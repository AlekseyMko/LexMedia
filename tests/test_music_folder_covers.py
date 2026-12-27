"""A folder of Music without a picture of its own shows the covers of the albums in it, on its tile and at the top of its page."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import folders
from test_kodi_skin_next_episode import includes_of
from test_kodi_skin_queue_edits import FOLDER, music_area, opened, song_row  # noqa: F401

HOME = "/music/"
METAL = [("Metal/1/a.mp3", 1), ("Metal/2/b.mp3", 2), ("Metal/3/c.mp3", 3), ("Metal/4/d.mp3", 4), ("Metal/5/e.mp3", 5)]


def songs(*found):
    return [{"file": HOME + file, "albumid": album, "songid": number} for number, (file, album) in enumerate(found)]


def told(found):
    return [(song["file"], song["albumid"]) for song in found]


def test_the_albums_below_a_folder_stand_in_the_order_of_their_files():
    held = songs(("Rock/10/a.mp3", 7), ("Rock/2/b.mp3", 5), ("Rock/2/a.mp3", 5), ("Rocks/a.mp3", 9), ("Pop/x.mp3", 3))
    assert folders.albums_below([HOME + "Rock/", HOME + "Pop/", HOME + "Empty/"], told(held)) == {HOME + "Rock/": [5, 7], HOME + "Pop/": [3], HOME + "Empty/": []}


def test_a_folder_of_a_share_is_found_without_its_user():
    assert folders.albums_below(["smb://nas/music/Rock/"], [("smb://me:secret@nas/music/Rock/a.mp3", 1)]) == {"smb://nas/music/Rock/": [1]}


def test_a_source_of_several_folders_has_the_albums_of_all_of_them():
    both = "multipath://%2fone%2f/%2ftwo%2f/"
    assert folders.albums_below([both, "/two/"], [("/one/a.mp3", 1), ("/two/b.mp3", 2), ("/three/c.mp3", 3)]) == {both: [1, 2], "/two/": [2]}


@pytest.mark.parametrize("albums, pictures, shown", [
    ([1, 2, 3, 4, 5], {1: "1", 2: "2", 3: "3", 4: "4", 5: "5"}, ["1", "2", "3", "4"]),
    ([1, 2, 3, 4, 5], {2: "2", 5: "5"}, ["2", "5", "song", "song"]),
    ([1, 2, 3], {1: "1", 2: "2", 3: "3"}, ["1", "2", "3", "folder"]),
    ([1, 2], {1: "1", 2: "2"}, ["1", "2", "", "folder"]),
    ([1, 2, 3], {1: "1"}, ["1", "song", "song", "folder"]),
    ([1, 2], {}, ["song"] * 4), ([1], {}, ["song"] * 4)])
def test_the_quarters_show_different_albums(albums, pictures, shown):
    assert folders.album_quarters(albums, pictures) == shown


@pytest.fixture
def library(music_area, monkeypatch):
    area, _ = music_area
    kodi = {"songs": songs(*METAL, ("One/a.mp3", 6), ("One/b.mp3", 6), ("Bare/a.mp3", 7)), "albums": {number: f"{number}.jpg" for number in range(1, 7)}, "asked": []}

    def call(method, params):
        kodi["asked"].append((method, params))
        if method == "AudioLibrary.GetSongs":
            found = [song for song in kodi["songs"] if params.get("filter", {}).get("albumid", song["albumid"]) == song["albumid"]]
            return {"songs": [{**song, "thumbnail": ""} for song in found], "limits": {"start": 0, "end": len(found), "total": len(found)}}
        assert method == "AudioLibrary.GetAlbums"
        return {"albums": [{"albumid": number, "thumbnail": picture} for number, picture in kodi["albums"].items()]}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "music_scope", lambda: ((HOME,), ("/else/",)))
    return area, kodi


def tile(name, cover=""):
    return {"label": name, "path": f"{HOME}{name}/", "cover": cover, "subtitle": "", "changed": ""}


def test_a_folder_without_a_picture_gets_four_covers_or_the_one_of_its_album(library):
    area, kodi = library
    tiles = area.with_covers([tile("Metal"), tile("One"), tile("Bare"), tile("Not scanned"), tile("Own", "own.jpg")])
    assert [(one["cover"], one.get("whole"), one.get("quarters")) for one in tiles] == [
        ("", None, ["1.jpg", "2.jpg", "3.jpg", "4.jpg"]), ("", "6.jpg", None), ("", None, ["song"] * 4), ("", None, None), ("own.jpg", None, None)]
    assert len([method for method, params in kodi["asked"] if method == "AudioLibrary.GetSongs" and "filter" not in params]) == 1, "one question for all folders"


def test_hidden_folders_and_sources_left_out_give_no_cover(library):
    area, kodi = library
    kodi["songs"] = [*songs(("Rock/a.mp3", 1), ("Rock/.old/b.mp3", 2)), {"file": "/else/c.mp3", "albumid": 3, "songid": 9}]
    assert [one.get("whole") for one in area.with_covers([tile("Rock"), {**tile("Left out"), "path": "/else/"}])] == ["1.jpg", None]


def test_only_the_missing_quarters_are_asked_for(library):
    area, kodi = library
    kodi["songs"], kodi["albums"] = songs(*((f"Metal/{number}/a.mp3", number) for number in range(1, 9))), {1: "1.jpg", 2: "2.jpg", 3: "3.jpg"}
    area.with_covers([tile("Metal")])
    assert len([1 for _, params in kodi["asked"] if "filter" in params]) == 1


def test_the_list_of_folders_carries_what_the_card_shows(library, monkeypatch):
    area, _ = library
    monkeypatch.setattr(area, "native_root_tiles", lambda roots: [tile("Metal"), tile("One")])
    monkeypatch.setattr(area, "warn_unreachable", lambda: None)
    monkeypatch.setattr(area, "music_roots", lambda: (HOME,))
    monkeypatch.setattr(area, "label", lambda name: "")
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda face, text, *_: ([text],), raising=False)

    class Item:
        def __init__(self, *_, **more):
            self.held = {}

        def setArt(self, art):
            self.art = art

        def setProperty(self, name, value):
            self.held[name] = value
    monkeypatch.setattr(area.xbmcgui, "ListItem", Item, raising=False)
    metal, one = [item for _, item, _ in area.albums_page({})]
    assert [metal.held.get(f"q{number}") for number in range(1, 5)] == ["1.jpg", "2.jpg", "3.jpg", "4.jpg"] and not metal.held["whole"]
    assert one.held["whole"] == "6.jpg" and not one.art["thumb"], "a folder.jpg that only the skin finds comes first"


def test_nothing_is_asked_when_every_folder_has_its_picture(library):
    area, kodi = library
    area.with_covers([tile("Own", "own.jpg")])
    assert not kodi["asked"]


def head(opened):
    return [opened.home.getProperty(f"lm.page.{name}") for name in ("cover", "q1", "q2", "q3", "q4")]


def test_the_page_of_a_folder_with_several_albums_has_their_covers(opened, monkeypatch):
    asked = []
    monkeypatch.setattr(opened.area, "folder_covers", lambda places: asked.append(places) or {FOLDER: {"quarters": ["1", "2", "", "folder"]}})
    rows = [{**song_row("a", "a.jpg"), "Album": "One"}, {**song_row("b", "b.jpg"), "Album": "Two"}]
    opened.show(FOLDER, rows)
    opened.area.page()
    assert head(opened) == ["", "1", "2", "", "folder"]
    assert asked == [[FOLDER]]
    opened.show("/elsewhere/", [{**song_row("a", "a.jpg"), "Album": "One"}])
    opened.area.page()
    assert head(opened) == ["a.jpg", "", "", "", ""], "one album has its cover, and nothing is left of the page before"


def test_the_page_has_the_one_cover_that_the_tile_has(opened, monkeypatch):
    """Songs without the name of an album are one album of Kodi's library."""
    monkeypatch.setattr(opened.area, "folder_covers", lambda places: {FOLDER: {"whole": "one.jpg"}})
    opened.show(FOLDER, [song_row("a"), song_row("b")])
    opened.area.page()
    assert head(opened) == ["one.jpg", "", "", "", ""]


def test_refresh_reads_the_folders_again_once_the_scan_is_over(library, monkeypatch):
    area, _ = library
    done = []
    monkeypatch.setattr(area, "label", lambda name: area.music.ALBUMS if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area, "scan", lambda: done.append("scan"))
    monkeypatch.setattr(area.xbmc, "executebuiltin", done.append)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(music)")
    area.refresh()
    assert done == ["scan", "Container.Refresh"]
    area.music_scanned()
    assert done == ["scan", "Container.Refresh", "Container.Refresh"]


def test_a_picture_of_the_folder_itself_comes_first(opened, monkeypatch):
    monkeypatch.setattr(opened.area, "folder_covers", lambda _: pytest.fail("not asked"))
    opened.show(FOLDER, [{**song_row("a"), "Album": "One"}, {**song_row("b"), "Album": "Two"}])
    opened.files.add(FOLDER + "folder.jpg")
    opened.area.page()
    assert head(opened) == [FOLDER + "folder.jpg", "", "", "", ""]


def test_a_late_answer_changes_nothing_on_another_page(opened, monkeypatch):
    def answered(places):
        opened.show("/elsewhere/")
        return {FOLDER: {"quarters": ["1", "2", "3", "4"]}}
    monkeypatch.setattr(opened.area, "folder_covers", answered)
    opened.show(FOLDER, [{**song_row("a"), "Album": "One"}, {**song_row("b"), "Album": "Two"}])
    opened.area.page()
    assert head(opened)[1:] == ["", "", "", ""]


@pytest.mark.parametrize("density", range(1, 6))
def test_the_own_picture_of_a_folder_lies_over_the_covers(skin_built, density):
    text = ET.tostring(includes_of(skin_built)[f"LM_Card_square_folders_{density}"], encoding="unicode")
    assert text.index("LM_PlaceholderMusic") < text.index(f"LM_Quarters_square_{density}") < text.index("Property(whole)") < text.index("LM_SquareArt")
    assert "LM_Quarters" not in ET.tostring(includes_of(skin_built)[f"LM_Card_square_{density}"], encoding="unicode"), "Home has no folders"


@pytest.mark.parametrize("name, info", [("square_1", "ListItem.Property(q{})"), ("head", "Window(home).Property(lm.page.q{})")])
def test_the_quarters_are_drawn_from_what_the_helper_tells(skin_built, name, info):
    found = includes_of(skin_built)[f"LM_Quarters_{name}"]
    textures = [node.text or "" for node in found.iter("texture")]
    for number in range(1, 5):
        assert f"$INFO[{info.format(number)}]" in textures and f"$INFO[{info.format(number)},lexmedia/quarter_,.png]" in textures
    assert found.find("control").findtext("visible") == f"!String.IsEmpty({info.format(1)})"
