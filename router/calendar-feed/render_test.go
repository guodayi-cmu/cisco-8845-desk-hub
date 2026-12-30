package main

import (
	"encoding/xml"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const phoneURL = "http://192.0.2.1:8089/cgi-bin/phone"

type pageDoc struct {
	Title  string `xml:"Title"`
	Prompt string `xml:"Prompt"`
	Items  []struct {
		Name      string `xml:"Name"`
		URL       string `xml:"URL"`
		IconIndex string `xml:"IconIndex"`
	} `xml:"MenuItem"`
	Icons []struct {
		Index string `xml:"Index"`
		URL   string `xml:"URL"`
	} `xml:"IconItem"`
	Keys []struct {
		Name     string `xml:"Name"`
		URL      string `xml:"URL"`
		Position string `xml:"Position"`
	} `xml:"SoftKeyItem"`
}

func readPage(t *testing.T, folder, name string) pageDoc {
	t.Helper()
	data, err := os.ReadFile(filepath.Join(folder, name))
	if err != nil {
		t.Fatal(err)
	}
	var doc pageDoc
	if err := xml.Unmarshal(data, &doc); err != nil {
		t.Fatalf("%s: %v", name, err)
	}
	return doc
}

func keyURL(doc pageDoc, position string) string {
	for _, k := range doc.Keys {
		if k.Position == position {
			return k.URL
		}
	}
	return ""
}

func renderFixture(t *testing.T, events []Event, now time.Time, zone *time.Location) string {
	t.Helper()
	folder := t.TempDir()
	snapshot := Snapshot{1, "public-ics", "ok", now.UTC().Format(time.RFC3339), zone.String(), events}
	if err := render(snapshot, folder, now, zone, phoneURL); err != nil {
		t.Fatal(err)
	}
	return folder
}

func TestOneListHoldsEveryOpenEvent(t *testing.T) {
	events := parseFixture(t,
		event("UID:a\nDTSTART;TZID=UTC:20261112T101500\nDTEND;TZID=UTC:20261112T111500\nSUMMARY:Design review\nLOCATION:Studio\n")+
			event("UID:b\nDTSTART;TZID=UTC:20261112T140000\nDTEND;TZID=UTC:20261112T150000\nSUMMARY:Studio kickoff\n")+
			event("UID:c\nDTSTART;TZID=UTC:20261113T090000\nDTEND;TZID=UTC:20261113T100000\nSUMMARY:Weekly sync\n")+
			event("UID:d\nDTSTART;VALUE=DATE:20261115\nDTEND;VALUE=DATE:20261116\nSUMMARY:Offsite\n"))
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 8, 0, 0, 0, zone)
	folder := renderFixture(t, events, now, zone)

	home := readPage(t, folder, "home.xml")
	if home.Title != "Calendar" || home.Prompt != "Upcoming · 4 events" {
		t.Fatalf("home header: %q %q", home.Title, home.Prompt)
	}
	want := []string{
		"Today 10:15  Design review",
		"Today 14:00  Studio kickoff",
		"Tomorrow 09:00  Weekly sync",
		"11/15 Sun All day  Offsite",
	}
	if len(home.Items) != len(want) {
		t.Fatalf("home rows: %d", len(home.Items))
	}
	for i, label := range want {
		if home.Items[i].Name != label {
			t.Fatalf("row %d: %q", i, home.Items[i].Name)
		}
	}
	for i, item := range home.Items {
		wantIcon := "0"
		if i == 3 {
			wantIcon = "1"
		}
		if item.IconIndex != wantIcon {
			t.Fatalf("row %d icon index %q, want %q", i, item.IconIndex, wantIcon)
		}
	}
	if len(home.Icons) != 2 || home.Icons[0].URL != "http://192.0.2.1:8089/phone-icons/graphite/clock.png" ||
		home.Icons[1].URL != "http://192.0.2.1:8089/phone-icons/graphite/calendar.png" {
		t.Fatalf("home icons: %+v", home.Icons)
	}
	if keyURL(home, "1") != "SoftKey:Select" || keyURL(home, "2") != phoneURL+"?page=reminders" ||
		keyURL(home, "3") != phoneURL+"?page=menu" || keyURL(home, "4") != phoneURL+"?page=menu" {
		t.Fatalf("home keys: %+v", home.Keys)
	}

	for _, name := range []string{"today.xml", "tomorrow.xml", "week.xml"} {
		if _, err := os.Stat(filepath.Join(folder, name)); err == nil {
			t.Fatalf("%s must not be generated any more", name)
		}
	}

	for _, item := range home.Items {
		id := item.URL[strings.LastIndex(item.URL, "-")+1:]
		if _, err := os.Stat(filepath.Join(folder, "event-"+id+".xml")); err != nil {
			t.Fatalf("row %q points at a missing detail page", item.Name)
		}
	}

	detail := readPage(t, folder, "event-0.xml")
	if detail.Title != "Design review" || detail.Prompt != "11/12 Thu" {
		t.Fatalf("detail page: %+v", detail)
	}
	if keyURL(detail, "2") != "Init:Services" || keyURL(detail, "4") != phoneURL+"?page=calendar" ||
		keyURL(detail, "3") != phoneURL+"?page=menu" {
		t.Fatalf("detail keys: %+v", detail.Keys)
	}
	data, _ := os.ReadFile(filepath.Join(folder, "event-0.xml"))
	if !strings.Contains(string(data), "Location: Studio") || !strings.Contains(string(data), "Time: 10:15–11:15") {
		t.Fatal("detail page lost the time or the location")
	}
}

func TestEmptyCalendarStillOffersThePage(t *testing.T) {
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 8, 0, 0, 0, zone)
	folder := renderFixture(t, nil, now, zone)

	home := readPage(t, folder, "home.xml")
	if len(home.Items) != 1 || home.Items[0].Name != "No upcoming events" {
		t.Fatalf("empty home: %+v", home.Items)
	}
	if home.Prompt != "Upcoming · No events" {
		t.Fatalf("empty prompt: %q", home.Prompt)
	}
	if keyURL(home, "1") != "SoftKey:Select" {
		t.Fatalf("empty home keys: %+v", home.Keys)
	}
	summary, _ := os.ReadFile(filepath.Join(folder, "phone-summary.txt"))
	if strings.TrimSpace(string(summary)) != "No upcoming events" {
		t.Fatalf("summary: %q", summary)
	}
}

func TestFinishedEventsLeaveTheListButKeepTheirPage(t *testing.T) {
	events := parseFixture(t,
		event("UID:done\nDTSTART;TZID=UTC:20261112T090000\nDTEND;TZID=UTC:20261112T100000\nSUMMARY:Finished\n")+
			event("UID:now\nDTSTART;TZID=UTC:20261112T101500\nDTEND;TZID=UTC:20261112T111500\nSUMMARY:Running\n")+
			event("UID:next\nDTSTART;TZID=UTC:20261112T140000\nDTEND;TZID=UTC:20261112T150000\nSUMMARY:Later\n"))
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 10, 30, 0, 0, zone)
	folder := renderFixture(t, events, now, zone)

	home := readPage(t, folder, "home.xml")
	if home.Prompt != "Upcoming · 2 events" || len(home.Items) != 2 {
		t.Fatalf("home: %q %+v", home.Prompt, home.Items)
	}
	if home.Items[0].Name != "Today 10:15  Running" || home.Items[1].Name != "Today 14:00  Later" {
		t.Fatalf("rows: %+v", home.Items)
	}
	if _, err := os.Stat(filepath.Join(folder, "event-0.xml")); err != nil {
		t.Fatal("the finished event lost its detail page")
	}
	summary, _ := os.ReadFile(filepath.Join(folder, "phone-summary.txt"))
	if strings.TrimSpace(string(summary)) != "11/12 10:15  Running" {
		t.Fatalf("summary should name the running event: %q", summary)
	}
}

func TestLongListIsNeverTruncated(t *testing.T) {
	body := ""
	for i := 0; i < 60; i++ {
		day := 12 + i%6
		hour := 8 + i%10
		body += event("UID:many" + string(rune('a'+i%26)) + string(rune('a'+i/26)) +
			"\nDTSTART;TZID=UTC:202611" + two(day) + "T" + two(hour) + "0000" +
			"\nDTEND;TZID=UTC:202611" + two(day) + "T" + two(hour) + "3000" +
			"\nSUMMARY:Event " + string(rune('A'+i%26)) + "\n")
	}
	events := parseFixture(t, body)
	if len(events) != 60 {
		t.Fatalf("fixture events: %d", len(events))
	}
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 8, 0, 0, 0, zone)
	folder := renderFixture(t, events, now, zone)

	home := readPage(t, folder, "home.xml")
	if len(home.Items) != 60 {
		t.Fatalf("the list dropped events: %d", len(home.Items))
	}
	if home.Prompt != "Upcoming · 60 events" {
		t.Fatalf("prompt: %q", home.Prompt)
	}
	seen := map[string]bool{}
	for _, item := range home.Items {
		id := item.URL[strings.LastIndex(item.URL, "-")+1:]
		if seen[id] {
			t.Fatalf("duplicate detail page %s", id)
		}
		seen[id] = true
		if _, err := os.Stat(filepath.Join(folder, "event-"+id+".xml")); err != nil {
			t.Fatalf("row %q points at a missing detail page", item.Name)
		}
	}
	pages, _ := filepath.Glob(filepath.Join(folder, "event-*.xml"))
	if len(pages) != 60 {
		t.Fatalf("detail pages: %d", len(pages))
	}
}

func TestRowsStayInsideTheNativeByteLimits(t *testing.T) {
	events := parseFixture(t, event("UID:long\nDTSTART;TZID=UTC:20261112T090000\nDTEND;TZID=UTC:20261112T100000\nSUMMARY:Class & <Demo> with a very long title that keeps going and going and going\nLOCATION:Building three room two zero one\n"))
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 8, 0, 0, 0, zone)
	folder := renderFixture(t, events, now, zone)

	files, _ := filepath.Glob(filepath.Join(folder, "*.xml"))
	for _, path := range files {
		data, _ := os.ReadFile(path)
		var doc pageDoc
		if err := xml.Unmarshal(data, &doc); err != nil {
			t.Fatalf("%s: %v", path, err)
		}
		if len(doc.Title) > 31 || len(doc.Prompt) > 31 {
			t.Fatalf("%s exceeds the 31-byte title or prompt limit", path)
		}
		for _, item := range doc.Items {
			if len(item.Name) > 63 {
				t.Fatalf("%s row exceeds the 63-byte menu limit: %q", path, item.Name)
			}
		}
	}
}

func two(n int) string {
	if n < 10 {
		return "0" + string(rune('0'+n))
	}
	return string(rune('0'+n/10)) + string(rune('0'+n%10))
}
