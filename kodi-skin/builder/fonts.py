"""LexMedia Sans: today's Noto Sans plus the Noto glyphs of every other script in the Basic Multilingual Plane, built into a cache.
The character | has a glyph of its own, because Kodi draws the text cursor with it."""
import hashlib
import http.client
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from threading import get_ident

import fontTools
from fontTools import subset
from fontTools.merge import Merger
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem

from .tokens import ROOT

FAMILY = "LexMedia Sans"
FACES = ("Regular", "Bold")


def usual_cache():
    """build/.cache of the checkout. A linked worktree uses the one of its main checkout and has nothing to download."""
    link = ROOT.parent / ".git"
    if link.is_file():
        folder = (link.parent / link.read_text(encoding="utf-8").removeprefix("gitdir:").strip()).resolve()
        if folder.parent.name == "worktrees":
            main = folder.parents[2] / ROOT.name
            if main.is_dir():
                return main / "build/.cache"
    return ROOT / "build/.cache"


CACHE = Path(os.environ.get("LEXMEDIA_CACHE") or usual_cache()) / "fonts"
SOURCES = json.loads((Path(__file__).with_name("fontsources.json")).read_text())
RETRY_PAUSES = (2, 5, 10)
DOWNLOADS = 8
UNITS = 1000
CJK_FROM = 0x2E80  # Kodi draws no character above U+FFFF; below this the other sources are better
CJK_CODECS = ("euc_jp", "gb2312", "big5", "euc_kr")  # the characters the Japanese, Chinese (simplified and traditional) and Korean standards encode
CJK_EXTRA = (*range(0x3000, 0x3100), *range(0xFF00, 0xFFF0))
VERTICAL = ("VORG", "vhea", "vmtx", "BASE")
CJK_LAYOUT = ("GSUB", "GPOS", "GDEF")
KEPT_FROM_BASE = ("hhea", "OS/2", "post")
LAYOUT_LIMIT = 0xFFFF
SEPARATOR = " | "
CURSOR = 0x7C
CURSOR_ENDS = (-90, 804)  # as far below the baseline as above the capitals, which are 714 high
CURSOR_ROOM = 60 # beside the line; Noto Sans has 239, which tears a word apart


def download(url):
    for pause in (*RETRY_PAUSES, None):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read()
        except (OSError, http.client.HTTPException) as error:
            lasting = isinstance(error, urllib.error.HTTPError) and error.code != 429 and error.code < 500
            if lasting or pause is None:
                raise
            time.sleep(pause)


@contextmanager
def whole(target):
    """A path of this process to write to; the target is there only once it is complete."""
    partial = target.with_suffix(f".{os.getpid()}-{get_ident()}.part")
    try:
        yield partial
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def fetch(entry):
    """The pinned file of an entry, downloaded once and checked against its sha256."""
    target = CACHE / f"{entry['sha256'][:16]}-{entry['url'].rsplit('/', 1)[1]}"
    if not target.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        data = download(entry["url"])
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"{entry['url']} is not the pinned file")
        with whole(target) as partial:
            partial.write_bytes(data)
    return target


def source_for(source, face):
    """The entry of a face; a script without a bold face is drawn with its regular one."""
    return source.get(face) or source["Regular"]


def flatten(font):
    """CFF outlines of a font to TrueType ones, which is all Kodi's HarfBuzz and FreeType need and what the Noto Sans beside them has."""
    glyph_set, order = font.getGlyphSet(), font.getGlyphOrder()
    glyf = newTable("glyf")
    glyf.glyphOrder, glyf.glyphs = order, {}
    for name in order:
        pen = TTGlyphPen(glyph_set)
        glyph_set[name].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        glyf.glyphs[name] = pen.glyph()
    del font["CFF "]
    font["glyf"], font["loca"] = glyf, newTable("loca")
    maxp = font["maxp"]
    maxp.tableVersion = 0x00010000
    for field in ("maxZones", "maxTwilightPoints", "maxStorage", "maxFunctionDefs", "maxInstructionDefs", "maxStackElements",
                  "maxSizeOfInstructions", "maxComponentElements"):
        setattr(maxp, field, 1 if field == "maxZones" else 0)
    font["head"].glyphDataFormat = 0
    font.sfntVersion = "\x00\x01\x00\x00"
    for table in CJK_LAYOUT:
        if table in font:
            del font[table]


def cjk_unicodes():
    encoded = set()
    for codec in CJK_CODECS:
        for code in range(CJK_FROM, LAYOUT_LIMIT):
            try:
                chr(code).encode(codec)
            except UnicodeEncodeError:
                continue
            encoded.add(code)
    return encoded | {code for code in CJK_EXTRA if code >= CJK_FROM}


def piece(font, unicodes, layout):
    """The glyphs of `unicodes` of a font, with the layout rules they need, as a font file in memory."""
    if font["head"].unitsPerEm != UNITS:
        scale_upem(font, UNITS)
    options = subset.Options()
    options.hinting, options.layout_features, options.notdef_outline = False, layout, True
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=sorted(unicodes))
    subsetter.subset(font)
    if "CFF " in font:
        flatten(font)
    for table in VERTICAL:
        if table in font:
            del font[table]
    out = io.BytesIO()
    font.save(out)
    out.seek(0)
    return out


def pieces(face):
    """(font file in memory, copyright) of every source in the order that decides who owns a code point; the first one owns it."""
    entries = [*(source_for(source, face) for source in SOURCES["sources"]), SOURCES["cjk"][face]]
    with ThreadPoolExecutor(DOWNLOADS) as pool:
        *files, cjk = pool.map(fetch, entries)
    claimed = set(TTFont(ROOT / f"src/fonts/NotoSans-{face}.ttf").getBestCmap())
    for source, file in zip(SOURCES["sources"], files):
        font = TTFont(file)
        low, high = source.get("range", (0x80, LAYOUT_LIMIT))
        ours = {code for code in font.getBestCmap() if low <= code <= high and not 0xD800 <= code < 0xF900} - claimed
        claimed |= ours
        yield piece(font, ours, ["*"]), font["name"].getDebugName(0)
    font = TTFont(cjk, fontNumber=0)
    ours = cjk_unicodes() - claimed
    yield piece(font, ours, []), font["name"].getDebugName(0)


def add_cursor(font):
    """Kodi has no text cursor of its own: it puts the character | into the text of an input field. This gives | a glyph that looks like
    a cursor, with the line of Noto Sans. It is a new one, because other glyphs are made of the old one."""
    old = font["glyf"][font.getBestCmap()[CURSOR]]
    line, (low, high) = old.xMax - old.xMin, CURSOR_ENDS
    left, right = CURSOR_ROOM, CURSOR_ROOM + line
    pen = TTGlyphPen(None)
    pen.moveTo((left, high))
    for corner in ((right, high), (right, low), (left, low)):
        pen.lineTo(corner)
    pen.closePath()
    order, glyph = [*font.getGlyphOrder(), "cursor"], pen.glyph()
    glyph.recalcBounds(font["glyf"])
    font["glyf"]["cursor"] = glyph
    font["hmtx"]["cursor"] = (right + CURSOR_ROOM, left)
    font.setGlyphOrder(order)
    font["glyf"].glyphOrder = order
    for table in font["cmap"].tables:
        if CURSOR in table.cmap:
            table.cmap[CURSOR] = "cursor"


def named(font, face, copyrights):
    names = font["name"]
    base = names.getDebugName(0)
    for platform in ((3, 1, 0x409), (1, 0, 0)):
        for number, text in {1: FAMILY if face in ("Regular", "Bold") else f"{FAMILY} {face}", 3: f"LexMedia Sans {face} 1.000",
                             4: f"{FAMILY} {face}", 5: "Version 1.000", 6: f"LexMediaSans-{face}",
                             0: SEPARATOR.join([base, *copyrights])}.items():
            names.setName(text, number, *platform)
        for number in (16, 17, 21, 22, 25):
            names.removeNames(nameID=number)


def build(face, target):
    base = ROOT / f"src/fonts/NotoSans-{face}.ttf"
    parts, copyrights = [], []
    for data, copyright in pieces(face):
        parts.append(data)
        if copyright not in copyrights:
            copyrights.append(copyright)
    merged = Merger().merge([base, *parts])
    original = TTFont(base)
    for table in KEPT_FROM_BASE:
        merged[table] = original[table]
    merged["post"].formatType = 3.0
    for field in ("xMin", "yMin", "xMax", "yMax", "created", "modified"):
        setattr(merged["head"], field, getattr(original["head"], field))
    named(merged, face, copyrights)
    add_cursor(merged)
    merged.recalcBBoxes = False
    merged.recalcTimestamp = False
    merged.save(target, reorderTables=False)


@cache
def recipe(fonttools):
    """Everything the file depends on: the pinned sources, the Noto Sans beside them, this code and fontTools."""
    digest = hashlib.sha256((Path(__file__).with_name("fontsources.json")).read_bytes() + Path(__file__).read_bytes())
    digest.update(fonttools.encode())
    for face in FACES:
        digest.update((ROOT / f"src/fonts/NotoSans-{face}.ttf").read_bytes())
    return digest.hexdigest()


def place(face):
    return CACHE / f"LexMediaSans-{face}-{recipe(fontTools.version)[:16]}.ttf"


def merged(face):
    """Path of LexMediaSans-<face> in the cache, built when there is none of this recipe."""
    target = place(face)
    if not target.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        with whole(target) as partial:
            build(face, partial)
    return target


def prepare():
    """Every face that is missing, each in a process of its own: one takes minutes."""
    missing = [face for face in FACES if not place(face).exists()]
    if len(missing) < 2:
        return
    environment = {**os.environ, "LEXMEDIA_CACHE": str(CACHE.parent.absolute())}
    runs = [subprocess.Popen([sys.executable, "-c", f"from builder.fonts import merged; merged({face!r})"], cwd=ROOT, env=environment) for face in missing]
    if any([run.wait() for run in runs]):
        raise ChildProcessError("LexMedia Sans was not built")


def notice():
    """The text that ships beside the font: what it is made of and under which licence."""
    copyrights = TTFont(merged("Regular"))["name"].getDebugName(0).split(SEPARATOR)
    return (f"{FAMILY} is a derivative of Noto Sans and of the Noto fonts of other scripts: the glyphs are merged into one file,\n"
            f"and the vertical bar is drawn anew.\n"
            f"It is licensed under the SIL Open Font License, Version 1.1, like every font it is made of (the text is in\n"
            f"noto-sans-ofl-1.1.txt and noto-sans-cjk-ofl-1.1.txt). It has a name of its own and does not use any Reserved Font Name.\n\n"
            "Copyright notices of the fonts it is made of:\n\n" + "\n".join(f"- {line}" for line in copyrights) + "\n")
