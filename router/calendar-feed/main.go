package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/url"
	"os"
	"runtime"
	"syscall"
	"time"
)

func run() error {
	began := time.Now()
	input := flag.String("input", "", "local ICS file; never a subscription URL")
	output := flag.String("output", "", "new rendered generation directory")
	days := flag.Int("days", 8, "look-ahead days")
	tz := flag.String("timezone", "UTC", "floating and display timezone")
	base := flag.String("phone-url", "http://192.0.2.1:8089/cgi-bin/phone", "base URL for the phone CGI")
	at := flag.String("now", "", "test clock RFC3339")
	flag.Parse()
	if *input == "" || *output == "" || *days < 1 || *days > 31 {
		return fmt.Errorf("invalid calendar arguments")
	}
	address, err := url.Parse(*base)
	if err != nil || address.Scheme != "http" || address.Hostname() == "" ||
		address.User != nil || address.RawQuery != "" || address.Fragment != "" ||
		address.Path != "/cgi-bin/phone" {
		return fmt.Errorf("invalid phone URL")
	}
	zone, err := time.LoadLocation(*tz)
	if err != nil {
		return fmt.Errorf("invalid display timezone")
	}
	now := time.Now().In(zone)
	if *at != "" {
		now, err = time.Parse(time.RFC3339, *at)
		if err != nil {
			return fmt.Errorf("invalid clock")
		}
		now = now.In(zone)
	}
	file, err := os.Open(*input)
	if err != nil {
		return fmt.Errorf("cannot open feed")
	}
	defer file.Close()
	data, err := io.ReadAll(io.LimitReader(file, 2097153))
	if err != nil || len(data) > 2097152 {
		return fmt.Errorf("feed exceeds size limit")
	}
	trimmed := bytes.TrimSpace(data)
	if !bytes.HasPrefix(trimmed, []byte("BEGIN:VCALENDAR")) || !bytes.HasSuffix(trimmed, []byte("END:VCALENDAR")) {
		return fmt.Errorf("incomplete iCalendar")
	}
	since := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, zone)
	events, err := parseCalendar(bytes.NewReader(data), since, since.AddDate(0, 0, *days), zone)
	if err != nil {
		return err
	}
	snapshot := Snapshot{1, "public-ics", "ok", now.UTC().Format(time.RFC3339), *tz, events}
	if err = render(snapshot, *output, now, zone, *base); err != nil {
		return fmt.Errorf("cannot write rendered generation")
	}
	var usage syscall.Rusage
	syscall.Getrusage(syscall.RUSAGE_SELF, &usage)
	rss := usage.Maxrss
	if runtime.GOOS == "darwin" {
		rss /= 1024
	}
	cpu := float64(usage.Utime.Sec+usage.Stime.Sec) + float64(usage.Utime.Usec+usage.Stime.Usec)/1e6
	return json.NewEncoder(os.Stdout).Encode(map[string]any{"status": "ok", "events": len(events), "source": "public-ics", "elapsed_ms": time.Since(began).Milliseconds(), "peak_rss_kib": rss, "cpu_seconds": cpu})
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err.Error())
		os.Exit(1)
	}
}
