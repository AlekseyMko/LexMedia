"""The three dots at the end of the rows of stations and TV channels, and in the corner of the tiles of stations. They open the menu that Kodi has for the row."""
import json
import sys
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from kodi_walk import Walk, decided
from test_helper_python_3_8 import Properties
from test_kodi_skin_queue_edits import music_area  # noqa: F401 - a fixture
from test_page_header import number_of

FILE, SLOTS = "MyPVRChannels.xml", 8
RADIO, TV = "Window.IsActive(radiochannels)", "Window.IsActive(tvchannels)"
LISTS = {"radio": (RADIO, "51", 5440, "520"), "tv": (TV, "56", 5450, "541")}
TILES = 5460


@pytest.fixture(params=LISTS)
def rows(skin_built, request):
    """`opened(place, count, first)`: the list with the focus on the row in this place of the page, whose first row is number `first` of all."""
    window, number, dots, header = LISTS[request.param]

    def opened(place=0, count=200, first=1):
        facts = [window, "Integer.IsGreater(Container(51).NumItems,0)", f"Container({number}).Position({place})"]
        facts += [f"Integer.IsEqual(Container({number}).CurrentItem,1)"] * (first + place == 1)
        facts += [f"String.IsEqual(Container({number}).CurrentItem,Container({number}).NumItems)"] * (first + place == count)
        walk = Walk(skin_built, FILE, facts=facts)
        shown = walk.shown
        empty = {f"String.IsEmpty(Container({number}).ListItemPosition({slot}).Label)" for slot in range(SLOTS) if first + slot > count}
        walk.facts |= empty
        walk.shown = lambda one: one.get("id") == number if one.get("id") in ("50", "51") else shown(one)
        return walk.point(number)
    return opened, number, dots, header


@pytest.mark.parametrize("place", range(SLOTS))
def test_right_leads_to_the_dots_of_the_row_and_left_back(rows, place):
    opened, number, dots, _ = rows
    walk = opened(place, first=30)
    walk.key("onright")
    assert (walk.at, walk.done) == (str(dots + place), []), "Right opens nothing"
    walk.key("onright")
    assert walk.at == str(dots + place)
    walk.key("onleft")
    assert (walk.at, walk.done) == (number, [])


def test_the_dots_with_the_focus_keep_their_icon(rows):
    opened, _, dots, _ = rows
    walk = opened(2)
    lit = [one for one in walk.parents[walk.one(dots + 2)].iter("control") if one.findtext("texture") == "lexmedia/icons/MoreVert.png"]
    assert [walk.shown(one) for one in lit] == [False]
    walk.point(dots + 2)
    assert [walk.shown(one) for one in lit] == [True] and lit[0].find("texture").get("colordiffuse") == "$VAR[LM_FocusInk]"


def test_up_and_down_on_the_dots_go_to_the_row_before_and_after(rows):
    opened, number, dots, _ = rows
    for way, step in (("onup", -1), ("ondown", 1)):
        walk = opened(3, first=30).point(dots + 3)
        walk.key(way)
        assert (walk.at, walk.done) == (number, [f"Control.Move({number},{step})"])


def test_at_the_ends_of_the_list_the_dots_lead_where_the_row_does(rows):
    opened, number, dots, header = rows
    walk = opened(0, count=1).point(dots)
    walk.key("onup")
    assert (walk.at, walk.done) == (header, []) == (opened(0, count=1).key("onup").at, [])
    walk = opened(0, count=1).point(dots)
    walk.facts |= {"Player.HasMedia", "Player.HasAudio"}
    walk.key("ondown")
    assert (walk.at, walk.properties["lm.before.bar"], walk.done) == ("8000", number, [])


def test_back_on_the_dots_leads_to_the_row(rows):
    opened, number, dots, _ = rows
    walk = opened(2).point(dots + 2)
    walk.key("onback")
    assert (walk.at, walk.done) == (number, [])


@pytest.mark.parametrize("pressed", [0, 5])
def test_a_press_on_the_dots_opens_the_menu_of_their_row_and_plays_nothing(rows, pressed):
    opened, number, dots, _ = rows
    walk = opened(2, first=30)
    asked = [way.text for way in walk.one(dots + pressed).findall("onclick") if way.text != "noop"]
    assert asked == [f"SetFocus({number},{pressed})", "Action(ContextMenu)"], "Kodi counts the row from the first one that shows"
    walk.click(dots + pressed)
    assert (walk.at, walk.done) == (number, ["Action(ContextMenu)"])


@pytest.mark.parametrize("count", [0, 1, 3, 8, 200])
def test_only_rows_that_are_there_have_dots(rows, count):
    opened, _, dots, _ = rows
    walk = opened(count=count)
    assert [walk.can_focus(walk.one(dots + slot)) for slot in range(SLOTS)] == [slot < count for slot in range(SLOTS)]


def test_the_way_out_that_kodi_shows_without_channels_has_no_dots(rows):
    opened, number, dots, _ = rows
    walk = opened(count=1)
    walk.facts.add(f"String.IsEqual(Container({number}).ListItemPosition(0).Label,..)")
    walk.key("onright")
    assert (walk.at, walk.done) == (number, [])


def placed(one):
    return [number_of(one, side) for side in ("left", "top", "width", "height")]


def test_the_dots_lie_over_those_that_every_row_draws(rows):
    opened, number, dots, _ = rows
    walk = opened()
    left, top, width, height = placed(walk.one(number))
    assert height == SLOTS * 82
    for layout in (*walk.one(number).findall("itemlayout"), *walk.one(number).findall("focusedlayout")):
        drawn, = (one for one in layout.iter("control") if one.findtext("texture") == "lexmedia/icons/MoreVert.png")
        assert drawn.findtext("visible") == "!ListItem.IsParentFolder" and placed(drawn) == [width - 48, 27, 24, 24]
        for slot in range(SLOTS):
            around = walk.parents[walk.one(dots + slot)]
            assert [a + b for a, b in zip(placed(around), placed(walk.parents[around]))] == [left + width - 60, top + 82 * slot + 15, 48, 48]
            icon = next(one for one in around.iter("control") if one.findtext("texture") == "lexmedia/icons/MoreVert.png")
            assert placed(icon) == [12, 12, 24, 24]


def test_no_text_and_no_bars_reach_the_dots(rows):
    opened, number, _, _ = rows
    walk = opened()
    for layout in (*walk.one(number).findall("itemlayout"), *walk.one(number).findall("focusedlayout")):
        parents = {child: parent for parent in layout.iter() for child in parent}
        for plays in (False, True):
            ends = {}
            for one in layout.iter("control"):
                around = [one]
                while parents[around[-1]] is not layout:
                    around.append(parents[around[-1]])
                if one.get("type") in ("label", "progress") and all(decided(each.findtext("visible"), {"true", "ListItem.HasEpg", *["ListItem.IsPlaying"] * plays}.__contains__) for each in around):
                    ends[one.get("type")] = max(ends.get(one.get("type"), 0), number_of(one, "left") + number_of(one, "width"))
            assert max(ends.values()) <= 544 - 60 and ends["label"] == (440 if plays else 476)
        bars, = (one for one in layout.iter("control") if one.get("type") == "group" and one.findtext("visible") == "ListItem.IsPlaying" and number_of(one, "left") > 400)
        assert number_of(bars, "left") == 454, "after the text of the row that plays and before its dots"


# the tiles


@pytest.fixture(params=range(1, 6))
def tiles(skin_built, request, monkeypatch):
    """The page of the stations as tiles in one of the five sizes."""
    from builder import layout
    density = request.param
    walk = Walk(skin_built, FILE, {"Skin.String(density)": str(density)}, [RADIO])
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot()
    return walk, root.find(f"include[@name='LM_StationTileDots_{density}']"), density, layout


def test_every_tile_of_the_screen_has_dots_over_the_drawn_ones(skin_built, tiles):
    _, dots, density, layout = tiles
    width, height = layout.size("square", density)
    step, columns = height + 82, int((1280 - 72) // (width + 16))
    rows = layout.rows_seen(52, step)
    found = {one.findtext("param[@name='id']"): one for one in dots.iter("include") if one.get("content") == "LM_RoundButton"}
    assert list(found) == [str(TILES + slot) for slot in range(rows * columns)]
    for slot, one in enumerate(found.values()):
        row, column = divmod(slot, columns)
        said = {param.get("name"): param.text for param in one.findall("param")}
        assert float(said["left"]) / 1.5 == pytest.approx(72 + 16 + column * (width + 16) + 8, abs=.01)
        assert float(said["top"]) / 1.5 == pytest.approx(52 + 16 + row * step + 8, abs=.01)
        assert said["click"] == f"NotifyAll(script.lexmedia,station_menu|{slot})"
        assert {said[way] for way in ("prev", "next", "up", "down")} == {"50"}, "only the pointer and a finger come here"
        assert f"ListItemPosition({slot}).Label" in said["visible"] and "!Container(50).Scrolling" in said["visible"]


def test_a_click_on_the_dots_of_a_tile_reaches_them_and_not_the_tile(tiles):
    walk, *_ = tiles
    for slot in (0, 2):
        assert walk.click(TILES + slot).done == [f"NotifyAll(script.lexmedia,station_menu|{slot})"]
        walk.done.clear()
        assert walk.key("onback").at == "50"
    walk.facts.add("String.IsEqual(Container(50).ListItemPosition(0).Label,..)")
    assert not walk.can_focus(walk.one(TILES)) and walk.can_focus(walk.one(TILES + 1)), "the way up has no menu"


def test_the_dots_of_the_tiles_go_with_the_last_row(skin_built, tiles):
    _, dots, density, _ = tiles
    grid = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot().find(f"include[@name='LM_MusicGrid_{density}']/definition")
    slide = grid.find("animation[@effect='slide']")
    own = dots.find("control/animation[@effect='slide']")
    assert (own.get("end"), own.get("condition")) == (slide.get("end"), slide.get("condition").replace("$PARAM[id]", "50"))
    assert dots.find("control/include[@content='LM_PlayerScroll']/param[@name='when']").text == grid.find("include[@content='LM_PlayerScroll']/param[@name='when']").text.replace("$PARAM[id]", "50")


def test_only_the_tiles_of_stations_draw_dots(skin_built):
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot()
    for density in range(1, 6):
        grid = root.find(f"include[@name='LM_MusicGrid_{density}']")
        assert grid.findtext("param[@name='dots']") == "false"
        assert root.find(f"include[@name='LM_StationsView_{density}']/control/include/param[@name='dots']").text == "true"
        assert root.find(f"include[@name='LM_AlbumsView_{density}']/control/include/param[@name='dots']") is None
        for layout in ("itemlayout", "focusedlayout"):
            assert len([one for one in grid.find(f"definition/{layout}").iter("control") if one.findtext("visible") == "$PARAM[dots] + !ListItem.IsParentFolder"]) == 1


def test_right_in_the_tiles_stays_with_the_tiles(skin_built):
    walk = Walk(skin_built, FILE, facts=[RADIO])
    panels = [one for one in walk.root.iter("control") if one.get("id") == "50"]
    assert panels and {one.findtext("onright") for one in panels} == {"noop"}


@pytest.mark.parametrize("current, position, slot, wanted", [(1, 0, 0, 0), (1, 0, 5, 5), (17, 4, 0, 12), (17, 4, 7, 19)])
def test_the_dots_of_a_tile_open_the_menu_of_that_tile(music_area, monkeypatch, current, position, slot, wanted):  # noqa: F811
    area, _ = music_area
    labels, done = {"Container(50).CurrentItem": str(current), "Container(50).Position": str(position)}, []
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: True)
    monkeypatch.setattr(area.xbmc, "executebuiltin", done.append)
    area.COMMANDS["station_menu"](str(slot))
    assert done == [f"SetFocus(50,{wanted},absolute)", "Action(ContextMenu)"]


def test_a_late_press_on_a_tile_does_nothing_elsewhere(music_area, monkeypatch):  # noqa: F811
    area, _ = music_area
    done = []
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", done.append)
    area.COMMANDS["station_menu"]("2")
    assert done == []


# the row of the menu that opens the page of a station


@pytest.fixture
def item(skin_built):
    root = ET.parse(skin_built.parent / "script.lexmedia/addon.xml").getroot()
    return root.find("extension[@point='kodi.context.item']/menu[@id='kodi.core.main']/item")


OLD = "!String.IsEmpty(Skin.String(station_songs))"


@pytest.mark.parametrize("window, radio, stations, old, there", [
    (RADIO, "", "", False, False), (RADIO, "1", "", False, True), (RADIO, "", "1", False, True), (RADIO, "", "", True, True),
    (TV, "1", "1", True, False), (None, "1", "1", True, False)])
def test_the_menu_has_the_page_of_a_station_only_for_who_records(skin_built, item, window, radio, stations, old, there):
    """window None: the page of the stations of another skin, which says nothing of itself."""
    said = {"Window(home).Property(lm.folders.radio)": radio, "Window(home).Property(lm.folders.stations)": stations}
    marks = {}
    if window:
        walk = Walk(skin_built, FILE, facts=[window, *([OLD] if old else [])])
        walk.fact = lambda fact, asked=walk.fact: not old if fact == "String.IsEmpty(Skin.String(station_songs))" else asked(fact)
        for way in walk.root.findall("onload"):
            if walk.holds(way.get("condition")) and way.text.startswith("SetProperty("):
                name, value, where = way.text[len("SetProperty("):-1].split(",")
                marks[f"Window({where}).Property({name})"] = value

    def fact(text):
        kind, _, inside = text.partition("(")
        name, _, value = inside[:-1].partition("),") if kind == "String.IsEqual" else (inside[:-1], "", "")
        now = {**said, **marks}.get(name + ")" * (kind == "String.IsEqual"), "")
        return now == value if kind == "String.IsEqual" else not now
    assert decided(item.findtext("visible"), fact) is there


def test_the_condition_of_the_row_names_no_setting_of_a_skin(item):
    """Kodi reads it once and keeps the number that the setting has in the skin of that moment."""
    assert "Skin." not in item.findtext("visible")


def test_the_page_takes_its_mark_along(skin_built):
    walk = Walk(skin_built, FILE, facts=[RADIO])
    assert "ClearProperty(lm.stations,radiochannels)" in [way.text for way in walk.root.findall("onunload")]


@pytest.mark.parametrize("name", ["Jazz", 'Rock & Pop 100%, "live" | (1)'])
def test_the_row_opens_the_page_of_the_station_whose_menu_it_was(item, music_area, monkeypatch, skin_built, name):  # noqa: F811
    """The pointer may be over another station by the time the helper gets to it."""
    area, _ = music_area
    home, done, opened = Properties(), [], []
    script = skin_built.parent / "script.lexmedia" / item.get("library")
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(executebuiltin=done.append))
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda number: home if number == 10000 else None))
    monkeypatch.setattr(sys, "listitem", SimpleNamespace(getLabel=lambda: name), raising=False)
    exec(compile(script.read_text(), str(script), "exec"), {})  # noqa: S102 - our own file, as Kodi runs it
    assert done == ["NotifyAll(script.lexmedia,music_about)"]
    monkeypatch.setattr(area.kodi, "home", lambda: home)
    monkeypatch.setattr(area, "label", lambda asked: "Another station" if "ListItem" in asked else home.getProperty(asked[len("Window(home).Property("):-1]))
    monkeypatch.setattr(area, "open_station", opened.append)
    area.COMMANDS["music_about"]()
    area.COMMANDS["music_about"]()
    assert opened == [name], "once for each press"


def test_kodi_finds_the_word_of_the_row(item, skin_built):
    number, words = item.findtext("label"), {}
    for folder in ("en_gb", "ru_ru", "de_de"):
        text = (skin_built.parent / f"script.lexmedia/resources/language/resource.language.{folder}/strings.po").read_text()
        assert 'msgid ""\nmsgstr ""\n' in text, "without a head Kodi reads nothing"
        _, _, entry = text.partition(f'msgctxt "#{number}"\n')
        words[folder] = [line.partition(" ")[2].strip('"') for line in entry.splitlines()[:2]]
    assert words["en_gb"] == ["Station page", ""] and words["ru_ru"] == ["Station page", "Страница станции"]
    assert words["de_de"][1]


@pytest.mark.parametrize("kept, said", [(None, ""), ({}, ""), ({"Jazz": "/songs/Jazz/"}, "1"), ([], ""), ("broken", "")])
def test_the_helper_tells_whether_a_station_has_a_folder_of_its_own(monkeypatch, tmp_path, kept, said):
    from lexmedia import library_folders
    monkeypatch.setattr(library_folders, "profile", lambda: tmp_path / "library-folders.json")
    if kept is not None:
        (tmp_path / "stations.json").write_text("{" if kept == "broken" else json.dumps(kept))
    told = {}
    library_folders.publish(told.__setitem__)
    assert told == {"lm.folders.radio": "", "lm.folders.stations": said}


def test_a_folder_chosen_for_a_station_is_told_at_once(music_area, monkeypatch):  # noqa: F811
    area, _ = music_area
    told = []
    monkeypatch.setattr(area.library_folders, "publish", lambda put: told.append(area.station_overrides()))
    monkeypatch.setattr(area, "browse", lambda *_: "/songs/Jazz")
    monkeypatch.setattr(area, "station_page", lambda name: "/songs/Jazz/")
    monkeypatch.setattr(area.music, "songs_folder", lambda *_: "")
    monkeypatch.setattr(area, "station_roots", lambda: ())
    area.choose_station_folder("Jazz")
    area.forget_station_folder("Jazz")
    assert told == [{"Jazz": "/songs/Jazz/"}, {}]
