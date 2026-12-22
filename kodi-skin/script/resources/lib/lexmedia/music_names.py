"""The names of the music library in one file, simplified for the search, so a library of any size stays out of memory.

The first line tells which library the names are from. Then a line for each song, album and artist: kind, number and a check of the exact
spelling, the simplified name, the simplified artists. The last line proves that the file is whole.
"""
import bisect
import hashlib
import json
import zlib

from . import search, tag_music
from .profile_files import replace_contents

FILE = "music-names.txt"
FORMAT = 1
# Not songsmodified: Kodi 21.3 changes it with every play.
CHANGES = ["librarylastupdated", "librarylastcleaned", "artistlinksupdated", "songslastadded"]
FIELDS = ["file", "title", "artist", "artistid", "album", "albumid"]
KINDS = {"s": "songs", "l": "albums", "a": "artists"}
END = "."
PARTS = "".join(KINDS) + END
LAST_LINE = f"\n{END}\n".encode()
CHUNK = 256 * 1024
SHELVES = 4096


def stamp(call, scope):
    """The first line of a file with the names of the library as it is now, nothing when Kodi does not tell."""
    changes = call("AudioLibrary.GetProperties", {"properties": CHANGES})
    songs = call("AudioLibrary.GetSongs", {"properties": [], "limits": {"start": 0, "end": 1}}).get("limits", {}).get("total")
    if not changes or songs is None:
        return b""
    return json.dumps({"format": FORMAT, "songs": songs, "scope": scope, **changes}, sort_keys=True).encode() + b"\n"


def current(path, stamp):
    """Whether the file is whole and has the names of the library as it is now."""
    try:
        with path.open("rb") as file:
            if not stamp or file.readline() != stamp:
                return False
            file.seek(-len(LAST_LINE), 2)
            return file.read() == LAST_LINE
    except OSError:
        return False


def spelling(name):
    return f"{zlib.crc32(name.encode('utf-8', 'replace')) & 0xFFFF:04x}"


def line(kind, number, name, artists=()):
    return f"{kind}{number}:{spelling(name)}\t{search.simplified(name)}\t{search.simplified(' '.join(artists))}\n".encode()


def first_time(path, seen):
    """Whether no song had this path yet. `seen` holds eight bytes for each path: the paths themselves would fill the memory of a TV box."""
    mark = hashlib.sha1(path.encode("utf-8", "replace")).digest()[:8]
    shelf = int.from_bytes(mark[:2], "big") % SHELVES
    if mark in seen[shelf]:
        return False
    seen[shelf] += mark
    return True


def build(path, stamp, blocks, scope):
    """Writes the names of the songs the music lists show, with their albums and artists. False when `blocks` ended before the last song.
    Each block is emptied before the next one is read, so there is never more than one in memory."""
    for left in path.parent.glob(f"{path.name}.*"):
        left.unlink()
    read = 0

    def content():
        nonlocal read
        seen, albums, artists = [b""] * SHELVES, {}, {}
        yield stamp
        for songs in blocks:
            read += len(songs)
            lines = []
            for song in sorted(tag_music.scoped_songs(songs, *scope), key=lambda song: song["songid"]):
                if not first_time(song["file"], seen):
                    continue
                lines.append(line("s", song["songid"], song["title"], song["artist"]))
                for number, name in tag_music.song_groups(song, "albums"):
                    if number and name and number not in albums:
                        albums[number] = line("l", number, name, song["artist"])
                for number, name in tag_music.song_groups(song, "artists"):
                    if number and name and number not in artists:
                        artists[number] = line("a", number, name)
            songs.clear()
            yield b"".join(lines)
        for lines in (albums, artists):
            yield from (lines[number] for number in sorted(lines))
        yield f"{END}\n".encode()

    return replace_contents(path, content(), verify=lambda: read >= json.loads(stamp)["songs"])


def find(path, typed, stopped):
    """The numbers of the best songs, albums and artists, or None when `stopped` says so. Once a kind has enough results, only better ones
    are looked for, so a single letter does not read every name."""
    query = search.asked(typed)
    found = {kind: [] for kind in KINDS}
    limit = {**dict.fromkeys(KINDS, search.NO_RANK), END: 0}
    with path.open("rb") as file:
        file.readline()
        rest = b"\n"
        while chunk := file.read(CHUNK):
            if stopped():
                return None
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
        number, spelled = head[2:-1].decode().split(":")
        score = search.rank(query, name, spelled == exact, artists)
        if score is not None:
            yield chr(head[1]), int(number), score
        at = packed.find(needle, packed.index(b"\n", at))
