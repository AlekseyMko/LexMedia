"""The names of the music library in one file, simplified for the search, so a library of any size stays out of memory.

The first line tells which library the names are from. Then a line for each song, album and artist: kind, number and a check of the exact
spelling, the simplified name, the simplified artists. The last line proves that the file is whole.
"""
import bisect
import hashlib
import json
import threading
import zlib
from time import monotonic

from . import search, tag_music
from .profile_files import replace_contents

FILE = "music-names.txt"
FORMAT = 2
# Not songsmodified: Kodi 21.3 changes it with every play.
CHANGES = ["librarylastupdated", "librarylastcleaned", "artistlinksupdated", "songslastadded", "albumsmodified", "artistsmodified"]
FIELDS = ["file", "title", "artist", "artistid", "album", "albumid"]
KINDS = {"S": "songs", "L": "albums", "A": "artists"}
END = "."
PARTS = "".join(KINDS) + END
LAST_LINE = f"\n{END}\n".encode()
CHUNK = 256 * 1024
LOOK_EVERY_S = 0.1
# Simplified text has no capitals, so numbers written with them are never taken for text.
AS_CAPITALS, AS_DIGITS = bytes.maketrans(b"0123456789", b"ABCDEFGHIJ"), bytes.maketrans(b"ABCDEFGHIJ", b"0123456789")
# Windows does not replace a file that is being read.
READING = threading.Lock()


def stamp(call, scope):
    """The first line of a file with the names of the library as it is now, nothing when Kodi does not tell. The scope is hashed because
    the address of a source can have a password."""
    changes = call("AudioLibrary.GetProperties", {"properties": CHANGES})
    songs = tag_music.library_size(call)
    if not changes or songs is None:
        return b""
    selection = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    return f"{FORMAT} {selection}\t{json.dumps([songs, changes], sort_keys=True)}\n".encode()


def kept(path):
    """The first line of the file, nothing when the file is not whole."""
    try:
        with READING, path.open("rb") as file:
            first = file.readline()
            file.seek(-len(LAST_LINE), 2)
            return first if file.read() == LAST_LINE else b""
    except OSError:
        return b""


def fits(first, stamp):
    """Whether a file with this first line has the format and the music folders of `stamp`, though maybe the names of an older library."""
    return bool(stamp) and first.partition(b"\t")[0] == stamp.partition(b"\t")[0]


def spelling(name):
    return (b":%d\t" % (zlib.crc32(name.encode("utf-8", "replace")) & 0xFFFF)).translate(AS_CAPITALS)


def line(kind, number, name, artists=()):
    head = kind.encode() + (b"%d" % number).translate(AS_CAPITALS) + spelling(name)
    return head + f"{search.simplified(name)}\t{search.simplified(' '.join(artists))}\n".encode()


def build(path, stamp, answers, scope):
    """Writes the names of the songs the music lists show, with their albums and artists. False when `answers` ended before the last song.
    Each answer is emptied before the next one is read, so there is never more than one in memory."""
    for left in path.parent.glob(f"{path.name}.*"):
        left.unlink()
    reached = {}

    def content():
        nonlocal reached
        albums, artists = {}, {}
        yield stamp
        for answer in answers:
            reached, lines = answer.get("limits", {}), []
            for _, song in tag_music.shown_songs(answer.pop("songs", []), *scope):
                if song["title"]:
                    lines.append(line("S", song["songid"], song["title"], song["artist"]))
                for number, name in tag_music.song_groups(song, "albums"):
                    if number and name and number not in albums:
                        albums[number] = line("L", number, name, song["artist"])
                for number, name in tag_music.song_groups(song, "artists"):
                    if number and name and number not in artists:
                        artists[number] = line("A", number, name)
            yield b"".join(lines)
        for lines in (albums, artists):
            yield from (lines[number] for number in sorted(lines))
        yield f"{END}\n".encode()

    return replace_contents(path, content(), verify=lambda: bool(reached) and reached["end"] >= reached["total"], replacing=READING)


def find(path, typed, stopped):
    """The numbers of the best songs, albums and artists, or None when `stopped` says so. Once a kind has enough results, only better ones
    are looked for, so a single letter does not read every name."""
    query = search.asked(typed)
    found = {kind: [] for kind in KINDS}
    limit = {**dict.fromkeys(KINDS, search.NO_RANK), END: 0}
    look = monotonic() + LOOK_EVERY_S
    with READING, path.open("rb") as file:
        file.readline()
        rest = b"\n"
        while chunk := file.read(CHUNK):
            if monotonic() >= look:
                if stopped():
                    return None
                look = monotonic() + LOOK_EVERY_S
            if b"\0" in chunk:
                raise ValueError("a part of the file was never written")
            chunk = rest + chunk
            cut = chunk.rfind(b"\n")
            chunk, rest = chunk[:cut + 1], chunk[cut:]
            if cut:
                first, last = chr(chunk[1]), chr(chunk[chunk.rfind(b"\n", 0, cut) + 1])
                wanted = max(limit[kind] for kind in PARTS[PARTS.index(first):PARTS.index(last) + 1])
                for kind, number, score in matches(chunk, query, wanted):
                    if score < limit[kind]:
                        bisect.insort(found[kind], (score, number))
                        del found[kind][search.ROWS:]
                        if len(found[kind]) == search.ROWS:
                            limit[kind] = found[kind][-1][0]
    return {KINDS[kind]: [number for _, number in rows] for kind, rows in found.items()}


def matches(chunk, query, wanted):
    """(kind, number, rank) of the lines that match, those with a rank below `wanted` for certain. The text is searched without its spaces,
    which finds a name written as one word too; the line with spaces tells the rank."""
    packed = chunk.translate(None, b" ")
    if wanted <= search.STARTS:
        needle = f"\t{query.packed}\t".encode()
    elif wanted <= search.WORD_STARTS:
        needle = f"\t{query.packed}".encode()
    else:
        needle = max(query.words, key=len).encode()
    exact, at, line_at = spelling(query.typed), packed.find(needle), 0
    while at >= 0:
        start = packed.rfind(b"\n", 0, at)
        head = packed[start:packed.index(b"\t", start) + 1]
        line_at = chunk.index(head, line_at)
        name, artists = chunk[line_at + len(head):chunk.index(b"\n", line_at + 1)].decode().split("\t")
        score = search.rank(query, name, head.endswith(exact), artists)
        if score is not None:
            yield chr(head[1]), int(head[2:head.index(b":")].translate(AS_DIGITS)), score
        at = packed.find(needle, packed.index(b"\n", at))
