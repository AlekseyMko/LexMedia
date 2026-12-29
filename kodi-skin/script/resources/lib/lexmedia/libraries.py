"""The libraries and the other entries of the side menu, without Kodi. A state is what libraries.json holds: {"order": every entry from the top,
"hidden": the libraries that are nowhere, "no_menu": the entries that only the side menu leaves out, "own": {slot: {"kind", "by", "values", "name"}}},
the own ones in the order of making, "each_ticked", see `sound`, and "aside" what only a newer version can read of the own ones. Every change gives a new state."""
from . import category_paths, music, order
from .text import in_address

SLOTS = tuple(f"own{number}" for number in range(1, 9))
KINDS = {name: name for name in ("movies", "music", "radio", "shows")}
JOINED = "libraries"  # the entry of the side menu that opens the library shown last
USUAL = (JOINED, *KINDS, "live_tv", "favourites", "search", "files")
NAMES = {JOINED: 31941, "live_tv": 31942, "favourites": 1036, "search": 137, "files": 744}  # the texts of the skin and of Kodi for what is no library, see home_places.NAMES
ENTRIES, VISIBLE = len(USUAL) + len(SLOTS), len(KINDS) + len(SLOTS)  # how many places the side menu has, and how many the libraries where they stand alone
ICONS = {JOINED: "VideoLibrary", "movies": "Movie", "music": "MusicNote", "radio": "Radio", "shows": "Tv", "live_tv": "LiveTv", "favourites": "Star",
         "search": "Search", "files": "Folder"}
HIDES = {"movies": "hide_movies", "music": "hide_music", "radio": "hide_radio", "shows": "hide_series"}
SWITCHES = (*HIDES.values(), "no_menu_libraries", "menu_favourites", "no_menu_live_tv")
WITH_RULES = ("movies", "shows")
FIELDS = {"genres": "genre", "tags": "tag"}  # what an own library can be made of beside folders, as Kodi's rules and titles name it
BY = (*FIELDS, "folders")
# Controls of the page Manage libraries: the first library, the first row of the form, its list of ticks, what has the focus until that is written, "Add library".
ROW, FORM, TICKS, WAITS = 5401, 6011, 5460, 5461
ADD = ROW + VISIBLE
TO_FORM = "form"  # what lm.settings.way says from OK on what leads to the form until the form has the focus


def sound_values(by, values):
    texts = [text for text in values if isinstance(text, str) and text.strip()] if isinstance(values, list) else []
    return [path for path in category_paths.roots(texts) if music.session_safe(path)] if by == "folders" else list(dict.fromkeys(texts))


def sound_own(found):
    """(the own libraries that can be read, each without the values that cannot, those of a newer version as they are)."""
    own, aside = {}, {}
    for slot, one in found.items():
        if not isinstance(one, dict):
            continue
        if slot not in SLOTS or one.get("kind") not in WITH_RULES or one.get("by") not in BY:
            aside[slot] = one
            continue
        values, name = sound_values(one["by"], one.get("values")), one.get("name")
        if values:
            own[slot] = {**one, "values": values, "name": name.strip() if isinstance(name, str) else ""}
    return own, aside


def behind(entries, entry, before, passed):
    """The entry stands behind another one and those of `passed` that follow it."""
    at = entries.index(before) + 1
    while at < len(entries) and entries[at] in passed:
        at += 1
    return [*entries[:at], entry, *entries[at:]]


def sound(state):
    """What can be read of a state, whatever was given, with every entry in its order once. What a newer version has written goes along unseen: its fields, its entries
    in the lists, and its own libraries, which stand under "aside" until a version reads them. In a list without "each_ticked" the entry "Libraries" of the side menu
    stood there in place of every library, so they lose their ticks once."""
    state = state if isinstance(state, dict) else {}
    lists = {name: [entry for entry in state[name] if isinstance(entry, str)] if isinstance(state.get(name), list) else [] for name in ("order", "hidden", "no_menu")}
    found, unread = (state[name] if isinstance(state.get(name), dict) else {} for name in ("own", "aside"))
    own, aside = sound_own({**found, **unread, **found})
    known = [*USUAL, *(slot for slot in SLOTS if slot in own)]
    if not state.get("each_ticked") and JOINED not in lists["no_menu"]:
        lists["no_menu"] += [*KINDS, *own]
    newer = {entry for entries in lists.values() for entry in entries if entry not in known and (entry in aside or entry not in SLOTS)}
    entries = list(dict.fromkeys(entry for entry in lists["order"] if entry in known or entry in newer))
    if JOINED not in entries:
        entries.insert(0, JOINED)
    for before, entry in zip(USUAL, USUAL[1:]):
        if entry not in entries:
            entries = behind(entries, entry, before, newer.union(SLOTS))
    made = []
    for slot, one in own.items():
        if slot not in entries:
            entries = behind(entries, slot, one["kind"], [other for other in made if own[other]["kind"] == one["kind"]])
        made.append(slot)
    hidden, no_menu = ([*(entry for entry in known if entry in lists[name]), *dict.fromkeys(entry for entry in lists[name] if entry in newer)] for name in ("hidden", "no_menu"))
    return {**{name: value for name, value in state.items() if name != "aside"}, "order": entries, "hidden": [entry for entry in hidden if entry not in USUAL or entry in KINDS],
            "no_menu": no_menu, "own": own, "each_ticked": True, **({"aside": aside} if aside else {})}


def from_settings(digits, on, state=None):
    """The state that the settings of the skin mean: the four digits of library_order and those of SWITCHES that are on. What they know nothing of stays as it is
    in `state`."""
    state = state or sound({})
    places = iter(order.read(digits))
    joined = "no_menu_libraries" in on
    out = {JOINED: not joined, **dict.fromkeys(KINDS, joined), "favourites": "menu_favourites" not in on, "live_tv": "no_menu_live_tv" in on}
    return sound({**state, "order": [next(places) if entry in KINDS else entry for entry in state["order"]],
                  "hidden": [*(name for name, flag in HIDES.items() if flag in on), *(name for name in state["hidden"] if name not in HIDES)],
                  "no_menu": [*(entry for entry, left_out in out.items() if left_out), *(entry for entry in state["no_menu"] if entry not in out)]})


def to_settings(state):
    """(the four digits, those of SWITCHES that are on), the way back: an older version reads them, this one only until the helper has written the strings for the first
    time. There the side menu has either "Libraries" or all of them: the latter as soon as a built-in one has a tick."""
    hidden, out = state["hidden"], state["no_menu"]
    return order.written(state["order"]), {*(flag for name, flag in HIDES.items() if name in hidden), *(["no_menu_libraries"] if JOINED not in out and {*KINDS} <= {*out} else []),
                                           *(["menu_favourites"] if "favourites" not in out else []), *(["no_menu_live_tv"] if "live_tv" in out else [])}


def kind(name, state):
    """movies, shows, music or radio, and nothing for an entry that is no library."""
    return state["own"][name]["kind"] if name in state["own"] else KINDS.get(name, "")


def in_order(state):
    """All libraries."""
    return [entry for entry in state["order"] if kind(entry, state)]


def visible(state):
    return [name for name in in_order(state) if name not in state["hidden"]]


def of_kind(wanted, state):
    return [name for name in in_order(state) if kind(name, state) == wanted]


def visible_of(wanted, state):
    return [name for name in of_kind(wanted, state) if name not in state["hidden"]]


def listed(state):
    """What the viewer can put in order: a hidden library is not among them."""
    return [entry for entry in state["order"] if (entry in USUAL or entry in state["own"]) and entry not in state["hidden"]]


def menu(state):
    """The entries that the side menu shows."""
    return [entry for entry in listed(state) if entry not in state["no_menu"]]


def pages_of(entry, state):
    """The libraries whose pages belong to an entry of the side menu: its own, and to "Libraries" those that have none there."""
    if entry == JOINED:
        return [name for name in in_order(state) if name not in menu(state)]
    return [entry] if kind(entry, state) else []


def said(by, values):
    """The genres, the tags or the folders in words."""
    return ", ".join(values if by in FIELDS else [music.path_title(path) or path for path in values])


def name_of(slot, state):
    """The name of an own library: the one it was given, else what it holds. Many scrapers write genres and tags in small letters."""
    one = state["own"][slot]
    holds = said(one["by"], one["values"])
    return one["name"] or (holds[0].upper() + holds[1:] if one["by"] in FIELDS else holds)


def free_slot(state):
    return next((slot for slot in SLOTS if slot not in {**state["own"], **state.get("aside", {})}), "")


def is_full(state):
    return not free_slot(state)


def swapped(entry, state, step, among):
    """The entry and the next one of `among` above (-1) or below it (1) change places. What lies between them stays where it is."""
    at = among.index(entry) + step
    if not 0 <= at < len(among):
        return state
    places = {entry: among[at], among[at]: entry}
    return {**state, "order": [places.get(one, one) for one in state["order"]]}


def move(name, state, step):
    """Among the libraries."""
    return swapped(name, state, step, in_order(state))


def move_entry(entry, state, step):
    """Among all entries."""
    return swapped(entry, state, step, listed(state))


def move_at(place, state, step):
    """The library that stands at this place among all."""
    return move(in_order(state)[place], state, step)


def move_entry_at(place, state, step):
    """The entry that stands at this place of the list "Side menu"."""
    return move_entry(listed(state)[place], state, step)


def tick_at(place, state):
    return toggled(listed(state)[place], state, "no_menu")


def noted(name, state, where, on):
    return sound({**state, where: [*(one for one in state[where] if one != name), *([name] if on else [])]})


def toggled(name, state, where):
    """where: "hidden" or "no_menu"."""
    return noted(name, state, where, name not in state[where])


def set_hidden(name, state, hidden):
    return noted(name, state, "hidden", hidden)


def set_in_menu(entry, state, inside):
    return noted(entry, state, "no_menu", not inside)


def add(kind, by, values, state):
    """In the free slot, which is the last of "own" then. Without one, or with no value that can be, the state stays as it is. It has a tick for the side menu when the
    built-in one of its kind does."""
    slot = free_slot(state)
    return sound({**state, "own": {**state["own"], slot: {"kind": kind, "by": by, "values": values}},
                  "no_menu": [*state["no_menu"], *([slot] if kind in state["no_menu"] else [])]}) if slot else state


def changed(slot, state, **new):
    return sound({**state, "own": {**state["own"], slot: {**state["own"][slot], **new}}})


def set_values(slot, state, values):
    """An own library keeps at least one."""
    return changed(slot, state, values=values) if sound_values(state["own"][slot]["by"], values) else state


def rename(slot, state, name):
    """Without a name it is named after what it holds."""
    return changed(slot, state, name=name)


def delete(slot, state):
    return sound({**state, "own": {other: one for other, one in state["own"].items() if other != slot}})


def written_in(operator, one):
    """Kodi takes "is" for any of the values and "isnot" for none of them, and asks for those of the show at an episode."""
    return {"field": FIELDS[one["by"]], "operator": operator, "value": one["values"]}


def inside(one):
    return written_in("is", one) if one["by"] in FIELDS else category_paths.within(one["values"])


def outside(one):
    return [written_in("isnot", one)] if one["by"] in FIELDS else category_paths.excluded(one["values"])


def rules(name, state, folders):
    """What a library holds, {} for everything of its kind. folders: those chosen for the built-in ones. A title in an own library is not in Movies or Shows, and one
    in a hidden library is in no visible one."""
    own = state["own"]
    held = inside(own[name]) if name in own else category_paths.included(category_paths.roots(folders.get(name, []))) if name in WITH_RULES else {}
    apart = [one for slot, one in own.items() if slot != name and one["kind"] == kind(name, state)
             and (name in WITH_RULES or slot in state["hidden"] and name not in state["hidden"])]
    return category_paths.group("and", [*([held] if held else []), *(rule for one in apart for rule in outside(one))])


def holdings(state):
    """What of a state decides where the titles are: an arrow, a name and the side menu change none of it."""
    return state["hidden"], {slot: {**one, "name": ""} for slot, one in state["own"].items()}


def any_of(names, state, folders):
    """What several libraries of one kind hold together, {} for everything. None for no library, which holds nothing. All of a kind hold everything, unless folders
    were chosen for Movies or Shows: that leaves out what is in none of them."""
    if names and {*of_kind(kind(names[0], state), state)} <= {*names} and not folders.get(kind(names[0], state)):
        return {}
    held =[rules(name, state, folders) for name in names]
    return None if not held else category_paths.group("or", held) if all(held) else {}


def shown(entries, state):
    """(the entry, its name when it is an own library, its icon) of each."""
    return [(entry, name_of(entry, state) if entry in state["own"] else "", ICONS[kind(entry, state) or entry]) for entry in entries]


def places_of(prefix, count, entries, state):
    said = {}
    for place, (entry, name, icon) in enumerate([*shown(entries, state), *[("", "", "")] * (count - len(entries))], 1):
        said.update({f"{prefix}_{place}": entry, f"{prefix}_{place}_name": name, f"{prefix}_{place}_icon": icon})
    return said


def printed(state, folders):
    """The strings of the skin that say all this, with an empty text for what is not there. lib_videos: the first visible library of films or shows. entry_1_for: see
    `pages_of`."""
    own, entries = state["own"], menu(state)
    return {**places_of("entry", ENTRIES, entries, state), **{f"entry_{place}_for": " ".join(pages_of(entry, state)) for place, entry in enumerate(entries + [""] * (ENTRIES - len(entries)), 1)},
            **places_of("lib", VISIBLE, visible(state), state),
            "lib_videos": next((name for name in visible(state) if kind(name, state) in WITH_RULES), ""),
            **{f"kind_{slot}": kind(slot, state) for slot in SLOTS}, **{f"by_{slot}": own[slot]["by"] if slot in own else "" for slot in SLOTS}, **{f"name_{slot}": name_of(slot, state) if slot in own else "" for slot in SLOTS},
            **{f"rule_{name}": in_address(category_paths.as_xsp(rules(name, state, folders))) if kind(name, state) else ""
               for name in (*WITH_RULES, *SLOTS)}}
