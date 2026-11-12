package main

import (
	"bytes"
	"encoding/json"
	"encoding/xml"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"
)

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
func keys(baseURL, page string, selectable bool) string {
	first, action := "Refresh", baseURL+"?page="+page
	if selectable {
		first, action = "Open", "SoftKey:Select"
	}
	parent := "calendar"
	if page == "calendar" {
		parent = "menu"
	}
	out := ""
	for _, k := range [][3]string{{first, action, "1"}, {"Today", baseURL + "?page=calendar-today", "2"}, {"Home", baseURL + "?page=menu", "3"}, {"Back", baseURL + "?page=" + parent, "4"}} {
		out += "<SoftKeyItem><Name>" + k[0] + "</Name><URL>" + escaped(k[1]) + "</URL><Position>" + k[2] + "</Position></SoftKeyItem>"
	}
	return out
}
func textPage(baseURL, title, prompt, body, page string) string {
	return "<?xml version=\"1.0\" encoding=\"UTF-8\"?><CiscoIPPhoneText><Title>" + escaped(short(title, 31)) + "</Title><Prompt>" + escaped(short(prompt, 31)) + "</Prompt><Text>" + escaped(body) + "</Text>" + keys(baseURL, page, false) + "</CiscoIPPhoneText>\n"
}
func eventWhen(e Event, zone *time.Location) string {
	a, b := time.Unix(e.StartEpoch, 0).In(zone), time.Unix(e.EndEpoch, 0).In(zone)
	if e.AllDay {
		return "All day"
	}
	if a.Format("20060102") == b.Format("20060102") {
		return a.Format("15:04") + "–" + b.Format("15:04")
	}
	return a.Format("01/02 15:04") + "–" + b.Format("01/02 15:04")
}
func dayEvents(events []Event, day time.Time) []Event {
	out := []Event{}
	for _, e := range events {
		if overlaps(e, day, day.AddDate(0, 0, 1)) {
			out = append(out, e)
		}
	}
	return out
}
func render(snapshot Snapshot, out string, now time.Time, zone *time.Location, baseURL string) error {
	if err := os.MkdirAll(out, 0755); err != nil {
		return err
	}
	today := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, zone)
	tomorrow := today.AddDate(0, 0, 1)
	todayList, tomorrowList := dayEvents(snapshot.Events, today), dayEvents(snapshot.Events, tomorrow)
	visible := todayList
	if len(visible) == 0 {
		for _, e := range snapshot.Events {
			if e.EndEpoch >= now.Unix() {
				visible = append(visible, e)
				if len(visible) == 5 {
					break
				}
			}
		}
	}
	if len(visible) > 20 {
		visible = visible[:20]
	}
	files := map[string]string{}
	for n, day := range []time.Time{today, tomorrow} {
		label, page, filename := "Today", "calendar-today", "today.xml"
		if n == 1 {
			label, page, filename = "Tomorrow", "calendar-tomorrow", "tomorrow.xml"
		}
		lines := []string{}
		for _, e := range dayEvents(snapshot.Events, day) {
			lines = append(lines, eventWhen(e, zone)+"  "+e.Title)
		}
		if len(lines) == 0 {
			lines = append(lines, "No events.")
		}
		files[filename] = textPage(baseURL, label+" "+day.Format("01/02"), "iCloud Calendar", strings.Join(lines, "\n"), page)
	}
	home := "<?xml version=\"1.0\" encoding=\"UTF-8\"?><CiscoIPPhoneIconFileMenu><Title>Calendar</Title><Prompt>" + escaped(short(now.Format("15:04")+" updated on router", 31)) + "</Prompt>"
	add := func(label, url string, icon int) {
		home += fmt.Sprintf("<MenuItem><Name>%s</Name><URL>%s</URL><IconIndex>%d</IconIndex></MenuItem>", escaped(short(label, 63)), escaped(url), icon)
	}
	for i, e := range visible {
		stamp := time.Unix(e.StartEpoch, 0).In(zone).Format("01/02 15:04")
		if len(todayList) > 0 {
			stamp = eventWhen(e, zone)
		}
		add(stamp+"  "+e.Title, fmt.Sprintf("%s?page=calendar-event-%d", baseURL, i), 0)
		body := e.Title + "\n" + eventWhen(e, zone) + "\nCalendar: " + e.Calendar
		if e.Location != "" {
			body += "\nLocation: " + e.Location
		}
		files[fmt.Sprintf("event-%d.xml", i)] = textPage(baseURL, "Event details", time.Unix(e.StartEpoch, 0).In(zone).Format("01/02 15:04"), body, fmt.Sprintf("calendar-event-%d", i))
	}
	if len(visible) == 0 {
		add("No upcoming events", baseURL+"?page=calendar-today", 0)
	}
	add(fmt.Sprintf("Tomorrow: %d events", len(tomorrowList)), baseURL+"?page=calendar-tomorrow", 0)
	add("Calendar reminders", baseURL+"?page=reminders", 1)
	for i, name := range []string{"calendar", "bell"} {
		home += fmt.Sprintf("<IconItem><Index>%d</Index><URL>%s/phone-icons/graphite/%s.png</URL></IconItem>", i, escaped(strings.TrimSuffix(baseURL, "/cgi-bin/phone")), name)
	}
	files["home.xml"] = home + keys(baseURL, "calendar", true) + "</CiscoIPPhoneIconFileMenu>\n"
	summary := "No upcoming events"
	for _, e := range snapshot.Events {
		if e.StartEpoch >= now.Unix() {
			summary = short(time.Unix(e.StartEpoch, 0).In(zone).Format("01/02 15:04")+"  "+e.Title, 63)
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
