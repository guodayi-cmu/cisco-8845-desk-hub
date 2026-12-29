#!/usr/bin/env python3
"""Render synthetic documentation images from this repository's real code.

The phone screens come from the OpenWrt phone CGI and Go calendar renderer.
Every input is fictional and lives in this file. Requires Python 3.11+, Pillow,
and Go (offline-capable once modules are cached). No network access is made.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/images"
FONT_DIR = Path("/System/Library/Fonts")

C = {
    "bg": "#080b0b", "surface": "#0d1110", "surface2": "#131816",
    "ink": "#f3f5ec", "muted": "#8d9892", "line": "#262e2a", "line_strong": "#3d4943",
    "acid": "#c8ff55", "cyan": "#7bdcf7", "coral": "#ff8c68",
}
S = {"paper": "#f8faf9", "ink": "#233237", "muted": "#4b5c62", "accent": "#2d6573", "sel": "#bce4ee"}

SAMPLE_ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Desk Hub Synthetic Docs//EN
BEGIN:VEVENT
UID:demo-design@example.invalid
DTSTART:20261018T103000Z
DTEND:20261018T111500Z
SUMMARY:Design review
LOCATION:Studio
END:VEVENT
BEGIN:VEVENT
UID:demo-kickoff@example.invalid
DTSTART:20261018T130000Z
DTEND:20261018T140000Z
SUMMARY:Studio kickoff
LOCATION:Room A
END:VEVENT
BEGIN:VEVENT
UID:demo-weekly@example.invalid
DTSTART:20261018T153000Z
DTEND:20261018T160000Z
SUMMARY:Weekly sync
LOCATION:Online
END:VEVENT
BEGIN:VEVENT
UID:demo-pairing@example.invalid
DTSTART:20261019T090000Z
DTEND:20261019T094500Z
SUMMARY:Pairing session
LOCATION:Room B
END:VEVENT
BEGIN:VEVENT
UID:demo-offsite@example.invalid
DTSTART;VALUE=DATE:20261020
DTEND;VALUE=DATE:20261021
SUMMARY:Team offsite
END:VEVENT
END:VCALENDAR
"""


def font(size, mono=False, weight=None):
    candidates = (
        (FONT_DIR / "SFNSMono.ttf", FONT_DIR / "Menlo.ttc") if mono else
        (FONT_DIR / "SFNS.ttf",)
    )
    for path in candidates:
        if path.exists():
            try:
                index = 0
                if not mono and path.name == "SFNS.ttf" and weight:
                    index = 5 if weight >= 550 else 4
                f = ImageFont.truetype(str(path), size, index=index)
                return f
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def text(draw, xy, value, size, color, mono=False, weight=None, anchor=None):
    draw.text(xy, str(value), font=font(size, mono, weight), fill=color, anchor=anchor)


def text_w(value, size, mono=False):
    box = font(size, mono=mono).getbbox(str(value))
    return box[2] - box[0]


def wrap(value, size, max_w):
    lines, cur = [], ""
    for word in value.split():
        candidate = f"{cur} {word}".strip()
        if cur and text_w(candidate, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = candidate
    if cur:
        lines.append(cur)
    return lines


def rrect(draw, box, fill=None, outline=None, radius=12, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


ICON_DIR = ROOT / "router/files/srv/cisco/www/phone-icons/graphite"


def load_icon(name, size):
    """The real row icon from the repository, so the pictures show what ships."""
    path = ICON_DIR / f"{name}.png"
    if not path.is_file():
        return None
    return Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


def build_environment(work):
    t = Path(work)
    state, cal, runtime, settings = t / "state", t / "calendar", t / "runtime", t / "state" / "settings"
    for p in (state / "status", state / "messages", cal, runtime, settings):
        p.mkdir(parents=True, exist_ok=True)
    now = int(__import__("time").time())
    rows = [
        ("msg-3", "1003", "10:14", "Coffee on your desk?", "no"),
        ("msg-2", "1002", "10:02", "Build passed, ready for a call.", "no"),
        ("msg-1", "1001", "09:40", "Send it to my 8845.", "yes"),
    ]
    (state / "messages" / "index").write_text("\n".join(r[0] for r in rows) + "\n")
    for mid, sender, stamp, body, read in rows:
        target = "1001" if sender != "1001" else "1003"
        (state / "messages" / mid).write_text(
            f"From: {sender}\nTo: {target}\nDate: 10-18 {stamp}\nRead: {read}\nText: {body}\n"
        )
    (state / "status" / "inbox-summary").write_text("2 unread message(s)\n")
    (state / "status" / "weather-summary").write_text("21°C  Partly cloudy\n")
    (state / "status" / "weather.txt").write_text(
        "21°C  Partly cloudy\nFeels 21°C  |  Humidity 54%  |  Wind 12 km/h\n\n"
        "10-18  Clear  Low 14°  High 22°C  Precip 10%\n"
        "10-19  Rain  Low 13°  High 20°C  Precip 20%\n"
        "10-20  Cloudy  Low 12°  High 19°C  Precip 30%\n\n"
        "Open-Meteo | Updated 10:20\n"
    )
    (state / "status" / "weather-icons").write_text("partly\nsun\nrain\ncloud\n")
    (state / "status" / "weather_epoch").write_text(f"{now}\n")
    (state / "status" / "mac_epoch").write_text(f"{now}\n")
    (state / "status" / "mac.txt").write_text(
        "Mac running 6.4 hours\nmacOS 26.1\nLoad 0.38 / 10 cores\n"
        "Free memory 6.8 GiB\nFree disk 152.4 GiB\nSee extension status on the router.\n"
    )
    (state / "status" / "mac-summary").write_text("Mac running 6.4 hours\n")
    (runtime / "pbx-status").write_text(
        "PBX: running\n1001: registered, reachable\n1002: registered, reachable\n1003: registered, reachable\n"
    )
    (settings / "reminders_enabled").write_text("1\n")
    (settings / "reminder_lead").write_text("10\n")
    (settings / "mac_actions_enabled").write_text("1\n")

    ics_path = t / "sample.ics"
    ics_path.write_text(SAMPLE_ICS)
    env = dict(os.environ, GOPROXY="off", GOSUMDB="off", CGO_ENABLED="0")
    subprocess.run(
        ["go", "run", ".", "--input", str(ics_path), "--output", str(cal),
         "--now", "2026-10-18T10:20:00Z", "--timezone", "UTC",
         "--phone-url", "http://192.0.2.1:8089/cgi-bin/phone"],
        cwd=ROOT / "router/calendar-feed", env=env, check=True, stdout=subprocess.DEVNULL,
    )
    store = t / "store"
    store.write_text('#!/bin/sh\nif [ "$1" = read-message ]; then exit 0; fi\nexit 0\n')
    store.chmod(0o755)
    cgi = t / "phone"
    cgi.write_text((ROOT / "router/files/srv/cisco/www/cgi-bin/phone").read_text().replace("@DISPLAY_TIMEZONE@", "UTC"))
    run_env = dict(os.environ, CISCO_STATE_DIR=str(state), CALENDAR_DIR=str(cal), CISCO_STATUS_DIR=str(runtime), CISCO_STORE=str(store))
    return run_env, cgi, cal


def phone_query(env, cgi, query):
    res = subprocess.run(["/bin/sh", str(cgi)], env=dict(env, QUERY_STRING=query), capture_output=True, check=True)
    body = res.stdout.split(b"\r\n\r\n", 1)[-1]
    return ET.fromstring(body)


def draw_screen(xml_root):
    img = Image.new("RGB", (800, 480), S["paper"])
    draw = ImageDraw.Draw(img)
    tag = xml_root.tag
    title = xml_root.findtext("Title") or "Desk Hub"
    prompt = xml_root.findtext("Prompt")
    text(draw, (400, 36), title, 26, S["ink"], weight=520, anchor="mm")
    if prompt:
        text(draw, (400, 86), prompt, 19, S["muted"], anchor="mm")
    if tag == "CiscoIPPhoneInput":
        label = xml_root.find("InputItem")
        label = label.findtext("DisplayName") if label is not None else "Message"
        text(draw, (64, 124), label, 19, S["muted"])
        rrect(draw, (64, 152, 736, 208), fill="#ffffff", outline=S["accent"], radius=3, width=2)
    elif tag in ("CiscoIPPhoneText", "CiscoIPPhoneInput"):
        y = 138 if prompt else 118
        for line in (xml_root.findtext("Text") or "").split("\n"):
            if line.strip():
                text(draw, (64, y), line, 21, S["ink"])
            y += 34
    else:
        items = xml_root.findall("MenuItem")
        icons = {item.findtext("Index"): (item.findtext("URL") or "").rsplit("/", 1)[-1].removesuffix(".png")
                 for item in xml_root.findall("IconItem")}
        start_y = 112 if prompt else 96
        visible = items[:5]
        row_h = min(64, max(46, (410 - start_y) // max(1, len(visible))))
        for i, item in enumerate(visible):
            top = start_y + i * row_h
            cy = top + (row_h - 6) // 2
            if i == 0:
                draw.rectangle((62, top, 738, top + row_h - 6), fill=S["sel"])
            text(draw, (92, cy), item.findtext("Name") or "", 23, S["ink"], anchor="lm")
            glyph = load_icon(icons.get(item.findtext("IconIndex") or "", ""), 44)
            if glyph is not None:
                img.paste(glyph, (688, cy - 22), glyph)
    draw.rectangle((0, 426, 800, 480), fill="#eef3f2")
    for key in sorted(xml_root.findall("SoftKeyItem"), key=lambda k: int(k.findtext("Position") or 0))[:4]:
        pos = int(key.findtext("Position") or 1)
        text(draw, (pos * 200 - 100, 453), key.findtext("Name"), 21, S["ink"], anchor="mm")
    draw.rectangle((0, 0, 800, 64), fill=S["paper"])
    text(draw, (400, 35), title, 26, S["ink"], weight=520, anchor="mm")
    return img


def draw_device(screen):
    img = Image.new("RGB", (1280, 840), C["bg"])
    draw = ImageDraw.Draw(img)
    for r in (560, 420, 280):
        draw.ellipse((640 - r, 430 - int(r * 0.6), 640 + r, 430 + int(r * 0.6)), fill="#0f1715" if r > 300 else "#111c18")
    rrect(draw, (190, 28, 1090, 808), fill="#2c363b", outline="#4b5b62", radius=34, width=2)
    rrect(draw, (202, 40, 1078, 796), fill="#222b30", outline="#172024", radius=26, width=1)
    text(draw, (238, 76), "CISCO 8845", 15, "#a9b7bb", mono=True)
    text(draw, (1040, 76), "1001", 15, "#8ea3a9", mono=True, anchor="ra")
    draw.ellipse((625, 56, 655, 86), fill="#101a20", outline="#4c5b61", width=3)
    draw.ellipse((635, 66, 645, 76), fill="#274b5c")

    fx, fy = 280, 110
    img.paste(screen.resize((720, 432), Image.Resampling.LANCZOS), (fx, fy))
    draw.rectangle((fx, fy, fx + 720, fy + 432), outline="#0e171b", width=3)
    labels = ("1001", "Calendar", "Messages", "Weather", "Mac")
    for i, label in enumerate(labels):
        cy = fy + 38 + i * 88
        rrect(draw, (214, cy - 14, 250, cy + 14), fill="#29525f", outline="#6b8c98", radius=5)
        text(draw, (206, cy), label, 10, "#a9c8cf", mono=True, anchor="rm")
    for i in range(5):
        cy = fy + 38 + i * 88
        rrect(draw, (1030, cy - 14, 1066, cy + 14), fill="#29525f" if i == 0 else "#2c373d", outline="#6b8c98" if i == 0 else "#526169", radius=5)
        if i == 0:
            text(draw, (1078, cy), "1001", 11, "#d9f8ff", mono=True, anchor="lm")

    for i in range(4):
        cx = fx + 90 + i * 180
        rrect(draw, (cx - 20, 556, cx + 20, 572), fill="#3d4b52", outline="#6b7d85", radius=4)
    pad_x, pad_y = 478, 610
    pad_labels = (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("*", "0", "#"))
    for row in range(4):
        for col in range(3):
            x, y = pad_x + col * 52, pad_y + row * 38
            rrect(draw, (x, y, x + 42, y + 28), fill="#3a474e", outline="#151d21", radius=5)
            text(draw, (x + 21, y + 14), pad_labels[row][col], 14, "#e6f0f1", mono=True, anchor="mm")
    rrect(draw, (684, 638, 742, 696), fill="#46575f", outline="#182228", radius=28)
    rrect(draw, (702, 656, 724, 678), fill="#2b363c", outline="#182228", radius=10)
    rrect(draw, (634, 650, 674, 684), fill="#3a474e", outline="#182228", radius=5)
    text(draw, (654, 667), "<", 14, "#e6f0f1", mono=True, anchor="mm")

    draw.rounded_rectangle((836, 606, 936, 738), radius=46, fill="#172125", outline="#42535b", width=3)
    draw.rounded_rectangle((848, 592, 924, 626), radius=14, fill="#10181b", outline="#42535b", width=2)
    draw.line((866, 626, 866, 704), fill="#10181b", width=12)
    draw.line((906, 626, 906, 704), fill="#10181b", width=12)
    draw.arc((856, 672, 916, 728), 0, 180, fill="#10181b", width=12)
    text(draw, (640, 830), "Synthetic screen content rendered by the project's phone CGI.", 13, C["muted"], anchor="mm")
    return img


def phone_montage(screens):
    img = Image.new("RGB", (1440, 1080), C["bg"])
    draw = ImageDraw.Draw(img)
    text(draw, (56, 46), "Native menus on the 8845", 34, C["ink"], weight=600)
    text(draw, (56, 94), "Live XML generated from fictional sample state. The handset draws every menu itself.", 16, C["muted"])
    positions = ((48, 146), (732, 146), (48, 590), (732, 590))
    labels = ("DESK HUB HOME", "UPCOMING EVENTS", "WEATHER", "SIP TEXT INBOX")
    for (label, screen), (x, y) in zip(zip(labels, screens), positions):
        rrect(draw, (x, y, x + 660, y + 420), fill="#20292d", outline="#3c4c52", radius=20, width=2)
        draw.rectangle((x + 20, y + 18, x + 640, y + 378), fill="#080b0b")
        small = screen.resize((600, 360), Image.Resampling.LANCZOS)
        img.paste(small, (x + 30, y + 20))
        text(draw, (x + 24, y + 400), label, 12, C["cyan"], mono=True, anchor="lm")
    return img


def dashboard_image():
    img = Image.new("RGB", (1440, 980), C["bg"])
    draw = ImageDraw.Draw(img)
    draw.ellipse((760, -260, 1520, 420), fill="#101c1d")
    draw.ellipse((-240, 540, 420, 1180), fill="#111b14")
    rrect(draw, (24, 20, 1416, 960), fill="#0a0d0c", outline=C["line_strong"], radius=10)
    draw.line((264, 20, 264, 960), fill=C["line_strong"], width=1)

    rrect(draw, (46, 42, 92, 88), fill=C["acid"], radius=0)
    text(draw, (69, 65), "8845", 15, "#09100a", mono=True, anchor="mm")
    text(draw, (106, 52), "DESK HUB", 14, C["ink"], weight=700)
    for i, (num, name) in enumerate((("01", "Today"), ("02", "Messages"), ("03", "Controls"), ("04", "System"))):
        y = 140 + i * 48
        draw.line((40, y, 248, y), fill=C["line"], width=1)
        color = C["acid"] if i == 0 else C["muted"]
        text(draw, (50, y + 24), num, 10, color, mono=True, anchor="lm")
        text(draw, (82, y + 24), name, 14, color, anchor="lm")
    draw.ellipse((86, 690, 162, 766), outline=C["line_strong"], width=1)
    draw.ellipse((104, 708, 144, 748), outline="#3a4b35", width=1)
    draw.ellipse((119, 723, 129, 733), fill=C["acid"])
    text(draw, (46, 800), "Local network", 11, C["muted"])
    text(draw, (46, 820), "LAN only", 16, C["ink"], weight=600)
    text(draw, (46, 860), "CISCO DESK PHONE", 10, C["muted"], mono=True)
    text(draw, (46, 880), "8845 · 1001", 20, C["ink"], weight=600)

    mx = 306
    text(draw, (mx, 56), "LOCAL PHONE CONSOLE", 11, C["muted"], mono=True)
    draw.ellipse((1256, 53, 1268, 65), fill=C["acid"])
    text(draw, (1280, 59), "8845 online", 12, C["muted"], anchor="lm")
    text(draw, (mx, 108), "Cisco 8845", 64, C["ink"], weight=600)
    text(draw, (mx, 170), "Desk Hub", 64, C["acid"], weight=600)
    text(draw, (1348, 126), "10:20", 52, C["ink"], mono=True, anchor="ra")
    text(draw, (1348, 184), "Sunday, October 18", 12, C["muted"], anchor="ra")
    rrect(draw, (mx, 258, mx + 190, 296), fill=C["acid"], radius=0)
    text(draw, (mx + 16, 277), "Open phone menu  >", 12, "#09100a", weight=700, anchor="lm")
    rrect(draw, (mx + 200, 258, mx + 288, 296), fill=C["bg"], outline=C["line_strong"], radius=0)
    text(draw, (mx + 244, 277), "Refresh", 12, C["ink"], anchor="mm")

    draw.line((mx, 318, 1374, 318), fill=C["line_strong"], width=1)
    draw.line((mx, 392, 1374, 392), fill=C["line_strong"], width=1)
    cells = [
        ("Cisco 8845", "Online", "Registered and reachable | 1001"),
        ("Mac status", "Online", "Desktop status available"),
        ("Local weather", "21° · Partly cloudy", "Weather is current"),
        ("Calendar reminders", "On", "10 min before | Skips active calls"),
    ]
    cw = (1374 - mx) / 4
    for i, (label, value, detail) in enumerate(cells):
        x = mx + i * cw
        if i:
            draw.line((x, 318, x, 392), fill=C["line"], width=1)
        off = 0 if i == 0 else 18
        text(draw, (x + off, 330), label, 10, C["muted"])
        text(draw, (x + off, 350), value, 16, C["ink"], weight=600)
        text(draw, (x + off, 374), detail, 9, C["muted"])

    draw.line((mx, 392, mx, 712), fill=C["line_strong"], width=1)
    draw.line((mx, 712, 1374, 712), fill=C["line_strong"], width=1)
    split_x = 948
    draw.line((split_x, 392, split_x, 712), fill=C["line_strong"], width=1)
    text(draw, (mx, 414), "Today", 19, C["ink"], weight=600)
    text(draw, (876, 418), "Calendar updated", 10, C["muted"], anchor="ra")
    draw.line((mx, 476, split_x - 32, 476), fill=C["line"], width=1)
    draw.line((mx, 560, split_x - 32, 560), fill=C["line"], width=1)
    text(draw, (mx, 492), "10:30", 44, C["ink"], mono=True)
    text(draw, (mx, 546), "45 min", 10, C["muted"], mono=True)
    text(draw, (mx + 190, 500), "Design review", 28, C["ink"], weight=600)
    text(draw, (mx + 190, 538), "Studio", 12, C["muted"])
    for row, (stamp, title, place) in enumerate((("10:30", "Design review", "Studio"), ("13:00", "Studio kickoff", "Room A"), ("15:30", "Weekly sync", "Online"))):
        y = 588 + row * 38
        draw.line((mx, y - 8, split_x - 32, y - 8), fill=C["line"], width=1)
        text(draw, (mx, y + 4), stamp, 11, C["acid"], mono=True)
        text(draw, (mx + 84, y + 3), title, 13, C["ink"])
        text(draw, (split_x - 36, y + 4), place, 10, C["muted"], anchor="ra")

    draw.rectangle((split_x + 1, 393, 1374, 711), fill=C["acid"])
    text(draw, (split_x + 28, 414), "Weather", 19, "#0a100a", weight=600)
    text(draw, (1348, 418), "Recent observation", 10, "#4b681e", anchor="ra")
    text(draw, (split_x + 26, 460), "21", 92, "#0a100a")
    text(draw, (split_x + 146, 474), "°C", 20, "#0a100a", mono=True)
    text(draw, (split_x + 28, 566), "Partly cloudy", 15, "#0a100a", weight=600)
    draw.line((split_x + 28, 596, 1346, 596), fill="#8cb832", width=1)
    for col, (k, v) in enumerate((("Feels like", "21°"), ("Humidity", "54%"), ("Wind", "12 km/h"))):
        x = split_x + 28 + col * 136
        text(draw, (x, 604), k, 9, "#486218")
        text(draw, (x, 622), v, 13, "#0a100a", mono=True)
    draw.line((split_x + 28, 644, 1346, 644), fill="#8cb832", width=1)
    for col, (d, temp) in enumerate((("Today", "14° / 22°"), ("Tomorrow", "13° / 20°"), ("Next", "12° / 19°"))):
        x = split_x + 28 + col * 136
        text(draw, (x, 658), d, 11, "#0a100a", weight=600)
        text(draw, (x, 680), temp, 10, "#385010", mono=True)

    text(draw, (mx, 734), "LAN messages", 19, C["ink"], weight=600)
    text(draw, (876, 738), "2 unread", 10, C["muted"], anchor="ra")
    for i, (who, stamp, body, unread) in enumerate((
        ("From 1003", "10-18 10:14", "Coffee on your desk?", True),
        ("From 1002", "10-18 10:02", "Build passed, ready for a call.", True),
        ("To 1003", "10-18 09:40", "Send it to my 8845.", False),
    )):
        y = 766 + i * 48
        draw.line((mx, y - 6, 910, y - 6), fill=C["line"], width=1)
        text(draw, (mx, y + 4), who, 12, C["ink"], weight=600)
        text(draw, (mx + 86, y + 4), stamp, 9, C["muted"], mono=True)
        text(draw, (mx + 12, y + 26), body, 13, "#c5ccc6")
        if unread:
            draw.ellipse((mx, y + 28, mx + 5, y + 33), fill=C["coral"])
            rrect(draw, (808, y + 2, 904, y + 25), outline=C["line_strong"], radius=0)
            text(draw, (856, y + 13), "Mark read", 9, C["acid"], anchor="mm")

    rrect(draw, (936, 734, 1350, 926), outline=C["line"], radius=0)
    text(draw, (956, 750), "Extensions", 12, C["cyan"], weight=600)
    for row, (num, label) in enumerate((("1001", "Cisco 8845"), ("1002", "Desktop softphone"), ("1003", "Mobile softphone"), ("600", "Echo test"), ("601", "Five-second tone"))):
        y = 780 + row * 27
        text(draw, (956, y), num, 13, C["acid"], mono=True)
        text(draw, (1026, y), label, 13, C["ink"])
    return img


def arrow(draw, p1, p2, label, color, label_offset=(0, -22), dashed=False):
    if dashed:
        steps = 24
        for i in range(0, steps, 2):
            a, b = i / steps, (i + 1) / steps
            draw.line((p1[0] + (p2[0] - p1[0]) * a, p1[1] + (p2[1] - p1[1]) * a,
                       p1[0] + (p2[0] - p1[0]) * b, p1[1] + (p2[1] - p1[1]) * b), fill=color, width=2)
    else:
        draw.line((p1, p2), fill=color, width=2)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = max(1, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / length, dy / length
    px, py = -uy * 6, ux * 6
    draw.polygon([(p2[0], p2[1]), (p2[0] - ux * 12 + px, p2[1] - uy * 12 + py), (p2[0] - ux * 12 - px, p2[1] - uy * 12 - py)], fill=color)
    mx, my = (p1[0] + p2[0]) / 2 + label_offset[0], (p1[1] + p2[1]) / 2 + label_offset[1]
    bw = text_w(label, 12, mono=True) + 18
    rrect(draw, (mx - bw / 2, my - 13, mx + bw / 2, my + 13), fill=C["bg"], radius=4)
    text(draw, (mx, my), label, 12, color, mono=True, anchor="mm")


def architecture_image():
    img = Image.new("RGB", (1440, 900), C["bg"])
    draw = ImageDraw.Draw(img)
    text(draw, (56, 46), "System architecture", 34, C["ink"], weight=600)
    text(draw, (56, 92), "OpenWrt owns the phone interface and SIP messaging. A Mac joins only for optional features.", 16, C["muted"])
    boxes = [
        (56, 164, 386, 350, "Cisco 8845", "Extension 1001", "Native XML + SIP/RTP", C["acid"]),
        (530, 164, 900, 350, "OpenWrt router", "DHCP · TFTP · HTTP XML", "Asterisk 20 + PJSIP", C["cyan"]),
        (1054, 164, 1384, 350, "Softphones", "1002 · Desktop client", "1003 · Mobile client", C["acid"]),
        (530, 570, 900, 756, "Mac voice receiver", "PJSIP + BlackHole", "Codex native Voice", C["coral"]),
        (1054, 570, 1384, 756, "iCloud & Open-Meteo", "Public ICS over HTTPS", "Weather over HTTPS", C["cyan"]),
    ]
    for x1, y1, x2, y2, title, l1, l2, accent in boxes:
        rrect(draw, (x1, y1, x2, y2), fill=C["surface"], outline=accent, radius=14, width=2)
        draw.rectangle((x1, y1, x1 + 6, y2), fill=accent)
        text(draw, (x1 + 24, y1 + 26), title, 23, C["ink"], weight=600)
        text(draw, (x1 + 24, y1 + 80), l1, 16, C["muted"], mono=True)
        text(draw, (x1 + 24, y1 + 114), l2, 16, C["muted"], mono=True)
    arrow(draw, (386, 224), (530, 224), "SIP", C["acid"])
    arrow(draw, (530, 288), (386, 288), "XML + MWI", C["cyan"], (0, 6))
    arrow(draw, (900, 224), (1054, 224), "SIP/RTP", C["acid"])
    arrow(draw, (1054, 288), (900, 288), "MESSAGE", C["cyan"], (0, 6))
    arrow(draw, (715, 350), (715, 570), "", C["coral"], (52, 0))
    rrect(draw, (670, 430, 760, 462), fill=C["bg"], radius=4)
    text(draw, (715, 446), "7001 only", 13, C["coral"], mono=True, anchor="mm")
    text(draw, (778, 438), "Only 1001", 12, C["muted"])
    text(draw, (778, 460), "can call", 12, C["muted"])
    poly = [(840, 350), (840, 400), (977, 400), (977, 610), (1054, 610)]
    for a, b in zip(poly, poly[1:]):
        draw.line((a, b), fill=C["cyan"], width=2)
    draw.polygon([(1054, 610), (1042, 604), (1042, 616)], fill=C["cyan"])
    text(draw, (962, 462), "ICS + weather", 12, C["cyan"], mono=True, anchor="rm")

    rrect(draw, (56, 560, 390, 766), outline=C["line_strong"], radius=14)
    text(draw, (82, 590), "LAN-only boundaries", 18, C["ink"], weight=600)
    for i, line in enumerate(("Plain SIP/RTP, HTTP and TFTP", "AMI bound to loopback", "Optional Mac helper is opt-in")):
        text(draw, (82, 630 + i * 36), "• " + line, 14, C["muted"])
    text(draw, (56, 838), "No real router, IP, MAC address, subscription URL, or personal event appears in these diagrams.", 14, C["muted"])
    return img


def voice_image():
    img = Image.new("RGB", (1440, 860), C["bg"])
    draw = ImageDraw.Draw(img)
    text(draw, (56, 46), "Extension 7001: Codex Voice with tasks that outlive the call", 32, C["ink"], weight=600)
    text(draw, (56, 92), "Native Codex Voice handles speech. A separate local Codex service runs tasks after you hang up.", 16, C["muted"])
    phases = [
        ("1  Call from 1001", C["acid"], [("8845 (1001)", "Dials 7001 over SIP"), ("Asterisk dialplan", "Checks CHANNEL(endpoint)=1001"), ("Mac PJSIP receiver", "Answers on LAN UDP 15160")]),
        ("2  Native Voice", C["cyan"], [("BlackHole buses", "Bridge PJSIP and Codex audio"), ("WebRTC session", "Codex native speech"), ("Task handoff", "Accepted work starts running")]),
        ("3  Hang up", C["coral"], [("SIP BYE", "Telephone leg closes"), ("thread/realtime/stop", "Voice audio ends"), ("Task service continues", "Running work finishes")]),
    ]
    for col, (heading, accent, items) in enumerate(phases):
        x = 56 + col * 466
        rrect(draw, (x, 154, x + 424, 766), fill=C["surface"], outline=accent, radius=16, width=2)
        text(draw, (x + 26, 182), heading, 22, accent, weight=600)
        for row, (title, body) in enumerate(items):
            y = 252 + row * 154
            rrect(draw, (x + 24, y, x + 400, y + 108), fill=C["surface2"], outline=C["line"], radius=10)
            text(draw, (x + 42, y + 20), title, 19, C["ink"], weight=600)
            text(draw, (x + 42, y + 58), body, 15, C["muted"])
            if row < 2:
                cx = x + 212
                draw.line((cx, y + 108, cx, y + 148), fill=accent, width=2)
                draw.polygon([(cx, y + 150), (cx - 6, y + 140), (cx + 6, y + 140)], fill=accent)
    text(draw, (56, 816), "Requires the Mac to stay awake and online. Background tasks use the saved 7001 conversation on the next call.", 14, C["muted"])
    return img


def page_animation(frames, path):
    """A loop that walks the pages the way the soft keys do."""
    images = []
    for index, (label, screen) in enumerate(frames):
        frame = Image.new("RGB", (800, 560), C["bg"])
        frame.paste(screen, (0, 0))
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 480, 800, 560), fill=C["surface"])
        text(draw, (24, 520), label, 18, C["ink"], anchor="lm")
        for step in range(len(frames)):
            cx = 700 + step * 12
            draw.ellipse((cx - 4, 516, cx + 4, 524), fill=C["acid"] if step == index else C["line_strong"])
        images.append(frame.convert("P", palette=Image.Palette.ADAPTIVE))
    images[0].save(path, save_all=True, append_images=images[1:], duration=1200, loop=0, optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="desk-hub-docs-") as tmp:
        env, cgi, cal = build_environment(tmp)
        home_xml = phone_query(env, cgi, "page=menu")
        # The home prompt carries the wall clock, which would change the picture
        # every day. Pin it to the same fictional moment as the calendar.
        home_prompt = home_xml.find("Prompt")
        if home_prompt is not None:
            home_prompt.text = "10/18 Sun | 10:20"
        cal_xml = ET.fromstring((cal / "home.xml").read_text())
        event_xml = ET.fromstring((cal / "event-0.xml").read_text())
        weather_xml = phone_query(env, cgi, "page=weather")
        detail_xml = phone_query(env, cgi, "page=weather-detail&day=0")
        mac_xml = phone_query(env, cgi, "page=mac")
        inbox_xml = phone_query(env, cgi, "page=messages")
        draw_device(draw_screen(home_xml)).save(OUT / "phone-desk-hub.png")
        phone_montage([
            draw_screen(home_xml), draw_screen(cal_xml), draw_screen(weather_xml), draw_screen(inbox_xml),
        ]).save(OUT / "phone-native-pages.png")
        page_animation([
            ("Home", draw_screen(home_xml)),
            ("Upcoming events", draw_screen(cal_xml)),
            ("Event detail", draw_screen(event_xml)),
            ("Weather", draw_screen(weather_xml)),
            ("Weather detail", draw_screen(detail_xml)),
            ("Mac", draw_screen(mac_xml)),
            ("Inbox", draw_screen(inbox_xml)),
        ], OUT / "phone-pages.gif")
    dashboard_image().save(OUT / "dashboard-overview.png")
    architecture_image().save(OUT / "architecture.png")
    voice_image().save(OUT / "codex-voice-flow.png")
    print(f"Generated 6 synthetic images in {OUT}")


if __name__ == "__main__":
    main()
