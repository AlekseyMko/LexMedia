"""The places for rows on Home, from the top, without Kodi. A string of the skin for each says what stands there; the builder reads here what it can say.
A place with libraries is a section. The menu of the sections works on a set-up: the libraries of each place, () for a place with nothing, each library once."""

from .libraries import HIDES

USUAL = ("cartoons", "movies", "music", "radio", "shows")  # what stands in each place while its string is empty
JOINED = "movies_cartoons"
ROWS = {**{name: (name,) for name in USUAL}, JOINED: ("movies", "cartoons"), "none": ()}  # what a string can say: the libraries of the row
WORDS = {frozenset(inside): word for word, inside in ROWS.items()}
FRESH = (JOINED, "shows", "music", "none", "none")
NAMES = {"cartoons": 31951, "movies": 31956, "music": 31957, "radio": 31958, "shows": 31959}  # the texts of the skin
SHOWN = {name: f"!Skin.HasSetting({flag})" for name, flag in HIDES.items()}
SHOWN["radio"] += " + PVR.HasRadioChannels"

SECTION, ADD, LIBRARY = 801, 806, 831  # rows of the menu: the first section, "Add section", the first library of a section


def setting(place):
    return f"home_place_{place}"


def string_of(place):
    return f"Skin.String({setting(place)})"


def read(label):
    """The set-up that the strings say. A library that two of them name stands in the first place. label: what gives the text of a string."""
    rows, known = [], set()
    for place, usual in enumerate(USUAL, 1):
        rows.append(tuple(name for name in ROWS.get(label(string_of(place)) or usual, ()) if name not in known))
        known.update(rows[-1])
    return rows


def words(rows):
    """What the strings say for this set-up, all of them: an empty one would bring back what is usual there."""
    return [WORDS[frozenset(row)] for row in rows]


def libraries(label):
    """The libraries on Home, from the top."""
    return [name for row in read(label) for name in row]


def seen(row, shown):
    """The libraries of a place that are not hidden. shown: the names of all that are not."""
    return [name for name in row if name in shown]


def listed(rows, shown):
    """The places with a section that the viewer sees."""
    return [place for place, row in enumerate(rows) if seen(row, shown)]


def is_last(rows, shown):
    return len(listed(rows, shown)) == 1


def names_of(row, shown):
    """The libraries that name a section: movies alone when they are in it."""
    inside = seen(row, shown)
    return ["movies"] if "movies" in inside else inside


def offered(row, shown):
    """The libraries that can stand in this section, those that do among them."""
    return seen(max((inside for inside in ROWS.values() if {*row} <= {*inside}), key=len), shown)


def free(rows, shown):
    """The libraries for a new section: those that stand nowhere or share a section."""
    alone = [inside for inside in (seen(row, shown) for row in rows) if len(inside) == 1]
    return [name for name in USUAL if name in shown and [name] not in alone]


def without(rows, *names):
    return [tuple(name for name in row if name not in names) for row in rows]


def moved(rows, shown, place, step):
    """The section and the next one above (-1) or below it (1) change places. A hidden one between them stays where it is."""
    order = listed(rows, shown)
    at = order.index(place) + step
    if not 0 <= at < len(order):
        return rows
    after = [*rows]
    after[place], after[order[at]] = rows[order[at]], rows[place]
    return after


def pressed(rows, shown, place, library):
    """A library comes into the section from wherever it stands, or leaves it unless it is the only one there."""
    inside = library in rows[place]
    if inside and len(seen(rows[place], shown)) == 1:
        return rows
    after = without(rows, library)
    if not inside:
        after[place] = ROWS[WORDS[frozenset((*after[place], library))]]
    return after


def deleted(rows, shown, place):
    """The libraries of the section stand nowhere. A hidden one keeps its place."""
    return rows if is_last(rows, shown) else without(rows, *seen(rows[place], shown))


def added(rows, library):
    """A new section of this library, below all others."""
    after = [*(row for row in without(rows, library) if row), (library,)]
    return after + [()] * (len(rows) - len(after))
