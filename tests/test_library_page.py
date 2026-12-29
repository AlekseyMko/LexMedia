"""The page of a library goes by the kind and the rule of the library on screen, whichever it is: a built-in one or one of the viewer's own."""
import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
from builder.areas import library
from kodi_walk import Walk
from lexmedia import libraries
from lexmedia.library import LIBRARIES, fragment
from lexmedia.libraries import SLOTS
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_next_episode import window
from test_ready_signal import built_timers

PAGE, SHEET = "Custom_1140_LexMediaLibrary.xml", "Custom_1142_LexMediaSheet.xml"
STRING = r"Skin\.String\((\w+)\)"
FULL = "Integer.IsGreater(Container(50).NumItems,0)"
KIDS, ANIME = ("movies", "tags", "Kids"), ("shows", "folders", "/anime/")
SORTS = [field for field, _ in library.SORTS]
EVERY_SHOW = '{"field":"title","operator":"isnot","value":["-"]}'
NO_CARTOONS = '{"field":"tag","operator":"isnot","value":["Cartoons"]}'
BEGUN = '{"field":"inprogress","operator":"true","value":[""]}'
FILTER = fragment({"genre": ["Drama"]})


def made(*own, off=()):
    state = libraries.from_settings("", off)
    for one in own:
        state = libraries.add(*one, state)
    return state


@lru_cache(maxsize=None)
def as_it_opens(built, file, density):
    return window(built, file, lambda condition: f"lm_density_{density}" in condition or "lm_density" not in condition)


class Page(Walk):
    """The page, or its sheet, with the strings that the helper prints for a list of libraries. It is read once, so another library comes into the open window."""

    def __init__(self, built, state, library="", tab="", file=PAGE, folders=None, facts=(FULL,), **strings):
        said = {**libraries.printed(state, folders or {}), "library": library, "library_tab": tab, **strings}
        super().__init__(built, file, {f"Skin.String({name})": text for name, text in said.items()}, ("Window.IsActive(1140)", *facts))

    def read(self, built, file, rows):
        return as_it_opens(built, file, 1)

    def value(self, text):
        def filled(found, value):
            return f"{found[2] or ''}{value}{found[3] or ''}" if value else ""
        text = re.sub(r"\$VAR\[(\w+)\]", lambda found: self.value(self.variable(found[1])), text)
        for told, name in ((STRING, "Skin.String({})"), (r"Window\(home\)\.Property\(([\w.]+)\)", "{}")):
            text = re.sub(rf"\$(?:ESC)?INFO\[{told}(?:,([^\],]*)(?:,([^\],]*))?)?\]", lambda found: filled(found, self.properties.get(name.format(found[1]), "")), text)
        return super().value(text)

    def fact(self, fact):
        if found := re.fullmatch(rf"String\.IsEqual\({STRING},{STRING}\)", fact):
            return self.string(found[1]) == self.string(found[2])
        return super().fact(fact)

    def do(self, texts):
        strings = [found for text in texts if (found := re.fullmatch(r"Skin\.SetString\((\w+),(.*)\)", self.value(text)))]
        self.properties.update({f"Skin.String({found[1]})": found[2] for found in strings})
        super().do([text for text in texts if not text.startswith("Skin.SetString(")])

    def string(self, name):
        return self.properties.get(f"Skin.String({name})", "")

    def says(self, variable):
        return unquote(self.value(f"$VAR[{variable}]"))

    def opens(self):
        self.run([(way.get("condition"), way.text) for way in self.root.findall("onload")])
        return self

    def rows(self):
        """{row: (its name, the address it asks)} of the tab For you."""
        found = {}
        for number in ("121", "122"):
            one = self.one(number)
            around = self.parents[one]
            found[number] = (self.value(around.find("control[@type='label']").findtext("label")), unquote(self.value(one.findtext("content"))))
        return found


def asks(kind, *rules, node="titles/?", of=None):
    return f'videodb://{kind}/{node}xsp={{"rules":{{"and":[{",".join(rules)}]}},"type":"{of or kind}"}}'


def rule_of(name, state, folders=None):
    return unquote(libraries.printed(state, folders or {})[f"rule_{name}"])


# the addresses

@pytest.mark.parametrize("name, kind, rule", [("", "movies", NO_CARTOONS), ("movies", "movies", NO_CARTOONS), ("cartoons", "movies", NO_CARTOONS.replace("isnot", "is")), ("shows", "tvshows", EVERY_SHOW)])
def test_a_built_in_library_asks_what_it_asked_before(skin_built, name, kind, rule):
    page = Page(skin_built, made(), name)
    assert page.says("LM_LibraryPath") == asks(kind, rule)
    page.properties[f"lm.where.{name or 'movies'}"] = FILTER
    assert page.says("LM_LibraryPath") == asks(kind, rule, unquote(FILTER)[1:])
    page.properties.update({"lm.lettered": "1", "lm.letter.B": "%7B%7D"})
    page.facts.add("String.IsEqual(Container(60).ListItem.Label,B)")
    assert page.says("LM_LibraryPath").endswith(f'&filter={{"rules":{{}},"type":"{kind}"}}')


def test_the_first_picture_after_an_installation_is_right_without_the_helper(skin_built):
    page = Page(skin_built, made(), "movies")
    page.properties = {}
    assert page.says("LM_LibraryPath") == asks("movies", NO_CARTOONS) and not page.holds("$EXP[lm_all_hidden]")
    page.properties = {"Skin.String(library)": "shows"}
    assert page.says("LM_LibraryPath") == asks("tvshows", EVERY_SHOW)
    assert page.opens().string("library") == "shows"


@pytest.mark.parametrize("name", ["", "cartoons", "own1"])
def test_the_tabs_of_a_library_of_films(skin_built, name):
    state = made(KIDS, ANIME)
    page, rule = Page(skin_built, state, name, "collections"), rule_of(name or "movies", state)
    assert page.says("LM_LibraryPath") == asks("movies", rule, node="sets/?")
    page.properties.update({"Skin.String(library_tab)": "", f"Skin.String(grouping_{name or 'movies'})": "seasons"})
    assert page.says("LM_LibraryPath") == asks("movies", rule) and page.says("LM_GroupingName") == "$LOCALIZE[31224]"
    page.properties["Skin.String(library_tab)"] = "folders"
    assert page.says("LM_LibraryPath") == f"plugin://script.lexmedia/folders?library={name or 'movies'}"


@pytest.mark.parametrize("name, folders", [("shows", {}), ("shows", {"shows": ["/tv/"]}), ("own2", {})])
def test_the_tabs_of_a_library_of_shows(skin_built, name, folders):
    for state in (made(KIDS, ANIME), made(KIDS)):
        if name == "own2" and "own2" not in state["own"]:
            continue
        rule, page = rule_of(name, state, folders), Page(skin_built, state, name, folders=folders)
        assert page.says("LM_LibraryPath") == asks("tvshows", rule or EVERY_SHOW)
        for how, node, of, text in (("seasons", "titles/-1/?", "tvshows", 31285), ("episodes", "titles/-1/-1/?", "episodes", 31286)):
            page.properties[f"Skin.String(grouping_{name})"] = how
            assert page.says("LM_LibraryPath") == (asks("tvshows", rule, node=node, of=of) if rule else f"videodb://tvshows/{node}")
            assert (page.says("LM_GroupingName"), page.says("LM_SortBy")) == (f"$LOCALIZE[{text}]", "none")
        page.properties["Skin.String(library_tab)"] = "folders"
        assert page.says("LM_LibraryPath") == f"plugin://script.lexmedia/folders?library={name}"
        page.properties["Skin.String(library_tab)"] = "collections"
        assert page.says("LM_LibraryPath") == "videodb://musicvideos/titles/?", "a show is in no collection"


def test_a_library_has_its_own_name_and_the_icon_of_its_kind(skin_built):
    state = made(KIDS, ANIME)
    said = {name: (page.says("LM_LibraryName"), page.says("LM_LibraryIcon")) for name in ("", "movies", "cartoons", "shows", "own1", "own2") for page in [Page(skin_built, state, name)]}
    film, tv = "lexmedia/icons/Movie.png", "lexmedia/icons/Tv.png"
    assert said == {"": ("$LOCALIZE[31956]", film), "movies": ("$LOCALIZE[31956]", film), "cartoons": ("$LOCALIZE[31951]", film), "shows": ("$LOCALIZE[31959]", tv), "own1": ("Kids", film), "own2": ("anime", tv)}


# For you

@pytest.mark.parametrize("name, kind, begun, new", [
    ("", "movies", 31260, 31954), ("cartoons", "movies", 31261, 31953), ("shows", "tvshows", 31262, 31955), ("own1", "movies", 31260, 31954), ("own2", "tvshows", 31262, 31955)])
@pytest.mark.parametrize("before", ["", "shows", "own1"])
def test_for_you_shows_the_library_that_was_picked_in_the_open_window(skin_built, name, kind, begun, new, before):
    state = made(KIDS, ANIME)
    page = Page(skin_built, state, before, "recommended")
    page.properties["Skin.String(library)"] = name
    rule = rule_of(name or "movies", state)
    assert page.rows() == {"121": (f"$LOCALIZE[{begun}]", asks(kind, rule, BEGUN)), "122": (f"$LOCALIZE[{new}]", asks(kind, rule))}


def test_there_is_one_pair_of_rows_for_every_library_whatever_window_condition_kodi_asks_as_it_opens(skin_built):
    uses = [one for one in ET.parse(skin_built / "xml" / PAGE).iter("include") if (one.get("content") or "").startswith("LM_Row_")]
    assert {one.findtext("param[@name='id']") for one in uses} == {"121", "122"}
    assert {one.get("condition") for one in uses} == {f"$EXP[lm_density_{density}]" for density in range(1, 6)}


def test_the_keys_go_through_the_two_rows(skin_built):
    rows = [f"Integer.IsGreater(Container({row}).NumItems,0)" for row in (121, 122)]
    page = Page(skin_built, made(KIDS), "own1", "recommended", facts=rows)
    page.focus("302")
    assert [page.key("ondown").at for _ in range(3)] == ["121", "122", "122"]
    assert [page.key("onup").at for _ in range(2)] == ["121", "302"]
    page.facts.update(("Player.HasAudio", "Player.HasMedia"))
    page.focus("122")
    assert page.key("ondown").at == "8000" and page.properties["lm.before.bar"] == "122"


# what each library remembers

ALL = ["", "cartoons", "shows", *SLOTS]


@pytest.mark.parametrize("name", ALL)
def test_every_library_has_its_sort_order_view_and_filter(skin_built, name):
    state = made(*[KIDS, ANIME] * 4)
    others = {f"{what}_{other}": value for other in ("movies", *ALL[1:]) if other != (name or "movies") for what, value in (("sort", "year"), ("order", "descending"), ("view", "list"))}
    page = Page(skin_built, state, name, **others)
    page.properties.update({f"lm.filters.{other}": "9" for other in ("movies", *ALL[1:]) if other != (name or "movies")})
    looks = ("LM_SortBy", "LM_SortName", "LM_SortOrder", "LM_FilterName")
    assert [page.says(look) for look in looks] == ["sorttitle", "$LOCALIZE[31210]", "ascending", "$LOCALIZE[31201]"]
    assert not any(page.holds(f"$EXP[{one}]") for one in ("lm_sorted", "lm_descending", "lm_library_list", "lm_filtered"))
    mine = name or "movies"
    page.properties.update({f"Skin.String(sort_{mine})": "rating", f"Skin.String(order_{mine})": "descending", f"Skin.String(view_{mine})": "list", f"lm.filters.{mine}": "2"})
    assert [page.says(look) for look in looks] == ["rating", "$LOCALIZE[31211]", "descending", "$LOCALIZE[31201] (2)"]
    assert all(page.holds(f"$EXP[{one}]") for one in ("lm_sorted", "lm_descending", "lm_library_list", "lm_filtered"))


@pytest.mark.parametrize("name", ALL)
def test_the_sheet_of_the_sorts_opens_on_the_one_in_use_and_ticks_it_alone(skin_built, name):
    for row, field in enumerate(SORTS, 731):
        page = Page(skin_built, made(*[KIDS, ANIME] * 4), name, file=SHEET, **{f"sort_{name or 'movies'}": field, "sort_own9": "year"})
        page.properties["lm.sheet"] = "sort"
        assert page.opens().at == str(row), field
        ticked = [number for number in range(731, 740) if any(page.holds(one.findtext("visible")) for one in page.parents[page.one(number)].findall("control[@type='image']")
                                                              if one.findtext("texture") == "lexmedia/icons/Check.png")]
        assert ticked == [row]


@pytest.mark.parametrize("name, rows", [("own1", ["741", "743", "744"]), ("own2", ["741", "745", "746", "743", "744"])])
def test_the_grouping_of_an_own_library_goes_by_its_kind(skin_built, name, rows):
    page = Page(skin_built, made(KIDS, ANIME), name, file=SHEET)
    page.properties["lm.sheet"] = "grouping"
    page.opens()
    down = [page.at, *(page.key("ondown").at for _ in rows[1:])]
    assert down == rows and [page.key("onup").at for _ in rows[1:]] == rows[-2::-1]


@pytest.mark.parametrize("on_screen, read, due", [("", "", True), ("", "movies", False), ("movies", "movies", False), ("", "shows", True), ("shows", "", True), ("shows", "shows", False), ("own3", "movies", True),
                                                  ("own3", "own2", True), ("own3", "own3", False)])
def test_the_genres_are_read_for_the_library_on_screen(skin_built, on_screen, read, due):
    timer = built_timers(skin_built)["lm_genres"]
    page = Page(skin_built, made(), on_screen, "genres")
    page.properties["lm.genre.library"] = read
    assert page.holds(timer.findtext("start")) == due and page.holds(timer.findtext("stop")) != due
    page.properties["Skin.String(library_tab)"] = ""
    assert not page.holds(timer.findtext("start"))


# the sheet of the libraries

def picker(skin_built, state, on_screen=""):
    page = Page(skin_built, state, on_screen, file=SHEET)
    page.properties["lm.sheet"] = "library"
    return page.opens()


def drawn(page, row):
    """(name, icon, whether it is ticked) of a row of the sheet."""
    pictures = [one for one in page.parents[page.one(row)].findall("control[@type='image']") if page.holds(one.findtext("visible"))]
    textures = [page.value(one.findtext("texture")) for one in pictures]
    return page.value(page.one(row).findtext("label")), textures[0].split("/")[-1], textures[1:] == ["lexmedia/icons/Check.png"]


NAMES = {"cartoons": ("$LOCALIZE[31951]", "Movie.png"), "movies": ("$LOCALIZE[31956]", "Movie.png"), "music": ("$LOCALIZE[31957]", "MusicNote.png"), "radio": ("$LOCALIZE[31958]", "Radio.png"),
         "shows": ("$LOCALIZE[31959]", "Tv.png")}
FULL_HOUSE = made(*[KIDS, ANIME] * 4)


@pytest.mark.parametrize("state", [made(), made(off=("hide_cartoons", "hide_music")), made(KIDS, ANIME), libraries.set_hidden("own1", made(KIDS, ANIME), True),
                                   libraries.move("shows", made(KIDS, ANIME), -1), FULL_HOUSE], ids=["usual", "hidden", "own", "own hidden", "moved", "all"])
def test_the_sheet_of_the_libraries_has_the_visible_ones_in_their_order(skin_built, state):
    shown = libraries.visible(state)
    for name in [name for name in shown if name not in ("music", "radio")]:
        page = picker(skin_built, state, "" if name == "movies" else name)
        rows = [str(row) for _, row in library.LIBRARY_ROWS if page.shown(page.one(row))]
        assert len(rows) == len(shown)
        named = {**NAMES, **{slot: (libraries.name_of(slot, state), "Movie.png" if libraries.kind(slot, state) == "movies" else "Tv.png") for slot in state["own"]}}
        assert [drawn(page, row) for row in rows] == [(*named[one], one == name) for one in shown]
        assert page.at == rows[shown.index(name)], "it opens on the library on screen"
        while page.at != rows[0]:
            before = page.at
            assert page.key("onup").at == rows[rows.index(before) - 1]
        assert [page.at, *(page.key("ondown").at for _ in rows[1:])] == rows and page.key("ondown").at == rows[-1] and not page.refused
        for row, one in zip(rows, shown):
            page.done.clear()
            page.click(row)
            assert [re.sub(r"\W", "|", text) for text in page.done] == ["Dialog|Close|1142|", f"NotifyAll|script|lexmedia|switch|{one}|"]


def test_a_long_sheet_of_libraries_scrolls(skin_built):
    page = picker(skin_built, FULL_HOUSE)
    around = page.one("700")
    pitch = float(page.one(f"{library.LIBRARY_ROWS[0][1]}0").findtext("height"))
    assert pitch * len(library.LIBRARY_ROWS) > float(around.findtext("height")) and around.findtext("scrolltime")
    assert float(around.findtext("top")) + float(around.findtext("height")) <= 1080


# a library that is gone

HIDE = ("hide_cartoons", "hide_movies", "hide_series")


@pytest.mark.parametrize("state, on_screen, opens", [
    (made(), "", ""), (made(), "shows", "shows"), (made(off=("hide_movies",)), "", "cartoons"), (made(off=("hide_movies",)), "cartoons", "cartoons"),
    (made(off=HIDE[:2]), "movies", "shows"), (made(off=("hide_series",)), "shows", "cartoons"), (made(KIDS), "own1", "own1"), (made(KIDS), "own2", "cartoons"),
    (libraries.set_hidden("own1", made(KIDS), True), "own1", "cartoons"), (made(KIDS, off=HIDE), "movies", "own1"), (made(off=HIDE), "shows", "shows"),
    (libraries.from_settings("3421", ("hide_series",)), "shows", "cartoons"), (libraries.from_settings("3421", HIDE[:2]), "", "shows")])
def test_the_window_opens_on_a_visible_library(skin_built, state, on_screen, opens):
    """The first of videos in the order, when the one on screen is hidden or deleted."""
    page = Page(skin_built, state, on_screen).opens()
    assert page.string("library") == opens
    assert [text for text in page.done if text.startswith("Skin.")] == []


@pytest.mark.parametrize("state, none", [(made(), False), (made(off=HIDE), True), (made(KIDS, off=HIDE), False), (libraries.set_hidden("own1", made(KIDS, off=HIDE), True), True),
                                         (made(off=(*HIDE, "hide_music", "hide_radio")), True), (libraries.from_settings("3421", HIDE[:2]), False)])
def test_the_page_says_so_when_every_library_of_videos_is_hidden(skin_built, state, none):
    page = Page(skin_built, state).opens()
    assert page.shown(page.one("5902")) == none and (page.at == "991") == none


# an empty library

NOTHING, NO_TAG, NO_FOLDER, ELSEWHERE, NO_GENRE = (f"$LOCALIZE[{number}]" for number in (31231, 31237, 31238, 31239, 31243))


@pytest.mark.parametrize("own, held, name, text", [
    ((("movies", "genres", "Animation"),), (), "own1", NO_GENRE), ((("shows", "genres", "Animation"),), ("own1",), "shows", ELSEWHERE),
    ((), ("shows",), "", NOTHING), ((), (), "shows", NOTHING), ((KIDS, ANIME), (), "own1", NO_TAG), ((KIDS, ANIME), (), "own2", NO_FOLDER), ((KIDS, ANIME), ("own1",), "", ELSEWHERE),
    ((KIDS, ANIME), ("own2",), "", NOTHING), ((KIDS, ANIME), ("own2",), "shows", ELSEWHERE), ((KIDS, ANIME), ("own1",), "shows", NOTHING), ((KIDS, ANIME), ("own1",), "cartoons", NOTHING),
    ((KIDS, ANIME), (), "movies", NOTHING)])
def test_an_empty_library_says_why(skin_built, own, held, name, text):
    page = Page(skin_built, made(*own), name, facts=())
    page.properties.update({f"lm.held.{one}": "3-1.5" for one in held})
    assert page.says("LM_EmptyText") == text and page.shown(page.one("992"))
    page.properties[f"lm.filters.{name or 'movies'}"] = "1"
    assert page.says("LM_EmptyText") == "$LOCALIZE[31232]" and not page.shown(page.one("992"))


# the helper

@pytest.fixture
def helper(home, monkeypatch):  # noqa: F811
    from lexmedia import area_library, area_music
    done = []
    monkeypatch.setattr(area_library, "opened", lambda name: done.append(("opened", name)))
    monkeypatch.setattr(area_library, "settle_on", lambda window, chip: done.append((window, chip)))
    monkeypatch.setattr(area_music.xbmc, "executebuiltin", lambda command, wait=False: done.append(command))
    return SimpleNamespace(library=area_library, commands={**area_library.COMMANDS, **area_music.COMMANDS}, done=done, patch=monkeypatch.setattr)


@pytest.mark.parametrize("name", LIBRARIES)
def test_a_library_of_videos_that_is_picked_comes_into_the_open_window(helper, name):
    helper.commands["switch"](name)
    assert helper.done == [("opened", name)]


@pytest.mark.parametrize("name, window, chip", [("music", "music", "511"), ("radio", "radiochannels", "521")])
def test_music_and_radio_have_windows_of_their_own(helper, name, window, chip):
    helper.commands["switch"](name)
    assert len(helper.done) == 2 and helper.done[0].startswith("ActivateWindow(") and helper.done[1] == (window, chip)


@pytest.mark.parametrize("name", LIBRARIES)
def test_the_grouping_is_noted_for_the_library_on_screen(helper, name):
    helper.patch(helper.library, "skin_string", {"library": name}.get)
    for how in ("seasons", "episodes", "titles", "folders"):
        helper.commands["grouping"](how)
    assert helper.done == [f"Skin.SetString(grouping_{name},seasons)", f"Skin.SetString(grouping_{name},episodes)", *[f"Skin.Reset(grouping_{name})"] * 2]


def test_the_filters_of_every_library_are_kept(tmp_path):
    from lexmedia.library import saved_filters
    kept = {name: {"genre": ["Drama"]} for name in LIBRARIES}
    assert saved_filters(json.dumps({**kept, "gone": {"genre": ["Drama"]}, "shows": 1})) == {name: one for name, one in kept.items() if name != "shows"}
