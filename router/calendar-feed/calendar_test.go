package main

import (
	"encoding/xml"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func fixture(events string) string {
	return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//8845 Test//EN\r\n" + strings.ReplaceAll(events, "\n", "\r\n") + "END:VCALENDAR\r\n"
}
func event(body string) string { return "BEGIN:VEVENT\n" + body + "END:VEVENT\n" }
func parseFixture(t *testing.T, events string) []Event {
	t.Helper()
	zone, _ := time.LoadLocation("UTC")
	since := time.Date(2026, 11, 12, 0, 0, 0, 0, zone)
	result, err := parseCalendar(strings.NewReader(fixture(events)), since, since.AddDate(0, 0, 8), zone)
	if err != nil {
		t.Fatal(err)
	}
	return result
}
func TestRecurrenceExceptionsOverridesAndStableIDs(t *testing.T) {
	master := event("UID:repeat\nDTSTART;TZID=UTC:20261112T090000\nDTEND;TZID=UTC:20261112T100000\nSUMMARY:Class\nRRULE:FREQ=DAILY;COUNT=5\nEXDATE;TZID=UTC:20261113T090000\nRDATE;TZID=UTC:20261118T090000\n")
	override := event("UID:repeat\nRECURRENCE-ID;TZID=UTC:20261114T090000\nDTSTART;TZID=UTC:20261114T110000\nDTEND;TZID=UTC:20261114T120000\nSUMMARY:Rescheduled class\n")
	cancelled := event("UID:repeat\nRECURRENCE-ID;TZID=UTC:20261115T090000\nSTATUS:CANCELLED\n")
	got := parseFixture(t, master+override+cancelled)
	if len(got) != 4 {
		t.Fatalf("expected 4 actual occurrences, got %d", len(got))
	}
	if got[1].Title != "Rescheduled class" || got[1].Start != "2026-11-14T11:00:00Z" {
		t.Fatalf("override did not replace original: %+v", got[1])
	}
	shiftedOverride := strings.ReplaceAll(override, "20261114T110000", "20261114T130000")
	shiftedOverride = strings.ReplaceAll(shiftedOverride, "20261114T120000", "20261114T140000")
	shifted := parseFixture(t, master+shiftedOverride+cancelled)
	if shifted[1].ID != got[1].ID {
		t.Fatal("rescheduling changed occurrence identity")
	}
}
func TestFloatingAndUTC(t *testing.T) {
	got := parseFixture(t, event("UID:floating\nDTSTART:20261112T090000\nDTEND:20261112T100000\nSUMMARY:Floating time\n")+event("UID:utc\nDTSTART:20261112T030000Z\nDTEND:20261112T040000Z\nSUMMARY:UTC\n"))
	if len(got) != 2 || got[1].Start != "2026-11-12T09:00:00Z" || got[1].Title != "Floating time" {
		t.Fatal(got)
	}
}
func TestDSTPreservesLocalWallTime(t *testing.T) {
	zone, _ := time.LoadLocation("UTC")
	since := time.Date(2026, 10, 24, 0, 0, 0, 0, zone)
	ics := fixture(event("UID:dst\nDTSTART;TZID=America/New_York:20261025T090000\nDTEND;TZID=America/New_York:20261025T100000\nRRULE:FREQ=WEEKLY;COUNT=2\n"))
	got, err := parseCalendar(strings.NewReader(ics), since, since.AddDate(0, 0, 10), zone)
	if err != nil || len(got) != 2 {
		t.Fatalf("%v %v", got, err)
	}
	if got[0].Start != "2026-10-25T13:00:00Z" || got[1].Start != "2026-11-01T14:00:00Z" {
		t.Fatal(got)
	}
}
func TestAllDayCrossDayAndExclusiveEnd(t *testing.T) {
	got := parseFixture(t, event("UID:all-day\nDTSTART;VALUE=DATE:20261111\nDTEND;VALUE=DATE:20261114\nSUMMARY:Overnight event\n"))
	zone, _ := time.LoadLocation("UTC")
	today := time.Date(2026, 11, 12, 0, 0, 0, 0, zone)
	if len(got) != 1 || !got[0].AllDay {
		t.Fatal(got)
	}
	if !overlaps(got[0], today, today.AddDate(0, 0, 1)) {
		t.Fatal("the all-day event must cover today")
	}
	if overlaps(got[0], today.AddDate(0, 0, 2), today.AddDate(0, 0, 3)) {
		t.Fatal("the exclusive end date must not cover the following day")
	}
}
func TestUnknownTimezoneAndFutureRangeAreRejected(t *testing.T) {
	zone, _ := time.LoadLocation("UTC")
	since := time.Date(2026, 11, 12, 0, 0, 0, 0, zone)
	for _, body := range []string{"UID:bad\nDTSTART;TZID=Custom/Unknown:20261112T090000\n", "UID:bad\nRECURRENCE-ID;RANGE=THISANDFUTURE:20261112T090000\nDTSTART:20261112T100000\n"} {
		_, err := parseCalendar(strings.NewReader(fixture(event(body))), since, since.AddDate(0, 0, 8), zone)
		if err == nil {
			t.Fatal("unsupported timezone/range must not produce guessed dates")
		}
	}
}
func TestExpansionIsBounded(t *testing.T) {
	zone, _ := time.LoadLocation("UTC")
	since := time.Date(2026, 11, 12, 0, 0, 0, 0, zone)
	_, err := parseCalendar(strings.NewReader(fixture(event("UID:huge\nDTSTART:20000101T000000Z\nRRULE:FREQ=SECONDLY\n"))), since, since.AddDate(0, 0, 8), zone)
	if err == nil {
		t.Fatal("unbounded recurrence accepted")
	}
}
func TestRenderedXMLAndByteLimits(t *testing.T) {
	events := parseFixture(t, event("UID:safe\nDTSTART:20261112T090000\nDTEND:20261112T100000\nSUMMARY:Class & <Demo> 𝄞𝅘𝅥𝅘𝅥𝅮𝅘𝅥𝄞𝅘𝅥𝅘𝅥𝅮𝅘𝅥𝄞𝅘𝅥𝅘𝅥𝅮𝅘𝅥𝄞𝅘𝅥𝅘𝅥𝅮𝅘𝅥𝄞𝅘𝅥𝅘𝅥𝅮𝅘𝅥\n"))
	zone, _ := time.LoadLocation("UTC")
	now := time.Date(2026, 11, 12, 8, 0, 0, 0, zone)
	snapshot := Snapshot{1, "public-ics", "ok", now.UTC().Format(time.RFC3339), zone.String(), events}
	folder := t.TempDir()
	if err := render(snapshot, folder, now, zone, "http://192.0.2.1:8089/cgi-bin/phone"); err != nil {
		t.Fatal(err)
	}
	files, _ := filepath.Glob(filepath.Join(folder, "*.xml"))
	if len(files) < 2 {
		t.Fatal("missing pages")
	}
	for _, path := range files {
		data, _ := os.ReadFile(path)
		var doc struct {
			Title  string `xml:"Title"`
			Prompt string `xml:"Prompt"`
			Items  []struct {
				Name string `xml:"Name"`
			} `xml:"MenuItem"`
		}
		if err := xml.Unmarshal(data, &doc); err != nil {
			t.Fatal(err)
		}
		if len(doc.Title) > 31 || len(doc.Prompt) > 31 {
			t.Fatal("native field byte limit")
		}
		for _, item := range doc.Items {
			if len(item.Name) > 63 {
				t.Fatal("menu byte limit")
			}
		}
	}
}
