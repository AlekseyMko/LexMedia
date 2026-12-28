"""Lists longer than a page: nothing is lost on the way, and Play and Shuffle take all of it."""
import xml.etree.ElementTree as ET
from collections import Counter
from types import SimpleNamespace

import pytest
from drawn_tree import stamp
from test_home_focus_after_menu import value
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds

LONG = 1203
PLAYLIST = "special://profile/playlists/video/long.m3u"


def film(number):
    return {"file": f"/films/{number}.mkv", "title": f"Film {number}", "type": "movie", "id": number, "filetype": "file"}


@pytest.fixture
def playlist(area, monkeypatch):
    """The page of a playlist with `area.long` items, as Kodi reads it from its file."""
    module, props = area.module, area.props
    area.long, area.started = LONG, []
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"files": [film(number) for number in range(area.long)]} if params["directory"] == PLAYLIST else {})
    monkeypatch.setattr(module, "once", lambda act: act())
    monkeypatch.setattr(module, "start_playlist", lambda files, music, at=0, shuffled=False: area.started.append((files, at, shuffled)))
    monkeypatch.setattr(module, "PLAYLIST_READ", ("", [], []))
    props["pl.file"] = PLAYLIST
    return area


@pytest.mark.parametrize("length", [1, 500, LONG])
def test_play_and_shuffle_take_the_whole_playlist(playlist, length):
    playlist.long = length
    playlist.module.playlist_read_rows()
    whole = [film(number)["file"] for number in range(length)]
    playlist.module.COMMANDS["playlist_play"]()
    playlist.module.COMMANDS["playlist_shuffle"]()
    assert playlist.started == [(whole, 0, False), (whole, 0, True)]


def names(area, name):
    out = []
    while area.props.get(f"{name}.{len(out)}.name"):
        out.append(area.props[f"{name}.{len(out)}.name"])
    return out


def walk(area, name, press):
    """The names of every page on the way to the last one and back, by OK on "Load more" and on "Back". The focus goes on with the first new
    row, and back to "Load more"."""
    pages = [names(area, name)]
    while pages[-1][-1] == "Load more":
        press(len(pages[-1]) - 1)
        pages.append(names(area, name))
        assert area.builtins[-1].endswith(",1,absolute)")
    for page in reversed(pages[:-1]):
        assert names(area, name)[0] == "Back"
        press(0)
        assert names(area, name) == page and area.builtins[-1].endswith(f",{len(page) - 1},absolute)")
    return pages


def without_steps(page):
    return [name for name in page if name not in ("Load more", "Back")]


@pytest.mark.parametrize("length, pages", [(500, 1), (501, 2), (LONG, 3)])
def test_a_playlist_shows_all_of_its_items_page_by_page(playlist, monkeypatch, length, pages):
    playlist.long = length
    monkeypatch.setattr(playlist.module.xbmc, "getCondVisibility", lambda condition: True)
    playlist.module.playlist_read_rows()
    found = walk(playlist, "pl", lambda row: playlist.module.COMMANDS["playlist_play"](str(row)))
    assert len(found) == pages and sum(map(without_steps, found), []) == [f"Film {number}" for number in range(length)]
    assert not playlist.started


def step(page):
    return {"name": "step", "turn": page}


ROW = {"name": "Film"}


@pytest.mark.parametrize("onward, rows, focus, taken", [
    pytest.param(True, [step(1), ROW, ROW], 1, "String.IsEqual(Container(55).ListItemAbsolute(0).Property(turn),1)", id="the next page"),
    pytest.param(False, [ROW, ROW, step(2)], 2, "String.IsEqual(Container(55).ListItemAbsolute(2).Property(turn),2)", id="the page before"),
    pytest.param(True, [ROW, ROW], 1, "String.IsEmpty(Container(55).ListItemAbsolute(0).Property(turn))", id="there is no next page any more"),
    pytest.param(True, [ROW], 0, "String.IsEmpty(Container(55).ListItemAbsolute(0).Property(turn))", id="one item is left"),
    pytest.param(False, [ROW, ROW], 1, "String.IsEmpty(Container(55).ListItemAbsolute(1).Property(turn))", id="the page before is the last one now"),
    pytest.param(True, [], None, None, id="nothing is left"),
])
def test_the_focus_after_a_step_is_on_a_row_that_is_there(area, monkeypatch, onward, rows, focus, taken):
    """The list may have become shorter since its steps were written."""
    asked = []
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: asked.append(condition) or True)
    area.module.focus_after_step(55, rows, onward)
    assert area.builtins == ([] if focus is None else [f"SetFocus(55,{focus},absolute)"])
    assert asked[:1] == ([taken] if taken else [])


HAS_FOCUS = "Control.HasFocus(55)"


@pytest.mark.parametrize("true", [
    pytest.param(lambda condition: condition == HAS_FOCUS, id="Kodi has not taken the rows"),
    pytest.param(lambda condition: condition != HAS_FOCUS, id="the viewer has gone elsewhere"),
])
def test_a_step_gives_no_focus_too_early_and_takes_none_from_elsewhere(area, monkeypatch, true):
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", true)
    area.module.focus_after_step(55, [step(1), ROW, ROW], True)
    assert not area.builtins


@pytest.fixture
def two_playlists(playlist, monkeypatch):
    """A long playlist and a short one, both on the page of the playlists."""
    module, short = playlist.module, [film(number) for number in (9001, 9002)]
    call = module.kodi.call
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"files": short} if params["directory"].endswith("short.m3u") else call(method, params))
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: True)
    playlist.props.update({"plist.0.name": "Long", "plist.0.file": "long.m3u", "plist.1.name": "Short", "plist.1.file": "short.m3u"})
    playlist.open = lambda at: module.COMMANDS["playlist_open"](str(at))
    playlist.short = [item["file"] for item in short]
    return playlist


def test_a_playlist_is_read_when_it_opens_and_not_for_every_page_of_it(two_playlists, monkeypatch):
    module, read = two_playlists.module, []
    call = module.kodi.call
    monkeypatch.setattr(module.kodi, "call", lambda method, params: read.append(params["directory"]) or call(method, params))
    two_playlists.open(0)
    walk(two_playlists, "pl", lambda row: module.COMMANDS["playlist_play"](str(row)))
    module.COMMANDS["playlist_shuffle"]()
    assert read == [PLAYLIST]
    two_playlists.open(1)
    two_playlists.open(0)
    assert len(read) == 3, "it may have changed meanwhile"
    module.playlist_reload_edit(None)
    assert len(read) == 4, "it was edited"


@pytest.mark.parametrize("command, shuffled", [("playlist_play", False), ("playlist_shuffle", True)])
def test_play_takes_the_playlist_that_is_open_and_not_the_one_before(two_playlists, command, shuffled):
    two_playlists.open(0)
    two_playlists.open(1)
    two_playlists.module.COMMANDS[command]()
    two_playlists.open(0)
    two_playlists.module.COMMANDS[command]()
    whole = [film(number)["file"] for number in range(LONG)]
    assert two_playlists.started == [(two_playlists.short, 0, shuffled), (whole, 0, shuffled)]


def test_play_does_not_take_the_files_of_another_playlist_than_the_named_one(two_playlists):
    """The page may name another playlist before its files are read."""
    two_playlists.open(0)
    two_playlists.props["pl.file"] = PLAYLIST.replace("long", "short")
    two_playlists.module.COMMANDS["playlist_play"]()
    assert two_playlists.started == [(two_playlists.short, 0, False)]


def test_a_playlist_opens_on_its_first_page(two_playlists):
    two_playlists.open(0)
    first = names(two_playlists, "pl")
    two_playlists.module.COMMANDS["playlist_play"]("500")
    assert names(two_playlists, "pl") != first
    two_playlists.open(0)
    assert names(two_playlists, "pl") == first


def test_ok_on_a_later_page_of_a_playlist_plays_that_item(playlist, monkeypatch):
    monkeypatch.setattr(playlist.module.xbmc, "getCondVisibility", lambda condition: True)
    playlist.module.playlist_read_rows()
    play = playlist.module.COMMANDS["playlist_play"]
    play("500")
    row = names(playlist, "pl").index("Film 700")
    play(str(row))
    play()
    assert [(len(files), at) for files, at, _ in playlist.started] == [(LONG, 700), (LONG, 0)]


@pytest.fixture
def folders(area, monkeypatch):
    """The folder view with one folder of `area.long` films and another one after it."""
    module = area.module
    area.long = LONG
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: True)
    monkeypatch.setattr(module, "once", lambda act: act())
    monkeypatch.setattr(module, "current_library", lambda: "movies")
    roots = [{"label": name, "file": f"/{name}/", "filetype": "directory"} for name in ("films", "more")]
    monkeypatch.setattr(module, "TREES", {"movies": {"expanded": set(), "loading": set(), "rows": [], "indexed": set(), "children": {module.VIDEO_ROOT: roots}}})
    monkeypatch.setattr(module, "read_folder", lambda path: [{"label": f"Film {number}", "file": f"/films/{number}.mkv", "filetype": "file"} for number in range(area.long)])
    monkeypatch.setattr(module, "scoped_folder", lambda entries, indexed: entries)
    monkeypatch.setitem(module.DRAWN, "tree", module.DrawnRows("tree"))
    area.labels = {}
    monkeypatch.setattr(module.xbmc, "getInfoLabel", lambda label: stamp(label, "tree", area.props) or area.labels.get(label, ""), raising=False)
    module.write_tree("movies")
    return area


def test_the_folder_view_shows_all_rows_page_by_page(folders):
    ok = folders.module.COMMANDS["tree_ok"]
    ok("0")
    found = walk(folders, "tree", lambda row: ok(str(row)))
    assert sum(map(without_steps, found), []) == ["films", *(f"Film {number}" for number in range(LONG)), "more"]
    assert len(found) == 5
    ok("0")
    assert names(folders, "tree") == ["films", "more"], "a folder that closes on the first page"


def test_the_folder_view_opens_on_its_first_page(folders, monkeypatch):
    module = folders.module
    sources = [{"label": f"Folder {number}", "file": f"/{number}/", "filetype": "directory"} for number in range(400)]
    monkeypatch.setattr(module, "source_paths", lambda name: [])
    monkeypatch.setattr(module, "video_sources", lambda indexed: sources)
    module.COMMANDS["tree"]()
    module.COMMANDS["tree_ok"]("300")
    assert names(folders, "tree")[:2] == ["Back", "Folder 300"]
    module.COMMANDS["tree"]()
    assert names(folders, "tree")[0] == "Folder 0"


def test_ok_and_the_menu_on_a_later_page_of_the_folder_view_mean_the_row_that_is_seen(folders, monkeypatch):
    module = folders.module
    ok = module.COMMANDS["tree_ok"]
    ok("0")
    ok("300")
    row = names(folders, "tree").index("Film 400")
    ok(str(row))
    assert folders.builtins[-1] == 'PlayMedia("/films/400.mkv")'
    asked = []
    monkeypatch.setattr(module.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=lambda entries: asked.append(entries) or -1), raising=False)
    for at in (row, 0):
        folders.labels["Container(55).CurrentItem"] = str(at + 1)
        module.tree_menu()
    assert len(asked) == 1, "Back has no menu"


@pytest.fixture
def show(area, monkeypatch):
    """The page of a show with `area.long` seasons of two episodes each; the first `area.seen` seasons are watched."""
    module = area.module
    area.long, area.seen = 75, 0

    def call(method, params):
        if method == "VideoLibrary.GetSeasons":
            return {"seasons": [{"season": number, "seasonid": 1000 + number, "title": f"Season {number}", "episode": 2, "watchedepisodes": 0} for number in range(1, area.long + 1)]}
        return {"episodes": [{"episodeid": 10 * season + number, "season": season, "episode": number, "file": f"/tv/{season}/{number}.mkv", "resume": {},
                              "playcount": int(season <= area.seen)} for season in range(1, area.long + 1) for number in (1, 2)]}

    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: True)
    monkeypatch.setattr(module.xbmc, "getLocalizedString", str, raising=False)
    monkeypatch.setattr(module, "fetch", lambda *_: {"title": "Show"})
    for name in ("describe_title", "describe_similar", "describe_streams"):
        monkeypatch.setattr(module, name, lambda *_: None)

    def opened():
        area.props["p.id"] = "7"
        module.describe_show({"kind": "tvshow", "id": 7}, module.titles.texts("en"), None, module.put)

    area.open = opened
    return area


@pytest.mark.parametrize("length, pages", [(2, 1), (30, 1), (31, 2), (75, 3)])
def test_every_season_of_a_show_has_its_chip(show, length, pages):
    """The focus goes on with the first new season, and back to the last one before "Load more": the chip with the focus is the season that is shown."""
    show.long = length
    show.open()
    found = [names(show, "season")]
    while found[-1][-1] == "Load more":
        show.module.COMMANDS["season_step"](str(len(found[-1]) - 1))
        found.append(names(show, "season"))
        assert show.builtins[-1] == "SetFocus(822)" and not show.props["season.at"]
    assert len(found) == pages and sum(map(without_steps, found), []) == [f"Season {number}" for number in range(1, length + 1)]
    for page in reversed(found[:-1]):
        show.module.COMMANDS["season_step"]("0")
        assert names(show, "season") == page and show.builtins[-1] == f"SetFocus({821 + len(page) - 2})"


def test_a_step_on_the_page_of_another_show_does_not_bring_the_seasons_of_the_one_before(show, monkeypatch):
    """The page of the other show has opened, but its seasons are not read yet."""
    show.open()
    before, asked = dict(show.props), []
    monkeypatch.setattr(show.module, "describe_again", lambda *_: asked.append(1))
    show.props["p.id"] = "8"
    show.module.COMMANDS["season_step"](str(len(names(show, "season")) - 1))
    assert show.props == {**before, "p.id": "8"} and asked == [1] and not show.builtins


@pytest.mark.parametrize("seen", [0, 27, 28, 40, 74])
def test_a_show_opens_on_the_page_of_its_next_episode(show, seen):
    show.seen = seen
    show.open()
    at = show.props["season.at"]
    assert (show.props["season"], show.props[f"season.{at}.name"], show.props[f"season.{at}.number"]) == (str(seen + 1), f"Season {seen + 1}", str(seen + 1))


def test_right_goes_from_every_season_to_the_next_one(skin_built):
    """Kodi goes along a row by the numbers of its controls and takes the first control of the window with the number, wherever it stands."""
    page = window(skin_built, "Custom_1141_LexMediaPage.xml")
    rows = [row for row in page.iter("control") if row.get("id") == "820"]
    own = [{one.get("id") for one in row.findall("control")} for row in rows]
    assert len(own) == 5 and len(own[0]) == 30 * 3 + 1 and all(ids == own[0] for ids in own), "one row for each size of the cards"
    everywhere = Counter(one.get("id") for one in page.iter("control"))
    assert {number for number in own[0] if everywhere[number] != len(rows)} == set()


def test_a_step_between_the_seasons_shows_no_season_of_its_own(skin_built):
    chip = next(one for one in ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").iter("control") if one.get("id") == "821")

    def does(tag, *true):
        return [way.text for way in chip.findall(tag) if holds(way.get("condition") or "true", "true", *true)]

    season = "String.IsEmpty(Window(home).Property(lm.season.0.turn))"
    assert not [way for way in does("onfocus") if "lm.season" in way or "season_card" in way]
    assert not [way for way in does("onfocus") + does("ondown") if "season_focus" in way or "lm.season" in way]
    assert "NotifyAll(script.lexmedia,season_focus|0)" in does("onfocus", season)
    assert "NotifyAll(script.lexmedia,season_step|0)" in does("onclick")
    assert len(does("onclick", season)) == 4 and not [way for way in does("onclick", season) if "season_step" in way]


def test_a_step_between_the_seasons_does_not_grow_under_the_focus(skin_built):
    """Kodi scrolls to a chip as wide as it was without the focus. A season gets the focus once more with its episodes, a step does not."""
    known = ["Skin.HasSetting(hide_watched_marks)"]
    focused, elsewhere = (value(skin_built, "Library", "LM_Season_28", *known, *more) for more in (["Control.HasFocus(849)"], []))
    assert focused == elsewhere == "[B]$INFO[Window(home).Property(lm.season.28.name)][/B]"
    a_season = [*known, "String.IsEmpty(Window(home).Property(lm.season.28.turn))"]
    assert value(skin_built, "Library", "LM_Season_28", *a_season) == "$INFO[Window(home).Property(lm.season.28.name)]"


@pytest.mark.parametrize("file, control, name, rows",[("Custom_1143_LexMediaPlaylist.xml", "1350", "pl", 500), ("Custom_1140_LexMediaLibrary.xml", "55", "tree", 300)])
def test_the_skin_has_a_place_for_every_row_and_both_steps(skin_built, file, control, name, rows):
    items = next(one for one in ET.parse(skin_built / "xml" / file).iter("control") if one.get("id") == control).findall("content/item")
    assert len(items) == rows + 2
    steps = {at: item.findtext("property[@name='turn']") for at, item in enumerate(items) if item.find("property[@name='turn']") is not None}
    assert steps == {at: f"$INFO[Window(home).Property(lm.{name}.{at}.turn)]" for at in (0, rows, rows + 1)}, "Kodi reads every property once a second"


def test_play_of_a_playlist_begins_with_its_first_item_on_every_page(skin_built):
    chip = next(one for one in ET.parse(skin_built / "xml/Custom_1143_LexMediaPlaylist.xml").iter("include") if one.findtext("param[@name='id']") == "1301")
    assert chip.findtext("param[@name='play_click']") == "NotifyAll(script.lexmedia,playlist_play)"


def test_a_playlist_that_was_open_when_the_helper_started_anew_plays_too(playlist):
    playlist.module.COMMANDS["playlist_play"]("3")
    assert playlist.started == [([film(number)["file"] for number in range(LONG)], 3, False)]
