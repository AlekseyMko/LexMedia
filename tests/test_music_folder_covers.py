"""A folder of Music without a picture of its own shows the covers of the albums in it, on its tile and at the top of its page."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import folders
from test_kodi_skin_queue_edits import FOLDER, music_area, opened, song_row  # noqa: F401

HOME = "/music/"
METAL = [("Metal/1/a.mp3", 1), ("Metal/2/b.mp3", 2), ("Metal/3/c.mp3", 3), ("Metal/4/d.mp3", 4), ("Metal/5/e.mp3", 5)]


def songs(*found):
    return [{"file": HOME + file, "albumid": album, "songid": number} for number, (file, album) in enumerate(found)]


def test_the_albums_below_a_folder_stand_in_the_order_of_their_files():
    held = songs(("Rock/10/a.mp3", 7), ("Rock/2/b.mp3", 5), ("Rock/2/a.mp3", 5), ("Rocks/a.mp3", 9), ("Pop/x.mp3", 3))
    assert folders.albums_below([HOME + "Rock/", HOME + "Pop/", HOME + "Empty/"], held) == {HOME + "Rock/": [5, 7], HOME + "Pop/": [3], HOME + "Empty/": []}


def test_a_folder_of_a_share_is_found_without_its_user():
    held = [{"file": "smb://me:secret@nas/music/Rock/a.mp3", "albumid": 1}]
    assert folders.albums_below(["smb://nas/music/Rock/"], held) == {"smb://nas/music/Rock/": [1]}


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
            rule = params.get("filter", {})
            found = [song for song in kodi["songs"] if song["file"].startswith(rule.get("value", "")) and rule.get("albumid", song["albumid"]) == song["albumid"]]
            return {"songs": [{**song, "thumbnail": ""} for song in found], "limits": {"start": 0, "end": len(found), "total": len(found)}}
        assert method == "AudioLibrary.GetAlbums"
        return {"albums": [{"albumid": number, "thumbnail": picture} for number, picture in kodi["albums"].items()]}

    monkeypatch.setattr(area.kodi, "call", call)
    return area, kodi


def tile(name, cover=""):
    return {"label": name, "path": f"{HOME}{name}/", "cover": cover, "subtitle": "", "changed": ""}


def test_a_folder_without_a_picture_gets_four_covers_or_the_one_of_its_album(library):
    area, kodi = library
    tiles = area.with_covers([tile("Metal"), tile("One"), tile("Bare"), tile("Not scanned"), tile("Own", "own.jpg")])
    assert [(one["cover"], one.get("quarters")) for one in tiles] == [
        ("", ["1.jpg", "2.jpg", "3.jpg", "4.jpg"]), ("6.jpg", None), ("", ["song"] * 4), ("", None), ("own.jpg", None)]
    assert len([method for method, params in kodi["asked"] if method == "AudioLibrary.GetSongs" and "filter" not in params]) == 1, "one question for all folders"


def test_nothing_is_asked_when_every_folder_has_its_picture(library):
    area, kodi = library
    area.with_covers([tile("Own", "own.jpg")])
    assert not kodi["asked"]


def head(opened):
    return [opened.home.getProperty(f"lm.page.{name}") for name in ("cover", "q1", "q2", "q3", "q4")]


def test_the_page_of_a_folder_with_several_albums_has_their_covers(opened, monkeypatch):
    asked = []
    monkeypatch.setattr(opened.area, "folder_covers", lambda places, **how: asked.append((places, how)) or {FOLDER: {"quarters": ["1", "2", "", "folder"]}})
    rows = [{**song_row("a", "a.jpg"), "Album": "One"}, {**song_row("b", "b.jpg"), "Album": "Two"}]
    opened.show(FOLDER, rows)
    opened.area.page()
    assert head(opened) == ["", "1", "2", "", "folder"]
    assert asked == [([FOLDER], {"filter": {"field": "path", "operator": "startswith", "value": FOLDER}})]
    opened.show("/elsewhere/", [{**song_row("a", "a.jpg"), "Album": "One"}])
    opened.area.page()
    assert head(opened) == ["a.jpg", "", "", "", ""], "one album has its cover, and nothing is left of the page before"


def test_a_picture_of_the_folder_itself_comes_first(opened, monkeypatch):
    monkeypatch.setattr(opened.area, "folder_covers", lambda *_, **how: pytest.fail("not asked"))
    opened.show(FOLDER, [{**song_row("a"), "Album": "One"}, {**song_row("b"), "Album": "Two"}])
    opened.files.add(FOLDER + "folder.jpg")
    opened.area.page()
    assert head(opened) == [FOLDER + "folder.jpg", "", "", "", ""]


def test_a_late_answer_changes_nothing_on_another_page(opened, monkeypatch):
    def answered(places, **how):
        opened.show("/elsewhere/")
        return {FOLDER: {"quarters": ["1", "2", "3", "4"]}}
    monkeypatch.setattr(opened.area, "folder_covers", answered)
    opened.show(FOLDER, [{**song_row("a"), "Album": "One"}, {**song_row("b"), "Album": "Two"}])
    opened.area.page()
    assert head(opened)[1:] == ["", "", "", ""]


def drawn(built, file, include):
    found = next(node for node in ET.parse(built / "xml" / file).getroot().iter("include") if node.get("name") == include)
    return [(node.text or "") for node in found.iter("texture")], ET.tostring(found, encoding="unicode")


@pytest.mark.parametrize("density", range(1, 6))
def test_the_own_picture_of_a_folder_lies_over_the_quarters(skin_built, density):
    text = drawn(skin_built, "Includes_LexMedia_Shared.xml", f"LM_Card_square_{density}")[1]
    assert text.index("LM_PlaceholderMusic") < text.index(f"LM_Quarters_square_{density}") < text.index("LM_SquareArt")


@pytest.mark.parametrize("name, info", [("square_1", "ListItem.Property(q{})"), ("head", "Window(home).Property(lm.page.q{})")])
def test_the_quarters_are_drawn_from_what_the_helper_tells(skin_built, name, info):
    textures, text = drawn(skin_built, "Includes_LexMedia_Shared.xml", f"LM_Quarters_{name}")
    for number in range(1, 5):
        assert f"$INFO[{info.format(number)}]" in textures and f"$INFO[{info.format(number)},lexmedia/quarter_,.png]" in textures
    assert f"!String.IsEmpty({info.format(1)})" in text and (skin_built / "media").exists()
