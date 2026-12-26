"""The buttons of the pages that hold other titles: a collection has the row of a film, an artist and a folder have theirs in the header."""
import pytest
from builder.template import SCALE
from test_kodi_skin_queue_edits import music_area  # noqa: F401 - a fixture
from test_large_music_lists import lists, songs  # noqa: F401 - a fixture
from test_music_pages import ALBUM, ALL_TRACKS, ARTIST, GENRE, PAGES, ROOTS, State, control as music_control, shown, ways as music_ways
from test_music_pages import includes, nav  # noqa: F401 - fixtures
from test_page_header import READ, SET, control, number_of, page, prop, ways  # noqa: F401 - page is a fixture

from lexmedia import menu

PLAY, SHUFFLE, DOTS, GRID = 902, 903, 904, 920


def row_of(page):
    row, = (one for one in page.iter("control") if one.get("type") == "grouplist" and str(DOTS) in {inner.get("id") for inner in one.iter("control")})
    return row


def test_a_collection_has_the_row_of_a_film(page):
    row = row_of(page)
    assert [one.get("id") for one in row.iter("control") if one.get("type") == "button"] == [str(PLAY), str(SHUFFLE), str(DOTS)]
    assert [ways(control(page, number), "onclick", SET) for number in (PLAY, SHUFFLE, DOTS)] == [
        ["NotifyAll(script.lexmedia,play|page)"], ["NotifyAll(script.lexmedia,shuffle|page)"], ["NotifyAll(script.lexmedia,menu|page)"]]
    assert control(page, PLAY).findtext("label") == "$LOCALIZE[31268]", "Play has its word"


def test_the_row_of_a_collection_stands_where_its_two_buttons_stood(page):
    row = row_of(page)
    assert (number_of(row, "left") + 8, number_of(row, "top") + 8) == (88, 328)


def test_the_ways_of_the_row_of_a_collection(page):
    facts = (SET, READ, prop("p.plot.cut"))
    assert [ways(control(page, number), "onright", *facts) for number in (PLAY, SHUFFLE, DOTS)] == [[str(SHUFFLE)], [str(DOTS)], []]
    assert [ways(control(page, number), "onleft", *facts) for number in (PLAY, SHUFFLE, DOTS)] == [["9000"], [str(PLAY)], [str(SHUFFLE)]]
    for number in (PLAY, SHUFFLE, DOTS):
        assert ways(control(page, number), "ondown", *facts) == [str(GRID)] and ways(control(page, number), "onup", *facts) == ["SetFocus($VAR[LM_Above_setplay])"]
        assert "SetProperty(lm.row,header,home)" in ways(control(page, number), "onfocus", *facts)
    assert ways(control(page, GRID), "onup", *facts) == [str(PLAY)]


def test_without_a_poster_the_facts_of_a_collection_start_at_the_left_edge(page):
    label, = (one for one in page.iter("control") if one.findtext("label") == "$INFO[Window(home).Property(lm.p.count)]" and one.findtext("font") == "lm_plain")
    parents = {child: parent for parent in page.iter() for child in parent}
    moves = [(one.get("end"), one.get("condition")) for one in parents[label].findall("animation")]
    assert [when for _, when in moves] == [prop("p.poster")]
    left = number_of(label, "left") + number_of(parents[label], "left")
    assert left == pytest.approx(281.33, abs=.1) and left + float(moves[0][0].split(",")[0]) / SCALE == pytest.approx(88, abs=.1)


@pytest.mark.parametrize("playcount, word", [(0, "watched"), (1, "unwatched")])
def test_the_dots_of_a_collection_have_what_its_other_buttons_have_not(playcount, word):
    assert menu.entries({"playcount": playcount}, "set", "page") == [word]
    assert menu.entries({"playcount": playcount}, "set") == ["play", word, "shuffle"], "a long press has all of it"


# an artist and a folder with folders

HEADER = ("618", "619", "616")
GRIDS = {"artist": PAGES["artist"], "folder": PAGES["folder"], "later page of an artist": {"path": ARTIST + "&page=2", "folders": True}}


@pytest.mark.parametrize("name", GRIDS)
def test_an_artist_and_a_folder_have_play_shuffle_and_the_dots_in_the_header(nav, name):
    state = State(nav, **{**GRIDS[name], "folders": True})
    for number, click in zip(HEADER, ("music_play|ordered", "music_play|shuffled", "music_menu|page")):
        button = music_control(nav, number)
        assert music_ways(button, "onclick", state) == [f"NotifyAll(script.lexmedia,{click})"] and shown(nav, button, state)
    assert music_ways(music_control(nav, 9980), "onright", state) == ["618"]
    assert [music_ways(music_control(nav, number), "onright", state) for number in HEADER[:2]] == [["619"], ["616"]]
    assert [music_ways(music_control(nav, number), "onleft", state) for number in HEADER] == [["9980"], ["618"], ["619"]]


@pytest.mark.parametrize("path", [*ROOTS, ALBUM, GENRE, ALL_TRACKS])
def test_no_other_page_has_these_buttons(nav, path):
    state = State(nav, path, folders=True)
    assert not [number for number in HEADER if shown(nav, music_control(nav, number), state)]


@pytest.fixture
def artist(lists, monkeypatch):
    """The page of the second artist on screen, and what goes into the queue."""
    queued = []
    monkeypatch.setattr(lists.area, "queue_up", lambda files, **how: queued.append((files, how)))
    monkeypatch.setattr(lists.area, "folder_grid", lambda: False)

    def show(count=12, order="", page=1):
        lists.library(songs(count)).order(order)
        lists.opened("albums", page, artists="2", title="Artist 0001")
        return lists.area
    show.queued, show.lists = queued, lists
    return show


@pytest.mark.parametrize("how", ["ordered", "shuffled"])
def test_play_of_an_artist_takes_every_song_of_it(artist, how):
    area = artist()
    area.play(how)
    (files, given), = artist.queued
    assert sorted(given["song_ids"]) == [5, 6, 7, 8] and len(files) == 4
    assert given["shuffled"] == (how == "shuffled") and given["source"] == "Artist 0001"


@pytest.mark.parametrize("order", ["", "name,desc", "date,desc"])
def test_play_has_the_order_of_the_page_with_the_tracks_of_the_artist(artist, order):
    area = artist(order=order)
    area.play("ordered")
    (_, given), = artist.queued
    rows = artist.lists.opened("tracks", artists="2")
    assert given["song_ids"] == [int(row.number) for _, row, _ in rows]


@pytest.mark.parametrize("order", ["", "name,desc"])
def test_the_dots_of_an_artist_have_its_songs_in_the_order_of_play(artist, monkeypatch, order):
    area, sheets = artist(order=order), []
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *given, **how: sheets.append(given[2]), raising=False)
    words = {"load_more": "", "back": "", "music": "Music", "play": "Play", "next": "Play next", "add": "Add to queue"}
    monkeypatch.setattr(area, "say", lambda: words)
    artist.lists.shown["System.CurrentControlID"] = "616"
    area.open_menu("page")
    assert [row["label"] for row in sheets[0]] == ["Play", "Play next", "Add to queue"]
    home = area.kodi.home()
    assert home.getProperty("lm.menu.title") == "Artist 0001" and home.getProperty("lm.menu.button") == "616"
    area.play_row()
    (_, given), = artist.queued
    assert [song["songid"] for song in area.menu_songs()] == given["song_ids"] and sorted(given["song_ids"]) == [5, 6, 7, 8]


def test_the_dots_of_a_folder_with_folders_are_the_menu_of_the_folder(artist, monkeypatch):
    area = artist()
    monkeypatch.setattr(area, "folder_grid", lambda: True)
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *_, **__: None, raising=False)
    monkeypatch.setattr(area, "say", lambda: dict.fromkeys(("play", "next", "add"), ""))
    artist.lists.shown.update({"Container.FolderPath": "/music/Box/", "System.CurrentControlID": "616"})
    area.tell(page_title="Box")
    area.open_menu("page")
    home = area.kodi.home()
    assert [home.getProperty(f"lm.menu.{name}") for name in ("kind", "file", "title")] == ["folder", "/music/Box/", "Box"]


def test_a_folder_that_kodi_has_not_scanned_goes_into_the_queue_too(artist, monkeypatch):
    area = artist()
    disk = {"/music/Box/": [("directory", "/music/Box/One/"), ("directory", "/music/Box/.trash/"), ("directory", "/music/Box/all.m3u"), ("file", "/music/Box/b.mp3"), ("file", "/music/Box/cover.jpg")],
            "/music/Box/One/": [("file", "/music/Box/One/a.flac")]}

    def call(method, params):
        if method == "Files.GetDirectory":
            return {"files": [{"filetype": kind, "file": file, "label": file.rstrip("/").rpartition("/")[2]} for kind, file in disk[params["directory"]]]}
        return {}
    monkeypatch.setattr(area.kodi, "call", call)
    area.tell(menu_kind="folder", menu_file="/music/Box/")
    assert area.menu_songs() == [{"file": "/music/Box/One/a.flac", "title": "a.flac"}, {"file": "/music/Box/b.mp3", "title": "b.mp3"}]


def test_no_control_of_a_page_has_the_number_of_one_of_the_side_menu(skin_built):
    """Kodi goes to the first one with the number that can have the focus, and a page stands before the menu."""
    import xml.etree.ElementTree as ET
    shared = {one.get("name"): one for one in ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot().findall("include")}

    def numbers(node):
        own = {one.get("id") for one in node.iter("control")} | {one.text for one in node.iter("param") if one.get("name") in ("id", "row")}
        return own.union(*(numbers(shared[name]) for one in node.iter("include") if (name := one.get("content") or one.text) in shared and not name.startswith("LM_MenuLibs_") and shared[name] is not node))
    menu_numbers = {number for number in numbers(shared["LM_SideMenu"]) if number and number.isdigit() and int(number) > 9000}
    assert {"9010"} <= menu_numbers
    for file in sorted((skin_built / "xml").glob("Custom_114*.xml")):
        content = next(one for one in ET.parse(file).getroot().iter("control") if one.get("id") == "5000")
        inside = {one.get("id") for one in content.iter("control")} | {one.text for one in content.iter("param") if one.get("name") in ("id", "row", "group")}
        assert not inside & menu_numbers, file.name
