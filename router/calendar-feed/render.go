package main

import (
	"bytes"
	"encoding/json"
	"encoding/xml"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
	"unicode/utf8"
)

// Titles and prompts stay within the 31-byte native limit, menu rows within 63.
const titleLimit = 31
const rowLimit = 63

func escaped(s string) string { var b bytes.Buffer; xml.EscapeText(&b, []byte(s)); return b.String() }

func short(s string, limit int) string {
	s = strings.Join(strings.Fields(s), " ")
	if len(s) <= limit {
		return s
	}
	s = s[:limit-3]
	for !utf8.ValidString(s) {
		s = s[:len(s)-1]
	}
	return s + "…"
}

// clip bounds a byte length without touching the spacing inside the label.
func clip(s string, limit int) string {
	if len(s) <= limit {
		return s
	}
	s = s[:limit-3]
	for !utf8.ValidString(s) {
		s = s[:len(s)-1]
	}
	return s + "…"
}

// rowLabel keeps the two-space separator between the time and the title and
// spends the remaining byte budget on the title.
func rowLabel(prefix, title string) string {
	room := rowLimit - len(prefix) - 2
	if room < 12 {
		room = 12
	}
	return prefix + "  " + short(title, room)
}

type key struct{ name, url, position string }

func keys(items ...key) string {
	out := ""
	for _, k := range items {
		out += "<SoftKeyItem><Name>" + escaped(k.name) + "</Name><URL>" + escaped(k.url) + "</URL><Position>" + k.position + "</Position></SoftKeyItem>"
	}
	return out
}

type row struct {
	label string
	url   string
	icon  int
}

func menuPage(iconBase, title, prompt string, rows []row, icons []string, ks ...key) string {
	out := "<?xml version=\"1.0\" encoding=\"UTF-8\"?><CiscoIPPhoneIconFileMenu><Title>" +
		escaped(short(title, titleLimit)) + "</Title><Prompt>" + escaped(short(prompt, titleLimit)) + "</Prompt>"
	for _, r := range rows {
		out += fmt.Sprintf("<MenuItem><Name>%s</Name><URL>%s</URL><IconIndex>%d</IconIndex></MenuItem>",
			escaped(clip(r.label, rowLimit)), escaped(r.url), r.icon)
	}
	for i, name := range icons {
		out += fmt.Sprintf("<IconItem><Index>%d</Index><URL>%s%s.png</URL></IconItem>", i, iconBase, name)
	}
	return out + keys(ks...) + "</CiscoIPPhoneIconFileMenu>\n"
}

func textPage(title, prompt, body string, ks ...key) string {
	return "<?xml version=\"1.0\" encoding=\"UTF-8\"?><CiscoIPPhoneText><Title>" + escaped(short(title, titleLimit)) +
		"</Title><Prompt>" + escaped(short(prompt, titleLimit)) + "</Prompt><Text>" + escaped(body) + "</Text>" +
		keys(ks...) + "</CiscoIPPhoneText>\n"
}

func startOfDay(t time.Time) time.Time {
	return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, t.Location())
}

func dayLabel(day time.Time) string { return day.Format("01/02 Mon") }

// whenLabel is the row prefix: today and tomorrow get a word, later days a date.
func whenLabel(e Event, now time.Time, zone *time.Location) string {
	start := time.Unix(e.StartEpoch, 0).In(zone)
	today := startOfDay(now)
	clock := start.Format("15:04")
	if e.AllDay {
		clock = "All day"
	}
	switch {
	case !start.Before(today) && start.Before(today.AddDate(0, 0, 1)):
		return "Today " + clock
	case !start.Before(today.AddDate(0, 0, 1)) && start.Before(today.AddDate(0, 0, 2)):
		return "Tomorrow " + clock
	default:
		return dayLabel(start) + " " + clock
	}
}

func spanOf(e Event, zone *time.Location) string {
	if e.AllDay {
		return "All day"
	}
	a, b := time.Unix(e.StartEpoch, 0).In(zone), time.Unix(e.EndEpoch, 0).In(zone)
	if a.Format("20060102") == b.Format("20060102") {
		return a.Format("15:04") + "–" + b.Format("15:04")
	}
	return a.Format("01/02 15:04") + "–" + b.Format("01/02 15:04")
}

// Timed events carry a clock, all-day events a calendar.
func rowIcon(e Event) int {
	if e.AllDay {
		return 1
	}
	return 0
}

func countLabel(n int) string {
	if n == 0 {
		return "No events"
	}
	if n == 1 {
		return "1 event"
	}
	return fmt.Sprintf("%d events", n)
}

// render writes one list of every event that has not ended yet plus one detail
// page per event. Nothing is dropped and nothing is capped: the phone scrolls.
func render(snapshot Snapshot, out string, now time.Time, zone *time.Location, baseURL string) error {
	if err := os.MkdirAll(out, 0755); err != nil {
		return err
	}
	iconBase := strings.TrimSuffix(baseURL, "/cgi-bin/phone") + "/phone-icons/graphite/"
	events := append([]Event{}, snapshot.Events...)
	sort.SliceStable(events, func(i, j int) bool { return events[i].StartEpoch < events[j].StartEpoch })

	page := func(name string) string { return baseURL + "?page=" + name }
	files := map[string]string{}

	// Detail pages use the event's index in this generation, so a list row can
	// link to them without a second lookup.
	for i, e := range events {
		start := time.Unix(e.StartEpoch, 0).In(zone)
		body := "Time: " + spanOf(e, zone) + "\nCalendar: " + e.Calendar
		if e.Location != "" {
			body += "\nLocation: " + short(e.Location, rowLimit)
		}
		files[fmt.Sprintf("event-%d.xml", i)] = textPage(e.Title, dayLabel(start), body,
			key{"Refresh", page(fmt.Sprintf("calendar-event-%d", i)), "1"},
			// The side keys stop answering inside an application, so the free
			// second slot leaves it in one press.
			key{"Exit", "Init:Services", "2"},
			key{"Home", page("menu"), "3"},
			key{"Back", page("calendar"), "4"})
	}

	rows := []row{}
	for i, e := range events {
		if e.EndEpoch < now.Unix() {
			continue
		}
		rows = append(rows, row{rowLabel(whenLabel(e, now, zone), e.Title),
			page(fmt.Sprintf("calendar-event-%d", i)), rowIcon(e)})
	}
	upcoming := len(rows)
	if upcoming == 0 {
		rows = append(rows, row{"No upcoming events", page("calendar"), 1})
	}
	files["home.xml"] = menuPage(iconBase, "Calendar", "Upcoming · "+countLabel(upcoming), rows,
		[]string{"clock", "calendar"},
		key{"Open", "SoftKey:Select", "1"},
		key{"Reminders", page("reminders"), "2"},
		key{"Home", page("menu"), "3"},
		key{"Back", page("menu"), "4"})

	summary := "No upcoming events"
	for _, e := range events {
		if e.EndEpoch >= now.Unix() {
			summary = rowLabel(time.Unix(e.StartEpoch, 0).In(zone).Format("01/02 15:04"), e.Title)
			break
		}
	}
	files["phone-summary.txt"] = summary + "\n"
	files["source"] = "public-ics\n"
	files["status"] = "ok\n"
	files["meta_epoch"] = fmt.Sprintf("%d\n", now.Unix())
	files["max_age"] = "7200\n"
	files["meta.txt"] = fmt.Sprintf("generated_epoch=%d\nstatus=ok\nsource=public-ics\n", now.Unix())
	data, err := json.Marshal(snapshot)
	if err != nil {
		return err
	}
	files["snapshot.json"] = string(data) + "\n"
	for name, body := range files {
		if err := os.WriteFile(filepath.Join(out, name), []byte(body), 0644); err != nil {
			return err
		}
	}
	return nil
}
