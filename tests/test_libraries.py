"""The list of the libraries and of the other entries of the side menu, without Kodi: it begins as what the settings of today mean, and says what each library holds."""
import copy
import json
from itertools import chain, combinations, permutations, product
from random import Random
from urllib.parse import unquote

import pytest
from fake_kodi_library import holds

from lexmedia import category_paths, libraries

BUILT_IN = ("movies", "music", "radio", "shows")
OTHERS = ("libraries", "live_tv", "favourites", "search", "files")
USUAL = ["libraries", *BUILT_IN, "live_tv", "favourites", "search", "files"]
HIDE = {"movies": "hide_movies", "music": "hide_music", "radio": "hide_radio", "shows": "hide_series"}
MENU = ("no_menu_libraries", "menu_favourites", "no_menu_live_tv")
ORDERS = ["", "junk", *("".join(order) for order in permutations("1234"))]
NAMES = ["Für Kinder", "Kids, Fun (2)", "1984", "[B]Bold[/B]", "a]b[c", "🎬 Kino", "Мультфильмы", 'say "hi"', "back\\slash\\", "x" * 3000]
GENRES = ["Animation", "Kids", "мультфильм", "Sci-Fi & Fantasy", "Drama", "Cartoons", "War"]


def subsets(of):
    return chain.from_iterable(combinations(of, many) for many in range(len(of) + 1))


def usual():
    return libraries.sound({})


def with_own(*made, state=None):
    """(kind, by, values) each."""
    state = state or usual()
    for kind, by, values in made:
        state = libraries.add(kind, by, values, state)
    return state


# --- what the settings of today mean


def test_nothing_set_is_the_usual_list():
    assert usual() == {"order": USUAL, "hidden": [], "no_menu": [*BUILT_IN], "own": {}, "each_ticked": True}
    assert libraries.from_settings("", ()) == {**usual(), "no_menu": ["libraries", "favourites"]}


def stood(digits):
    """The libraries as four digits say it."""
    return [{"1": "movies", "2": "shows", "3": "music", "4": "radio"}[digit] for digit in digits]


def test_every_order_hidden_library_and_switch_gives_the_side_menu_the_chips_and_the_picker_of_an_older_version_and_the_way_back():
    for text in ORDERS:
        digits = text if text in ORDERS[2:] else "1342"
        for hidden, switches in product(subsets(BUILT_IN), subsets(MENU)):
            on = {*(HIDE[name] for name in hidden), *switches}
            state = libraries.from_settings(text, on)
            seen = [name for name in stood(digits) if name not in hidden]
            rest = [*(["live_tv"] if "no_menu_live_tv" not in on else []), *(["favourites"] if "menu_favourites" in on else []), "search", "files"]
            assert libraries.menu(state) == [*(["libraries"] if "no_menu_libraries" in on else seen), *rest], (text, on)
            assert libraries.visible(state) == seen
            assert libraries.sound(state) == state
            assert libraries.to_settings(state) == (digits, on)


@pytest.mark.parametrize("ticked, joined", [(("libraries",), True), ((), False), (BUILT_IN, False), (("libraries", *BUILT_IN), False), (("libraries", "music"), False), (("music",), False), (("libraries", "own1"), True)])
def test_an_older_version_shows_libraries_in_place_of_all_when_no_built_in_one_has_a_tick(ticked, joined):
    """It knows only the one or the others."""
    state = with_own(("movies", "tags", ["Kids"]))
    for name in ("libraries", *BUILT_IN, "own1"):
        state = libraries.set_in_menu(name, state, name in ticked)
    assert ("no_menu_libraries" in libraries.to_settings(state)[1]) == joined


def test_the_switches_that_are_read_are_all_of_today():
    assert sorted(libraries.SWITCHES) == sorted([*HIDE.values(), *MENU])


# --- a list from before every entry had a tick of its own


def shown_before(state):
    """The side menu of that version: "Libraries" stood in it for all of them, whatever their ticks said."""
    names = [entry for entry in state["order"] if entry not in state["hidden"] and entry not in state["no_menu"]]
    return [entry for entry in names if "libraries" not in names or not libraries.kind(entry, state)]


def test_the_menu_looks_as_before_and_from_then_on_each_entry_goes_by_its_own_tick():
    random, joined = Random(26), 0
    for _ in range(500):
        found = a_state(random)
        found = {**{name: value for name, value in found.items() if name != "each_ticked"}, "no_menu": random.sample(found["order"], random.randrange(4))}
        state = libraries.sound(found)
        assert libraries.menu(state) == shown_before(found) and libraries.sound(state) == state
        assert {name: value for name, value in state.items() if name not in ("no_menu", "each_ticked")} == {name: value for name, value in found.items() if name != "no_menu"}
        joined += "libraries" in libraries.menu(state)
        for name in libraries.visible(state):
            assert {*libraries.menu(libraries.set_in_menu(name, state, True))} == {*libraries.menu(state), name}
    assert joined > 100


def test_a_new_library_stands_in_the_menu_when_the_built_in_one_of_its_kind_does():
    state = libraries.set_in_menu("shows", libraries.from_settings("", ()), False)
    state = with_own(("movies", "tags", ["Kids"]), ("shows", "tags", ["Anime"]), state=state)
    assert [name for name in ("own1", "own2") if name in libraries.menu(state)] == ["own1"]
    assert libraries.menu(libraries.set_in_menu("own2", state, True)) == ["movies", "own1", "music", "radio", "own2", "live_tv", "search", "files"]
    hidden = with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings("", {"hide_movies"}))
    assert "own1" in libraries.menu(hidden), "the tick of Movies is still there"


def test_each_page_belongs_to_one_entry():
    """That of a library to its own one, or to "Libraries" when it has none."""
    state = libraries.set_in_menu("libraries", libraries.set_in_menu("music", with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings("", {"hide_radio"})), False), True)
    said = libraries.printed(state, {})
    due = {"libraries": "music radio", "movies": "movies", "own1": "own1", "shows": "shows"}
    assert {said[f"entry_{place}"]: said[f"entry_{place}_for"] for place in range(1, 18)} == {**dict.fromkeys(("live_tv", "search", "files", ""), ""), **due}


# --- the list "Side menu"


def test_an_arrow_and_a_tick_go_by_the_place_in_the_list():
    state = libraries.set_hidden("music", with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings("", ())), True)
    names = ["libraries", "movies", "own1", "radio", "shows", "live_tv", "favourites", "search", "files"]
    assert libraries.listed(state) == names
    for at, entry in enumerate(names):
        assert libraries.tick_at(at, state) == libraries.toggled(entry, state, "no_menu")
        for step in (-1, 1):
            assert libraries.move_entry_at(at, state, step) == libraries.move_entry(entry, state, step)


def test_the_settings_of_today_change_only_what_they_know():
    own = with_own(("movies", "tags", ["Kids"]), ("shows", "tags", ["Anime"]), state=libraries.from_settings("", ()))
    own = libraries.set_hidden("own2", libraries.set_in_menu("search", libraries.set_in_menu("own1", own, False), False), True)
    own = libraries.move_entry("files", own, -1)
    state = libraries.from_settings("3142", {"hide_radio", "menu_favourites"}, own)
    assert state["own"] == own["own"]
    assert state["hidden"] == ["radio", "own2"] and state["no_menu"] == ["libraries", "search", "own1"]
    assert libraries.in_order(state) == ["music", "own1", "movies", "radio", "shows", "own2"]
    assert [one for one in state["order"] if one in OTHERS] == [one for one in own["order"] if one in OTHERS]


@pytest.mark.parametrize("text", ORDERS)
def test_the_same_settings_again_change_nothing(text):
    on = {"hide_movies", "no_menu_live_tv"}
    state = libraries.from_settings(text, on, with_own(("movies", "tags", ["Kids"])))
    state = libraries.move("own1", state, -1)
    assert libraries.from_settings(text, on, state) == state


@pytest.mark.parametrize("text", ORDERS)
def test_an_arrow_moves_the_library_that_stands_there_alone(text):
    """Among all, a hidden one too. An own one does not go along with Movies."""
    before = libraries.set_in_menu("search", with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings(text, {"hide_radio"})), False)
    for place, step in product(range(5), (-1, 1)):
        state, due = libraries.move_at(place, before, step), libraries.in_order(before)
        if not 0 <= place + step < 5:
            assert state == before
            continue
        due[place], due[place + step] = due[place + step], due[place]
        assert libraries.in_order(state) == due and {**state, "order": before["order"]} == before


def test_a_switch_turns_what_holds():
    state = libraries.from_settings("", ())
    hidden = libraries.toggled("movies", state, "hidden")
    assert hidden == libraries.set_hidden("movies", state, True) and libraries.toggled("movies", hidden, "hidden") == state
    assert libraries.toggled("favourites", state, "no_menu") == libraries.set_in_menu("favourites", state, True)


# --- a file of any kind becomes a sound one


@pytest.mark.parametrize("broken", [None, [], "movies", 7, {}, {"order": "movies", "hidden": "movies", "no_menu": 1, "own": []}, {"order": [[], {}, None, 1], "hidden": [{}], "no_menu": [[]], "own": {"own1": []}}])
def test_a_broken_state_is_the_usual_one(broken):
    assert libraries.sound(broken) == usual()


def test_what_is_whole_stays_when_something_beside_it_is_broken():
    kids = {"kind": "movies", "by": "tags", "values": ["Kids"], "name": "Kinder"}
    found = libraries.sound({"order": ["files", "music", "podcasts", "music", "own1", "own3", "own9"], "hidden": ["own1", "own3", "search", "podcasts"], "no_menu": ["own1", "search", "settings"],
                             "own": {"own1": kids, "own2": {**kids, "kind": "music"}, "own3": {**kids, "by": "genre"}, "own4": {**kids, "values": []}, "own5": {**kids, "values": [3, "", " ", "Kids", "Kids"], "name": 5},
                                     "own6": {"kind": "shows", "by": "folders", "values": ["/shows", "smb://user:secret@nas/shows/", "/shows/"]}, "own9": kids, "movies": kids}})
    assert found["own"] == {"own1": kids, "own5": {**kids, "name": ""}, "own6": {"kind": "shows", "by": "folders", "values": ["/shows/"], "name": ""}}
    assert found["aside"] == {"own2": {**kids, "kind": "music"}, "own3": {**kids, "by": "genre"}, "own9": kids, "movies": kids}
    assert found["hidden"] == ["own1", "own3", "podcasts"] and found["no_menu"] == [*BUILT_IN, "search", "own1", "own5", "own6", "settings"]
    assert found["order"] == ["libraries", "movies", "own5", "files", "music", "podcasts", "own1", "own3", "own9", "radio", "shows", "own6", "live_tv", "favourites", "search"]


# --- what a newer version has written

NEWER = {"version": 2, "each_ticked": True, "order": ["libraries", "podcasts", "own9", "movies","own1", "own2", "music", "radio", "shows", "live_tv", "favourites", "search", "files"],
         "hidden": ["movies", "own9"], "no_menu": ["favourites", "podcasts"], "looks": {"own9": "wide"},
         "own": {"own1": {"kind": "movies", "by": "tags", "values": ["Kids"], "name": "", "icon": "Bear"}, "own2": {"kind": "podcasts", "by": "tags", "values": ["News"], "name": ""},
                 "own3": {"kind": "movies", "by": "actors", "values": ["Chaplin"]}, "own9": {"kind": "shows", "by": "tags", "values": ["Anime"], "name": ""}}}


def as_newer(state):
    """All that a newer version finds of its own in a state: it reads what stands aside as `sound` does."""
    own = {**state["own"], **state.get("aside", {})}
    return {**{name: state.get(name) for name in ("version", "looks")}, "podcasts": [name for name in ("order", "hidden", "no_menu") if "podcasts" in state[name]],
            "own9": [name for name in ("order", "hidden", "no_menu") if "own9" in state[name]], "place": state["order"].index("own9"),
            "own": {slot: own[slot] for slot in ("own2", "own3", "own9")}, "icon": own["own1"].get("icon")}


CHANGES = {"nothing": lambda state: state, "move": lambda state: libraries.move("shows", state, -1), "move_entry": lambda state: libraries.move_entry("files", state, -1),
           "move_at": lambda state: libraries.move_at(2, state, 1), "hide": lambda state: libraries.toggled("music", state, "hidden"), "menu": lambda state: libraries.toggled("search", state, "no_menu"),
           "rename": lambda state: libraries.rename("own1", state, "Mine"), "values": lambda state: libraries.set_values("own1", state, ["Fun"]), "add": lambda state: libraries.add("shows", "tags", ["Late"], state),
           "delete": lambda state: libraries.delete("own4", libraries.add("movies", "tags", ["x"], state)), "settings": lambda state: libraries.from_settings("4321", {"hide_radio"}, state)}


@pytest.mark.parametrize("change", CHANGES)
def test_what_a_newer_version_has_written_is_still_there_after_a_change(change):
    before = libraries.sound(copy.deepcopy(NEWER))
    after = json.loads(json.dumps(CHANGES[change](before)))
    assert libraries.sound(after) == after and as_newer(after) == as_newer(before)
    assert as_newer(before) == {"version": 2, "looks": {"own9": "wide"}, "podcasts": ["order", "no_menu"], "own9": ["order", "hidden"], "place": 2,
                                "own": {slot: NEWER["own"][slot] for slot in ("own2", "own3", "own9")}, "icon": "Bear"}


def test_what_a_newer_version_has_written_is_shown_nowhere_and_nothing_takes_its_slot():
    state = libraries.sound(NEWER)
    known = {name: value for name, value in NEWER.items() if name in ("order", "hidden", "no_menu")}
    plain = libraries.sound({**{name: [one for one in value if one not in ("podcasts", "own2", "own9")] for name, value in known.items()}, "each_ticked": True, "own": {"own1": NEWER["own"]["own1"]}})
    assert libraries.printed(state, {}) == libraries.printed(plain, {}) and "own9" not in libraries.listed(state) and "podcasts" not in libraries.listed(state)
    assert libraries.free_slot(state) == "own4" and [*libraries.add("movies", "tags", ["x"], state)["own"]] == ["own1", "own4"]


def test_a_newer_version_takes_back_what_stood_aside(monkeypatch):
    state = libraries.sound(NEWER)
    monkeypatch.setattr(libraries, "SLOTS", (*libraries.SLOTS, "own9"))
    again = libraries.sound(state)
    assert [*again["own"]] == ["own1", "own9"] and [*again["aside"]] == ["own2", "own3"] and again["order"] == state["order"] and "own9" in again["hidden"]


def test_a_library_that_is_deleted_leaves_nothing_for_the_next_one_in_its_slot():
    state = libraries.set_in_menu("own1", libraries.set_hidden("own1", with_own(("movies", "tags", ["Kids"])), True), False)
    assert libraries.delete("own1", state) == usual()


def test_folders_of_a_joined_source_are_taken_apart():
    state = with_own(("movies", "folders", ["multipath://%2fone/%2ftwo/"]))
    assert state["own"]["own1"]["values"] == ["/one/", "/two/"]


def test_own_ones_that_the_order_does_not_know_stand_behind_the_built_in_one_of_their_kind_in_the_order_of_making():
    def one(kind):
        return {"kind": kind, "by": "tags", "values": ["x"], "name": ""}
    own = {"own3": one("movies"), "own1": one("shows"), "own2": one("movies"), "own4": one("shows")}
    for order in ([], ["movies", "own2", "shows"]):
        assert libraries.in_order(libraries.sound({"own": own, "order": order})) == ["movies", "own3", "own2", "music", "radio", "shows", "own1", "own4"]


def anything(random, depth=0):
    """A value of any kind, often one that a state could hold."""
    known = [*USUAL, *libraries.SLOTS, "own9", "podcasts", "kind", "by", "values", "name", "genres", "tags", "folders", "/films/", "smb://user:secret@nas/x/", "", None, 1, True]
    if depth > 3 or random.random() < .5:
        return random.choice(known)
    many = random.randrange(6)
    if random.random() < .5:
        return [anything(random, depth + 1) for _ in range(many)]
    return {str(random.choice(known)): anything(random, depth + 1) for _ in range(many)}


def a_state(random):
    """One the viewer could have made."""
    state = libraries.from_settings(random.choice(ORDERS), {flag for flag in libraries.SWITCHES if random.random() < .3})
    for _ in range(random.randrange(25)):
        name, own = random.choice(state["order"]), random.choice([None, *state["own"]])
        values = random.sample(["/films/", "/films/kids/", "/kids/"], 2) if own and state["own"][own]["by"] == "folders" else random.sample(NAMES, 2)
        by = random.choice(["genres", "tags", "folders"])
        state = random.choice([
            lambda: libraries.move(name, state, random.choice([-1, 1])) if libraries.kind(name, state) else state,
            lambda: libraries.move_entry(name, state, random.choice([-1, 1])) if name not in state["hidden"] else state,
            lambda: libraries.set_hidden(name, state, random.random() < .6), lambda: libraries.set_in_menu(name, state, random.random() < .5),
            lambda: libraries.add(random.choice(["movies", "shows"]), by, ["/films/kids/"] if by == "folders" else random.sample(NAMES, random.randrange(1, 3)), state),
            lambda: libraries.set_values(own, state, values) if own else state, lambda: libraries.rename(own, state, random.choice(["", *NAMES])) if own else state,
            lambda: libraries.delete(own, state) if own else state])()
    return state


def test_anything_becomes_a_sound_state_and_a_sound_one_stays():
    random = Random(49)
    for turn in range(3000):
        if turn % 2:
            found = {name: anything(random) for name in ("order", "hidden", "no_menu", "own")}
        else:
            found = copy.deepcopy(a_state(random))
            found[random.choice([*found])] = anything(random)
        state = libraries.sound(found)
        assert sorted(libraries.listed({**state, "hidden": []})) == sorted([*USUAL, *state["own"]]), found
        assert len({*state["order"]}) == len(state["order"]) and not {*libraries.SLOTS} - {*state["own"], *state.get("aside", {})} & {*state["order"], *state["hidden"], *state["no_menu"]}
        assert {*state["hidden"]} & {*USUAL} <= {*libraries.in_order(state)}
        assert all(one["values"] and one["kind"] in ("movies", "shows") and one["by"] in ("genres", "tags", "folders") and isinstance(one["name"], str) for one in state["own"].values())
        assert libraries.sound(state) == state == libraries.sound(json.loads(json.dumps(state)))


def test_whatever_the_viewer_does_the_state_stays_sound():
    random = Random(25)
    for _ in range(500):
        state = a_state(random)
        assert libraries.sound(state) == state and [*libraries.sound(state)["own"]] == [*state["own"]]


# --- questions


def test_kinds_and_the_entries_that_are_no_library():
    state = with_own(("shows", "tags", ["Anime"]), ("movies", "tags", ["Kids"]))
    assert {name: libraries.kind(name, state) for name in state["order"]} == {
        "movies": "movies", "own2": "movies", "shows": "shows", "own1": "shows", "music": "music", "radio": "radio", **dict.fromkeys(OTHERS, "")}
    assert libraries.of_kind("movies", state) == ["movies", "own2"] and libraries.of_kind("shows", state) == ["shows", "own1"]


def test_libraries_is_an_entry_beside_the_others():
    state = libraries.set_in_menu("music", with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings("", ())), False)
    before = libraries.menu(state)
    assert before == ["movies", "own1","radio", "shows", "live_tv", "search", "files"]
    more = libraries.set_in_menu("libraries", state, True)
    assert libraries.menu(more) == ["libraries", *before] and libraries.visible(more) == libraries.visible(state)
    assert libraries.set_in_menu("libraries", more, False) == state


@pytest.mark.parametrize(("by", "values", "name"), [
    ("tags", ["Anime"], "Anime"), ("tags", ["based on novel or book", "Kids"], "Based on novel or book, Kids"), ("genres", ["мультфильм", "семейный"], "Мультфильм, семейный"), ("genres", ["3D"], "3D"),
    ("folders", ["/usb/Für Kinder/"], "Für Kinder"), ("folders", ["smb://nas/a/", "/b/c/"], "a, c")])
def test_a_library_is_named_by_the_viewer_or_after_what_it_holds(by, values, name):
    state = with_own(("shows", by, values))
    assert libraries.name_of("own1", state) == name
    named = libraries.rename("own1", state, "  Мои ")
    assert libraries.name_of("own1", named) == "Мои" and libraries.rename("own1", named, " ") == state


# --- changes


def test_a_library_changes_places_with_the_next_library_and_the_other_entries_stay():
    state = libraries.sound({"order": ["movies", "live_tv", "music", "search", "radio", "shows"]})
    moved = libraries.move("music", state, -1)
    assert [one for one in moved["order"] if one not in ("libraries", "files", "favourites")] == ["music", "live_tv", "movies", "search", "radio", "shows"]
    assert libraries.move("movies", moved, -1) == state
    assert libraries.move("movies", state, -1) == state == libraries.move("shows", state, 1)


def test_an_entry_changes_places_with_the_next_one_that_the_list_shows():
    state = libraries.set_hidden("shows", usual(), True)
    moved = libraries.move_entry("live_tv", state, -1)
    assert moved["order"] == ["libraries", "movies", "music", "live_tv", "shows", "radio", "favourites", "search", "files"]
    assert libraries.move_entry("libraries", state, -1) == state == libraries.move_entry("files", state, 1)


def test_only_a_library_can_be_hidden_and_it_comes_back_where_it_stood():
    state = with_own(("movies", "tags", ["Kids"]))
    for name in state["order"]:
        hidden = libraries.set_hidden(name, state, True)
        assert (name in libraries.visible(hidden) or name in libraries.menu(hidden)) == (name in OTHERS)
        assert libraries.set_hidden(name, hidden, False) == state


def test_a_new_library_takes_the_lowest_free_slot_and_stands_behind_those_made_before():
    state = with_own(("movies", "tags", ["a"]), ("movies", "tags", ["b"]), ("shows", "tags", ["c"]))
    state = libraries.add("movies", "tags", ["d"], libraries.delete("own1", state))
    assert [*state["own"]] == ["own2", "own3", "own1"] and libraries.of_kind("movies", state) == ["movies", "own2", "own1"]
    away = libraries.move("own2", state, -1)
    assert libraries.of_kind("movies", libraries.add("movies", "tags", ["e"], away)) == ["own2", "movies", "own1", "own4"]


def test_there_are_as_many_as_there_are_slots():
    state = usual()
    for number, _ in enumerate(libraries.SLOTS, 1):
        assert not libraries.is_full(state) and libraries.free_slot(state) == f"own{number}"
        state = libraries.add("movies", "tags", [f"tag {number}"], state)
    assert len(state["own"]) == 8 and libraries.is_full(state) and libraries.add("shows", "tags", ["one more"], state) == state


def test_a_library_keeps_a_value():
    state = with_own(("movies", "tags", ["Kids"]))
    assert libraries.set_values("own1", state, []) == state == libraries.set_values("own1", state, [" "])
    assert libraries.set_values("own1", state, ["Kids", "Anime"])["own"]["own1"]["values"] == ["Kids", "Anime"]


def test_nothing_that_was_given_is_changed():
    state = with_own(("movies", "tags", ["Kids"]), ("shows", "folders", ["/shows/"]))
    before = copy.deepcopy(state)
    libraries.move("own1", state, 1), libraries.move_entry("files", state, -1), libraries.set_hidden("own1", state, True), libraries.set_in_menu("files", state, False)
    libraries.add("movies", "tags", ["x"], state), libraries.set_values("own1", state, ["x"]), libraries.rename("own1", state, "x"), libraries.delete("own1", state), libraries.sound(state)
    assert state == before


# --- what a library holds

ROOTS = ["/films/", "/films/kids/", "/kids/", "D:\\Videos\\", "smb://nas/films/"]
SOME = [paths for many in range(3) for paths in combinations(ROOTS, many)]
CHOICES = [{name: list(paths) for name, paths in (("movies", movies), ("shows", shows)) if paths} for movies, shows in product(SOME, SOME)]


def test_without_own_libraries_movies_and_shows_hold_everything_or_what_is_in_their_folders_whatever_is_hidden():
    for folders in CHOICES:
        for hidden in ((), BUILT_IN):
            state = {**usual(), "hidden": [*hidden]}
            for name in ("movies", "shows"):
                assert libraries.rules(name, state, folders) == category_paths.included(folders.get(name, []))
            assert libraries.rules("music", state, folders) == libraries.rules("radio", state, folders) == {}
    assert libraries.rules("movies", usual(), {}) == {} == libraries.rules("movies", usual(), {"cartoons": ["/kids/"]}), "folders of an older version are not read"


def test_the_rules_of_an_own_library_and_of_the_built_in_one_beside_it():
    state = with_own(("movies", "tags", ["Kids", "Anime"]), ("shows", "folders", ["/anime/"]))
    assert libraries.rules("own1", state, {}) == {"field": "tag", "operator": "is", "value": ["Kids", "Anime"]}
    assert libraries.rules("own2", state, {}) == {"field": "path", "operator": "between", "value": ["/anime/", "/anime0"]}
    outside = {"field": "tag", "operator": "isnot", "value": ["Kids", "Anime"]}
    assert libraries.rules("movies", state, {}) == outside
    assert libraries.rules("movies", state, {"movies": ["/films/"]}) == {"and": [{"field": "path", "operator": "startswith", "value": "/films/"}, outside]}
    assert libraries.rules("shows", state, {}) == category_paths.excluded(["/anime/"])[0]


def test_a_library_of_genres_holds_what_has_one_of_them_and_takes_it_out_of_the_built_in_one():
    """Kodi asks "is" for any of the values and "isnot" for none of them, and an episode for the genres of its show."""
    state = with_own(("shows", "genres", ["Animation", "Family"]))
    assert libraries.rules("own1", state, {}) == {"field": "genre", "operator": "is", "value": ["Animation", "Family"]}
    assert libraries.rules("shows", state, {}) == {"field": "genre", "operator": "isnot", "value": ["Animation", "Family"]}
    for genres, where in ((["Drama", "Family"], "own1"), (["Animation", "Family"], "own1"), (["Drama"], "shows"), ([], "shows")):
        assert [name for name in ("shows", "own1") if holds(libraries.rules(name, state, {}), {"path": "/", "tags": ["Animation"], "genres": genres})] == [where]


def titles(random):
    folders = [*ROOTS, "/other/", "/films/kids2/", "/films/Ünder, Süß [x]/", "D:\\Videos2\\"]
    return [{"path": random.choice(folders) + random.choice(["", "1984/", "Ä/"]), "tags": random.sample(["Cartoons", "Kids", *NAMES[:8]], random.randrange(4)),
             "genres": random.sample(GENRES, random.randrange(4))} for _ in range(40)]


def some_libraries(random):
    kind = random.choice(["movies", "shows"])
    state = usual()
    for _ in range(random.randrange(1, 6)):
        by = random.choice(["genres", "tags", "folders"])
        values = random.sample({"genres": GENRES, "tags": ["Cartoons", "Kids", *NAMES[:8]], "folders": ROOTS}[by], random.randrange(1, 4))
        state = with_own((random.choice([kind, kind, "movies", "shows"]), by, values), state=state)
    return kind, state


def test_every_title_stands_somewhere_and_nowhere_when_a_hidden_library_holds_it():
    random, seen = Random(1984), {"in an own one": 0, "in two": 0, "in Movies or Shows": 0, "hidden": 0}
    for _ in range(1500):
        kind, state = some_libraries(random)
        folders = random.choice([{}, *CHOICES])
        inside = {name: libraries.rules(name, state, folders) for name in libraries.of_kind(kind, state)}
        hidden = [name for name in state["own"] if random.random() < .4]
        fewer = state
        for name in hidden:
            fewer = libraries.set_hidden(name, fewer, True)
        shown = {name: libraries.rules(name, fewer, folders) for name in libraries.of_kind(kind, fewer) if name not in hidden}
        today = libraries.rules(kind, usual(), folders)
        for title in titles(random):
            where = [name for name, rule in inside.items() if holds(rule, title)]
            own = [name for name in where if name in state["own"]]
            assert (kind in where) == (holds(today, title) and not own), "Movies and Shows have what is in no own one"
            now = [name for name, rule in shown.items() if holds(rule, title)]
            assert now == ([] if {*own} & {*hidden} else [name for name in where if name not in hidden])
            for name, true in (("in an own one", own), ("in two", len(own) > 1), ("in Movies or Shows", kind in where), ("hidden", {*own} & {*hidden})):
                seen[name] += bool(true)
    assert min(seen.values()) > 1000, seen


ALIKE = ["/m/TV_Kids/", "/m/TV Kids/", "/m/tv_kids/", "/m/100%/", "/m/100 films/", "/m/TV_Kids2/", "/m/TV_Kids0/", "D:\\TV_Kids\\", "d:\\tv_kids\\"]


@pytest.mark.parametrize("folder", ALIKE)
def test_a_folder_is_that_of_an_own_library_letter_by_letter_so_nothing_is_in_it_and_beside_it(folder):
    """Kodi takes _ and % of "starts with" for any letters, and Latin letters without their case."""
    state = with_own(("movies", "folders", [folder]))
    hidden = libraries.set_hidden("own1", state, True)
    for other in ALIKE:
        title = {"path": f"{other}1984/", "tags": []}
        assert [name for name in libraries.of_kind("movies", state) if holds(libraries.rules(name, state, {}), title)] == ["own1" if other == folder else "movies"], other
        assert holds(libraries.rules("movies", hidden, {}), title) == (other != folder)


def test_a_folder_chosen_for_a_built_in_library_is_compared_as_ever():
    """So a path that another way of writing a source gave its case is still found."""
    rule = libraries.rules("movies", usual(), {"movies": ["/m/TV_Kids/"]})
    assert [path for path in ALIKE if holds(rule, {"path": path, "tags": []})] == ["/m/TV_Kids/", "/m/TV Kids/", "/m/tv_kids/"]


def test_deleting_brings_back_exactly_what_was_there():
    random = Random(7)
    for _ in range(300):
        _, state = some_libraries(random)
        folders = random.choice(CHOICES)
        more = with_own(("movies", "tags", ["Kids"]), state=state)
        slot = [*more["own"]][-1]
        more = libraries.set_in_menu(slot, libraries.set_hidden(slot, libraries.rename(slot, more, "Mine"), True), False)
        back = libraries.delete(slot, more)
        assert back == state and [*back["own"]] == [*state["own"]]
        assert libraries.printed(back, folders) == libraries.printed(state, folders)


def test_kinds_do_not_touch_each_other():
    state = with_own(("shows", "tags", ["Kids"]))
    state = libraries.set_hidden("own1", state, True)
    assert libraries.rules("movies", state, {}) == {}


def test_two_hidden_libraries_still_hold_what_is_in_both():
    state = with_own(("movies", "tags", ["a"]), ("movies", "tags", ["b"]))
    state = libraries.set_hidden("own2", libraries.set_hidden("own1", state, True), True)
    assert all(holds(libraries.rules(name, state, {}), {"path": "/", "tags": ["a", "b"]}) for name in ("own1", "own2"))


def test_several_libraries_together_hold_what_one_of_them_holds():
    random = Random(3)
    for _ in range(300):
        kind, state = some_libraries(random)
        folders = random.choice(CHOICES)
        names = random.sample(libraries.of_kind(kind, state), random.randrange(1, len(libraries.of_kind(kind, state)) + 1))
        joined = libraries.any_of(names, state, folders)
        for title in titles(random):
            assert holds(joined, title) == any(holds(libraries.rules(name, state, folders), title) for name in names)


def test_together_with_one_that_holds_everything_there_is_no_rule_and_none_at_all_is_not_everything():
    state = libraries.move("own1", with_own(("shows", "tags", ["Anime"])), -1)
    alone = with_own(("movies", "tags", ["Kids"]))
    assert libraries.any_of(["shows"], alone, {}) == {} == libraries.any_of(["movies", "shows"], usual(), {})
    assert libraries.any_of(["own1"], state, {}) == libraries.rules("own1", state, {})
    assert libraries.any_of([], state, {}) is None


def test_all_libraries_of_a_kind_need_no_rule_unless_folders_leave_something_out():
    state = libraries.set_hidden("own2", with_own(("movies", "tags", ["Kids"]), ("movies", "folders", ["/kids/"]), ("shows", "tags", ["Anime"])), True)
    films, shows = libraries.of_kind("movies", state), libraries.of_kind("shows", state)
    assert libraries.any_of(films, state, {"shows": ["/shows/"]}) == {} == libraries.any_of(shows, state, {"movies": ["/films/"]})
    assert libraries.any_of(films, state, {"movies": ["/films/"]}) and libraries.any_of(shows, state, {"shows": ["/shows/"]})
    assert libraries.visible_of("movies", state) == [name for name in films if name != "own2"] and libraries.any_of(libraries.visible_of("movies", state), state, {})


# --- the strings of the skin


def test_the_strings_of_the_usual_list():
    said = libraries.printed(libraries.from_settings("", ()), {})
    assert [said[f"entry_{place}"] for place in range(1, 18)] == [*BUILT_IN, "live_tv", "search", "files", *[""] * 10]
    assert [said[f"entry_{place}_icon"] for place in range(1, 8)] == ["Movie", "MusicNote", "Radio", "Tv", "LiveTv", "Search", "Folder"]
    assert [said[f"lib_{place}"] for place in range(1, 13)] == [*BUILT_IN, *[""] * 8]
    assert not any(text for name, text in said.items() if name.endswith("_name") or "own" in name or name.startswith("rule_"))
    assert len(said) == 4 * 17 + 3 * 12 + 3 * 8 + 10 + 1


@pytest.mark.parametrize("digits, hidden, first", [("", (), "movies"), ("3421", (), "shows"), ("3412", ("movies",), "own1"), ("3421", ("movies", "shows"), "own1"), ("", ("movies", "shows", "own1"), "")])
def test_the_first_visible_library_of_films_or_shows_is_told(digits, hidden, first):
    state = with_own(("movies", "tags", ["Kids"]), state=libraries.from_settings(digits, ()))
    assert libraries.printed({**state, "hidden": [*hidden]}, {})["lib_videos"] == first


def test_places_have_no_gaps_and_an_own_library_brings_its_name():
    state = with_own(("shows", "tags", ["Anime"]), ("movies", "folders", ["/usb/Kids, more/"]), state=libraries.from_settings("", {"hide_music", "menu_favourites"}))
    said = libraries.printed(state, {})
    assert [said[f"entry_{place}"] for place in range(1, 10)] == ["movies", "own2", "radio", "shows", "own1", "live_tv", "favourites", "search", "files"]
    assert [said[f"lib_{place}"] for place in range(1, 7)] == ["movies", "own2", "radio", "shows", "own1", ""]
    assert (said["entry_2_name"], said["lib_2_name"], said["name_own2"], said["kind_own2"], said["lib_2_icon"]) == (*["Kids, more"] * 3, "movies", "Movie")
    assert (said["entry_5_name"], said["entry_5_icon"], said["entry_5"], said["entry_1_name"]) == ("Anime", "Tv", "own1", "")
    assert json.loads(unquote(said["rule_own1"])) == {"field": "tag", "operator": "is", "value": ["Anime"]}
    assert (said["by_own1"], said["by_own2"], said["by_own3"]) == ("tags", "folders", "")


@pytest.mark.parametrize("name", NAMES)
def test_a_rule_with_any_name_has_nothing_that_ends_an_address_or_a_command(name):
    for by, value in (("genres", name), ("tags", name), ("folders", f"/films/{name}/")):
        state = with_own(("movies", by, [value]))
        for slot in ("own1", "movies"):
            text = libraries.printed(state, {})[f"rule_{slot}"]
            assert not {*text} & {*",()[]\"\\&?# "} and json.loads(unquote(text)) == category_paths.xsp_rule(libraries.rules(slot, state, {}))


def test_a_folder_whose_name_is_not_utf_8_can_be_printed():
    state = with_own(("movies", "folders", ["/films/\udce4/"]))
    said = libraries.printed(state, {})
    assert "%E4" in said["rule_own1"] and said["name_own1"] == "ä"


def test_the_icons_are_those_of_the_side_menu():
    from builder.areas import shared
    said = libraries.printed(usual(), {})
    assert {said[f"lib_{place}"]: said[f"lib_{place}_icon"] for place in range(1, 5)} == {"movies": "Movie", "shows": "Tv", "music": "MusicNote", "radio": "Radio"}
    assert [said[f"entry_{place}_icon"] for place in range(1, 6)] == ["VideoLibrary", "LiveTv", "Star", "Search", "Folder"]
    known = {name for file in (shared.ROOT / "src/areas").glob("*/icons.json") for name in json.loads(file.read_text())}
    assert all(text in known for name, text in said.items() if name.endswith("_icon") and text)
