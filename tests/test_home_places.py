"""The eight places for rows on Home: the helper says what the libraries of each section show, from the strings with the sections. Without one of these a place has the library
it always had."""
import json
import re
from functools import lru_cache
from itertools import combinations
from urllib.parse import quote, unquote

import pytest
from fake_kodi_library import FakeKodi
from kodi_walk import Walk
from test_kodi_skin_next_episode import window
from test_ready_signal import built_timers

from lexmedia import category_paths, home_places, libraries, library
from lexmedia.calls import BETWEEN_FILLED

PLACES = tuple(range(102, 110))
ROWS = (101, *PLACES)
AS_EVER = ("cartoons", "movies", "music", "radio", "shows")
JOINED = "movies_cartoons"
TURNED = ("shows", "music", "movies", "radio", "cartoons")
SECTIONS = (JOINED, "shows", "music", "none", "none")
OWN = ("shows_own2", "own1", "music", "cartoons", "own3", "radio", "movies")
LAYOUTS = {"nothing stored": ("",) * 5, "stored as ever": AS_EVER, "another order": TURNED, "films and cartoons in one row": SECTIONS, "own libraries": OWN}
MADE = (("movies", "Kids"), ("shows", "Anime"), ("shows", "Late, very late"))  # own1 to own3 where a place names one: (kind, tag)
VIDEO =(f"NotifyAll({BETWEEN_FILLED.join(('script.lexmedia,ok', '$ESCINFO[ListItem.DBTYPE]', '$ESCINFO[ListItem.DBID]', 'open', '$ESCVAR[LM_PageName]'))})",)
# what OK does on a card
OPENS = {**dict.fromkeys(("cartoons", "movies", JOINED, "shows", "own1", "shows_own2", "own3"), VIDEO), "music": ("SetProperty(lm.from,home,home)", "ActivateWindow(Music,$ESCINFO[ListItem.Property(path)],return)"),
         "radio": ("SetProperty(lm.from,home,home)", "NotifyAll(script.lexmedia,radio)", "PlayMedia($ESCINFO[ListItem.FileNameAndPath])")}
# what a place shows of a library: (the shape of its cards, its title, its address if it is always the same, what the last card does)
SHOWS = {"music": ("square", "$LOCALIZE[31962]", None, "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"),
         "radio": ("square", "$LOCALIZE[31963]", "pvr://channels/radio/*/", "ActivateWindow(RadioChannels,pvr://channels/radio/*/,return)")}
TITLES = {"cartoons": "$LOCALIZE[31953]", "movies": "$LOCALIZE[31954]", "shows": "$LOCALIZE[31955]", "shows_own2": "$LOCALIZE[31955]", "own1": "Kids", "own3": "Late, very late"}


def address_of(kind, rule):
    """Kodi's list of what a rule lets through. The rule is escaped, for a folder can have any character."""
    return f'videodb://{kind}/titles/?xsp={{"rules":{{"and":[{quote(json.dumps(rule, separators=(",", ":")), safe="")}]}},"type":"{kind}"}}' if rule else f"videodb://{kind}/titles/?"


@lru_cache(maxsize=None)
def loaded(built, stored):
    asks = Walk(built, "Home.xml", stored)
    return window(built, "Home.xml", asks.holds)


class Home(Walk):
    """Home of a profile that keeps these places, "" for one it says nothing about. there: the rows that have something to show. folders: those chosen for libraries."""

    def __init__(self, built, places=LAYOUTS["nothing stored"], there=ROWS, hidden=(), density="", folders=(), **properties):
        self.places, self.folders = places, dict(folders)
        self.words = {**dict.fromkeys(PLACES, "none"), **{row: said or usual for row, said, usual in zip(PLACES, places, (*AS_EVER, *["none"] * 3))}}
        self.stored = (("Skin.String(density)", density), *self.told(hidden).items())
        super().__init__(built, "Home.xml", {"lm.profile.name": "System.ProfileName", "lm.albums.listed": "1", "lm.continue.listed": "1", **dict(self.stored), **properties})
        self.timers, self.runs = built_timers(built), set()
        self.has(*there).hides(*hidden)

    def told(self, hidden):
        """The strings of the helper for the rows, with these libraries hidden."""
        state = libraries.sound({})
        for kind, tag in MADE if any("own" in word for word in self.places) else ():
            state = libraries.add(kind, "tags", tag, state)
        self.state = libraries.sound({**state, "hidden": [*hidden]})
        strings = {**{f"home_place_{place}": word for place, word in enumerate(self.places, 1)}, **{f"kind_{slot}": one["kind"] for slot, one in state["own"].items()}}
        self.label = lambda name: strings.get(name[len("Skin.String("):-1], "")
        return {f"Skin.String({name})": text for name, text in home_places.printed(self.state, self.folders, self.label).items()}

    def tells(self, **held):
        """The helper has counted the titles of these libraries, see area_home.tell_titles."""
        for row, inside in home_places.sections(self.label, self.state):
            self.properties[f"lm.held.{row}"] = "".join(held.get(name, "") for name in inside)
        return self

    def read(self, built, file, rows):
        return loaded(built, self.stored)

    def value(self, text):
        asked = re.sub(r"\$INFO\[Window\(home\)\.Property\((lm\.asked\.\d+)\),([^,]*),\]", lambda found: found[2] + self.properties[found[1]] if found[1] in self.properties else "", text)
        text = re.sub(r"\$VAR\[(\w+)\]", lambda found: self.variable(found[1]), asked)
        for name, text_of in self.properties.items():
            if name.startswith("Skin.String("):
                text = text.replace(f"$INFO[{name}]", text_of).replace(f"$INFO[{name},$COMMA ]", f", {text_of}")
        return super().value(text)

    def has(self, *there):
        self.facts = {"true", "Window.IsActive(home)", "PVR.HasRadioChannels", *(fact for fact in self.facts if "hide_" in fact)}
        for name in ("lm.continue", "lm.albums"):
            self.properties.pop(name, None)
        for row in there:
            if row == 101 or self.words[row] == "music":
                self.properties["lm.continue" if row == 101 else "lm.albums"] = "3"
            elif self.words[row] != "none":
                self.facts.add(f"Integer.IsGreater(Container({row}).NumItems,0)")
        return self

    def hides(self, *names):
        """While Home is on screen: it keeps the rows it has loaded."""
        self.properties.update(self.told(names))
        self.facts = {fact for fact in self.facts if "hide_" not in fact} | {f"Skin.HasSetting(hide_{'series' if name == 'shows' else name})" for name in names}
        return self

    def drawn_rows(self):
        return [row for row in ROWS if self.one(row) is not None and self.shown(self.one(row))]

    def shelf(self, row):
        """What a place shows: (the shape of its cards, its title, its address, what the last card does)"""
        group, cards = self.one(row + 5000), self.one(row)
        title, = {self.value(label.text) for label in group.findall("control[@type='label']/label")[:1]}
        shape, = {re.search(r"mask_(\w+)_1\.png", picture.text)[1] for picture in group.findall("control[@type='image']/texture")}
        last, *_ = [way.text for way in cards.findall("onclick") if way.get("condition") == "String.IsEqual(ListItem.Property(node.type),target_folder)"]
        content = cards.find("content")
        return shape, title, self.value(content.text) if content.get("target") else None, self.value(last.replace("$ESCINFO[Skin", "$INFO[Skin"))

    def opens(self, row):
        return tuple(way.text for way in self.one(row).findall("onclick") if way.text != "noop" and "lm.hold" not in way.text and self.holds(way.get("condition")))

    def time_comes(self, name):
        """What a timer does when it starts now, and whether it does."""
        timer = self.timers[name]
        if timer.find("start") is not None and self.holds(timer.findtext("start")):
            self.run([(way.get("condition"), way.text) for way in timer.findall("onstart")])
            return True
        return False

    def fact(self, fact):
        if found := re.fullmatch(r"Skin\.TimerIsRunning\((\w+)\)", fact):
            return found[1] in self.runs
        return super().fact(fact)

    def look(self):
        """What Kodi does twice a second: it goes through the timers by their names, and starts or stops each."""
        for name in sorted(name for name in self.timers if name.startswith(("lm_home_", "lm_first_"))):
            timer = self.timers[name]
            if name not in self.runs:
                self.runs |= {name} if self.time_comes(name) else set()
            elif self.holds(timer.findtext("stop")):
                self.runs.remove(name)
                self.run([(way.get("condition"), way.text) for way in timer.findall("onstop")])
            for action in [action for action in self.done if action.startswith("Skin.TimerStart(")]:
                self.done.remove(action)
                self.runs.add(action[len("Skin.TimerStart("):-1])
        return self

    def looks(self):
        for _ in range(4):
            self.look()
        return self.at

    def comes_back_to(self, row):
        """Home opens again: Kodi gives the focus back to the row that had it, or to nothing when that row cannot have it."""
        self.properties["lm.home.row"], self.at = str(row), ""
        if self.one(row) is not None and self.holds(self.holds_items(row)):
            self.focus(str(row))
        return self

    def holds_items(self, row):
        """Kodi gives no focus to a list without items, unless they are still to come."""
        written = {101: "lm.continue"}.get(row, "lm.albums" if self.words.get(row) == "music" else None)
        return f"!String.IsEmpty(Window(home).Property({written}))" if written else f"Integer.IsGreater(Container({row}).NumItems,0) | Container({row}).IsUpdating"


@pytest.fixture
def home(skin_built):
    return lambda *given, **more: Home(skin_built, *given, **more)


def expected(home, word):
    if word in SHOWS:
        return SHOWS[word]
    names = word.split("_")
    kind = "tvshows" if libraries.kind(names[0], home.state) == "shows" else "movies"
    return "poster", TITLES[word], address_of(kind,category_paths.xsp_rule(libraries.any_of(names, home.state, home.folders))), f"NotifyAll(script.lexmedia,library{BETWEEN_FILLED}{names[0]})"


def sorting(home, row):
    content = home.one(row).find("content")
    return tuple(content.get(name) for name in ("target", "sortby", "sortorder", "limit", "browse"))


@pytest.mark.parametrize("layout, rows", [("nothing stored", 5), ("stored as ever", 5), ("another order", 5), ("own libraries", 7)])
def test_every_place_shows_its_library(home, layout, rows):
    page = home(LAYOUTS[layout])
    assert page.drawn_rows() == list(ROWS[:rows + 1])
    for row, word in [*page.words.items()][:rows]:
        assert page.shelf(row) == expected(page, word) and page.opens(row) == OPENS[word], row
        if word != "music":
            assert sorting(page, row) == {"radio": ("pvr", "", "", "20", "auto")}.get(word, ("videos", "dateadded", "descending", "20", "auto"))


def test_the_addresses_of_the_rows_without_chosen_folders(home):
    page = home()
    assert page.shelf(102)[2] == "videodb://movies/titles/?xsp={\"rules\":{\"and\":[%7B%22field%22%3A%22tag%22%2C%22operator%22%3A%22is%22%2C%22value%22%3A%5B%22Cartoons%22%5D%7D]},\"type\":\"movies\"}"
    assert page.shelf(106)[2] == "videodb://tvshows/titles/?"
    page.properties["Skin.String(row_1_rule)"] = ""
    assert page.shelf(102)[2] == "videodb://movies/titles/?", "nothing is left out"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_place_goes_with_its_library(home, layout):
    page = home(LAYOUTS[layout])
    there = [row for row in PLACES if page.words[row] != "none"]
    for row in there:
        names = page.words[row].split("_")
        assert page.hides(*names).drawn_rows() == [101, *(one for one in there if one != row)]
        assert page.hides(*(name for name in libraries.in_order(page.state) if name not in names)).drawn_rows() == [101, row]


@pytest.mark.parametrize("places, hidden, title, library", [
    (("shows_own2",), ("shows",), "Anime", "own2"), (("own2_own3",), (), "Anime, Late, very late", "own2"), (("own2_own3",), ("own2",), "Late, very late", "own3"),
    (("movies_cartoons_own1",), ("movies",), "$LOCALIZE[31951], Kids", "cartoons"), (("cartoons_own1",), ("cartoons",), "Kids", "own1"), (("movies_cartoons_own1",), (), "$LOCALIZE[31954]", "movies")])
def test_a_row_with_own_libraries_is_named_by_what_it_shows_and_follows_when_one_is_hidden(home, places, hidden, title, library):
    """At once, for the row was loaded with all of them."""
    page = home((*places, *["none"] * 4)).hides(*hidden)
    _, said, address, last = page.shelf(102)
    assert (said, last) == (title, f"NotifyAll(script.lexmedia,library{BETWEEN_FILLED}{library})")
    kind = libraries.kind(library, page.state)
    left = [name for name in places[0].split("_") if name not in hidden]
    assert address == address_of({"movies": "movies", "shows": "tvshows"}[kind], category_paths.xsp_rule(libraries.any_of(left, page.state, {})))


def test_shows_take_the_place_of_films_without_another_load_of_home(home):
    page = home(("movies", "shows", "none", "none", "none"))
    page.places = ("shows", "movies", "none", "none", "none")
    page.hides()
    assert page.shelf(102) == expected(page, "shows") and page.shelf(103) == expected(page, "movies") and page.drawn_rows() == [101, 102, 103]


def test_a_row_of_another_kind_waits_until_home_is_loaded_anew(home):
    page = home(("movies", "music", "none", "none", "none"))
    page.places = ("music", "movies", "none", "none", "none")
    assert page.hides().drawn_rows() == [101], "posters are no albums"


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


def films_of(address):
    if address == "videodb://movies/titles/?":
        return {film["movieid"] for film in FILMS}
    found = json.loads(unquote(address.partition("?xsp=")[2]))
    assert address.startswith("videodb://movies/titles/?xsp=") and found["type"] == "movies"
    return {film["movieid"] for film in FakeKodi(FILMS).call("VideoLibrary.GetMovies", {"filter": found["rules"], "properties": []})["movies"]}


def films_in(name, selections):
    return {film["movieid"] for film in library.items(FakeKodi(FILMS).call, name, [], libraries.sound({}), selections)}


@pytest.mark.parametrize("folders", FOLDERS)
@pytest.mark.parametrize("hidden, title, shows", [((), 31954, ("movies", "cartoons")), (("cartoons",), 31954, ("movies",)), (("movies",), 31953, ("cartoons",))])
def test_films_and_cartoons_stand_in_one_row_without_a_hidden_library(home, folders, hidden, title, shows):
    page = home(SECTIONS, hidden=hidden, folders=FOLDERS[folders])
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
    page.tells(**{name: f"5-{at}.5" for at, name in enumerate(held, 1)})
    assert page.drawn_rows() == [101, *asks], "Kodi fills no list in a hidden group"
    before = {row: page.shelf(row)[2] for row in asks}
    assert page.time_comes("lm_home_fill")
    assert sorted(name for name in page.properties if name.startswith("lm.asked.")) == [f"lm.asked.{row}" for row in asks]
    assert all(page.shelf(row)[2].startswith(f"{before[row]}&asked=5-") for row in asks)
    assert not page.time_comes("lm_home_fill") and page.drawn_rows() == [101]


def test_a_row_of_two_libraries_asks_again_for_the_second_one_and_not_for_a_hidden_one(home):
    page = home(SECTIONS, there=(101,))
    page.tells(movies="5-1.5")
    assert page.time_comes("lm_home_fill")
    page.hides("cartoons").tells(movies="5-1.5", cartoons="2-2.5")
    assert not page.time_comes("lm_home_fill")
    page.hides().tells(movies="5-1.5", cartoons="2-2.5")
    assert page.time_comes("lm_home_fill") and not page.time_comes("lm_home_fill")


@pytest.mark.parametrize("hidden, asks", [((), [102, 103, 106]), (("cartoons",), [103, 106]), (("movies",), [102, 106]), (("shows",), [102, 103]), (("cartoons", "movies", "shows"), [])])
def test_with_nothing_stored_a_hidden_library_is_not_asked_for(home, hidden, asks):
    page = home(there=(101,), hidden=hidden).tells(cartoons="5-1.5", movies="5-1.5", shows="5-1.5")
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
    assert page.looks() == str(gone)
    page.has(*left).at = ""
    assert page.looks() == place


NONE_LEFT = ("", "none", "", "", "")
OTHER = ("", "radio", "", "none", "")


@pytest.mark.parametrize("places, hidden, row, left, place", [
    pytest.param(AS_EVER, ("movies",), 103, (102, 104, 106), "102", id="its library is hidden"),
    pytest.param(AS_EVER, ("movies",), 103, (101, 102, 106), "101", id="its library is hidden, there is something to continue"),
    pytest.param(AS_EVER, ("movies",), 103, (), "141", id="its library is hidden and nothing else is there"),
    pytest.param(AS_EVER, AS_EVER, 103, (), "141", id="every library is hidden"),
    pytest.param(AS_EVER, ("music",), 104, (106,), "106", id="the albums are hidden"),
    pytest.param(NONE_LEFT, (), 103, (102, 106), "102", id="nothing stands in its place any more"),
    pytest.param(OTHER, ("radio",), 103, (102, 106), "102", id="a hidden library stands in its place now"),
    pytest.param(OTHER, (), 103, (102, 106), "102", id="a library without titles stands in its place now"),
    pytest.param(SECTIONS, ("movies", "cartoons"), 102, (103, 104), "103", id="both libraries of its row are hidden"),
    pytest.param(AS_EVER, (), 103, (106,), "106", id="its last title has gone"),
    pytest.param(AS_EVER, (), 101, (104,), "104", id="nothing is left to continue"),
])
@pytest.mark.parametrize("another_window", [None, "title"])
def test_home_that_opens_without_the_row_it_was_left_on_gives_the_focus_to_what_is_left(home, places, hidden, row, left, place, another_window):
    page = home(places, there=left, hidden=hidden, **({"lm.row": another_window} if another_window else {"lm.row": str(row)}))
    page.properties.pop("lm.continue.listed")
    page.comes_back_to(row)
    assert page.at == "", "Kodi leaves the focus nowhere"
    assert page.looks() == "", "Home has just opened, and nothing is known of its rows"
    page.properties["lm.continue.listed"] = "1"
    assert page.looks() == place


@pytest.mark.parametrize("hidden, chip", [((), "112"), (("movies",), "111"), (AS_EVER, "116")])
def test_home_that_was_left_on_a_library_of_the_header_has_the_focus_there_when_that_library_is_hidden(home, hidden, chip):
    page = home(hidden=hidden, **{"lm.home.row": "110", "lm.home.opened": "1"})
    page.at = "" if hidden else "112"
    page.run([(way.get("condition"), way.text) for way in page.root.findall("onload")])
    assert page.at == chip


def test_a_row_that_still_loads_or_is_there_keeps_the_focus_as_home_opens_again(home):
    page = home(there=(101, 102))
    page.facts.add("Container(103).IsUpdating")
    assert page.comes_back_to(103).looks() == "103"
    page.at = ""
    assert page.looks() == "", "the pointer stands beside a row that still loads"
    assert page.has(101, 102, 103).looks() == "", "the pointer stands between two cards"


def test_home_that_opens_for_the_first_time_keeps_the_focus_in_the_header_until_its_place_is_known(home):
    page = home(there=(102,), hidden=("movies",), **{"lm.home.row": "103", "lm.row": "103"})
    page.focus("5291")
    assert page.at == "5291" and "lm.home.row" not in page.properties
    page.properties.pop("lm.continue.listed")
    assert page.looks() == "5291"
    page.at = ""
    page.properties["lm.continue.listed"] = "1"
    assert page.looks() == "", "Home was not left on any row"


@pytest.mark.parametrize("at", ["112", "116", "102", "9001"])
def test_a_viewer_who_has_moved_or_opened_the_menu_keeps_the_focus(home, at):
    page = home(there=(101, 102), hidden=("cartoons",) if at == "116" else ("movies",)).comes_back_to(103)
    page.at = at
    assert page.look().at == at and "lm_home_lost" not in page.runs
    assert page.looks() == at


def test_a_dialog_over_home_keeps_the_focus_and_home_gets_it_afterwards(home):
    dialog = "System.HasActiveModalDialog"
    page = home(there=(102,), hidden=("movies",)).comes_back_to(103)
    page.facts.add(dialog)
    assert page.looks() == "", "Kodi would look for the row in the dialog"
    page.facts.discard(dialog)
    page.look()
    assert page.at == "" and "lm_home_lost" in page.runs
    page.facts.add(dialog)
    assert page.looks() == "", "it opened just before the focus moved"
    page.facts.discard(dialog)
    assert page.looks() == "102"


def test_another_window_keeps_the_focus_when_a_library_is_hidden_there(home):
    page = home(there=(102,), hidden=("movies",)).comes_back_to(103)
    page.facts.discard("Window.IsActive(home)")
    assert page.look().at == "" and "lm_home_lost" not in page.runs
    assert page.looks() == ""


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
