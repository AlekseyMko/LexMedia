"""The five places for rows on Home: a string of the skin says which libraries stand in each of them. Without one a place has the library it always had."""
import json
import re
from functools import lru_cache
from itertools import combinations
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi
from kodi_walk import Walk
from test_kodi_skin_next_episode import window
from test_ready_signal import built_timers

from lexmedia import library, library_folders
from lexmedia.calls import BETWEEN_FILLED

PLACES = (102, 103, 104, 105, 106)
ROWS = (101, *PLACES)
AS_EVER = ("cartoons", "movies", "music", "radio", "shows")
JOINED = "movies_cartoons"
TURNED = ("shows", "music", "movies", "radio", "cartoons")
SECTIONS = (JOINED, "shows", "music", "none", "none")
LAYOUTS = {"nothing stored": ("",) * 5, "stored as ever": AS_EVER, "another order": TURNED, "films and cartoons in one row": SECTIONS}
VIDEO = (f"NotifyAll({BETWEEN_FILLED.join(('script.lexmedia,ok', '$ESCINFO[ListItem.DBTYPE]', '$ESCINFO[ListItem.DBID]', 'open', '$ESCVAR[LM_PageName]'))})",)
# what OK does on a card
OPENS = {"cartoons": VIDEO, "movies": VIDEO, JOINED: VIDEO, "shows": VIDEO, "music": ("SetProperty(lm.from,home,home)", "ActivateWindow(Music,$ESCINFO[ListItem.Property(path)],return)"),
         "radio": ("SetProperty(lm.from,home,home)", "NotifyAll(script.lexmedia,radio)", "PlayMedia($ESCINFO[ListItem.FileNameAndPath])")}
# what a place shows of a library: (the shape of its cards, its title, its address, what the last card does)
SHOWS = {"cartoons": ("poster", "$LOCALIZE[31953]", "$VAR[LM_MoviePath_cartoons]", "NotifyAll(script.lexmedia,library|cartoons)"),
         "movies": ("poster", "$LOCALIZE[31954]", "$VAR[LM_MoviePath_movies]", "NotifyAll(script.lexmedia,library|movies)"),
         "music": ("square", "$LOCALIZE[31962]", None, "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"),
         "radio": ("square", "$LOCALIZE[31963]", "pvr://channels/radio/*/", "ActivateWindow(RadioChannels,pvr://channels/radio/*/,return)"),
         "shows": ("poster", "$LOCALIZE[31955]", "$VAR[LM_MoviePath_shows]", "NotifyAll(script.lexmedia,library|shows)")}


@lru_cache(maxsize=None)
def loaded(built, stored):
    asks = Walk(built, "Home.xml", stored)
    return window(built, "Home.xml", asks.holds)


class Home(Walk):
    """Home of a profile that keeps these places, "" for one it says nothing about. there: the rows that have something to show."""

    def __init__(self, built, places=LAYOUTS["nothing stored"], there=ROWS, hidden=(), density="", **properties):
        self.stored = (("Skin.String(density)", density), *((f"Skin.String(home_place_{at + 1})", said) for at, said in enumerate(places)))
        super().__init__(built, "Home.xml", {"lm.profile.name": "System.ProfileName", "lm.albums.listed": "1", "lm.continue.listed": "1", **dict(self.stored), **properties})
        self.words = {row: said or usual for row, said, usual in zip(PLACES, places, AS_EVER)}
        self.timers = built_timers(built)
        self.has(*there).hides(*hidden)

    def read(self, built, file, rows):
        return loaded(built, self.stored)

    def value(self, text):
        asked = re.sub(r"\$INFO\[Window\(home\)\.Property\((lm\.asked\.\d+)\),([^,]*),\]", lambda found: found[2] + self.properties[found[1]] if found[1] in self.properties else "", text)
        return super().value(asked)

    def has(self, *there):
        self.facts = {"true", "Window.IsActive(home)", "PVR.HasRadioChannels", *(fact for fact in self.facts if "hide_" in fact)}
        for name in ("lm.continue", "lm.albums"):
            self.properties.pop(name, None)
        for row in there:
            if row == 101 or self.words[row] == "music":
                self.properties["lm.continue" if row == 101 else "lm.albums"] = "3"
            else:
                self.facts.add(f"Integer.IsGreater(Container({row}).NumItems,0)")
        return self

    def hides(self, *names):
        self.facts = {fact for fact in self.facts if "hide_" not in fact} | {f"Skin.HasSetting(hide_{'series' if name == 'shows' else name})" for name in names}
        return self

    def drawn_rows(self):
        return [row for row in ROWS if self.one(row) is not None and self.shown(self.one(row))]

    def shelf(self, row):
        """What a place shows, as SHOWS has it."""
        group, cards = self.one(row + 5000), self.one(row)
        title, = {self.value(label.text) for label in group.findall("control[@type='label']/label")[:1]}
        shape, = {re.search(r"mask_(\w+)_1\.png", picture.text)[1] for picture in group.findall("control[@type='image']/texture")}
        last, *_ = [way.text for way in cards.findall("onclick") if way.get("condition") == "String.IsEqual(ListItem.Property(node.type),target_folder)"]
        content = cards.find("content")
        return shape, title, self.value(content.text) if content.get("target") else None, self.value(last.replace("$ESCVAR", "$VAR"))

    def opens(self, row):
        return tuple(way.text for way in self.one(row).findall("onclick") if way.text != "noop" and "lm.hold" not in way.text and self.holds(way.get("condition")))

    def time_comes(self, name):
        """What a timer does when it starts now, and whether it does."""
        timer = self.timers[name]
        if self.holds(timer.findtext("start")):
            self.run([(way.get("condition"), way.text) for way in timer.findall("onstart")])
            return True
        return False


@pytest.fixture
def home(skin_built):
    return lambda *given, **more: Home(skin_built, *given, **more)


def expected(home, word):
    shape, title, address, last = SHOWS[word]
    return shape, title, address and home.value(address), last


def sorting(home, row):
    content = home.one(row).find("content")
    return tuple(content.get(name) for name in ("target", "sortby", "sortorder", "limit", "browse"))


@pytest.mark.parametrize("layout", ["nothing stored", "stored as ever", "another order"])
def test_every_place_shows_its_library(home, layout):
    page = home(LAYOUTS[layout])
    assert page.drawn_rows() == list(ROWS)
    for row, word in page.words.items():
        assert page.shelf(row) == expected(page, word) and page.opens(row) == OPENS[word], row
        if word != "music":
            assert sorting(page, row) == {"radio": ("pvr", "", "", "20", "auto")}.get(word, ("videos", "dateadded", "descending", "20", "auto"))


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_place_goes_with_its_library(home, layout):
    page = home(LAYOUTS[layout])
    there = [row for row in PLACES if page.words[row] != "none"]
    for row in there:
        names = page.words[row].split("_")
        assert page.hides(*names).drawn_rows() == [101, *(one for one in there if one != row)]
        assert page.hides(*(name for name in AS_EVER if name not in names)).drawn_rows() == [101, row]


@pytest.mark.parametrize("said", ["none", "podcasts", "movies_shows"])
def test_a_place_with_nothing_or_with_what_the_skin_does_not_know_has_no_row(home, said):
    page = home(("", said, "", "", ""))
    page.facts.add("Container(103).IsUpdating")
    assert page.one(103) is None and page.drawn_rows() == [101, 102, 104, 105, 106]
    assert page.variable("LM_HomeBelow_102") == "104" and page.variable("LM_HomeAbove_104") == "102"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_up_and_down_go_from_every_row_to_the_next_one_that_is_there(home, layout):
    page = home(LAYOUTS[layout])
    possible = [row for row in ROWS if page.words.get(row) != "none"]
    for count in range(len(possible) + 1):
        for there in combinations(possible, count):
            page.has(*there)
            assert page.drawn_rows() == list(there)
            page.focus("116")
            way, last = [], there[-1] if there else 141
            for _ in (*(there or [141]), last):
                page.key("ondown")
                way.append(int(page.at))
            assert way == [*(there or [141]), last]
            back = [int(page.key("onup").at) for _ in there or [141]]
            assert back == [*reversed(there[:-1]), 111]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_last_row_leads_to_the_player(home, layout):
    page = home(LAYOUTS[layout])
    page.facts.add("Player.HasAudio")
    last = page.drawn_rows()[-1]
    assert page.variable(f"LM_HomeBelow_{last}") == "8000" and page.holds(f"$EXP[lm_HomeBelow_{last}_to_bar]")


FILMS = [{"movieid": number, "file": f"/films/{folder}/{number}.mkv", "tag": tags}
         for number, (folder, tags) in enumerate([("new", []), ("new", ["Cartoons"]), ("old", []), ("old", ["Cartoons"]), ("kids", []), ("kids", ["Cartoons"])])]
FOLDERS = {"no folders": {}, "folders of films": {"movies": ["/films/new/"]}, "folders of cartoons": {"cartoons": ["/films/kids/"]},
           "folders of both": {"movies": ["/films/new/"], "cartoons": ["/films/kids/"]}}


def as_asked(rule):
    """A rule of an address as the JSON of Kodi takes it."""
    if "field" in rule:
        return {**rule, "value": rule["value"][0]}
    return {how: [as_asked(part) for part in parts] for how, parts in rule.items()}


def films_of(address):
    found = json.loads(unquote(address.partition("?xsp=")[2]))
    assert address.startswith("videodb://movies/titles/?xsp=") and found["type"] == "movies"
    return {film["movieid"] for film in FakeKodi(FILMS).call("VideoLibrary.GetMovies", {"filter": as_asked(found["rules"]), "properties": []})["movies"]}


def films_in(name, selections):
    method, asked, key = library.question(name, [], selections=selections)
    return {film["movieid"] for film in FakeKodi(FILMS).call(method, asked)[key]}


@pytest.mark.parametrize("folders", FOLDERS)
@pytest.mark.parametrize("hidden, title, shows", [((), 31954, ("movies", "cartoons")), (("cartoons",), 31954, ("movies",)), (("movies",), 31953, ("cartoons",))])
def test_films_and_cartoons_stand_in_one_row_without_a_hidden_library(home, monkeypatch, folders, hidden, title, shows):
    monkeypatch.setattr(library_folders, "load", lambda: FOLDERS[folders])
    page = home(SECTIONS, hidden=hidden)
    library_folders.publish(page.properties.__setitem__)
    shape, said, address, last = page.shelf(102)
    assert (shape, said, last) == ("poster", f"$LOCALIZE[{title}]", f"NotifyAll(script.lexmedia,library{BETWEEN_FILLED}{shows[0]})") and page.opens(102) == OPENS[JOINED]
    assert sorting(page, 102) == ("videos", "dateadded", "descending", "20", "auto")
    assert films_of(address) == set().union(*(films_in(name, FOLDERS[folders]) for name in shows))
    if folders == "no folders" and not hidden:
        assert films_of(address) == {film["movieid"] for film in FILMS}


def test_the_row_of_films_and_cartoons_goes_when_both_are_hidden(home):
    page = home(SECTIONS, hidden=("movies", "cartoons"))
    assert page.drawn_rows() == [101, 103, 104] and page.variable("LM_HomeBelow_101") == "103"


@pytest.mark.parametrize("layout, held, asks", [
    ("nothing stored", ("cartoons",), [102]), ("nothing stored", ("movies", "cartoons", "shows"), [102, 103, 106]), ("another order", ("cartoons",), [106]),
    ("another order", ("movies", "shows"), [102, 104]), ("films and cartoons in one row", ("movies",), [102]), ("films and cartoons in one row", ("cartoons",), [102]),
    ("films and cartoons in one row", ("movies", "cartoons", "shows"), [102, 103])])
def test_an_empty_row_asks_again_once_when_a_library_in_it_tells_of_titles(home, layout, held, asks):
    page = home(LAYOUTS[layout], there=(101,))
    page.properties.update({f"lm.held.{name}": f"5-{at}.5" for at, name in enumerate(held, 1)})
    assert page.drawn_rows() == [101, *asks], "Kodi fills no list in a hidden group"
    before = {row: page.shelf(row)[2] for row in asks}
    assert page.time_comes("lm_home_fill")
    assert sorted(name for name in page.properties if name.startswith("lm.asked.")) == [f"lm.asked.{row}" for row in asks]
    assert all(page.shelf(row)[2].startswith(f"{before[row]}&asked=5-") for row in asks)
    assert not page.time_comes("lm_home_fill") and page.drawn_rows() == [101]


def test_a_row_of_two_libraries_asks_again_for_the_second_one_and_not_for_a_hidden_one(home):
    page = home(SECTIONS, there=(101,))
    page.properties["lm.held.movies"] = "5-1.5"
    assert page.time_comes("lm_home_fill")
    page.properties["lm.held.cartoons"] = "2-2.5"
    page.hides("cartoons")
    assert not page.time_comes("lm_home_fill")
    page.hides()
    assert page.time_comes("lm_home_fill") and not page.time_comes("lm_home_fill")


@pytest.mark.parametrize("hidden, asks", [((), [102, 103, 106]), (("cartoons",), [103, 106]), (("movies",), [102, 106]), (("shows",), [102, 103]), (("cartoons", "movies", "shows"), [])])
def test_with_nothing_stored_a_hidden_library_is_not_asked_for(home, hidden, asks):
    page = home(there=(101,), hidden=hidden, **{f"lm.held.{name}": "5-1.5" for name in ("cartoons", "movies", "shows")})
    assert page.time_comes("lm_home_fill") == bool(asks)
    assert sorted(name for name in page.properties if name.startswith("lm.asked.")) == [f"lm.asked.{row}" for row in asks]


def test_the_stations_keep_their_address_in_a_place_that_held_an_empty_row_of_films(home):
    page = home(("radio", "movies", "music", "cartoons", "shows"), **{"lm.asked.102": "5-1.5"})
    assert page.shelf(102) == expected(page, "radio")


@pytest.mark.parametrize("layout, gone, left, place", [
    ("nothing stored", 103, (102, 106), "102"), ("another order", 103, (104, 105), "104"), ("another order", 102, (106,), "106"),
    ("films and cartoons in one row", 102, (103,), "103"), ("films and cartoons in one row", 104, (101, 102), "101")])
def test_the_focus_goes_from_a_row_that_has_gone_to_what_is_left(home, layout, gone, left, place):
    page = home(LAYOUTS[layout], there=(*left, gone)).point(gone)
    row = page.timers["lm_home_row"]
    lost = row.find("onstop")
    assert page.holds(row.findtext("start")) and not page.holds(lost.get("condition"))
    page.has(*left)
    assert page.holds(lost.get("condition")), "the skin remembers that the row has gone"
    page.at = ""
    page.facts.add("Skin.TimerIsRunning(lm_home_lost)")
    assert page.time_comes("lm_home_focus") and page.at == place


@pytest.mark.parametrize("layout", LAYOUTS)
def test_home_left_through_the_menu_comes_back_to_the_row_it_was_left_on(home, layout):
    page = home(LAYOUTS[layout])
    there = page.drawn_rows()
    for row in there:
        page.properties.update({"lm.home.pick": "1", "lm.home.row": str(row)})
        if page.words.get(row) == "music":
            page.facts.add(f"Integer.IsGreater(Container({row}).NumItems,0)")
        assert page.time_comes("lm_home_back") and page.at == str(row)
        assert "lm.home.pick" not in page.properties


ALBUMS, VIDEOS = "backdrops/albums/$INFO[Container({}).ListItem.Property(dbid)]", "backdrops/$INFO[Container({0}).ListItem.DBTYPE]-$INFO[Container({0}).ListItem.DBID]"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_backdrop_goes_by_what_stands_in_the_place(home, layout):
    page = home(LAYOUTS[layout])
    for row, word in page.words.items():
        kind = word if word in ("music", "radio", "none") else "videos"
        for baked, ready in ((("lm.baked", "lm.baked.albums"), ("music", "videos")), (("lm.baked",), ("videos",)), (("lm.baked.albums",), ("music",))):
            page.properties = {**dict(page.stored), "lm.row": str(row), **dict.fromkeys(baked, "1")}
            said = page.variable("LM_Backdrop")
            assert ({"music": ALBUMS, "videos": VIDEOS}[kind].format(row) in said) if kind in ready else not said, (row, baked)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_albums_of_another_profile_are_not_shown_wherever_they_stand(home, layout):
    page = home(LAYOUTS[layout])
    albums = next(row for row, word in page.words.items() if word == "music")
    page.facts.add(f"Integer.IsGreater(Container({albums}).NumItems,0)")
    rest = [row for row in page.drawn_rows() if row not in (101, albums)]
    page.properties["lm.profile.name"] = "anna"
    assert page.drawn_rows() == rest and page.variable("LM_HomeBelow_110") == str(rest[0])
    page.focus("116")
    assert [int(page.key("ondown").at) for _ in rest] == rest


def test_the_stations_need_channels_wherever_they_stand(home):
    page = home(("radio", *AS_EVER[:3], "shows"))
    page.facts.discard("PVR.HasRadioChannels")
    assert page.drawn_rows() == [101, 103, 104, 105, 106]
