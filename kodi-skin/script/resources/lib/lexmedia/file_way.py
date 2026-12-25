"""The way to a folder of Files, from the source it is in: "Files / Video / Films / 2019"."""
from urllib.parse import unquote

from . import category_paths, music

SIGNED = ("dav", "davs", "http", "https")  # their names are written with signs like %20
KEYS = {**dict.fromkeys(SIGNED, "?;#|"), "ftp": "?;|", "ftps": "?;|"}  # where Kodi ends the names and an address may keep a password; every other protocol has no names in its addresses
BETWEEN, LEFT_OUT = " / ", "…"


def without_user(path):
    """As Kodi gives the folder of a list: what stands before the first @ of the server's name is the user and the password."""
    scheme, mark, rest = path.partition("://")
    server, between, inside = rest.partition("/")
    return scheme + mark + (server.partition("@")[2] if "@" in server else server) + between + inside


def scheme_of(path):
    return path.partition("://")[0].lower()


def has_names(path):
    """Whether the parts of the path are names of folders."""
    if "://" not in path or music.on_share(path):
        return True
    keys = KEYS.get(scheme_of(path))
    return keys is not None and not any(key in path for key in keys)


def places(path):
    """The folder, or the several ones of a source that puts them together."""
    return [without_user(place) for place in category_paths.roots([path])]


def names(path, sources):
    """The source and the folders down to this one; none for a path outside every source, and for one that has no names."""
    here = next(iter(places(path)), "")
    if not here or not has_names(here):
        return []
    labels = {}
    for source in sources:
        for place in places(source["file"]):
            labels.setdefault(place, source["label"].rstrip("/\\") or source["label"])
    chain = music.folder_chain(here, tuple(labels))
    between = category_paths.separator(here)
    folders = [folder[len(above):].rstrip(between) for above, folder in zip(chain, chain[1:])]
    return [labels[chain[0]], *(unquote(name) if scheme_of(here) in SIGNED else name for name in folders)] if chain else []


def fitted(parts, face, width, size=1):
    """The parts in one line; when that is too wide, without those in the middle: the folders next to the last one stay longest, the last one always."""
    count = len(parts)
    ways = [BETWEEN.join(parts), *(BETWEEN.join([*parts[:head], LEFT_OUT, *parts[-tail:]])
                                   for tail in range(max(1, count - 3), 0, -1) for head in (2, 1) if head + tail < count)]
    return next((way for way in ways if face.width(way, size) <= width), ways[-1])
