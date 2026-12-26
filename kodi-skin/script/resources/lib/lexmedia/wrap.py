"""How wide a text is and where it breaks, so that the skin knows the height of what it shows."""
import json
from functools import lru_cache
from pathlib import Path
from unicodedata import east_asian_width

WIDTHS = Path(__file__).with_name("widths.json")


def unknown(char):
    """The width of a letter that is not in the font: the Chinese, Japanese and Korean ones fill a whole square."""
    return 1 if east_asian_width(char) in "WF" else 0.6


class Face:
    """The advance widths of one face of the skin's font, as shares of its size."""

    def __init__(self, widths):
        self.widths = widths

    def width(self, text, size, stretch=1.0):
        return sum(self.widths[char] if char in self.widths else unknown(char) for char in text) * size * stretch


@lru_cache(maxsize=None)
def faces():
    return {name: Face(widths) for name, widths in json.loads(WIDTHS.read_text(encoding="utf-8")).items()}


def lines(face, text, size, width, stretch=1.0):
    out = []
    for paragraph in text.replace("\r", "").split("\n"):
        line = ""
        for word in paragraph.split():
            longer = f"{line} {word}" if line else word
            if line and face.width(longer, size, stretch) > width:
                out.append(line)
                line = word
            else:
                line = longer
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def cut(face, text, size, width, limit, stretch=1.0):
    """(lines that are shown, whether something is missing); the last one ends in an ellipsis then."""
    found = lines(face, text, size, width, stretch)
    if len(found) <= limit:
        return found, False
    last = found[limit - 1]
    while last and face.width(last + "…", size, stretch) > width:
        last = last[:-1]
    return [*found[:limit - 1], last.rstrip(" ,.;:-") + "…"], True
