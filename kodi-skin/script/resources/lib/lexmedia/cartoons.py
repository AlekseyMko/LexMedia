"""The step from a version where Cartoons were a built-in library, without Kodi: what they held becomes the first own library, in the same places. The profile is read
once, before it has a list of its own. Folders, files, tags and the old settings stay as they are, so the way back is open."""
from . import category_paths, home_places, libraries, library

OLD, SLOT = "cartoons", libraries.SLOTS[0]
TAG, HIDES = "Cartoons", f"hide_{OLD}"


def tagged(folders):
    """The films that were in it without folders of its own: those with the tag that are in no folder chosen for Movies."""
    return category_paths.group("and", [{"field": "tag", "operator": "is", "value": TAG}, *category_paths.excluded(category_paths.roots(folders.get("movies", [])))])


def are_away(said, folders):
    """Hidden ones by the tag beside folders chosen for Movies, which kept their films with the tag. An own library would take those along, and the others are in none without it."""
    return said.get(HIDES) == "true" and bool(folders.get("movies")) and not folders.get(OLD)


def with_library(state, said, folders, name):
    """In front of Movies, where it stood in every order."""
    chosen, at = folders.get(OLD), state["order"].index("movies")
    one = {"kind": "movies", "by": "folders" if chosen else "tags", "values": chosen or [TAG], "name": name}
    return libraries.sound({**state, "order": [*state["order"][:at], SLOT, *state["order"][at:]], "own": {SLOT: one},
                            "hidden": [*state["hidden"], *([SLOT] if said.get(HIDES) == "true" else [])], "no_menu": [*state["no_menu"], *([SLOT] if "movies" in state["no_menu"] else [])]})


def on_home(state, said):
    """The strings of the places on Home. Without the library its section goes, and Movies take the place of the last one."""
    usual, known = dict(enumerate((OLD, *home_places.USUAL), 1)), {**libraries.KINDS, SLOT: "movies"}
    names = [home_places.setting(place) for place in range(1, home_places.COUNT + 1)]
    words = {home_places.string_of(name): (said.get(name) or usual.get(place, home_places.NOTHING)).replace(OLD, SLOT) for place, name in enumerate(names, 1)}
    rows = [row for row in home_places.followed(home_places.read(words.get, known), known, state) if row]
    return dict(zip(names, home_places.words(rows + [()] * (home_places.COUNT - len(rows)))))


def brought(state, said, folders, name):
    """(the list with the library, what the strings of the skin are to say besides). said: the settings of the skin. name: empty when it held nothing, then it is forgotten."""
    if name:
        state = with_library(state, said, folders, name)
    strings, was_open = on_home(state, said), said.get("library") == OLD
    if name:
        strings.update({f"kind_{SLOT}": "movies", **{f"{what}_{SLOT}": said.get(f"{what}_{OLD}") or "" for what in library.KEPT}, **({"library": SLOT} if was_open else {})})
    elif was_open:
        strings.update(library="movies", library_tab=said.get("tab_movies") or "")
    return state, strings
