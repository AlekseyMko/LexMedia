"""A title of a hidden library stands nowhere among others: not beside a film, not on the page of a person and not in a collection. Its own page still opens."""
import json
import re
from random import Random
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi, libraries_are
from test_libraries import CHOICES, some_libraries, titles, with_own
from test_own_libraries import film, show

from lexmedia import libraries, library

ANNA, BEN = {"name": "Anna", "role": "", "thumbnail": "anna.png"}, {"name": "Ben", "role": "", "thumbnail": ""}
LIKE = {"genre": ["Drama"], "director": ["Carol"], "cast": [ANNA], "set": "Harbour", "setid": 7, "plot": "", "ratings": {}, "studio": [], "mpaa": "", "streamdetails": {}, "trailer": "", "playcount": 0}
PRIVATE = libraries.set_hidden("own1", with_own(("movies", "tags", ["Private"])), True)
PRIVATE_SHOWS = libraries.set_hidden("own1", with_own(("shows", "tags", ["Private"])), True)


@pytest.fixture
def page(area, monkeypatch):
    """opened(films, shows, state, folders) gives the module of the pages; ids(name) the titles that Kodi lists under the address in this property."""
    module = area.module
    monkeypatch.setattr(module.kodi, "ask", lambda method, params: (module.kodi.call(method, params), ""))
    monkeypatch.setattr(module, "describe_cast", lambda *_: None)
    monkeypatch.setattr(module.xbmc, "getLocalizedString", str, raising=False)

    def opened(films=(), shows=(), state=None, folders=None):
        area.library = FakeKodi(films, shows=shows)
        monkeypatch.setattr(module.kodi, "call", area.library.call)
        libraries_are(monkeypatch, module, folders, state)
        area.props.clear()
        return module

    def ids(name):
        address = area.props.get(f"p.{name}")
        if not address:
            return []
        kind, place, rules = re.fullmatch(r"videodb://(movies|tvshows)/(titles|sets/\d+)/(?:\?xsp=(.+))?", address).groups()
        asked = json.loads(unquote(rules)) if rules else {"type": kind, "rules": {}}
        assert asked["type"] == kind and '"value":"' not in unquote(rules or ""), "a smart playlist has lists of values"
        found = area.library.listed(kind, area.library.video["Movie" if kind == "movies" else "TVShow"], {"filter": asked["rules"]})[kind]
        within = place.partition("/")[2]
        return sorted(one[f"{kind[:-1]}id"] for one in found if not within or any(one["movieid"] == each["movieid"] and each["setid"] == int(within) for each in area.library.video["Movie"]))

    area.opened, area.ids = opened, ids
    area.questions = lambda: [method for method, _ in area.library.asked]
    return area


def describe(module, kind, ident):
    module.describe({"kind": kind, "id": ident}, module.put)


FILMS = [film(1, "/films/", **LIKE), film(2, "/films/", "Private", **LIKE), film(3, "/films/", **LIKE)]


def test_a_film_of_a_hidden_library_stands_beside_no_other(page):
    module = page.opened(FILMS, state=PRIVATE)
    describe(module, "movie", 1)
    assert page.ids("similar") == [3] and page.ids("set") == [3]
    describe(module, "movie", 2)
    assert page.props["p.name"] == "Film 2" and page.props["p.file"] == "/films/2.mkv" and page.ids("similar") == [1, 3] == page.ids("set"), "its own page opens"


def test_a_person_has_the_titles_that_can_be_seen(page):
    module = page.opened([*FILMS, film(4, **{**LIKE, "cast": [], "director": ["Anna"]})], [show(1, cast=[ANNA]), show(2, cast=[BEN])], PRIVATE)
    describe(module, "person", "Anna")
    assert page.ids("titles") == [1, 3, 4] and page.ids("shows") == [1] and page.props["p.count"].startswith("4 ")
    module = page.opened(FILMS, [show(1, "/shows/", "Private", cast=[ANNA]), show(2, cast=[ANNA])], PRIVATE_SHOWS)
    describe(module, "person", "Anna")
    assert page.ids("titles") == [1, 2, 3] and page.ids("shows") == [2] and page.props["p.count"].startswith("4 ")


def test_a_collection_shows_plays_and_marks_what_can_be_seen(page, monkeypatch):
    module = page.opened(FILMS, state=PRIVATE)
    describe(module, "set", 7)
    assert page.ids("titles") == [1, 3] and page.props["p.count"].startswith("2 ") and page.props["p.name"] == "Harbour"
    played, marked = [], []
    monkeypatch.setattr(module, "start_playlist", lambda files, *_, **__: played.append(files))
    monkeypatch.setattr(module, "stack", lambda: [{"kind": "set", "id": 7}])
    monkeypatch.setattr(module, "changed", lambda: None)
    monkeypatch.setattr(module, "playlist_notice", lambda *_: None)
    monkeypatch.setattr(module.menu, "watched_call", lambda kind, ident, seen: marked.append(ident) or ("VideoLibrary.GetMovies", {}))
    module.play()
    module.shuffle("page")
    module.act("play", module.details("set", 7), "set", 7)
    module.act("shuffle", module.details("set", 7), "set", 7)
    assert played == [["/films/1.mkv", "/films/3.mkv"]] * 4
    module.menu_pick("set", "7", "watched")
    assert marked == [1, 3]


@pytest.mark.parametrize("kind, ident", [("person", "Anna"), ("set", 7)])
def test_a_page_with_nothing_to_show_says_so_and_offers_the_way_back(page, kind, ident):
    """It can be opened from the page of a hidden film. Without a row the focus would be nowhere."""
    module = page.opened([FILMS[1]], state=PRIVATE)
    describe(module, kind, ident)
    assert page.props["p.failed"] == "Nothing to display" and not page.props["p.retry"] and not page.ids("titles")
    module = page.opened([FILMS[0]], state=PRIVATE)
    describe(module, kind, ident)
    assert not page.props["p.failed"] and page.ids("titles") == [1]


def test_films_with_the_file_name_of_a_hidden_one_are_still_told_apart(page):
    """Kodi knows a title of a list by its name and its folder alone, so the hidden ones count for the names."""
    discs = [{**one, "file": f"/films/{one['movieid']}/film.mkv"} for one in FILMS]
    module = page.opened(discs, state=PRIVATE)
    describe(module, "movie", 1)
    assert page.ids("similar") == [3]
    same = [show(number, f"/{number}/", *tags, title=title, genre=["Drama"], ratings={}, plot="") for number, title, tags in ((1, "One", ()), (2, "Two", ["Private"]), (3, "Two", ()))]
    module = page.opened(shows=same, state=PRIVATE_SHOWS)
    module.describe_similar(same[0], "tvshow", module.put)
    assert page.ids("similar") == [3]


def test_every_place_has_the_titles_of_the_visible_libraries_whatever_they_are_made_of(page):
    random, seen = Random(20), {"shown": 0, "left out": 0}
    for _ in range(150):
        _, state = some_libraries(random)
        for name in libraries.in_order(state):
            if random.random() < .4:
                state = libraries.set_hidden(name, state, True)
        folders = random.choice(CHOICES)
        films = [film(number, one["path"], *one["tags"], **{**LIKE, "genre": ["Drama", *one["genres"]]}) for number, one in enumerate(titles(random)[:12], 1)]
        module = page.opened(films, state=state, folders=folders)
        visible = sorted(one["movieid"] for one in library.placed(page.library.call, "movies", [], state, folders))
        describe(module, "movie", 1)
        others = [number for number in visible if number != 1]
        assert page.ids("set") == others
        assert page.ids("similar") == sorted(one["movieid"] for one in module.titles.similar(films[0], [one for one in films if one["movieid"] in others], "movieid"))
        for kind, ident in (("person", "Anna"), ("set", 7)):
            describe(module, kind, ident)
            assert page.ids("titles") == visible
        seen["shown"] += len(visible)
        seen["left out"] += len(films) - len(visible)
    assert min(seen.values()) > 300, seen


def test_kodi_is_asked_nothing_more_while_everything_can_be_seen_and_one_thing_when_not(page):
    asked = {}
    for name, state in (("all", with_own(("movies", "tags", ["Private"]))), ("some", PRIVATE)):
        for kind, ident in (("movie", 1), ("person", "Anna"), ("set", 7)):
            module = page.opened(FILMS, state=state)
            describe(module, kind, ident)
            asked[name, kind] = len(page.questions())
    assert asked == {("all", "movie"): 2, ("some", "movie"): 3, ("all", "person"): 2, ("some", "person"): 2, ("all", "set"): 1, ("some", "set"): 2}


def test_without_a_visible_library_of_films_no_film_is_asked_for(page):
    module = page.opened(FILMS, [show(1, cast=[ANNA])], libraries.set_hidden("movies", with_own(), True))
    describe(module, "person", "Anna")
    assert page.ids("titles") == [] and page.ids("shows") == [1] and page.questions() == ["VideoLibrary.GetTVShows"]
    describe(module, "movie", 1)
    assert page.props["p.file"] == "/films/1.mkv" and not page.props["p.similar"] and not page.props["p.set"] and page.questions()[1:] == ["VideoLibrary.GetMovieDetails"]


@pytest.mark.parametrize("state, watched", [(PRIVATE, 1), (None, 0)])
def test_a_collection_is_watched_when_all_of_it_that_can_be_seen_is(page, monkeypatch, state, watched):
    """Else the menu of a collection with a hidden film offers to mark it for ever. One question for the films, whatever is done with them."""
    films = [{**one, "playcount": int(one["movieid"] != 2)} for one in FILMS]
    module = page.opened(films, state=state)
    assert module.details("set", 7)["playcount"] == watched
    marked = []
    monkeypatch.setattr(module, "changed", lambda: None)
    monkeypatch.setattr(module, "playlist_notice", lambda *_: None)
    monkeypatch.setattr(module, "start_playlist", lambda *_, **__: None)
    monkeypatch.setattr(module.menu, "watched_call", lambda kind, ident, seen: marked.append(ident) or ("VideoLibrary.GetMovies", {}))
    for entry in ("unwatched", "play", "shuffle"):
        page.library.asked.clear()
        module.menu_pick("set", "7", entry)
        assert page.questions().count("VideoLibrary.GetMovieSetDetails") == 1, entry
    assert marked == [1, 3], "each of them that can be seen and was watched"
