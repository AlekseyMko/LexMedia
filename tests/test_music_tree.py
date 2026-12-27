"""Music folders as a tree: the first level is the list of tiles, one more folder is read when it is opened."""
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

ROCK, JAZZ = "/music/Rock/", "/music/Jazz/"
LIVE = f"{ROCK}Live/"
NOTIFY = "NotifyAll(script.lexmedia,music_tree)"


class Home(dict):
    def getProperty(self, name):
        return self.get(name, "")

    def setProperty(self, name, value):
        self[name] = value

    def clearProperty(self, name):
        self.pop(name, None)


def folder(path, changed="", cover=""):
    return {"file": path, "filetype": "directory", "label": path.rstrip("/").rsplit("/", 1)[-1], "lastmodified": changed, "art": {"thumb": cover}}


def song(path, title="", artist=(), seconds=0, cover=""):
    return {"file": path, "filetype": "file", "label": path.rsplit("/", 1)[-1], "title": title, "artist": list(artist), "duration": seconds, "art": {"thumb": cover}}


DISK = {
    ROCK: [song(f"{ROCK}10.mp3", "Ten"), folder(f"{ROCK}Alpha/", "2026-01-01"), song(f"{ROCK}2.mp3", "Two", ["A", "B"], 225, "2.jpg"),
           folder(LIVE, "2026-03-01", "live.jpg"), folder(f"{ROCK}.hidden/"), song(f"{ROCK}.secret.mp3"), song(f"{ROCK}cover.jpg"),
           {"file": f"{ROCK}list.m3u", "filetype": "directory", "label": "list"}],
    LIVE: [song(f"{LIVE}a.flac", "", (), 3723)],
    JAZZ: [song(f"{JAZZ}x.mp3")],
}


@pytest.fixture
def tree():
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_library, area_music
        yield Tree(area_library, area_music)


class Tree:
    def __init__(self, library, area):
        self.library, self.area = library, area
        self.home, self.labels, self.true, self.done, self.read, self.queued, self.opened = Home(), {}, {"Skin.HasSetting(music_tree)"}, [], [], [], []
        self.disk = {path: list(entries) for path, entries in DISK.items()}
        xbmc = area.xbmc
        xbmc.getInfoLabel = lambda name: self.labels.get(name, "")
        xbmc.getCondVisibility = lambda condition: condition in self.true
        xbmc.executebuiltin = lambda command, *_: self.done.append(command)
        xbmc.Monitor = lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=lambda _: False)
        library.xbmc = xbmc
        area.kodi.home = lambda: self.home
        area.kodi.spoken = lambda: "en"
        area.kodi.call = self.call
        area.xbmcvfs.exists = lambda path: False
        self.guard, library.once = library.once, lambda act: act()
        library.WAIT_STEPS = 1
        area.queue_up = lambda files, **asked: self.queued.append((files, asked))
        area.open_music = self.opened.append
        area.remember_source = lambda *given, **_: self.home.setProperty("source", "|".join(given))

    def call(self, method, params):
        assert method == "Files.GetDirectory" and params["media"] == "music"
        self.read.append(params["directory"])
        return {"files": self.disk.get(params["directory"], [])}

    def first(self, *tiles):
        self.home.setProperty("lm.mtree.first", json.dumps([[*tile, ""][:5] for tile in tiles or [["Jazz", JAZZ, "jazz.jpg", ""], ["Rock", ROCK, "", ""]]]))

    def rows(self, field="name"):
        return [self.home.getProperty(f"lm.mtree.{at}.{field}") for at in range(int(self.home.getProperty("lm.mtree.count") or 0))]

    def press(self, name):
        self.area.music_tree_ok(str(self.rows().index(name)))


def test_the_first_level_is_the_list_of_tiles_and_reads_nothing(tree):
    tree.first()
    tree.area.music_tree()
    assert tree.rows() == ["Jazz", "Rock"] and not tree.read
    assert tree.rows("thumb") == ["jazz.jpg", ""] and tree.rows("folder") == ["1", "1"] and tree.rows("depth") == ["0", "0"]


@pytest.mark.parametrize("chosen", [True, False])
def test_the_first_level_hands_its_tiles_over_only_to_a_tree(tree, chosen):
    area = tree.area
    tree.true = {"Skin.HasSetting(music_tree)"} if chosen else set()
    area.warn_unreachable = lambda: None
    area.music_roots = lambda: ("/music/",)
    area.wrap = SimpleNamespace(faces=lambda: {"Regular": None})
    area.with_covers = lambda tiles: [{**tile, "whole": "album.jpg"} if tile["label"] == "Rock" else tile for tile in tiles]
    area.album_card = lambda tile, *_: tile["label"]
    area.native_root_tiles = lambda _: [area.native_folder_tile(JAZZ, {"thumbnail": "jazz.jpg", "lastmodified": "2026"}), area.native_folder_tile(ROCK)]
    assert area.albums_page({"sort": "name,desc"}) == ["Rock", "Jazz"]
    assert (NOTIFY in tree.done) == chosen
    wanted = [["Rock", ROCK, "", "", "album.jpg"], ["Jazz", JAZZ, "jazz.jpg", "2026", ""]] if chosen else []
    assert json.loads(tree.home.getProperty("lm.mtree.first") or "[]") == wanted


def test_the_list_opens_without_a_look_for_folder_pictures(tree):
    tree.area.xbmcvfs.exists = lambda path: pytest.fail("the plugin waits for the disk")
    tree.area.hand_over([{"label": "Rock", "path": ROCK, "cover": "", "changed": ""}])


def test_a_folder_picture_follows_the_rows_and_comes_before_the_cover_of_the_album(tree):
    before, there = [], {f"{ROCK}folder.jpg", f"{ROCK}Alpha/folder.jpg"}

    def exists(path):
        before.append(tree.rows("thumb"))
        return path in there
    tree.area.xbmcvfs.exists = exists
    tree.first(["Jazz", JAZZ, "jazz.jpg", "", ""], ["Rock", ROCK, "", "", "album.jpg"])
    tree.area.music_tree()
    assert before == [["jazz.jpg", "album.jpg"]] and tree.rows("thumb") == ["jazz.jpg", f"{ROCK}folder.jpg"]
    tree.press("Rock")
    assert tree.rows("thumb")[2:4] == [f"{ROCK}Alpha/folder.jpg", "live.jpg"] and len(before) == 2, "only the folders that are new are looked at"
    tree.area.music_tree()
    assert tree.rows("thumb")[1:3] == [f"{ROCK}folder.jpg", f"{ROCK}Alpha/folder.jpg"]


@pytest.mark.parametrize("shown,moved", [(True, []), (False, ["SetFocus(50,0,absolute)"])])
def test_another_order_leaves_the_hidden_tiles_alone(tree, shown, moved):
    area, given = tree.area, []
    tree.labels["Container.FolderPath"] = area.music.ALBUMS
    tree.true = {"Control.IsVisible(55)"} if shown else set()
    area.wait_for = lambda ready: True
    area.give_focus = given.append
    area.rearrange(field="date")
    assert [done for done in tree.done if done.startswith("SetFocus")] == moved and given == [area.SORT_CHIPS["date"]]


def test_ok_opens_a_folder_in_place_with_folders_first_and_songs_by_file_name(tree):
    tree.first()
    tree.area.music_tree()
    tree.press("Rock")
    assert tree.rows() == ["Jazz", "Rock", "Alpha", "Live", "Two", "Ten"] and tree.read == [ROCK]
    assert tree.rows("depth") == ["0", "0", "1", "1", "1", "1"] and tree.rows("folder") == ["1", "1", "1", "1", "", ""]
    assert tree.rows("open")[1] == "1" and tree.rows("thumb")[3:5] == ["live.jpg", "2.jpg"]
    assert tree.rows("second")[4:] == ["A, B", ""] and tree.rows("facts")[4:] == ["3:45", ""]
    assert "SetFocus(55,1,absolute)" in tree.done
    tree.press("Live")
    assert tree.rows()[3:5] == ["Live", "a.flac"] and tree.rows("facts")[4] == "1:02:03"
    tree.press("Rock")
    assert tree.rows() == ["Jazz", "Rock"]
    tree.press("Rock")
    assert tree.rows() == ["Jazz", "Rock", "Alpha", "Live", "a.flac", "Two", "Ten"] and tree.read == [ROCK, LIVE]


@pytest.mark.parametrize("order,folders", [("", ["Alpha", "Live"]), ("name,desc", ["Live", "Alpha"]), ("date,desc", ["Live", "Alpha"]), ("date,asc", ["Alpha", "Live"])])
def test_the_folders_inside_follow_the_order_of_the_header_and_the_songs_do_not(tree, order, folders):
    tree.labels["Skin.String(music_sort)"] = order
    tree.first()
    tree.area.music_tree()
    tree.press("Rock")
    assert tree.rows()[2:] == [*folders, "Two", "Ten"]


def test_ok_on_a_remote_opens_the_folder(tree):
    """The key goes to the helper first, whose guard against a held key then lets Kodi press the row."""
    tree.first()
    tree.area.music_tree()
    tree.labels.update({"System.CurrentControlID": "55", "Container.FolderPath": tree.area.music.ALBUMS})
    tree.library.once = tree.guard

    def kodi(command, *_):
        tree.done.append(command)
        if command == "Action(Select)":
            tree.area.music_tree_ok("1")
    tree.area.xbmc.executebuiltin = kodi
    tree.area.ok()
    assert tree.rows()[2:4] == ["Alpha", "Live"]


def test_a_folder_says_it_is_loading_while_it_is_read(tree):
    seen = []
    tree.first()
    tree.area.music_tree()
    call = tree.call
    tree.area.kodi.call = lambda *given: seen.append(tree.rows("loading")) or call(*given)
    tree.press("Rock")
    assert seen == [["", "1"]] and set(tree.rows("loading")) == {""}


def test_ok_on_a_song_plays_its_folder_from_that_song_on(tree):
    tree.first()
    tree.area.music_tree()
    tree.press("Rock")
    tree.press("Ten")
    assert tree.queued == [([f"{ROCK}2.mp3", f"{ROCK}10.mp3"], {"first": 1, "source": "Rock", "folder": ROCK})]


@pytest.mark.parametrize("how,shuffled", [("ordered", False), ("shuffled", True)])
def test_the_buttons_of_a_folder_row_play_all_of_it(tree, how, shuffled):
    tree.first()
    tree.area.music_tree()
    tree.labels.update({"Container(55).CurrentItem": "1", "Container(55).Position": "0"})
    tree.area.music_tree_play("1", how)
    assert tree.opened == [{"item": {"directory": ROCK, "recursive": True, "media": "music"}, "options": {"shuffled": shuffled}}]
    assert tree.home.getProperty("source") == f"Rock|{ROCK}"


def menu(tree, button, item):
    shown = []
    tree.area.kodi.show_sheet = lambda *given, **_: shown.append(given)
    tree.labels.update({"System.CurrentControlID": button, "Container(55).CurrentItem": str(item), "Container(55).Position": "0",
                        "Container(51).ListItem.FileNameAndPath": "/wrong.mp3", "Container(51).ListItem.DBID": "9"})
    tree.area.open_menu("row")
    return shown, {name: tree.home.getProperty(f"lm.menu.{name}") for name in ("file", "kind", "title", "folder", "song", "artist", "cover")}


@pytest.mark.parametrize("button,item", [("55", 2), ("5601", 1), ("5611", 1)])
def test_the_menu_of_a_folder_row_is_about_that_folder(tree, button, item):
    tree.first()
    tree.area.music_tree()
    shown, asked = menu(tree, button, item)
    assert shown and asked == {"file": ROCK, "kind": "folder", "title": "Rock", "folder": "1", "song": "", "artist": "", "cover": ""}


def test_play_now_in_the_menu_of_a_song_is_ok_on_it(tree):
    tree.first()
    tree.area.music_tree()
    tree.press("Rock")
    shown, asked = menu(tree, "55", 5)
    assert shown and asked == {"file": f"{ROCK}2.mp3", "kind": "track", "title": "Two", "folder": "", "song": "", "artist": "A, B", "cover": "2.jpg"}
    assert tree.area.menu_songs() == [{"file": f"{ROCK}2.mp3", "title": "Two", "artist": "A, B", "album": "", "cover": "2.jpg"}]
    tree.area.play_row()
    assert tree.queued == [([f"{ROCK}2.mp3", f"{ROCK}10.mp3"], {"first": 0, "source": "Rock", "folder": ROCK})]


def many(tree, count=320):
    tree.disk[ROCK] = [song(f"{ROCK}{number}.mp3", f"s{number}") for number in range(count)]
    tree.first(["Rock", ROCK, "", ""])
    tree.area.music_tree()
    tree.press("Rock")


def test_a_long_tree_goes_on_with_load_more_and_a_step_has_no_menu(tree):
    many(tree)
    assert len(tree.rows()) == 301 and tree.rows()[-1] == "Load more"
    assert menu(tree, "55", 301)[0] == []
    tree.press("Load more")
    assert tree.rows()[0] == "Back" and len(tree.rows()) == 22


def test_ok_on_a_song_of_the_second_page_still_plays_the_whole_folder(tree):
    many(tree)
    tree.press("Load more")
    tree.press("s300")
    files, asked = tree.queued[0]
    assert len(files) == 320 and files[asked["first"]] == f"{ROCK}300.mp3"


def opened_tree(tree):
    tree.first()
    tree.area.music_tree()
    tree.press("Rock")
    tree.press("Live")


def test_a_list_loaded_again_keeps_the_open_folders_and_the_row_of_the_focus(tree):
    opened_tree(tree)
    tree.labels["Container(55).CurrentItem"] = "2"
    tree.done.clear()
    tree.disk[ROCK].append(folder(f"{ROCK}Beta/"))
    tree.first(["Rock", ROCK, "", ""], ["Jazz", JAZZ, "", ""])
    tree.true.add("Integer.IsEqual(Container(55).NumItems,8)")
    tree.area.music_tree()
    assert tree.rows() == ["Rock", "Alpha", "Beta", "Live", "a.flac", "Two", "Ten", "Jazz"]
    assert tree.done == ["Control.Move(55,-1)"], "Rock has moved from the second place to the first"


def test_a_folder_that_is_gone_is_forgotten_and_one_under_a_closed_folder_stays_open(tree):
    opened_tree(tree)
    tree.press("Rock")
    tree.area.music_tree()
    tree.press("Rock")
    assert tree.rows()[3:5] == ["Live", "a.flac"]
    tree.disk[ROCK] = [song(f"{ROCK}2.mp3")]
    tree.area.music_tree()
    assert tree.rows() == ["Jazz", "Rock", "2.mp3"]
    assert tree.library.tree_state("music")["expanded"] == {ROCK}
    tree.first(["Jazz", JAZZ, "", ""])
    tree.area.music_tree()
    assert tree.library.tree_state("music")["expanded"] == set()


@pytest.mark.parametrize("mode,setting,button", [("tree", "Skin.SetBool(music_tree)", 517), ("tiles", "Skin.Reset(music_tree)", 516)])
def test_a_view_button_sets_the_choice_loads_the_list_again_and_keeps_the_focus(tree, mode, setting, button):
    given = []
    tree.area.give_focus = given.append
    tree.area.music_view(mode)
    assert tree.done == [setting, "Container.Refresh"] and given == [button]


@pytest.mark.parametrize("item,quick,done", [("3", True, "SetFocus(55,0,absolute)"), ("1", False, "Action(Back)"), ("3", False, "Action(Back)")])
def test_back_from_further_down_goes_to_the_first_row_first(tree, item, quick, done):
    tree.labels.update({"Container.FolderPath": tree.area.music.ALBUMS, "System.CurrentControlID": "55"})
    tree.true = {"!Skin.HasSetting(no_quick_jumps) + Integer.IsGreater(Container(55).CurrentItem,1)"} if quick else set()
    tree.area.music_back()
    assert tree.done == [done]


def test_the_queue_of_a_folder_names_it_as_the_source(tree):
    """queue_up itself, not the stand-in of it."""
    from importlib import reload
    area = reload(tree.area)
    said = []
    area.queue_items = lambda files: [{"file": file} for file in files]
    area.clear_queue = lambda: None
    area.queue_size = lambda: 0
    area.kodi.call = lambda *_: "OK"
    area.keep = lambda *_: None
    area.remember_source = lambda *given, **asked: said.append((given, asked))
    area.playback.shuffle_options = lambda _: {}
    area.queue_up(["/music/Rock/a.mp3"], source="Rock", folder=ROCK)
    area.queue_up(["/music/Rock/a.mp3"], source="Evening")
    assert said == [(("Rock", ROCK), {"song": ""}), (("Evening", ""), {"song": "/music/Rock/a.mp3"})]


def test_the_skin_finds_the_commands(tree):
    assert {"music_view", "music_tree", "music_tree_ok", "music_tree_play"} <= set(tree.area.COMMANDS)
