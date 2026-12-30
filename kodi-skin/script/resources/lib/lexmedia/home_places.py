"""The places for rows on Home, from the top, without Kodi. A string of the skin for each says which libraries stand there, hidden ones too; others say what it shows.
A place with libraries is a section, and they are of one kind. The menu of the sections works on a set-up: the libraries of each place, () for a place with
nothing, each library once. state: the list of the module `libraries`. label: what gives the text of a string."""

from . import category_paths, libraries
from .text import in_address

ROW_NUMBERS = range(102, 110)  # the controls of the rows, one for each place
COUNT = len(ROW_NUMBERS)
USUAL = ("movies", "music", "radio", "shows")  # what stands in the first places while their strings are empty
NOTHING = "none"
FRESH = ("movies", "shows", "music", NOTHING, NOTHING)
SAID = (*(f"home_place_{place}" for place in range(1, COUNT + 1)), *(f"kind_{slot}" for slot in libraries.SLOTS))  # the strings that `read` and `printed` ask for
KINDS = tuple(f"row_{place}_kind" for place in range(1, COUNT + 1))  # and `is_old`
NAMES = {"movies": 31956, "music": 31957, "radio": 31958, "shows": 31959}  # the texts of the skin
IN_A_ROW = (*USUAL, *libraries.SLOTS)

SECTION, ADD, LIBRARY, BACK = 801, 809, 831, 849  # controls of the menu: the first section, "Add section", the first library of a section, what stands above them
DELETE = LIBRARY + libraries.VISIBLE  # and below them


def setting(place):
    return f"home_place_{place}"


def string_of(name):
    return f"Skin.String({name})"


def kinds(state):
    return {**libraries.KINDS, **{slot: one["kind"] for slot, one in state["own"].items()}}


def in_a_row(names):
    return tuple(sorted(names, key=IN_A_ROW.index))


def read(label, known):
    """The set-up that the strings say. A library that two of them name stands in the first place. known: the kind of every library, by its name."""
    rows, taken = [], set()
    for place in range(1, COUNT + 1):
        names = (label(string_of(setting(place))) or dict(enumerate(USUAL, 1)).get(place, NOTHING)).split("_")
        sound = len({known.get(name) for name in names if name in known or name not in libraries.SLOTS}) == 1
        rows.append(in_a_row({name for name in names if sound and name in known and name not in taken}))
        taken.update(rows[-1])
    return rows


def words(rows):
    """What the strings say for this set-up, all of them: an empty one would bring back what is usual there."""
    return ["_".join(row) or NOTHING for row in rows]


def seen(row, state):
    """The libraries of a place that are not hidden, the built-in ones first."""
    shown = libraries.visible(state)
    return [name for name in row if name in libraries.KINDS and name in shown] + [name for name in shown if name in row and name in state["own"]]


def sections(label, state):
    """(number of the row, the libraries it shows) for each place."""
    return [(number, seen(row, state)) for number, row in zip(ROW_NUMBERS, read(label, kinds(state)))]


def listed(rows, state):
    """The places with a section that the viewer sees."""
    return [place for place, row in enumerate(rows) if seen(row, state)]


def is_last(rows, state):
    return len(listed(rows, state)) == 1


def names_of(row, state):
    """The libraries that name a section: Movies or Shows alone when they are in it."""
    inside = seen(row, state)
    return inside[:1] if inside[:1] in (["movies"], ["shows"]) else inside


def offered(row, state):
    """The libraries that can stand in this section, those that do among them."""
    return seen(in_a_row(libraries.of_kind(libraries.kind(row[0], state), state)), state)


def free(rows, state):
    """The libraries for a new section: those that stand nowhere or share a section. None when every place is taken."""
    alone = [seen(row, state) for row in rows]
    return [] if all(rows) else [name for name in libraries.visible(state) if [name] not in alone]


def without(rows, *names):
    return [tuple(name for name in row if name not in names) for row in rows]


def moved(rows, state, place, step):
    """The section and the next one above (-1) or below it (1) change places. A hidden one between them stays where it is."""
    order = listed(rows, state)
    at = order.index(place) + step
    if not 0 <= at < len(order):
        return rows
    after = [*rows]
    after[place], after[order[at]] = rows[order[at]], rows[place]
    return after


def joined(rows, place, library):
    """The library stands in this place and nowhere else."""
    after = without(rows, library)
    after[place] = in_a_row((*after[place], library))
    return after


def pressed(rows, state, place, library):
    """A library comes into the section from wherever it stands, or leaves it unless it is the only one there."""
    if library not in rows[place]:
        return joined(rows, place, library)
    return rows if len(seen(rows[place], state)) == 1 else without(rows, library)


def deleted(rows, state, place):
    """The libraries of the section stand nowhere. A hidden one keeps its place."""
    return rows if is_last(rows, state) else without(rows, *seen(rows[place], state))


def added(rows, library):
    """A new section of this library, below all others."""
    after = [*(row for row in without(rows, library) if row), (library,)]
    return after + [()] * (COUNT - len(after))


def followed(rows, known, state):
    """The set-up after own libraries were made or deleted. known: the kinds as they were before; a slot that has another one now holds another library. A new one joins
    the section with the built-in one of its kind, else the first section of its kind. When the last library on Home goes, the built-in one of its kind takes the place."""
    now = kinds(state)
    others = [slot for slot in libraries.SLOTS if known.get(slot) != now.get(slot)]
    for slot in others:
        place = next((at for at, row in enumerate(rows) if slot in row), None)
        rows = without(rows, slot)
        if place is not None and not listed(rows, state) and not any(known[slot] in row for row in rows):
            rows = joined(rows, place, known[slot])
    for slot in (slot for slot in others if slot in now):
        alike = [at for at, row in enumerate(rows) if row and now[row[0]] == now[slot]]
        if alike:
            rows = joined(rows, next((at for at in alike if now[slot] in rows[at]), alike[0]), slot)
    return rows


def printed(state, folders, label):
    """The strings for the rows, and those of the places when own libraries have come or gone since the kinds of the slots were written."""
    known = {**libraries.KINDS, **{slot: kind for slot in libraries.SLOTS if (kind := label(string_of(f"kind_{slot}")))}}
    stored = read(label, known)
    rows = followed(stored, known, state)
    said = {} if rows == stored else {setting(place): word for place, word in enumerate(words(rows), 1)}
    for place, row in enumerate(rows, 1):
        inside = seen(row, state)
        library = inside[0] if inside else ""
        said.update({f"row_{place}_kind": libraries.kind(library, state), f"row_{place}_rule": in_address(category_paths.as_xsp(libraries.any_of(inside, state, folders))),
                     f"row_{place}_title": ", ".join(libraries.name_of(name, state) for name in names_of(row, state) if name in state["own"]), f"row_{place}_library": library})
    return said


def is_old(loaded, label):
    """Whether Home shows other kinds of rows than the strings say. loaded: what it said of them as it was opened, nothing when it was not. A row of films shows shows as well."""
    now = "-".join(label(string_of(name)) for name in KINDS)
    return loaded != "" and loaded.replace("shows", "movies") != now.replace("shows", "movies")
