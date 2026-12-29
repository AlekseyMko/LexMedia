"""The sections of Home without Kodi: what the strings of the skin say, what the viewer can do with them, what is stored afterwards and what the skin is told to show."""
import json
import sys
from itertools import combinations, product
from pathlib import Path
from random import Random
from urllib.parse import unquote

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import category_paths, home_places as places, libraries  # noqa: E402

EVERY = {"own8", "movies", "music", "radio", "shows"}
JOINED = ("movies", "own8")
NOTHING = [()] * 3
AS_EVER_SAID = ("own8", "movies", "music", "radio", "shows")
AS_EVER = [*((name,) for name in AS_EVER_SAID), *NOTHING]
THREE = [JOINED, ("shows",), ("music",), (), (), *NOTHING]
KIDS, HORROR, ANIME = ("movies", "Kids"), ("movies", "Horror"), ("shows", "Anime")
CARTOONS = {"own8": {"kind": "movies", "by": "tags", "values": ["Cartoons"], "name": ""}}  # it stands before Movies


def usual(hidden=(), *own):
    """The list of the libraries with these hidden, CARTOONS, and own ones of (kind, tag) in own1 and on."""
    state = libraries.sound({"hidden": [*hidden], "own": CARTOONS, "order": ["libraries", "own8"]})
    for kind, tag in own:
        state = libraries.add(kind, "tags", [tag], state)
    return libraries.sound({**state, "hidden": [*hidden]})


ALL = usual()


def strings(*said):
    return {f"home_place_{place}": word for place, word in enumerate(said, 1)}


def label(said):
    return lambda name: said.get(name[len("Skin.String("):-1], "")


def read(*said, state=ALL):
    return places.read(label(strings(*said)), places.kinds(state))


def sound(rows, state=ALL):
    inside, kinds = [name for row in rows for name in row], places.kinds(state)
    return (len(rows) == 8 and len(inside) == len(set(inside)) and set(inside) <= {*kinds} and all(len({kinds[name] for name in row}) < 2 for row in rows)
            and read(*places.words(rows), state=state) == list(rows))


@pytest.mark.parametrize("said, rows", [
    ((), [("movies",), ("music",), ("radio",), ("shows",), (), *NOTHING]), (AS_EVER_SAID, AS_EVER), (("movies_own8", "shows", "music", "none", "none"), THREE),
    pytest.param(("shows", "", "", "", ""), [("shows",), ("music",), ("radio",), (), (), *NOTHING], id="a library twice stands in the first place"),
    pytest.param(("own8", "movies_own8", "none", "none", "none"), [("own8",), ("movies",), (), (), (), *NOTHING], id="the second half of two"),
    pytest.param(("podcasts", "movies", "none", "none", "none"), [(), ("movies",), (), (), (), *NOTHING], id="what the skin does not know"),
    pytest.param(("movies_podcasts", "movies_shows", "music_radio", "movies_movies", "_"), [(), (), (), ("movies",), (), *NOTHING], id="what cannot stand together"),
    pytest.param(("none", "", "none", "none", "none", "shows", "radio", "movies"), [(), ("music",), (), (), (), ("shows",), ("radio",), ("movies",)], id="all eight places")])
def test_every_text_gives_a_sound_set_up(said, rows):
    assert read(*said) == rows and sound(rows)


def test_own_libraries_stand_in_a_section_with_others_of_their_kind():
    state = usual((), KIDS, ANIME, HORROR)
    assert read("own3_own1_movies", "shows_own2", state=state)[:2] == [("movies", "own1", "own3"), ("shows", "own2")]
    assert read("movies_own2", state=state)[0] == (), "a film library and one of shows"
    assert read("movies_own7", "own6", state=state)[:2] == [("movies",), ()], "a library that is there no more"


def test_whatever_the_strings_say_the_set_up_is_sound():
    state = usual((), KIDS, ANIME)
    said = ["", "podcasts", "none", *EVERY, "movies_own8", "movies_own1", "own2", "own2_shows", "own1_own2", "own5"]
    assert all(sound(read(*words, state=state), state) for words in product(said, repeat=3))


def test_a_section_without_a_library_that_is_shown_is_not_listed():
    assert places.listed(AS_EVER, ALL) == [0, 1, 2, 3, 4]
    assert places.listed(AS_EVER, usual(("movies", "radio"))) == [0, 2, 4]
    assert places.listed(THREE, usual(EVERY - {"own8", "music"})) == [0, 2]
    assert places.listed(THREE, usual(EVERY - {"radio"})) == []


@pytest.mark.parametrize("row, hidden, names, inside", [
    (JOINED, (), ["movies"], ["movies", "own8"]), (JOINED, ("movies",), ["own8"], ["own8"]), (JOINED, ("own8",), ["movies"], ["movies"]),
    (("shows",), (), ["shows"], ["shows"]), (("shows", "own2"), (), ["shows"], ["shows", "own2"]), (("shows", "own2"), ("shows",), ["own2"], ["own2"]),
    (("own8", "own1", "own3"), (), ["own8", "own1", "own3"], ["own8", "own1", "own3"]), (("own1", "own3"), ("own1",), ["own3"], ["own3"])])
def test_the_base_library_names_a_section_and_a_hidden_library_is_not_named(row, hidden, names, inside):
    state = usual(hidden, KIDS, ANIME, HORROR)
    assert places.names_of(row, state) == names and places.seen(row, state) == inside


def test_own_libraries_follow_the_order_of_the_list_behind_the_built_in_ones():
    state = libraries.move("own3", usual((), KIDS, ANIME, HORROR), -1)
    assert libraries.of_kind("movies", state) == ["own8", "movies", "own3", "own1"]
    assert places.seen(("movies", "own8", "own1", "own3"), state) == ["movies", "own8", "own3", "own1"]


def test_two_sections_change_places_and_a_hidden_one_between_them_stays():
    assert places.moved(AS_EVER, ALL, 1, -1) == [("movies",), ("own8",), ("music",), ("radio",), ("shows",), *NOTHING]
    shown = usual(("music", "radio"))
    down = places.moved(AS_EVER, shown, 1, 1)
    assert down == [("own8",), ("shows",), ("music",), ("radio",), ("movies",), *NOTHING]
    assert places.moved(down, shown, 4, -1) == AS_EVER


@pytest.mark.parametrize("place, step", [(0, -1), (4, 1)])
def test_nothing_goes_beyond_the_ends(place, step):
    assert places.moved(AS_EVER, ALL, place, step) == AS_EVER


@pytest.mark.parametrize("row, hidden, offered", [
    (("movies",), (), ["movies", "own8", "own1"]), (("own8",), (), ["movies", "own8", "own1"]), (JOINED, (), ["movies", "own8", "own1"]), (("own1",), (), ["movies", "own8", "own1"]),
    (("movies",), ("own8", "own1"), ["movies"]), (("shows",), (), ["shows", "own2"]), (("music",), (), ["music"]), (("radio",), (), ["radio"])])
def test_the_libraries_that_can_stand_in_a_section(row, hidden, offered):
    assert places.offered(row, usual(hidden, KIDS, ANIME)) == offered


def test_a_library_comes_from_the_section_it_stood_in_and_that_goes_when_it_is_empty():
    joined = places.pressed(AS_EVER, ALL, 1, "own8")
    assert joined == [(), JOINED, ("music",), ("radio",), ("shows",), *NOTHING]
    assert places.pressed(AS_EVER, ALL, 0, "movies") == [JOINED, (), ("music",), ("radio",), ("shows",), *NOTHING]
    assert places.listed(joined, ALL) == [1, 2, 3, 4]
    own = usual((), KIDS)
    assert places.pressed(places.pressed(THREE, own, 0, "own1"), own, 0, "own8")[0] == ("movies", "own1")


def test_a_library_is_taken_out_and_then_stands_nowhere():
    assert places.pressed(THREE, ALL, 0, "own8") == [("movies",), ("shows",), ("music",), (), (), *NOTHING]
    assert places.pressed(THREE, ALL, 0, "movies") == [("own8",), ("shows",), ("music",), (), (), *NOTHING]


@pytest.mark.parametrize("hidden, place, library", [((), 1, "shows"), (("own8",), 0, "movies"), (("movies",), 0, "own8")])
def test_the_only_library_of_a_section_that_is_shown_cannot_be_taken_out(hidden, place, library):
    assert places.pressed(THREE, usual(hidden), place, library) == THREE


def test_a_deleted_section_leaves_its_libraries_nowhere_and_a_hidden_one_where_it_is():
    assert places.deleted(THREE, ALL, 0) == [(), ("shows",), ("music",), (), (), *NOTHING]
    assert places.deleted(THREE, usual(("own8",)), 0) == [("own8",), ("shows",), ("music",), (), (), *NOTHING]


@pytest.mark.parametrize("hidden, place", [(EVERY - {"music"}, 2), (("shows", "music"), 0)])
def test_the_last_section_that_is_shown_cannot_be_deleted(hidden, place):
    assert places.is_last(THREE, usual(hidden)) and places.deleted(THREE, usual(hidden), place) == THREE
    assert not places.is_last(THREE, ALL)


@pytest.mark.parametrize("rows, hidden, free", [
    (AS_EVER, (), []), (THREE, (), ["own8", "movies", "radio"]), (THREE, ("radio",), ["own8", "movies"]),
    (THREE, ("own8",), ["radio"]), (THREE, EVERY - {"music"}, []), (THREE, EVERY - {"radio"}, ["radio"])])
def test_a_new_section_can_be_made_of_what_stands_nowhere_or_shares_a_section(rows, hidden, free):
    assert places.free(rows, usual(hidden)) == free


def test_there_is_no_new_section_when_every_place_is_taken():
    state = usual((), *[KIDS] * 4)
    full = [("own8",), ("movies",), ("music",), ("radio",), ("shows",), ("own1",), ("own2", "own3")]
    assert places.free([*full, ()], state) == ["own2", "own3", "own4"]
    assert places.free([*full, ("own4",)], state) == []
    assert places.free([*full, ("own4",)], libraries.set_hidden("own4", state, True)) == [], "a hidden library keeps its place"


def test_a_new_section_stands_at_the_end():
    assert places.added(THREE, "radio") == [JOINED, ("shows",), ("music",), ("radio",), (), *NOTHING]
    assert places.added(THREE, "movies") == [("own8",), ("shows",), ("music",), ("movies",), (), *NOTHING]
    assert places.added([(), ("shows",), (), (), ("music",), (), (), ("own8",)], "radio") == [("shows",), ("music",), ("own8",), ("radio",), (), *NOTHING]


def steps(rows, state):
    """Every set-up that one press in the menu leads to."""
    order = places.listed(rows, state)
    for place in order:
        yield from (places.moved(rows, state, place, step) for step in (-1, 1))
        yield from (places.pressed(rows, state, place, library) for library in places.offered(rows[place], state))
        yield places.deleted(rows, state, place)
    yield from (places.added(rows, library) for library in places.free(rows, state))


@pytest.mark.parametrize("hidden", [set(), {"own8"}, {"movies"}, {"radio"}, {"movies", "own8"}, {"shows", "music"}])
def test_every_set_up_that_can_be_reached_is_sound_keeps_a_section_and_what_is_hidden(hidden):
    state, reached, ahead = usual(hidden), set(), [tuple(AS_EVER), tuple(THREE)]
    before = {start: {name for row in start for name in row} & hidden for start in ahead}
    while ahead:
        rows = ahead.pop()
        for after in map(tuple, steps(rows, state)):
            assert sound(after) and places.listed(after, state), (rows, after)
            assert {name for row in after for name in row} & hidden in before.values()
            if after not in reached:
                reached.add(after)
                ahead.append(after)
    assert len(reached) > 5


# --- own libraries come and go


def followed(rows, before, after):
    return places.followed(rows, places.kinds(before), after)


@pytest.mark.parametrize("rows, one, wanted", [
    (AS_EVER, KIDS, [("own8",), ("movies", "own1"), ("music",), ("radio",), ("shows",), *NOTHING]), (THREE, ANIME, [JOINED, ("shows", "own1"), ("music",), (), (), *NOTHING]),
    pytest.param([("shows",), ("own8",), *[()] * 6], KIDS, [("shows",), ("own1", "own8"), *[()] * 6], id="Movies stand in none"),
    pytest.param([("shows",), *[()] * 7], KIDS, [("shows",), *[()] * 7], id="no section of films")])
def test_a_new_library_joins_the_section_of_the_built_in_one_of_its_kind(rows, one, wanted):
    assert followed(rows, ALL, usual((), one)) == wanted
    assert followed(wanted, usual((), one), usual((), one)) == wanted


def test_a_new_library_joins_a_section_that_is_hidden():
    assert followed(AS_EVER, ALL, usual(("movies",), KIDS))[1] == ("movies", "own1")


@pytest.mark.parametrize("rows, own, hidden, wanted", [
    ([("shows",), ("own8", "own1"), *[()] * 6], [KIDS], (), [("shows",), ("own8",), *[()] * 6]),
    ([("shows",), ("own1",), *[()] * 6], [KIDS], (), [("shows",), *[()] * 7]),
    pytest.param([(), ("own1",), *[()] * 6], [KIDS], (), [(), ("movies",), *[()] * 6], id="the last one on Home"),
    pytest.param([(), ("own1",), *[()] * 6], [ANIME], (), [(), ("shows",), *[()] * 6], id="the last one on Home, of shows"),
    pytest.param([("music",), ("own1",), *[()] * 6], [KIDS], ("music",), [("music",), ("movies",), *[()] * 6], id="only a hidden one is left"),
    pytest.param([("own8", "own1"), *[()] * 7], [KIDS], ("own8",), [JOINED, *[()] * 7], id="a hidden one is left in its section"),
    pytest.param([("movies",), ("own1",), *[()] * 6], [KIDS], ("movies",), [("movies",), *[()] * 7], id="Movies stand on Home, hidden")])
def test_a_deleted_library_leaves_its_section_and_the_last_one_leaves_it_to_the_built_in_one(rows, own, hidden, wanted):
    assert followed(rows, usual(hidden, *own), usual(hidden)) == wanted


def test_a_slot_that_was_used_again_is_another_library():
    rows = [("shows",), ("movies",), ("own1",), *[()] * 5]
    assert followed(rows, usual((), KIDS), usual((), ANIME)) == [("shows", "own1"), ("movies",), *[()] * 6]


def test_whatever_happens_to_the_libraries_and_the_sections_home_keeps_what_the_viewer_has_set_up():
    chance, sizes = Random(49), set()
    for _ in range(150):
        state, rows = usual(chance.sample(sorted(EVERY), chance.choice((0, 0, 1, 3)))), [*chance.choice((AS_EVER, THREE))]
        for _ in range(40):
            before = {name for row in rows for name in row}
            taken, had = [slot for slot in libraries.SLOTS if slot in state["own"]], bool(places.listed(rows, state))
            what = chance.random()
            if what < .3:
                after = libraries.add(chance.choice(("movies", "shows")), "tags", ["Kids"], state)
            elif what < .45 and taken:
                after = libraries.delete(chance.choice(taken), state)
            elif what < .6:
                name = chance.choice(libraries.in_order(state))
                after = libraries.set_hidden(name, state, name not in state["hidden"])
            else:
                after = state
            follows = followed(rows, state, after)
            now = {name for row in follows for name in row}
            assert sound(follows, after), (rows, state, after)
            if {*after["own"]} == {*state["own"]}:
                assert follows == rows, "a hidden library keeps its place"
            gone, new = {*state["own"]} - {*after["own"]}, {*after["own"]} - {*state["own"]}
            assert before - gone <= now and now - before <= new | {state["own"][slot]["kind"] for slot in gone}
            if had and gone and libraries.visible({**after, "hidden": [one for one in after["hidden"] if one in ("own8", "music", "radio")]}) and not {"movies", "shows"} & {*after["hidden"]}:
                assert places.listed(follows, after), (rows, state, after)
            rows, state = follows, after
            ahead = [*steps(rows, state)]
            if ahead:
                pressed = chance.choice(ahead)
                assert sound(pressed, state) and places.listed(pressed, state)
                hidden = {*state["hidden"]}
                assert {name for row in pressed for name in row} & hidden == {name for row in rows for name in row} & hidden
                rows = pressed
            sizes.add(len(places.listed(rows, state)))
    assert {0, 1, 8} <= sizes


# --- what the skin is told


def printed(said=AS_EVER_SAID, state=ALL, folders=(), **more):
    return places.printed(state, dict(folders), label({**strings(*said), "kind_own8": "movies", **more}))


def rows_of(said):
    """(kind, title, library) of each place that shows something."""
    return {place: tuple(said[f"row_{place}_{what}"] for what in ("kind", "title", "library")) for place in range(1, 9) if said[f"row_{place}_kind"]}


def rule_of(said, place):
    text = unquote(said[f"row_{place}_rule"])
    return json.loads(text) if text else {}


def test_with_nothing_stored_the_skin_is_told_the_usual_rows_and_no_section_is_written():
    said = printed((), libraries.sound({}), kind_own8="")
    assert [*said] == [f"row_{place}_{what}" for place in range(1, 9) for what in ("kind", "rule", "title", "library")]
    assert rows_of(said) == {place: (name, "", name) for place, name in enumerate(("movies", "music", "radio", "shows"), 1)}
    assert not any(said[f"row_{place}_rule"] for place in range(1, 9))
    assert rule_of(printed(), 1) == {"field": "tag", "operator": "is", "value": ["Cartoons"]}


def test_a_row_shows_the_visible_libraries_of_its_section():
    three = ("movies_own8_own1", "shows_own2", "music")
    own = (KIDS, ANIME)
    said, state = printed(three, usual((), *own), kind_own1="movies", kind_own2="shows"), usual((), *own)
    assert rows_of(said)[1] == ("movies", "", "movies") and rows_of(said)[2] == ("shows", "", "shows")
    assert rule_of(said, 1) == category_paths.xsp_rule(libraries.any_of(["movies", "own8", "own1"], state, {}))
    state = usual(("movies", "shows"), *own)
    said = printed(three, state, kind_own1="movies", kind_own2="shows")
    assert [rows_of(said)[place] for place in (1, 2)] ==[("movies", "Cartoons, Kids", "own8"), ("shows", "Anime", "own2")]
    assert rule_of(said, 1) == category_paths.xsp_rule(libraries.any_of(["own8", "own1"], state, {}))
    said = printed(three, usual(("movies", "own8", "own1"), *own), kind_own1="movies", kind_own2="shows")
    assert 1 not in rows_of(said) and not any(said[f"row_1_{what}"] for what in ("rule", "title", "library"))


def test_a_section_of_own_libraries_has_their_names_as_its_title():
    state = libraries.rename("own2", usual((), KIDS, HORROR), "Late, very late")
    said = printed(("own1_own2", "movies"), state, kind_own1="movies", kind_own2="movies")
    assert rows_of(said)[1] == ("movies", "Kids, Late, very late", "own1")


def test_a_rule_has_the_chosen_folders():
    folders = {"movies": ["/films/a, [b]/"]}
    assert rule_of(printed(folders=folders), 2) == category_paths.xsp_rule(libraries.rules("movies", ALL, folders))
    assert "," not in printed(folders=folders)["row_2_rule"] and "[" not in printed(folders=folders)["row_2_rule"]


def test_the_strings_of_the_places_are_written_only_when_an_own_library_came_or_went():
    came = printed(state=usual((), KIDS))
    assert [came[f"home_place_{place}"] for place in range(1, 9)] == ["own8", "movies_own1", "music", "radio", "shows", "none", "none", "none"]
    assert "home_place_1" not in printed(("own8", "movies_own1"), usual((), KIDS), kind_own1="movies")
    went = printed(("own1", "none", "none", "none", "none"), kind_own1="movies")
    assert went["home_place_1"] == "movies" and rows_of(went) == {1: ("movies", "", "movies")}


@pytest.mark.parametrize("hidden", [chosen for many in range(6) for chosen in combinations(sorted(EVERY), many)])
def test_no_library_that_is_hidden_is_told_to_the_skin(hidden):
    said = printed(state=usual(hidden))
    assert [library for *_, library in rows_of(said).values()] == [name for name in AS_EVER_SAID if name not in hidden]


def test_what_a_fresh_install_shows():
    assert read(*places.FRESH) == [("movies",), ("shows",), ("music",), (), (), *NOTHING]


def test_the_row_of_a_library_twice_is_asked_for_once():
    assert places.sections(label({"home_place_1": "shows"}), usual(("radio",))) == [(102, ["shows"]), (103, ["music"]), (104, []), (105, []), (106, []), (107, []), (108, []), (109, [])]


@pytest.mark.parametrize("before, now, old", [("movies-shows-music-radio----", "shows-movies-music-radio----", False), ("movies-shows-music-----", "movies-music-shows-----", True),
                                              ("movies-------", "movies-shows------", True), ("movies-shows------", "movies-------", True), ("", "movies-------", False)])
def test_home_has_to_be_opened_anew_only_for_another_kind_of_row(before, now, old):
    said = {f"row_{place}_kind": kind for place, kind in enumerate(now.split("-"), 1)}
    assert places.is_old(before, label(said)) == old
