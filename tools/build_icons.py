"""Render the shared 18 px native menu icons."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "router/files/srv/cisco/www"


def symbol(name):
    # Draw at 4× and scale down to the Cisco IconFileMenu 18 px limit.
    image = Image.new("RGBA", (72, 72))
    brush = ImageDraw.Draw(image)
    ink = (25, 100, 119, 255)

    def line(*points):
        brush.line([tuple(v * 4 for v in p) for p in points], fill=ink, width=5,
                   joint="curve")

    def box(points):
        brush.rounded_rectangle(tuple(v * 4 for v in points), radius=4,
                                outline=ink, width=5)

    if name == "calendar":
        box((3, 4, 14.5, 14))
        line((6, 2.8), (6, 6))
        line((11.5, 2.8), (11.5, 6))
        line((3.5, 7.7), (14, 7.7))
        line((6, 10.5), (10.5, 10.5))
    elif name == "weather":
        brush.arc((11, 15, 38, 42), 155, 338, fill=ink, width=5)
        line((2, 7), (3, 7))
        line((6, 2), (6, 3.4))
        line((2.7, 3.6), (3.8, 4.8))
        brush.arc((19, 31, 39, 54), 72, 295, fill=ink, width=5)
        brush.arc((28, 25, 51, 50), 174, 340, fill=ink, width=5)
        brush.arc((44, 33, 62, 54), 258, 95, fill=ink, width=5)
        line((7.1, 13.1), (13.2, 13.1))
    elif name == "mac":
        box((2.6, 4, 15, 12.5))
        line((8.8, 12.5), (8.8, 15))
        line((6.1, 15), (11.5, 15))
    elif name == "mail":
        box((2.8, 4.9, 15, 13.7))
        line((3.4, 5.6), (8.9, 9.6), (14.4, 5.6))
    elif name == "bell":
        brush.arc((21, 11, 51, 44), 180, 360, fill=ink, width=5)
        line((5.25, 7), (5.25, 10), (3.9, 12.7), (14.1, 12.7), (12.75, 10), (12.75, 7))
        line((8, 15), (10, 15))
    elif name == "control":
        for y, x in ((5, 7), (9, 12), (13, 8)):
            line((3, y), (15, y))
            line((x, y - 1.35), (x, y + 1.35))
    elif name == "people":
        brush.ellipse((22, 12, 46, 36), outline=ink, width=5)
        brush.arc((13, 36, 55, 68), 180, 360, fill=ink, width=5)
    elif name == "info":
        brush.ellipse((12, 12, 60, 60), outline=ink, width=5)
        line((9, 8), (9, 12))
        brush.ellipse((33, 21, 39, 27), fill=ink)
    else:
        raise ValueError(name)
    return image.resize((18, 18), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    icons = ROOT / "phone-icons/graphite"
    icons.mkdir(parents=True, exist_ok=True)
    for name in ("calendar", "weather", "mac", "mail", "bell", "control", "people", "info"):
        symbol(name).save(icons / f"{name}.png", optimize=True)
