"""The sections of Home without Kodi: what the strings of the skin say, what the viewer can do with them, and what is stored afterwards."""
import sys
from itertools import product
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import home_places as places  # noqa: E402

EVERY = {"cartoons", "movies", "music", "radio", "shows"}
JOINED = ("movies", "cartoons")
AS_EVER = [("cartoons",), ("movies",), ("music",), ("radio",), ("shows",)]
THREE = [JOINED, ("shows",), ("music",), (), ()]


def read(*said):
    strings = {f"Skin.String(home_place_{place})": word for place, word in enumerate(said, 1)}
    return places.read(lambda name: strings.get(name, ""))


def sound(rows):
    inside = [name for row in rows for name in row]
    return len(rows) == 5 and len(inside) == len(set(inside)) and set(inside) <= EVERY and read(*places.words(rows)) == list(rows)


@pytest.mark.parametrize("said, rows", [
    ((), AS_EVER), (("cartoons", "movies", "music", "radio", "shows"), AS_EVER), (("movies_cartoons", "shows", "music", "none", "none"), THREE),
    pytest.param(("shows", "", "", "", ""), [("shows",), ("movies",), ("music",), ("radio",), ()], id="a library twice stands in the first place"),
    pytest.param(("cartoons", "movies_cartoons", "none", "none", "none"), [("cartoons",), ("movies",), (), (), ()], id="the second half of two"),
    pytest.param(("podcasts", "movies", "none", "none", "none"), [(), ("movies",), (), (), ()], id="what the skin does not know")])
def test_every_text_gives_a_sound_set_up(said, rows):
    assert read(*said) == rows and sound(rows)


def test_whatever_the_strings_say_the_set_up_is_sound():
    said = ["", "podcasts", *places.ROWS]
    assert all(sound(read(*words)) for words in product(said, repeat=3))


def test_a_section_without_a_library_that_is_shown_is_not_listed():
    assert places.listed(AS_EVER, EVERY) == [0, 1, 2, 3, 4]
    assert places.listed(AS_EVER, EVERY - {"movies", "radio"}) == [0, 2, 4]
    assert places.listed(THREE, {"cartoons", "music"}) == [0, 2]
    assert places.listed(THREE, {"radio"}) == []


@pytest.mark.parametrize("row, shown, names, inside", [
    (JOINED, EVERY, ["movies"], ["movies", "cartoons"]), (JOINED, EVERY - {"movies"}, ["cartoons"], ["cartoons"]), (JOINED, EVERY - {"cartoons"}, ["movies"], ["movies"]),
    (("shows",), EVERY, ["shows"], ["shows"])])
def test_movies_name_a_section_and_a_hidden_library_is_not_named(row, shown, names, inside):
    assert places.names_of(row, shown) == names and places.seen(row, shown) == inside


def test_two_sections_change_places_and_a_hidden_one_between_them_stays():
    assert places.moved(AS_EVER, EVERY, 1, -1) == [("movies",), ("cartoons",), ("music",), ("radio",), ("shows",)]
    shown = EVERY - {"music", "radio"}
    down = places.moved(AS_EVER, shown, 1, 1)
    assert down == [("cartoons",), ("shows",), ("music",), ("radio",), ("movies",)]
    assert places.moved(down, shown, 4, -1) == AS_EVER


@pytest.mark.parametrize("place, step", [(0, -1), (4, 1)])
def test_nothing_goes_beyond_the_ends(place, step):
    assert places.moved(AS_EVER, EVERY, place, step) == AS_EVER


@pytest.mark.parametrize("row, shown, offered", [
    (("movies",), EVERY, ["movies", "cartoons"]), (("cartoons",), EVERY, ["movies", "cartoons"]), (JOINED, EVERY, ["movies", "cartoons"]), (("movies",), EVERY - {"cartoons"}, ["movies"]),
    (("shows",), EVERY, ["shows"]), (("music",), EVERY, ["music"]), (("radio",), EVERY, ["radio"])])
def test_the_libraries_that_can_stand_in_a_section(row, shown, offered):
    assert places.offered(row, shown) == offered


def test_a_library_comes_from_the_section_it_stood_in_and_that_goes_when_it_is_empty():
    joined = places.pressed(AS_EVER, EVERY, 1, "cartoons")
    assert joined == [(), JOINED, ("music",), ("radio",), ("shows",)]
    assert places.pressed(AS_EVER, EVERY, 0, "movies") == [JOINED, (), ("music",), ("radio",), ("shows",)]
    assert places.listed(joined, EVERY) == [1, 2, 3, 4]


def test_a_library_is_taken_out_and_then_stands_nowhere():
    assert places.pressed(THREE, EVERY, 0, "cartoons") == [("movies",), ("shows",), ("music",), (), ()]
    assert places.pressed(THREE, EVERY, 0, "movies") == [("cartoons",), ("shows",), ("music",), (), ()]


@pytest.mark.parametrize("rows, shown, place, library", [(THREE, EVERY, 1, "shows"), (THREE, EVERY - {"cartoons"}, 0, "movies"), (THREE, EVERY - {"movies"}, 0, "cartoons")])
def test_the_only_library_of_a_section_that_is_shown_cannot_be_taken_out(rows, shown, place, library):
    assert places.pressed(rows, shown, place, library) == rows


def test_a_deleted_section_leaves_its_libraries_nowhere_and_a_hidden_one_where_it_is():
    assert places.deleted(THREE, EVERY, 0) == [(), ("shows",), ("music",), (), ()]
    assert places.deleted(THREE, EVERY - {"cartoons"}, 0) == [("cartoons",), ("shows",), ("music",), (), ()]


@pytest.mark.parametrize("shown, place", [({"music"}, 2), (EVERY - {"shows", "music"}, 0)])
def test_the_last_section_that_is_shown_cannot_be_deleted(shown, place):
    assert places.is_last(THREE, shown) and places.deleted(THREE, shown, place) == THREE
    assert not places.is_last(THREE, EVERY)


@pytest.mark.parametrize("rows, shown, free", [
    (AS_EVER, EVERY, []), (THREE, EVERY, ["cartoons", "movies", "radio"]), (THREE, EVERY - {"radio"}, ["cartoons", "movies"]),
    (THREE, EVERY - {"cartoons"}, ["radio"]), (THREE, {"music"}, []), (THREE, {"radio"}, ["radio"])])
def test_a_new_section_can_be_made_of_what_stands_nowhere_or_shares_a_section(rows, shown, free):
    assert places.free(rows, shown) == free


def test_a_new_section_stands_at_the_end():
    assert places.added(THREE, "radio") == [JOINED, ("shows",), ("music",), ("radio",), ()]
    assert places.added(THREE, "movies") == [("cartoons",), ("shows",), ("music",), ("movies",), ()]
    assert places.added([(), ("shows",), (), (), ("music",)], "radio") == [("shows",), ("music",), ("radio",), (), ()]
    full = places.added([JOINED, ("radio",), ("music",), (), ("shows",)], "cartoons")
    assert full == [("movies",), ("radio",), ("music",), ("shows",), ("cartoons",)]


def steps(rows, shown):
    """Every set-up that one press in the menu leads to."""
    order = places.listed(rows, shown)
    for place in order:
        yield from (places.moved(rows, shown, place, step) for step in (-1, 1))
        yield from (places.pressed(rows, shown, place, library) for library in places.offered(rows[place], shown))
        yield places.deleted(rows, shown, place)
    yield from (places.added(rows, library) for library in places.free(rows, shown))


@pytest.mark.parametrize("hidden", [set(), {"cartoons"}, {"movies"}, {"radio"}, {"movies", "cartoons"}, {"shows", "music"}])
def test_every_set_up_that_can_be_reached_is_sound_keeps_a_section_and_what_is_hidden(hidden):
    shown, reached, ahead = EVERY - hidden, set(), [tuple(AS_EVER), tuple(THREE)]
    before = {start: {name for row in start for name in row} & hidden for start in ahead}
    while ahead:
        rows = ahead.pop()
        for after in map(tuple, steps(rows, shown)):
            assert sound(after) and places.listed(after, shown), (rows, after)
            assert {name for row in after for name in row} & hidden in before.values()
            if after not in reached:
                reached.add(after)
                ahead.append(after)
    assert len(reached) > 5


def test_what_a_fresh_install_shows():
    assert read(*places.FRESH) == THREE


def test_the_row_of_a_library_twice_is_asked_for_once():
    strings = {"Skin.String(home_place_1)": "shows"}
    assert places.libraries(lambda name: strings.get(name, "")) == ["shows", "movies", "music", "radio"]
