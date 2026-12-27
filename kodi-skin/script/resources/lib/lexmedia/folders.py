"""The folders of a library, worked out from the paths of its files. Without Kodi.

A folder is a node: () holds all sources, (2,) is the third source, (2, "old") the folder "old" in it."""
import heapq
import re
from typing import NamedTuple
from urllib.parse import quote, unquote

from . import category_paths, file_way, music
from .text import natural

QUARTERS = 4
INSIDE = ("archive", "bluray", "iso9660", "rar", "udf", "zip")  # their addresses begin with the quoted path of the file that holds the film
KEYS = "?|"  # where the names end in an address of a protocol that file_way does not know


class Title(NamedTuple):
    kind: str
    number: int
    name: str


class Tile(NamedTuple):
    """A folder with the first titles below it, or a title: only that one has a kind."""
    name: str
    node: tuple = ()
    titles: tuple = ()
    kind: str = ""
    number: int = 0


class Source(NamedTuple):
    name: str
    address: str  # without a user
    given: str
    roots: list


class Placed(NamedTuple):
    path: tuple
    names: list
    root: str
    title: Title
    file: str


def address_of(path):
    """The address of a file on the disk or the server that holds it, without a user and without what stands behind the names."""
    path = category_paths.first_file(path)
    while file_way.scheme_of(path) in INSIDE:
        path = unquote(path.partition("://")[2].partition("/")[0])
    if "://" in path and not music.on_share(path):
        path = re.split(f"[{file_way.KEYS.get(file_way.scheme_of(path), KEYS)}]", path, maxsplit=1)[0]
    return file_way.without_user(path)


def folders_of(address):
    """(the names of the folders of an address, the same as they are compared). The address of a folder ends with its separator."""
    scheme, mark, rest = address.partition("://") if "://" in address else ("", "", address)
    parts = re.split(r"[/\\]" if category_paths.separator(address) == "\\" else "/", rest)[:-1]
    names = [scheme + mark, *(part for part in parts if part)]
    return names, [name.casefold() for name in names] if address[1:2] == ":" else names


def in_order(titles):
    return sorted(titles, key=place_of)


def place_of(title):
    return natural(title.name), title.number


def quarters(titles, pictures):
    """The four quarters of a folder: the picture of a title or the word for its kind, nothing, and last the word for a folder when one is left."""
    return filled([pictures.get(title) or title.kind for title in titles[:QUARTERS]])


def filled(found):
    return found if len(found) == QUARTERS else [*found, *[""] * (QUARTERS - 1 - len(found)), "folder"]


def albums_below(places, songs):
    """{address of a folder: the numbers of the albums of its songs, in the order of their files}. songs: (file, number of the album)."""
    below = {place: {} for place in places}
    wanted = {}
    for place in places:
        for root in category_paths.roots([place]):
            wanted.setdefault(address_of(root), []).append(below[place])
    lengths, known = sorted({len(address) for address in wanted}), {}
    for file, album in songs:
        folder = category_paths.file_folder(file)
        if folder not in known:
            clean = address_of(folder)
            known[folder] = [albums for length in lengths for albums in wanted.get(clean[:length], ())]
        for albums in known[folder]:
            albums[album] = min(file, albums.get(album, file))
    return {place: sorted(albums, key=lambda album: natural(albums[album])) for place, albums in below.items()}


def album_quarters(albums, pictures):
    """The quarters of a folder of music: covers of different albums, then the word for a song where an album has none. Without any cover all four say so."""
    covers = [pictures[album] for album in albums if pictures.get(album)]
    if not covers:
        return ["song"] * QUARTERS
    return filled([*covers, *["song"] * (len(albums) - len(covers))][:QUARTERS])


class Folders:
    def __init__(self, files, sources):
        """files: (kind, number, name, file), a show once for each of its files. sources: (name, address). A file outside all of them is left out."""
        self.sources, self.placed = [], []
        for name, address in sources:
            roots = category_paths.roots(map(address_of, category_paths.roots([address])))
            clean = roots[0] if len(roots) == 1 else "multipath://" + "".join(f"{quote(root, safe='')}/" for root in roots)
            self.sources.append(Source(name, clean, address, [(root, folders_of(root)[1]) for root in roots]))
        known = {}
        for kind, number, name, file in files:
            folder = category_paths.file_folder(file)
            if folder not in known:
                names, keys = folders_of(address_of(folder))
                known[folder] = [((at, *keys[inside:]), names[inside:], root) for at, root, inside in self.holders(keys)]
            self.placed += [Placed(path, names, root, Title(kind, number, name), file) for path, names, root in known[folder]]
        self.count = len({one.title for one in self.placed})
        self.first = self.opened()

    def holders(self, keys):
        """(source, its root, how many names that has) of the sources a path is in."""
        for at, source in enumerate(self.sources):
            root = next(((root, len(inside)) for root, inside in source.roots if keys[:len(inside)] == inside), None)
            if root:
                yield (at, *root)

    def below(self, node):
        return [one for one in self.placed if one.path[:len(node)] == node]

    def files(self, node):
        return list(dict.fromkeys(one.file for one in self.below(node)))

    def tiles(self, node):
        """What stands on a level. A folder in which everything belongs to one title is that title."""
        groups, titles = {}, set()
        for one in self.below(node):
            if len(one.path) > len(node):
                groups.setdefault(one.path[:len(node) + 1], []).append(one)
            else:
                titles.add(one.title)
        folders = []
        for inner, inside in groups.items():
            held = {one.title for one in inside}
            if len(held) == 1:
                titles |= held
            else:
                folders.append(Tile(self.name(inner, inside[0]), inner, tuple(heapq.nsmallest(QUARTERS, held, key=place_of))))
        folders.sort(key=lambda tile: (natural(tile.name), tile.node))
        return [*folders, *(Tile(title.name, kind=title.kind, number=title.number) for title in in_order(titles))]

    def opened(self):
        """The first level: a folder that stands alone is opened at once, until there is a choice."""
        node = ()
        while True:
            tiles = self.tiles(node)
            if len(tiles) != 1 or tiles[0].kind:
                return node
            node = tiles[0].node

    def name(self, node, inside=None):
        if len(node) == 1:
            return self.sources[node[0]].name
        inside = inside or self.below(node)[0]
        name = inside.names[len(node) - 2]
        return unquote(name) if file_way.scheme_of(inside.root) in file_way.SIGNED else name

    def address(self, node):
        source = self.sources[node[0]]
        if len(node) == 1:
            return source.address
        inside = self.below(node)[0]
        between = category_paths.separator(inside.root)
        return inside.root + between.join(inside.names[:len(node) - 1]) + between

    def node(self, address, source=""):
        """The folder of an address, whether it is there or not. `source` tells which one it was opened from when one lies inside another."""
        if not address:
            return ()
        keys = folders_of(address)[1]
        found = [(at,) for at, one in enumerate(self.sources) if address in (one.address, one.given)] + [(at, *keys[inside:]) for at, _, inside in self.holders(keys)]
        return min(found, key=lambda node: self.address(node[:1]) != source, default=())

    def nearest(self, node):
        """The folder, or the nearest one above it that is shown as a folder. What is not below the first level is that level."""
        if not self.below(node):
            while node and len({one.title for one in self.below(node)}) < 2:
                node = node[:-1]
        return node if len(node) > len(self.first) and node[:len(self.first)] == self.first else self.first

    def above(self, node):
        """The level a folder stands on, and its place there. With one title left it stands there as that title."""
        parent, held = node[:-1], {one.title for one in self.below(node)}
        return parent, next(at for at, tile in enumerate(self.tiles(parent)) if tile.node == node or tile.kind and {Title(tile.kind, tile.number, tile.name)} == held)
