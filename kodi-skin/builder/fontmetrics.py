"""Advance widths of a TrueType font, so that boxes can be as wide as the text Kodi will draw in them."""
import struct
from functools import cache
from pathlib import Path


class Font:
    def __init__(self, path):
        data = Path(path).read_bytes()
        count = struct.unpack(">H", data[4:6])[0]
        tables = {}
        for i in range(count):
            tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
            tables[tag.decode()] = data[offset:offset + length]
        self.units = struct.unpack(">H", tables["head"][18:20])[0]
        self.metrics = struct.unpack(">H", tables["hhea"][34:36])[0]
        self.hmtx = tables["hmtx"]
        self.glyphs = self.read_cmap(tables["cmap"])

    @staticmethod
    def read_cmap(table):
        count = struct.unpack(">H", table[2:4])[0]
        for i in range(count):
            platform, _, offset = struct.unpack(">HHI", table[4 + 8 * i:12 + 8 * i])
            if platform not in (0, 3) or struct.unpack(">H", table[offset:offset + 2])[0] != 4:
                continue
            segments = struct.unpack(">H", table[offset + 6:offset + 8])[0] // 2
            at = offset + 14

            def column(index, code="H"):
                start = at + 2 * segments * index + (2 if index else 0)
                return struct.unpack(f">{segments}{code}", table[start:start + 2 * segments])
            ends, starts, deltas, ranges = column(0), column(1), column(2, "h"), column(3)
            glyphs = {}
            range_at = at + 2 * segments * 3 + 2
            for n, (end, start, delta, shift) in enumerate(zip(ends, starts, deltas, ranges)):
                for code in range(start, min(end, 0xFFFE) + 1):
                    if shift == 0:
                        glyph = code + delta & 0xFFFF
                    else:
                        place = range_at + 2 * n + shift + 2 * (code - start)
                        glyph = struct.unpack(">H", table[place:place + 2])[0]
                        glyph = glyph + delta & 0xFFFF if glyph else 0
                    if glyph:
                        glyphs[code] = glyph
            return glyphs
        raise ValueError("no usable character map")

    def advance(self, char):
        glyph = min(self.glyphs.get(ord(char), 0), self.metrics - 1)
        return struct.unpack(">H", self.hmtx[4 * glyph:4 * glyph + 2])[0] / self.units

    def width(self, text, size):
        return sum(self.advance(char) for char in text) * size


@cache
def load(path):
    return Font(path)
