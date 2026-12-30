"""An update from a version where Cartoons were a built-in library: they become an own library with the same films in the same places, or go when they held nothing."""
import json
from itertools import product
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi, holds
from test_library_list import ESTUARY, LEXMEDIA, assert_in_step, helper  # noqa: F401 - fixture
from test_own_libraries import film

from lexmedia import category_paths, continue_watching, libraries, library

FILMS, KIDS, INSIDE = "/films/", "/kids/", "/films/kids/"
TITLES = [{"path": path, "tags": tags} for path in (FILMS, KIDS, INSIDE, "/other/") for tags in ([], ["Cartoons"], ["Horror"])]
CHOSEN = [{}, {"cartoons": [KIDS]}, {"cartoons": [INSIDE]}, {"movies": [FILMS]}, {"movies": [FILMS], "cartoons": [KIDS]}, {"movies": [FILMS], "cartoons": [INSIDE]}]
TAGGED = {"none": [], "outside": [KIDS], "only in the folder of Movies": [FILMS, INSIDE]}
USUAL = ("cartoons", "movies", "music", "radio", "shows")
SECTIONS = [(), USUAL, ("movies_cartoons", "shows", "music", "none", "none"), ("shows", "none", "cartoons", "movies", "none"), ("cartoons", "none", "none", "none", "none"),
            ("shows", "movies", "none", "none", "none")]
OF_DIGITS = {"1": ("cartoons", "movies"), "2": ("shows",), "3": ("music",), "4": ("radio",)}


def old_rule(name, folders):
    """What Movies and Cartoons held in 0.3.0."""
    movies, cartoons = (category_paths.roots(folders.get(one, [])) for one in ("movies", "cartoons"))
    tag = {"field": "tag", "operator": "is" if name == "cartoons" else "isnot", "value": "Cartoons"}
    if name == "movies":
        if movies:
            conflicting = [one for one in cartoons if any(category_paths.contains(movie, one) or category_paths.contains(one, movie) for movie in movies)]
            return category_paths.group("and", [category_paths.included(movies), *category_paths.excluded(conflicting)])
        return category_paths.group("and", category_paths.excluded(cartoons)) if cartoons else tag
    return category_paths.included(cartoons) if cartoons else category_paths.group("and", [tag, *category_paths.excluded(movies)])


def renamed(names, used):
    return ["own1" if name == "cartoons" else name for name in names if used or name != "cartoons"]


@pytest.fixture
def updated(helper, tmp_path):  # noqa: F811
    """A profile that an older version has left, before the helper has written anything."""
    kodi = helper()

    def left(settings=None, folders=None, tagged=(), sections=(), skin=LEXMEDIA):
        for name in ("libraries.json", "library-folders.json", "filters.json"):
            (tmp_path / "addon_data/script.lexmedia" / name).unlink(missing_ok=True)
        kodi.skin, kodi.strings, kodi.marks, kodi.told, kodi.calls = skin, {"density": "3", **(settings or {})}, {}, [], []
        kodi.strings.update({f"home_place_{place}": word for place, word in enumerate(sections, 1)})
        kodi.saves()
        kodi.films = [{"movieid": number, "title": "Film", "file": f"{path}film.mkv", "tag": ["Cartoons"]} for number, path in enumerate(tagged)]
        if folders:
            kodi.keeps("library-folders.json", json.dumps(folders))
        return kodi
    return left


def rule(kodi, name):
    text = unquote(kodi.strings.get(f"rule_{name}", ""))
    return json.loads(text) if text else {}


@pytest.mark.parametrize("folders", CHOSEN, ids=lambda folders: "+".join(folders) or "no folders")
@pytest.mark.parametrize("tagged", TAGGED)
def test_every_film_stays_where_it_was_and_so_do_the_libraries_in_the_menu_and_on_home(updated, folders, tagged):
    for digits, hidden, sections, fails, joined in product(("", "3142"), (False, True), SECTIONS, (False, True), (False, True)):
        settings = {"library_order": digits, "hide_radio": True, **({"no_menu_libraries": True} if joined else {}),"menu_favourites": True, **({"hide_cartoons": True} if hidden else {})}
        kodi = updated(settings, folders, TAGGED[tagged], sections)
        kodi.fails = fails
        looks = kodi.list.now()[0]
        kodi.list.publish()
        apart = hidden and [*folders] == ["movies"]  # what they hid was in no visible library anyway, and Movies had the rest
        used = not apart and bool("cartoons" in folders or fails or any(holds(old_rule("cartoons", folders), {"path": path, "tags": ["Cartoons"]}) for path in TAGGED[tagged]))
        state, case = kodi.held(), (digits, hidden, sections, fails, joined)
        assert looks == state, "a task that asks before the list is written has the same one"
        assert_in_step(kodi, state, folders)
        stood = [name for digit in digits or "1342" for name in OF_DIGITS[digit]]
        assert libraries.in_order(state) == renamed(stood, used) and [*state["own"]] == ["own1"] * used, case
        assert state["hidden"] == ["radio", *["own1"] * (used and hidden)], case
        assert libraries.menu(state) == [*(["libraries"] if joined else libraries.visible(state)), "live_tv", "favourites", "search", "files"], case
        # Home
        before = [renamed(word.split("_"), used) for word in sections or USUAL if word != "none"]
        shown = [names[0] for names in ([name for name in names if name not in state["hidden"]] for names in before) if names]
        due = shown if used or any(before) else ["movies"]
        assert [kodi.strings[f"row_{place}_library"] for place in range(1, 9) if f"row_{place}_library" in kodi.strings] == due, case
        assert [name for place in range(1, 9) for name in kodi.strings[f"home_place_{place}"].split("_") if name != "none"] == [name for names in before for name in names] or due == ["movies"]
        # the films
        if used:
            own = state["own"]["own1"]
            assert own == {"kind": "movies", "by": "folders" if "cartoons" in folders else "tags", "values": folders.get("cartoons", ["Cartoons"]), "name": "Cartoons"}
            for title in TITLES:
                was = [name for name in ("cartoons", "movies") if holds(old_rule(name, folders), title)]
                now = [name for name in ("own1", "movies") if holds(rule(kodi, name), title)]
                if hidden and "own1" in now:
                    assert "movies" not in now
                if "cartoons" not in folders and "Cartoons" in title["tags"]:
                    assert now == ["own1"], "also out of a folder chosen for Movies"
                else:
                    assert now == renamed(was, True), (case, title)
        elif apart:
            for title in TITLES:
                assert holds(rule(kodi, "movies"), title) == holds(old_rule("movies", folders), title), (case, title)
        elif not folders:
            assert "rule_movies" not in kodi.strings


@pytest.mark.parametrize("folders", CHOSEN, ids=lambda folders: "+".join(folders) or "no folders")
def test_what_could_be_seen_before_the_update_can_be_seen_after_it_while_cartoons_are_hidden(updated, folders):
    films = [film(number, title["path"], *title["tags"]) for number, title in enumerate(TITLES)]
    before = {number for number, title in enumerate(TITLES) if holds(old_rule("movies", folders), title)}
    kodi = updated({"hide_cartoons": True}, folders, tagged=[KIDS])
    kodi.list.publish()
    asked, row = FakeKodi(films), next(name for name, text in kodi.strings.items() if name.startswith("row_") and text == "movies" and name.endswith("_library"))
    of_row = json.loads(unquote(kodi.strings.get(row.replace("library", "rule"), "")) or "{}")
    found = {"search": {one["movieid"] for one in library.placed(asked.call, "movies", ["title"], *kodi.list.now())},
             "continue watching": {one["dbid"] for one in continue_watching.collect(asked.call, *kodi.list.now())},
             "home": {number for number, title in enumerate(TITLES) if holds(of_row, title)}, "library page": {number for number, title in enumerate(TITLES) if holds(rule(kodi, "movies"), title)}}
    assert found == dict.fromkeys(found, before)


def test_cartoons_that_hid_nothing_of_movies_are_not_asked_for(updated):
    kodi = updated({"hide_cartoons": True, "library": "cartoons", "library_tab": "genres"}, {"movies": [FILMS]}, tagged=[KIDS], sections=("cartoons", "shows", "none", "none", "none"))
    kodi.keeps("filters.json", json.dumps({"cartoons": CHOICE}))
    kodi.list.publish()
    assert kodi.held()["own"] == {} and not [call for call in kodi.calls if call[0].startswith("VideoLibrary.")]
    assert kodi.strings["library"] == "movies" and kodi.strings["home_place_1"] == "shows" and "own1" not in (kodi.data / "filters.json").read_text()


REMEMBERED = {"sort_cartoons": "year", "order_cartoons": "descending", "view_cartoons": "list", "grouping_cartoons": "folders", "tab_cartoons": "genres",
              "sort_movies": "rating", "tab_movies": "collections"}
CHOICE = {"genre": ["Family"]}


@pytest.mark.parametrize("was_open", ["cartoons", "movies", "shows", ""])
@pytest.mark.parametrize("used", [True, False])
def test_what_was_set_for_cartoons_goes_along_or_is_forgotten(updated, was_open, used):
    kodi = updated({**REMEMBERED, "library": was_open, "library_tab": "genres"}, tagged=[KIDS] * used)
    kodi.keeps("filters.json", json.dumps({"cartoons": CHOICE, "movies": {"unwatched": "yes"}}))
    before = dict(kodi.strings)
    kodi.list.publish()
    assert {name: kodi.strings.get(f"{name}_own1") for name in ("sort", "order", "view", "grouping", "tab")} == (
        {"sort": "year", "order": "descending", "view": "list", "grouping": "folders", "tab": "genres"} if used else dict.fromkeys(("sort", "order", "view", "grouping", "tab")))
    forgotten = was_open == "cartoons" and not used
    assert kodi.strings["library"] == ("own1" if was_open == "cartoons" and used else "movies" if forgotten else was_open)
    assert kodi.strings["library_tab"] == ("collections" if forgotten else "genres"), "the tab on the screen is that of the library that was open"
    assert {name: kodi.strings[name] for name in REMEMBERED} == REMEMBERED, "the way back"
    assert {name for name in before if name not in kodi.strings} == set()
    kept = json.loads((kodi.data / "filters.json").read_text(encoding="utf-8"))
    assert kept.get("own1") == (CHOICE if used else None) and kept["movies"] == {"unwatched": "yes"}
    assert kodi.marks.get("lm.filters.own1", "") == ("1" if used else "") and ("Family" in kodi.marks.get("lm.where.own1", "")) == used


def test_it_is_done_once_and_what_the_viewer_does_afterwards_stays(updated):
    folders = {"cartoons": [KIDS], "movies": [FILMS]}
    kodi = updated({"hide_cartoons": True, **REMEMBERED}, folders)
    chosen = (kodi.data / "library-folders.json").read_bytes()
    kodi.list.publish()
    assert kodi.strings["hide_cartoons"] is True and (kodi.data / "library-folders.json").read_bytes() == chosen
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == []
    kodi.list.change(kodi.libraries.rename, "own1", name="For Emma")
    assert kodi.strings["name_own1"] == "For Emma"
    kodi.list.change(kodi.libraries.delete, "own1")
    kodi.list.publish()
    assert kodi.held()["own"] == {} and "own1" not in {text for text in kodi.strings.values() if text is not True}
    assert not holds(rule(kodi, "movies"), {"path": KIDS, "tags": []}) and "cartoons" not in rule(kodi, "movies"), "the folders of Cartoons are not read any more"


@pytest.mark.parametrize("language, name", [("English (UK)", "Cartoons"), ("Russian", "Мультфильмы"), ("Bulgarian", "Анимация"), ("Klingon", "Cartoons")])
def test_the_library_has_the_name_that_stood_on_the_screen(updated, language, name):
    kodi = updated(tagged=[KIDS])
    kodi.language = language
    kodi.list.publish()
    assert kodi.strings["name_own1"] == name == kodi.held()["own"]["own1"]["name"]


def test_kodi_is_asked_for_one_film_and_only_when_no_folder_says_it(updated):
    kodi = updated(tagged=[KIDS] * 3)
    kodi.list.publish()
    (method, asked), = [call for call in kodi.calls if call[0].startswith("VideoLibrary.")]
    assert method == "VideoLibrary.GetMovies" and asked["limits"] == {"start": 0, "end": 1}
    kodi = updated(folders={"cartoons": [KIDS]})
    kodi.list.publish()
    assert not [call for call in kodi.calls if call[0].startswith("VideoLibrary.")]


def test_a_new_installation_has_no_cartoons_whatever_tags_kodi_has(helper):  # noqa: F811
    kodi = helper(skin=ESTUARY)
    kodi.films = [{"movieid": 1, "title": "Film", "file": "/kids/film.mkv", "tag": ["Cartoons"]}]
    kodi.sections.first()
    kodi.list.publish()
    assert kodi.held()["own"] == {} and libraries.in_order(kodi.held()) == ["movies", "music", "radio", "shows"]
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert kodi.held()["own"] == {} and [call for call in kodi.calls if call[0] == "VideoLibrary.GetMovies"] == []


def test_under_another_skin_the_step_waits_for_ours_whose_strings_it_writes(updated):
    kodi = updated({"sort_cartoons": "year"}, tagged=[KIDS], skin=ESTUARY)
    kodi.list.publish()
    assert not kodi.file.exists() and kodi.told == [] and [*kodi.list.now()[0]["own"]] == ["own1"]
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert [*kodi.held()["own"]] == ["own1"] and kodi.strings["sort_own1"] == "year" and kodi.strings["row_1_library"] == "own1"


def test_without_cartoons_home_is_the_usual_one_that_the_skin_shows_at_its_start_and_is_not_loaded_again(updated):
    """See Startup.xml."""
    kodi = updated()
    kodi.strings.update({name: text for name, text in kodi.places.printed(libraries.from_settings("", ()), {}, lambda _: "").items() if text})
    kodi.opens_home()
    kodi.list.publish()
    assert not [call for call in kodi.calls if call[0] == "GUI.ActivateWindow"] and kodi.strings["row_1_library"] == "movies"
    kodi.on_screen = ()


@pytest.mark.parametrize("at", ["tell_skin", "save"])
def test_a_step_that_was_cut_short_is_done_again_to_the_same_end(updated, monkeypatch, at):
    kodi = updated({**REMEMBERED, "library": "cartoons"}, tagged=[KIDS], sections=("shows", "movies_cartoons", "none", "none", "none"))
    kodi.keeps("filters.json", json.dumps({"cartoons": CHOICE}))

    def fails(_):
        raise OSError
    with monkeypatch.context() as now, pytest.raises(OSError):
        now.setattr(kodi.list, at, fails)
        kodi.list.publish()
    assert not kodi.file.exists()
    kodi.saves()
    kodi.list.publish()
    assert_in_step(kodi, kodi.held())
    assert (kodi.strings["library"], kodi.strings["sort_own1"], kodi.strings["home_place_2"], kodi.strings["row_2_library"]) == ("own1", "year", "movies_own1", "movies")
    assert json.loads((kodi.data / "filters.json").read_text()) == {"own1": CHOICE}


def test_a_list_that_is_broken_does_not_bring_cartoons_back(updated):
    """The step was done when it was made. Like every own library they can still be told from the broken file."""
    kodi = updated(tagged=[KIDS])
    kodi.keeps("libraries.json", "{")
    kodi.list.publish()
    assert kodi.held()["own"] == {}
