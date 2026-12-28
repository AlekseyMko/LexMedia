"""A folder of Music without a picture of its own shows the covers of the albums in it, on its tile and at the top of its page."""
import json
import xml.etree.ElementTree as ET
from types import SimpleNamespace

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
    kodi = {"songs": songs(*METAL, ("One/a.mp3", 6), ("One/b.mp3", 6), ("Bare/a.mp3", 7)), "albums": {number: f"{number}.jpg" for number in range(1, 7)}, "asked": [], "scanned": "2027-01-01", "done": [],
            "shown": {"Container.FolderPath": area.music.ALBUMS}, "true": {"Window.IsActive(music)"}}

    def call(method, params):
        kodi["asked"].append((method, params))
        if method == "AudioLibrary.GetSongs":
            found = [song for song in kodi["songs"] if params.get("filter", {}).get("albumid", song["albumid"]) == song["albumid"]]
            return {"songs": [{**song, "thumbnail": ""} for song in found], "limits": {"start": 0, "end": params["limits"]["end"], "total": kodi.get("total", len(found))}}
        if method == "AudioLibrary.GetProperties":
            return {"librarylastupdated": kodi["scanned"]}
        assert method == "AudioLibrary.GetAlbums"
        return {"albums": [{"albumid": number, "thumbnail": picture} for number, picture in kodi["albums"].items()]}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "music_scope", lambda: ((HOME,), ("/else/",)))
    monkeypatch.setattr(area, "label", lambda name: kodi["shown"].get(name, ""))
    monkeypatch.setattr(area.xbmc, "executebuiltin", kodi["done"].append)
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=lambda _: False))
    monkeypatch.setattr(area, "WAIT_STEPS", 2)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in kodi["true"])
    return area, kodi


def tile(name, cover=""):
    return {"label": name, "path": f"{HOME}{name}/", "cover": cover, "subtitle": "", "changed": ""}


def covered(area, tiles):
    """The tiles as they are once the service has looked."""
    area.with_covers(tiles)
    area.cover_folders()
    return area.with_covers(tiles)


def whole_library_read(kodi):
    return len([method for method, params in kodi["asked"] if method == "AudioLibrary.GetSongs" and "albumid" in params["properties"]])


def test_the_list_opens_without_a_question_and_the_covers_follow(library):
    area, kodi = library
    tiles = [tile("Metal"), tile("One")]
    assert area.with_covers(tiles) == tiles and not kodi["asked"] and kodi["done"] == [area.COVER_FOLDERS]
    area.cover_folders()
    assert kodi["done"][1:] == ["Container.Refresh"]
    assert [one.get("whole") for one in area.with_covers(tiles)] == [None, "6.jpg"] and area.with_covers(tiles)[0]["quarters"][0] == "1.jpg"


def test_the_library_is_read_again_only_after_a_change(library):
    area, kodi = library
    covered(area, [tile("Metal")])
    area.cover_folders()
    assert whole_library_read(kodi) == 1 and kodi["done"].count("Container.Refresh") == 1
    kodi["scanned"], kodi["albums"][1] = "2027-01-02", "new.jpg"
    assert covered(area, [tile("Metal")])[0]["quarters"][0] == "new.jpg"
    assert whole_library_read(kodi) == 2 and kodi["done"].count("Container.Refresh") == 2
    kodi["scanned"] = "2027-01-03"
    area.cover_folders()
    assert whole_library_read(kodi) == 3 and kodi["done"].count("Container.Refresh") == 2, "the same covers need no new list"


def test_another_order_of_the_folders_reads_nothing_again(library):
    area, kodi = library
    covered(area, [tile("Metal"), tile("One")])
    covered(area, [tile("One"), tile("Metal")])
    assert whole_library_read(kodi) == 1


@pytest.mark.parametrize("shown, true", [
    ("/music/Metal/", {"Window.IsActive(music)"}), ("albums?group=artists", {"Window.IsActive(music)"}), ("", set())])
def test_covers_that_come_late_reload_no_other_list(library, shown, true):
    area, kodi = library
    area.with_covers([tile("Metal")])
    kodi["shown"]["Container.FolderPath"] = {"": area.music.ALBUMS, "albums?group=artists": area.music.ALBUMS + "?group=artists"}.get(shown, shown)
    kodi["true"].clear()
    kodi["true"].update(true)
    area.cover_folders()
    assert "Container.Refresh" not in kodi["done"] and area.with_covers([tile("Metal")])[0]["quarters"]


def test_covers_found_before_the_list_is_there_wait_for_it(library, monkeypatch):
    """Kodi loads a list behind its busy dialog, a modal one, and tells of the page before until then."""
    area, kodi = library
    area.with_covers([tile("One")])
    kodi["true"].add("System.HasActiveModalDialog")
    kodi["shown"]["Container.FolderPath"] = "/before/"
    steps = iter([lambda: kodi["true"].clear(), lambda: kodi["true"].add("Window.IsActive(music)"),
                  lambda: kodi["shown"].update({"Container.FolderPath": area.music.ALBUMS})])

    def wait(_):
        assert "Container.Refresh" not in kodi["done"]
        next(steps)()
        return False
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=wait))
    monkeypatch.setattr(area, "WAIT_STEPS", 5)
    area.cover_folders()
    assert kodi["done"][-1] == "Container.Refresh"


def test_an_open_menu_puts_the_covers_off_until_it_closes(library, monkeypatch):
    area, kodi = library
    area.with_covers([tile("One")])
    kodi["true"].add("System.HasActiveModalDialog")
    waits = []

    def wait(_):
        waits.append("Container.Refresh" in kodi["done"])
        if len(waits) == 10 * area.WAIT_STEPS:
            kodi["true"].remove("System.HasActiveModalDialog")
        return False
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=wait))
    area.cover_folders()
    assert len(waits) == 10 * area.WAIT_STEPS and not any(waits) and kodi["done"][-1] == "Container.Refresh"


def test_a_scan_reads_the_library_once_at_its_end(library):
    area, kodi = library
    area.with_covers([tile("One")])
    kodi["true"].add("Library.IsScanningMusic")
    area.cover_folders()
    assert not whole_library_read(kodi) and "Container.Refresh" not in kodi["done"]
    kodi["true"].remove("Library.IsScanningMusic")
    assert covered(area, [tile("One")])[0]["whole"] == "6.jpg"


def test_a_scan_that_began_meanwhile_loads_the_list_itself(library, monkeypatch):
    area, kodi = library
    area.with_covers([tile("One")])
    read = area.folder_covers
    monkeypatch.setattr(area, "folder_covers", lambda places: kodi["true"].add("Library.IsScanningMusic") or read(places))
    area.cover_folders()
    assert whole_library_read(kodi) and "Container.Refresh" not in kodi["done"]


def test_kodi_that_ends_stops_the_reading_and_nothing_is_kept(library, monkeypatch):
    area, kodi = library
    area.with_covers([tile("One")])
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: True, waitForAbort=lambda _: True))
    monkeypatch.setattr(area.tag_music, "BLOCK", 1)
    kodi["total"] = 9
    area.cover_folders()
    assert whole_library_read(kodi) == 1 and not area.known_covers() and not area.kodi.home().getProperty("lm.folders.stamp") and "Container.Refresh" not in kodi["done"]


@pytest.mark.parametrize("stops_at", ["reading", "menu"])
def test_the_service_can_stop_at_any_moment(library, monkeypatch, stops_at):
    """Kodi tells only the monitors there are at that moment."""
    area, kodi = library
    area.with_covers([tile("One")])
    kodi["true"].add("System.HasActiveModalDialog")
    monitors, steps = [], []

    def stop():
        for one in monitors:
            one.told = True

    class Monitor:
        def __init__(self):
            self.told = False
            monitors.append(self)

        def abortRequested(self):
            return self.told

        def waitForAbort(self, _):
            steps.append(1)
            assert len(steps) < 50, "never ends"
            told = self.told
            if len(steps) == 3:  # right after this wait
                stop()
            return told
    looked = area.folder_covers
    monkeypatch.setattr(area, "folder_covers", lambda places: (looked(places), stops_at == "reading" and stop())[0])
    monkeypatch.setattr(area.xbmc, "Monitor", Monitor)
    area.cover_folders()
    assert "Container.Refresh" not in kodi["done"] and bool(area.known_covers()) == (stops_at == "menu")


def test_a_folder_more_is_looked_up(library):
    area, _ = library
    covered(area, [tile("Metal")])
    assert covered(area, [tile("Metal"), tile("One")])[1]["whole"] == "6.jpg"


def test_the_service_knows_the_call_and_what_it_is_about(library, monkeypatch):
    area, _ = library
    told = []
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command: told.append((command, area.kodi.home().getProperty("lm.folders.blank"))))
    area.with_covers([tile("One")])
    (command, blank), = told
    assert area.COMMANDS[command.partition(",")[2].rstrip(")")] == area.cover_folders and blank == json.dumps([HOME + "One/"])


def test_a_library_that_does_not_answer_is_asked_again_later(library, monkeypatch):
    area, kodi = library
    area.with_covers([tile("One")])
    answers = area.kodi.call
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {})
    area.cover_folders()
    monkeypatch.setattr(area.kodi, "call", answers)
    area.cover_folders()
    assert area.with_covers([tile("One")])[0]["whole"] == "6.jpg"


def test_a_folder_without_a_picture_gets_four_covers_or_the_one_of_its_album(library):
    area, kodi = library
    tiles = covered(area, [tile("Metal"), tile("One"), tile("Bare"), tile("Not scanned"), tile("Own", "own.jpg")])
    assert [(one["cover"], one.get("whole"), one.get("quarters")) for one in tiles] == [
        ("", None, ["1.jpg", "2.jpg", "3.jpg", "4.jpg"]), ("", "6.jpg", None), ("", None, ["song"] * 4), ("", None, None), ("own.jpg", None, None)]
    assert whole_library_read(kodi) == 1, "one question for all folders"


def test_hidden_folders_and_sources_left_out_give_no_cover(library):
    area, kodi = library
    kodi["songs"] = [*songs(("Rock/a.mp3", 1), ("Rock/.old/b.mp3", 2)), {"file": "/else/c.mp3", "albumid": 3, "songid": 9}]
    assert [one.get("whole") for one in covered(area, [tile("Rock"), {**tile("Left out"), "path": "/else/"}])] == ["1.jpg", None]


def test_only_the_missing_quarters_are_asked_for(library):
    area, kodi = library
    kodi["songs"], kodi["albums"] = songs(*((f"Metal/{number}/a.mp3", number) for number in range(1, 9))), {1: "1.jpg", 2: "2.jpg", 3: "3.jpg"}
    covered(area, [tile("Metal")])
    assert len([1 for _, params in kodi["asked"] if "filter" in params]) == 1


def test_the_list_of_folders_carries_what_the_card_shows(library, monkeypatch):
    area, _ = library
    monkeypatch.setattr(area, "native_root_tiles", lambda roots: [tile("Metal"), tile("One")])
    monkeypatch.setattr(area, "warn_unreachable", lambda: None)
    monkeypatch.setattr(area, "music_roots", lambda: (HOME,))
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
    covered(area, [tile("Metal"), tile("One")])
    metal, one = [item for _, item, _ in area.albums_page({})]
    assert [metal.held.get(f"q{number}") for number in range(1, 5)] == ["1.jpg", "2.jpg", "3.jpg", "4.jpg"] and not metal.held["whole"]
    assert one.held["whole"] == "6.jpg" and not one.art["thumb"], "a folder.jpg that only the skin finds comes first"


def test_nothing_is_asked_when_every_folder_has_its_picture(library):
    area, kodi = library
    covered(area, [tile("Own", "own.jpg")])
    assert not whole_library_read(kodi)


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


@pytest.mark.parametrize("now, scanning, shown", [
    ("as it was", False, ["", "1", "2", "", "folder"]), ("changed", False, ["new.jpg", "", "", "", ""]), ("changed", True, ["", "1", "2", "", "folder"])])
def test_the_page_takes_the_covers_its_tile_has_while_they_hold(opened, monkeypatch, now, scanning, shown):
    """During a scan the library changes with every album, and reading it all for each page would take a TV box seconds."""
    seen = opened.area.xbmc.getCondVisibility
    monkeypatch.setattr(opened.area.xbmc, "getCondVisibility", lambda condition: scanning if condition == "Library.IsScanningMusic" else seen(condition))
    monkeypatch.setattr(opened.area, "folder_covers", lambda _: {FOLDER: {"whole": "new.jpg"}})
    monkeypatch.setattr(opened.area, "covers_stamp", lambda: now)
    opened.home.setProperty("lm.folders.stamp", "as it was")
    opened.home.setProperty("lm.folders.covers", '{"%s": {"quarters": ["1", "2", "", "folder"]}}' % FOLDER)
    opened.show(FOLDER, [{**song_row("a"), "Album": "One"}, {**song_row("b"), "Album": "Two"}])
    opened.area.page()
    assert head(opened) == shown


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
