package main

// The ICS and RRULE engines are the pinned libraries used by xdamman/ics-cli.
// This adapter adds exclusions, detached overrides, bounded expansion, and the
// existing Cisco snapshot format. It never fetches or prints subscription URLs.
import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"sort"
	"strconv"
	"strings"
	"time"
	_ "time/tzdata"

	ical "github.com/arran4/golang-ical"
	"github.com/teambition/rrule-go"
)

const maxEvents = 200
const maxIterations = 100000

type Event struct {
	ID         string `json:"id"`
	Start      string `json:"start"`
	End        string `json:"end"`
	StartEpoch int64  `json:"startEpoch"`
	EndEpoch   int64  `json:"endEpoch"`
	AllDay     bool   `json:"allDay"`
	Title      string `json:"title"`
	Location   string `json:"location"`
	Calendar   string `json:"calendar"`
}

type Snapshot struct {
	SchemaVersion int     `json:"schemaVersion"`
	Source        string  `json:"source"`
	Status        string  `json:"status"`
	GeneratedAt   string  `json:"generatedAt"`
	TimeZone      string  `json:"timeZone"`
	Events        []Event `json:"events"`
}

func prop(e *ical.VEvent, name string) *ical.IANAProperty {
	return e.GetProperty(ical.ComponentProperty(name))
}
func value(e *ical.VEvent, name string) string {
	if p := prop(e, name); p != nil {
		return p.Value
	}
	return ""
}
func text(s string) string {
	return strings.NewReplacer("\\n", "\n", "\\N", "\n", "\\,", ",", "\\;", ";", "\\\\", "\\").Replace(s)
}
func parameter(p *ical.IANAProperty, key string) string {
	for k, values := range p.ICalParameters {
		if strings.EqualFold(k, key) && len(values) > 0 {
			return strings.Trim(values[0], "\"")
		}
	}
	return ""
}
func stamp(p *ical.IANAProperty, raw string, floating *time.Location) (time.Time, bool, error) {
	if p == nil {
		return time.Time{}, false, errors.New("missing event timestamp")
	}
	allDay := parameter(p, "VALUE") == "DATE" || len(raw) == 8
	zone := floating
	if tz := parameter(p, "TZID"); tz != "" {
		var err error
		zone, err = time.LoadLocation(tz)
		if err != nil {
			return time.Time{}, false, errors.New("unsupported event timezone")
		}
	}
	layout := "20060102T150405"
	if allDay {
		layout = "20060102"
	} else if strings.HasSuffix(raw, "Z") {
		layout = "20060102T150405Z"
		zone = time.UTC
	}
	t, err := time.ParseInLocation(layout, raw, zone)
	if err != nil {
		return time.Time{}, false, errors.New("invalid event timestamp")
	}
	return t, allDay, nil
}
func eventTime(e *ical.VEvent, name string, zone *time.Location) (time.Time, bool, error) {
	p := prop(e, name)
	if p == nil {
		return time.Time{}, false, errors.New("missing event timestamp")
	}
	return stamp(p, p.Value, zone)
}

type template struct {
	raw        *ical.VEvent
	start, end time.Time
	allDay     bool
	daySpan    int
}

func eventTemplate(e *ical.VEvent, zone *time.Location, fallback *template) (template, error) {
	t := template{raw: e}
	var err error
	t.start, t.allDay, err = eventTime(e, "DTSTART", zone)
	if err != nil {
		return t, err
	}
	if prop(e, "DTEND") != nil {
		t.end, _, err = eventTime(e, "DTEND", zone)
		if err != nil {
			return t, err
		}
	} else if duration := value(e, "DURATION"); duration != "" {
		// RFC durations are normally emitted as DTEND by iCloud. Support the
		// standard week/day/time form without treating months as minutes.
		rest := strings.TrimPrefix(duration, "P")
		if rest == duration {
			return t, errors.New("invalid duration")
		}
		seconds, number, inTime := int64(0), "", false
		for _, r := range rest {
			if r >= '0' && r <= '9' {
				number += string(r)
				continue
			}
			if r == 'T' && number == "" {
				inTime = true
				continue
			}
			n, e := strconv.ParseInt(number, 10, 32)
			if e != nil {
				return t, errors.New("invalid duration")
			}
			number = ""
			switch {
			case r == 'W' && !inTime:
				seconds += n * 604800
			case r == 'D' && !inTime:
				seconds += n * 86400
			case r == 'H' && inTime:
				seconds += n * 3600
			case r == 'M' && inTime:
				seconds += n * 60
			case r == 'S' && inTime:
				seconds += n
			default:
				return t, errors.New("unsupported duration")
			}
		}
		if number != "" {
			return t, errors.New("invalid duration")
		}
		t.end = t.start.Add(time.Duration(seconds) * time.Second)
	} else if fallback != nil {
		if t.allDay {
			t.end = t.start.AddDate(0, 0, fallback.daySpan)
		} else {
			t.end = t.start.Add(fallback.end.Sub(fallback.start))
		}
	} else if t.allDay {
		t.end = t.start.AddDate(0, 0, 1)
	} else {
		t.end = t.start
	}
	if t.end.Before(t.start) {
		return t, errors.New("event ends before start")
	}
	if t.allDay {
		a := time.Date(t.start.Year(), t.start.Month(), t.start.Day(), 0, 0, 0, 0, time.UTC)
		b := time.Date(t.end.Year(), t.end.Month(), t.end.Day(), 0, 0, 0, 0, time.UTC)
		t.daySpan = int(b.Sub(a).Hours() / 24)
	}
	return t, nil
}
func occurrence(t template, original, start time.Time, calendar string, master *template) Event {
	end := start.Add(t.end.Sub(t.start))
	if t.allDay {
		end = start.AddDate(0, 0, t.daySpan)
	}
	title, location := value(t.raw, "SUMMARY"), value(t.raw, "LOCATION")
	if master != nil {
		if title == "" {
			title = value(master.raw, "SUMMARY")
		}
		if location == "" {
			location = value(master.raw, "LOCATION")
		}
	}
	if title == "" {
		title = "Untitled event"
	}
	hash := sha256.Sum256([]byte(value(t.raw, "UID") + "\x00" + original.UTC().Format(time.RFC3339)))
	return Event{hex.EncodeToString(hash[:12]), start.UTC().Format(time.RFC3339), end.UTC().Format(time.RFC3339),
		start.Unix(), end.Unix(), t.allDay, text(title), text(location), text(calendar)}
}
func overlaps(e Event, since, until time.Time) bool {
	return e.StartEpoch < until.Unix() && (e.EndEpoch > since.Unix() || e.StartEpoch >= since.Unix())
}

func parseCalendar(reader io.Reader, since, until time.Time, zone *time.Location) ([]Event, error) {
	cal, err := ical.ParseCalendar(reader)
	if err != nil {
		return nil, errors.New("invalid iCalendar")
	}
	if len(cal.Events()) > 5000 {
		return nil, errors.New("too many event components")
	}
	calendar := "iCloud Calendar"
	for _, p := range cal.CalendarProperties {
		if p.IANAToken == "X-WR-CALNAME" {
			calendar = p.Value
		}
	}
	masters := map[string]*ical.VEvent{}
	overrides := map[string]map[int64]*ical.VEvent{}
	for _, e := range cal.Events() {
		uid := value(e, "UID")
		if uid == "" {
			return nil, errors.New("event UID missing")
		}
		if p := prop(e, "RECURRENCE-ID"); p != nil {
			if parameter(p, "RANGE") != "" {
				return nil, errors.New("RECURRENCE-ID RANGE is unsupported")
			}
			rid, _, er := stamp(p, p.Value, zone)
			if er != nil {
				return nil, er
			}
			if overrides[uid] == nil {
				overrides[uid] = map[int64]*ical.VEvent{}
			}
			overrides[uid][rid.Unix()] = e
		} else {
			masters[uid] = e
		}
	}
	out := []Event{}
	iterations := 0
	for uid, raw := range masters {
		if value(raw, "STATUS") == "CANCELLED" {
			continue
		}
		t, er := eventTemplate(raw, zone, nil)
		if er != nil {
			return nil, er
		}
		set := rrule.Set{}
		set.DTStart(t.start)
		set.RDate(t.start)
		if rule := value(raw, "RRULE"); rule != "" {
			opts, e := rrule.StrToROptionInLocation(rule, t.start.Location())
			if e != nil {
				return nil, errors.New("invalid recurrence rule")
			}
			opts.Dtstart = t.start
			r, e := rrule.NewRRule(*opts)
			if e != nil {
				return nil, errors.New("invalid recurrence rule")
			}
			set.RRule(r)
		}
		for _, kind := range []string{"RDATE", "EXDATE"} {
			for _, p := range raw.GetProperties(ical.ComponentProperty(kind)) {
				for _, rawDate := range strings.Split(p.Value, ",") {
					d, _, e := stamp(p, rawDate, zone)
					if e != nil {
						return nil, e
					}
					if kind == "RDATE" {
						set.RDate(d)
					} else {
						set.ExDate(d)
					}
				}
			}
		}
		iterator := set.Iterator()
		for next, ok := iterator(); ok; next, ok = iterator() {
			iterations++
			if iterations > maxIterations {
				return nil, errors.New("recurrence expansion limit reached")
			}
			if !next.Before(until) {
				break
			}
			if overrides[uid][next.Unix()] != nil {
				continue
			}
			e := occurrence(t, next, next, calendar, nil)
			if overlaps(e, since, until) {
				out = append(out, e)
			}
			if len(out) > maxEvents {
				return nil, errors.New("event window exceeds limit")
			}
		}
		for rid, detached := range overrides[uid] {
			if value(detached, "STATUS") == "CANCELLED" {
				continue
			}
			d, e := eventTemplate(detached, zone, &t)
			if e != nil {
				return nil, e
			}
			x := occurrence(d, time.Unix(rid, 0), d.start, calendar, &t)
			if overlaps(x, since, until) {
				out = append(out, x)
			}
		}
		delete(overrides, uid)
	}
	for _, detached := range overrides {
		for rid, raw := range detached {
			if value(raw, "STATUS") == "CANCELLED" {
				continue
			}
			t, e := eventTemplate(raw, zone, nil)
			if e != nil {
				return nil, e
			}
			x := occurrence(t, time.Unix(rid, 0), t.start, calendar, nil)
			if overlaps(x, since, until) {
				out = append(out, x)
			}
		}
	}
	if len(out) > maxEvents {
		return nil, errors.New("event window exceeds limit")
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].StartEpoch == out[j].StartEpoch {
			return out[i].ID < out[j].ID
		}
		return out[i].StartEpoch < out[j].StartEpoch
	})
	return out, nil
}
