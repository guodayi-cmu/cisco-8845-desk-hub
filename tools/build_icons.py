"""Render the shared 44 px native menu icons.

The phone draws menu icons at the right edge of each row on a pale page, and
the selected row is light blue, so the glyphs use a dark ink with one teal
accent and no background chip. Everything is drawn at four times the final
size and reduced, which keeps the edges clean at 44 px.

Weather rows carry a condition glyph instead of a generic one, so the icon on
a row always says what the row is about.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "router/files/srv/cisco/www"
SIZE = 44
SCALE = 4
INK = (23, 33, 43, 255)
ACCENT = (15, 138, 148, 255)
SOFT = (107, 122, 134, 255)
CLEAR = (0, 0, 0, 0)
PAPER = (255, 255, 255, 240)


def canvas():
    image = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), CLEAR)
    return image, ImageDraw.Draw(image)


def line(draw, points, fill=INK, width=3):
    draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=fill,
              width=width * SCALE, joint="curve")
    radius = width * SCALE / 2
    for x, y in points:
        draw.ellipse([x * SCALE - radius, y * SCALE - radius,
                      x * SCALE + radius, y * SCALE + radius], fill=fill)


def box(draw, rect, fill=None, outline=INK, width=3, radius=6):
    left, top, right, bottom = [value * SCALE for value in rect]
    draw.rounded_rectangle([left, top, right, bottom], radius=radius * SCALE,
                           fill=fill, outline=outline, width=width * SCALE)


def circle(draw, centre, radius, fill=None, outline=INK, width=3):
    x, y = centre
    draw.ellipse([(x - radius) * SCALE, (y - radius) * SCALE,
                  (x + radius) * SCALE, (y + radius) * SCALE],
                 fill=fill, outline=outline, width=width * SCALE)


def rays(draw, centre, inner, outer, fill=ACCENT, width=2, step=45):
    cx, cy = centre
    for angle in range(0, 360, step):
        x1 = cx + inner * math.cos(math.radians(angle))
        y1 = cy + inner * math.sin(math.radians(angle))
        x2 = cx + outer * math.cos(math.radians(angle))
        y2 = cy + outer * math.sin(math.radians(angle))
        line(draw, [(x1, y1), (x2, y2)], fill=fill, width=width)


def cloud(draw, dy=0):
    """A cloud that hides whatever was drawn behind it."""
    circle(draw, (16, 27 + dy), 6, fill=PAPER, outline=INK, width=3)
    circle(draw, (25, 24 + dy), 8, fill=PAPER, outline=INK, width=3)
    circle(draw, (33, 28 + dy), 5, fill=PAPER, outline=INK, width=3)
    box(draw, (15, 26 + dy, 36, 34 + dy), fill=PAPER, outline=None, width=0, radius=4)
    line(draw, [(11, 34 + dy), (38, 34 + dy)], width=3)


def calendar(draw):
    box(draw, (7, 10, 37, 38), radius=5)
    draw.rectangle([7 * SCALE, 10 * SCALE, 37 * SCALE, 18 * SCALE], fill=ACCENT)
    line(draw, [(15, 6), (15, 12)], width=3)
    line(draw, [(29, 6), (29, 12)], width=3)
    for row in (24, 31):
        for column in (14, 22, 30):
            circle(draw, (column, row), 1.6, fill=ACCENT, outline=ACCENT, width=1)


def weather(draw):
    circle(draw, (16, 16), 6, outline=ACCENT, width=3)
    rays(draw, (16, 16), 9, 12)
    cloud(draw, dy=1)


def sun(draw):
    circle(draw, (22, 22), 8, fill=ACCENT, outline=ACCENT, width=1)
    rays(draw, (22, 22), 13, 18, width=3)


def moon(draw):
    circle(draw, (22, 22), 14, fill=ACCENT, outline=ACCENT, width=1)
    circle(draw, (30, 17), 12, fill=CLEAR, outline=CLEAR, width=1)


def partly(draw):
    circle(draw, (15, 15), 5, outline=ACCENT, width=3)
    rays(draw, (15, 15), 8, 11)
    cloud(draw, dy=2)


def overcast(draw):
    cloud(draw, dy=0)


def fog(draw):
    cloud(draw, dy=-5)
    line(draw, [(12, 34), (32, 34)], fill=ACCENT, width=3)
    line(draw, [(17, 40), (37, 40)], fill=ACCENT, width=3)


def drizzle(draw):
    cloud(draw, dy=-4)
    for x in (15, 22, 29):
        circle(draw, (x, 39), 1.8, fill=ACCENT, outline=ACCENT, width=1)


def rain(draw):
    cloud(draw, dy=-5)
    for x in (16, 24, 32):
        line(draw, [(x, 33), (x - 3, 41)], fill=ACCENT, width=3)


def sleet(draw):
    cloud(draw, dy=-5)
    line(draw, [(16, 33), (13, 41)], fill=ACCENT, width=3)
    circle(draw, (23, 38), 1.8, fill=ACCENT, outline=ACCENT, width=1)
    line(draw, [(32, 33), (29, 41)], fill=ACCENT, width=3)


def snow(draw):
    cloud(draw, dy=-5)
    for x in (15, 23, 31):
        for angle in (0, 60, 120):
            dx = 3.4 * math.cos(math.radians(angle))
            dy = 3.4 * math.sin(math.radians(angle))
            line(draw, [(x - dx, 38 - dy), (x + dx, 38 + dy)], fill=ACCENT, width=2)


def storm(draw):
    cloud(draw, dy=-5)
    line(draw, [(26, 31), (20, 37), (25, 37), (19, 43)], fill=ACCENT, width=3)


def mac(draw):
    box(draw, (8, 9, 36, 29), radius=3)
    line(draw, [(4, 35), (40, 35)], width=3)
    line(draw, [(18, 35), (26, 35)], fill=ACCENT, width=3)
    line(draw, [(14, 22), (20, 17), (25, 21), (31, 14)], fill=ACCENT, width=2)


def mail(draw):
    box(draw, (6, 11, 38, 33), radius=4)
    line(draw, [(8, 13), (22, 24), (36, 13)], width=3)


def bell(draw):
    line(draw, [(22, 6), (22, 9)], width=3)
    line(draw, [(13, 28), (13, 20)], width=3)
    line(draw, [(31, 28), (31, 20)], width=3)
    draw.arc([12 * SCALE, 8 * SCALE, 32 * SCALE, 28 * SCALE], 180, 360, fill=INK, width=3 * SCALE)
    line(draw, [(10, 30), (34, 30)], width=3)
    circle(draw, (22, 35), 3, fill=ACCENT, outline=ACCENT, width=1)


def control(draw):
    for index, y in enumerate((12, 22, 32)):
        line(draw, [(7, y), (37, y)], fill=SOFT, width=3)
        knob = (14, 26, 20)[index]
        circle(draw, (knob, y), 4.5, fill=(255, 255, 255, 255), outline=ACCENT, width=3)


def people(draw):
    circle(draw, (16, 15), 6, outline=INK, width=3)
    draw.arc([6 * SCALE, 22 * SCALE, 26 * SCALE, 44 * SCALE], 200, 340, fill=INK, width=3 * SCALE)
    circle(draw, (30, 17), 5, outline=ACCENT, width=3)
    draw.arc([23 * SCALE, 24 * SCALE, 39 * SCALE, 44 * SCALE], 210, 330, fill=ACCENT, width=3 * SCALE)


def info(draw):
    circle(draw, (22, 22), 15, outline=INK, width=3)
    circle(draw, (22, 14), 2.2, fill=ACCENT, outline=ACCENT, width=1)
    line(draw, [(22, 20), (22, 31)], fill=ACCENT, width=3)


def clock(draw):
    circle(draw, (22, 22), 15, outline=INK, width=3)
    line(draw, [(22, 12), (22, 22), (29, 26)], fill=ACCENT, width=3)


def listing(draw):
    for y in (12, 22, 32):
        circle(draw, (9, y), 2.2, fill=ACCENT, outline=ACCENT, width=1)
        line(draw, [(16, y), (38, y)], width=3)


def status(draw):
    circle(draw, (22, 24), 15, outline=INK, width=3)
    line(draw, [(10, 24), (16, 24), (19, 16), (24, 31), (27, 24), (34, 24)], fill=ACCENT, width=3)


def help(draw):
    circle(draw, (22, 22), 15, outline=INK, width=3)
    draw.arc([16 * SCALE, 12 * SCALE, 28 * SCALE, 24 * SCALE], 160, 380, fill=ACCENT, width=3 * SCALE)
    line(draw, [(22, 22), (22, 25)], fill=ACCENT, width=3)
    circle(draw, (22, 31), 2.2, fill=ACCENT, outline=ACCENT, width=1)


GLYPHS = {
    "calendar": calendar,
    "weather": weather,
    "mac": mac,
    "mail": mail,
    "bell": bell,
    "control": control,
    "people": people,
    "info": info,
    "clock": clock,
    "list": listing,
    "status": status,
    "help": help,
    "sun": sun,
    "moon": moon,
    "partly": partly,
    "cloud": overcast,
    "fog": fog,
    "drizzle": drizzle,
    "rain": rain,
    "sleet": sleet,
    "snow": snow,
    "storm": storm,
}


def symbol(name):
    image, draw = canvas()
    GLYPHS[name](draw)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    icons = ROOT / "phone-icons/graphite"
    icons.mkdir(parents=True, exist_ok=True)
    for name in GLYPHS:
        symbol(name).save(icons / f"{name}.png", optimize=True)
        print(f"{name}.png")
