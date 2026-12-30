"""Music folders as a tree: the first level is the list of tiles, one more folder is read when it is opened."""
import json
import sys
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from drawn_tree import label_of_a_row

ROCK, JAZZ = "/music/Rock/", "/music/Jazz/"
LIVE = f"{ROCK}Live/"
ADDON = "plugin://plugin.audio.radio/"
ADDON_TOP = f"{ADDON}?list=top"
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
    ADDON: [{**song(f"{ADDON}play?id=2", "Second"), "label": "Second"}, {**folder(ADDON_TOP), "label": "...Top"}],
    ADDON_TOP: [{**song(f"{ADDON}play?id=9", "Nine"), "label": "Nine"}, {**song(f"{ADDON}play?id=1", "One"), "label": "One"}, {**folder(ADDON), "label": "Home"}],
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
        self.at, self.stamp, self.down, self.library_songs = None, b"1", set(), []
        area.music_names = SimpleNamespace(stamp=lambda *_: self.stamp)
        area.music_scope = lambda: (("/music/",), [])
        xbmc = area.xbmc
        xbmc.getInfoLabel = self.label
        xbmc.getCondVisibility = lambda condition: condition in self.true or condition == f"Integer.IsEqual(Container(55).NumItems,{len(self.rows())})"
        xbmc.executebuiltin = self.builtin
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

    def label(self, name):
        if name == "Container(55).CurrentItem" and self.at is not None:
            return str(self.at + 1)
        return label_of_a_row(name,"lm.mtree", self.home, self.at, self.at) or self.labels.get(name, "")

    def builtin(self, command, *_):
        if command.startswith("SetProperty("):
            self.home.setProperty(*command[len("SetProperty("):].split(",")[:2])
            return
        if command == "ClearProperty(lm.turning,home)":
            self.home.clearProperty("lm.turning")
            return
        self.done.append(command)
        if command.startswith("Control.Move(55,"):
            self.at += int(command[len("Control.Move(55,"):-1])
        if command.startswith("SetFocus(55,"):
            self.at = int(command.split(",")[1])

    def call(self, method, params):
        if method == "AudioLibrary.GetSongs":
            return {"songs": self.library_songs, "limits": {"start": 0, "end": len(self.library_songs), "total": len(self.library_songs)}}
        assert method == "Files.GetDirectory" and params["media"] == "music"
        self.read.append(params["directory"])
        if params["directory"] in self.down:
            return {}
        files = self.disk.get(params["directory"], [])
        return {"files": files, "limits": {"start": 0, "end": len(files), "total": len(files)}}

    def first(self, *tiles):
        self.home.setProperty("lm.mtree.first", json.dumps(tiles or [["Jazz", JAZZ, "jazz.jpg", ""], ["Rock", ROCK, "", ""]]))

    def show(self, *tiles):
        self.first(*tiles)
        self.area.music_tree()

    def selected(self):
        return self.rows()[self.at]

    def rows(self, field="name"):
        return [self.home.getProperty(f"lm.mtree.{at}.{field}") for at in range(int(self.home.getProperty("lm.mtree.count") or 0))]

    def stamp_of(self, name):
        return self.rows("stamp")[self.rows().index(name)]

    def press(self, name):
        self.area.music_tree_ok(self.stamp_of(name))


def test_the_first_level_is_the_list_of_tiles_and_reads_nothing(tree):
    tree.first()
    tree.area.music_tree()
    assert tree.rows() == ["Jazz", "Rock"] and not tree.read
    assert tree.rows("thumb") == ["jazz.jpg", ""] and tree.rows("folder") == ["1", "1"] and tree.rows("depth") == ["0", "0"]


def test_the_first_rows_do_not_wait_for_the_library(tree):
    seen = []
    tree.area.music_names.stamp = lambda *_: seen.append(tree.rows()) or b"1"
    tree.show()
    assert seen == [["Jazz", "Rock"]]


def test_kodi_that_ends_stops_the_reading(tree):
    looked = []
    tree.show()
    tree.press("Rock")
    tree.press("Live")
    tree.read.clear()
    tree.stamp = b"2"
    tree.area.xbmcvfs.exists = looked.append
    tree.area.xbmc.Monitor = lambda: SimpleNamespace(abortRequested=lambda: bool(tree.read), waitForAbort=lambda _: False)
    tree.area.music_tree()
    assert tree.read == [ROCK] and not looked


def test_a_reading_that_breaks_leaves_no_folder_loading(tree):
    tree.show()
    call = tree.area.kodi.call

    def broken(method, params):
        raise RuntimeError
    tree.area.kodi.call = broken
    with pytest.raises(RuntimeError):
        tree.press("Rock")
    tree.area.kodi.call = call
    tree.press("Rock")
    assert tree.rows("loading") == [""] * len(tree.rows()) and "Alpha" in tree.rows()


@pytest.mark.parametrize("first,chosen,known", [(True, True, True), (True, False, False), (False, True, False)])
def test_a_helper_that_starts_anew_knows_the_rows_on_screen(tree, first, chosen, known):
    tree.true = {"Skin.HasSetting(music_tree)"} if chosen else set()
    if first:
        tree.first()
    tree.area.know_tree_again()
    assert bool(tree.area.TREE_STATE["rows"]) == known and bool(tree.home.getProperty("lm.mtree.count")) == known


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
    wanted = [["Rock", ROCK, "", "album.jpg"], ["Jazz", JAZZ, "jazz.jpg", ""]] if chosen else []
    assert json.loads(tree.home.getProperty("lm.mtree.first") or "[]") == wanted


def test_the_list_opens_without_a_look_for_folder_pictures(tree):
    tree.area.xbmcvfs.exists = lambda path: pytest.fail("the plugin waits for the disk")
    tree.area.hand_over([{"label": "Rock", "path": ROCK, "cover": ""}])


def test_a_folder_picture_follows_the_rows_and_comes_before_the_cover_of_the_album(tree):
    before, there = [], {f"{ROCK}folder.jpg", f"{ROCK}Alpha/folder.jpg"}

    def exists(path):
        before.append(tree.rows("thumb"))
        return path in there
    tree.area.xbmcvfs.exists = exists
    tree.show(["Jazz", JAZZ, "jazz.jpg", ""], ["Rock", ROCK, "", "album.jpg"])
    assert before == [["jazz.jpg", "album.jpg"]] and tree.rows("thumb") == ["jazz.jpg", f"{ROCK}folder.jpg"]
    tree.press("Rock")
    assert tree.rows("thumb")[2:4] == [f"{ROCK}Alpha/folder.jpg", "live.jpg"] and len(before) == 2, "only the folders that are new are looked at"
    tree.area.music_tree()
    assert tree.rows("thumb")[1:3] == [f"{ROCK}folder.jpg", f"{ROCK}Alpha/folder.jpg"] and len(before) == 2
    there.discard(f"{ROCK}folder.jpg")
    tree.stamp = b"2"
    tree.area.music_tree()
    assert tree.rows("thumb")[1:3] == ["album.jpg", f"{ROCK}Alpha/folder.jpg"] and len(before) == 4, "looked for anew once something has changed"


def test_folder_pictures_are_looked_for_on_the_page_that_shows_and_none_is_an_answer(tree):
    asked = []
    tree.area.xbmcvfs.exists = lambda path: asked.append(path)
    tree.disk[ROCK] = [folder(f"{ROCK}{number:03}/") for number in range(320)]
    tree.show(["Rock", ROCK, "r.jpg", ""])
    tree.press("Rock")
    assert len(asked) == 299 and asked[-1] == f"{ROCK}298/folder.jpg"
    tree.press("Load more")
    assert len(asked) == 320
    tree.press("Back")
    assert len(asked) == 320


def test_an_add_on_is_not_asked_for_folder_pictures(tree):
    tree.area.xbmcvfs.exists = lambda path: pytest.fail("Kodi says yes to every address of an add-on")
    tree.show(["Radio", ADDON, "", ""])
    tree.press("Radio")
    assert tree.rows("thumb") == ["", "", ""]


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
    assert not [done for done in tree.done if done.startswith("SetFocus")], "the rows come in below the one that was pressed"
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
            tree.press("Rock")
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
    assert tree.queued == [([f"{ROCK}2.mp3", f"{ROCK}10.mp3"], {"first": 1, "source": "Rock", "folder": ROCK, "song_ids": [0, 0]})]


@pytest.mark.parametrize("how,shuffled", [("ordered", False), ("shuffled", True)])
def test_the_buttons_of_a_folder_row_play_all_of_it(tree, how, shuffled):
    tree.first()
    tree.area.music_tree()
    tree.area.music_tree_play(how, tree.stamp_of("Rock"))
    assert tree.opened == [{"item": {"directory": ROCK, "recursive": True, "media": "music"}, "options": {"shuffled": shuffled}}]
    assert tree.home.getProperty("source") == f"Rock|{ROCK}"


def menu(tree, button, item):
    shown = []
    tree.area.kodi.show_sheet = lambda *given, **_: shown.append(given)
    tree.at = item - 1
    tree.labels.update({"System.CurrentControlID": button,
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
    assert tree.queued == [([f"{ROCK}2.mp3", f"{ROCK}10.mp3"], {"first": 0, "source": "Rock", "folder": ROCK, "song_ids": [0, 0]})]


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
    tree.at = 1
    tree.done.clear()
    tree.disk[ROCK].append(folder(f"{ROCK}Beta/"))
    tree.show(["Rock", ROCK, "", ""], ["Jazz", JAZZ, "", ""])
    assert tree.rows() == ["Rock", "Alpha", "Beta", "Live", "a.flac", "Two", "Ten", "Jazz"]
    assert tree.done == ["Control.Move(55,-1)"], "Rock has moved from the second place to the first"


def test_a_folder_that_is_gone_is_forgotten_and_one_under_a_closed_folder_stays_open(tree):
    opened_tree(tree)
    tree.press("Rock")
    tree.stamp = b"2"
    tree.area.music_tree()
    tree.press("Rock")
    assert tree.rows()[3:5] == ["Live", "a.flac"]
    tree.disk[ROCK] = [song(f"{ROCK}2.mp3")]
    tree.stamp = b"3"
    tree.area.music_tree()
    assert tree.rows() == ["Jazz", "Rock", "2.mp3"]
    assert tree.area.TREE_STATE["expanded"] == {ROCK}
    tree.show(["Jazz", JAZZ, "", ""])
    assert tree.area.TREE_STATE["expanded"] == set()


def test_a_listing_with_nothing_changed_reads_nothing_and_takes_the_covers_over(tree):
    opened_tree(tree)
    tree.read.clear()
    tree.show(["Jazz", JAZZ, "new.jpg", ""], ["Rock", ROCK, "", "album.jpg"])
    assert not tree.read and tree.rows("thumb")[:2] == ["new.jpg", "album.jpg"] and len(tree.rows()) == 7


@pytest.mark.parametrize("change", ["scan", "order", "refresh"])
def test_a_listing_after_a_change_reads_the_open_folders_and_no_other(tree, change):
    opened_tree(tree)
    tree.press("Jazz")
    tree.press("Jazz")
    tree.read.clear()
    tree.disk[LIVE].append(song(f"{LIVE}b.flac"))
    if change == "scan":
        tree.stamp = b"2"
    elif change == "order":
        tree.labels["Skin.String(music_sort)"] = "name,desc"
    else:
        tree.area.scan = lambda: None
        tree.area.refresh()
    tree.area.music_tree()
    assert tree.read == [ROCK, LIVE] and "b.flac" in tree.rows()


def held(tree, path):
    """The disk has its answer for the first question about this folder, and gives it only when told."""
    asked, answer, call = Event(), Event(), tree.area.kodi.call

    def slow(method, params):
        found = call(method, params)
        if params.get("directory") == path and not asked.is_set():
            asked.set()
            assert answer.wait(10)
        return found
    tree.area.kodi.call = slow
    return asked, answer


def pressed(tree, at):
    thread = Thread(target=tree.area.music_tree_ok, args=(tree.rows("stamp")[at],), daemon=True)
    thread.start()
    return thread


def test_ok_on_another_row_while_a_folder_is_read_is_about_that_row_and_does_not_wait(tree):
    tree.show(["Rock", ROCK, "", ""], ["Jazz", JAZZ, "", ""])
    asked, answer = held(tree, ROCK)
    first = pressed(tree, 0)
    assert asked.wait(5)
    second = pressed(tree, 1)
    second.join(1)
    waits, shown = second.is_alive(), tree.rows()
    answer.set()
    first.join(5)
    second.join(5)
    assert not waits and shown == ["Rock", "Jazz", "x.mp3"]
    assert tree.rows() == ["Rock", "Alpha", "Live", "Two", "Ten", "Jazz", "x.mp3"]


def test_a_second_ok_while_a_folder_is_read_only_closes_it(tree):
    tree.show(["Rock", ROCK, "", ""], ["Jazz", JAZZ, "", ""])
    asked, answer = held(tree, ROCK)
    first = pressed(tree, 0)
    assert asked.wait(5)
    second = pressed(tree, 0)
    second.join(1)
    waits, still_open = second.is_alive(), tree.rows("open")
    answer.set()
    first.join(5)
    second.join(5)
    assert not waits and still_open == ["", ""] and tree.rows() == ["Rock", "Jazz"] and tree.read == [ROCK]
    tree.press("Rock")
    assert len(tree.rows()) == 6 and tree.read == [ROCK], "what was read is kept"


def test_the_selection_stays_where_the_viewer_went_during_a_reading(tree):
    tree.show(["Rock", ROCK, "", ""], ["Jazz", JAZZ, "", ""])
    tree.at = 0
    asked, answer = held(tree, ROCK)
    first = pressed(tree, 0)
    assert asked.wait(5)
    tree.at = 1
    answer.set()
    first.join(5)
    assert len(tree.rows()) == 6 and tree.selected() == "Jazz"


def test_an_answer_from_before_a_change_is_not_taken(tree):
    tree.show(["Rock", ROCK, "", ""])
    asked, answer = held(tree, ROCK)
    first = pressed(tree, 0)
    assert asked.wait(5)
    tree.disk[ROCK] = [song(f"{ROCK}new.mp3")]
    tree.stamp = b"2"
    changed = Thread(target=tree.area.music_tree, daemon=True)
    changed.start()
    changed.join(1)
    answer.set()
    first.join(5)
    changed.join(5)
    assert tree.rows() == ["Rock", "new.mp3"]


def test_of_several_rows_of_one_folder_the_selection_stays_on_the_nearest(tree):
    same = {**folder(f"{ADDON}?same"), "label": "Same"}
    tree.disk.update({f"{ADDON}a/": [same], f"{ADDON}b/": [same]})
    tree.show(["A", f"{ADDON}a/", "", ""], ["Jazz", JAZZ, "", ""], ["B", f"{ADDON}b/", "", ""])
    tree.press("A")
    tree.press("B")
    assert tree.rows() == ["A", "Same", "Jazz", "B", "Same"]
    tree.at = 4
    tree.press("Jazz")
    assert tree.rows() == ["A", "Same", "Jazz", "x.mp3", "B", "Same"] and tree.at == 5


def test_a_source_with_songs_of_its_own_shows_no_folder_of_the_first_level_again(tree):
    tree.disk["/music/"] = [folder(ROCK), folder(JAZZ), folder("/music/New/"), song("/music/loose.mp3")]
    tree.show(["Jazz", JAZZ, "", ""], ["music", "/music/", "", ""], ["Rock", ROCK, "", ""])
    tree.press("music")
    assert tree.rows() == ["Jazz", "music", "New", "loose.mp3", "Rock"]


def test_folders_have_the_names_they_have_on_the_disk(tree):
    """Kodi gives a folder with one album the name of the album."""
    several, web, hidden, local = "multipath://%2fa%2fMix/%2fb%2fMix/", "davs://host/My%20Music/", "davs://host/%2eold/", f"{JAZZ}100%25/"
    tree.disk[JAZZ] = [{**folder(path), "label": "Name of the album"} for path in (several, web, hidden, local, "smb://nas/50%20/")]
    tree.disk[several] = [song("/a/Mix/1.mp3")]
    tree.show()
    tree.press("Jazz")
    assert tree.rows() == ["Jazz", "100%25", "50%20", "Mix", "My Music", "Rock"]
    tree.press("Mix")
    tree.press("1.mp3")
    assert tree.queued[0][1]["source"] == "Mix" and not tree.queued[0][1]["folder"], "the playing screen looks for the song below the folder that is named"


def test_an_add_on_shows_what_kodi_gives_as_it_is(tree):
    tree.show(["Radio", ADDON, "", ""])
    tree.press("Radio")
    assert tree.rows() == ["Radio", "...Top", "Second"]
    tree.press("...Top")
    assert tree.read == [ADDON, ADDON_TOP] and tree.rows() == ["Radio", "...Top", "Nine", "One", "Second"], "its own order"
    tree.press("One")
    files, asked = tree.queued[0]
    assert files == [f"{ADDON}play?id=9", f"{ADDON}play?id=1"] and asked["first"] == 1 and asked["source"] == "...Top"


def test_a_folder_of_an_add_on_that_leads_back_to_one_above_it_ends_there(tree):
    tree.disk.update({f"{ADDON}a": [folder(f"{ADDON}b")], f"{ADDON}b": [folder(f"{ADDON}a"), song(f"{ADDON}play", "One")]})
    tree.disk[ADDON] = [folder(f"{ADDON}a")]
    tree.show(["Radio", ADDON, "", ""])
    for name in ("Radio", "a", "b"):
        tree.press(name)
    assert tree.rows() == ["Radio", "a", "b", "One"] and tree.read == [ADDON, f"{ADDON}a", f"{ADDON}b"]


def test_a_folder_that_does_not_answer_closes_with_a_message_and_opens_the_next_time(tree):
    said = []
    tree.area.xbmcgui.Dialog = lambda: SimpleNamespace(notification=lambda *given: said.append(given[:2]))
    tree.labels.update({"$LOCALIZE[257]": "Error", "$LOCALIZE[15301]": "Could not connect"})
    tree.show()
    tree.down.add(ROCK)
    tree.press("Rock")
    assert tree.rows() == ["Jazz", "Rock"] and set(tree.rows("open")) == {""} and said == [("Error", "Could not connect")]
    tree.down.clear()
    tree.press("Rock")
    assert len(tree.rows()) == 6 and len(said) == 1


def test_an_empty_folder_opens_without_a_message(tree):
    tree.area.xbmcgui.Dialog = lambda: pytest.fail("the folder has answered")
    tree.disk[ROCK] = []
    tree.show()
    tree.press("Rock")
    assert tree.rows("open") == ["", "1"]


def test_a_cue_sheet_plays_from_the_first_song_of_the_pressed_file_on(tree):
    tree.disk[JAZZ] = [song(f"{JAZZ}{name}") for name in ("1 loose.mp3", "2 album.flac", "3 single.mp3")]
    tree.library_songs = [{"file": f"{JAZZ}{name}", "disc": disc, "track": track, "songid": number} for name, disc, track, number in (
        ("3 single.mp3", 0, 1, 40), ("2 album.flac", 2, 1, 31), ("2 album.flac", 1, 2, 33), ("2 album.flac", 1, 1, 35))]
    tree.true.add("Library.HasContent(music)")
    tree.show()
    tree.press("Jazz")
    tree.press("3 single.mp3")
    tree.press("2 album.flac")
    assert [asked["song_ids"] for _, asked in tree.queued] == [[0, 35, 33, 31, 40]] * 2 and [asked["first"] for _, asked in tree.queued] == [4, 1]
    assert tree.queued[0][0] == [f"{JAZZ}1 loose.mp3", *[f"{JAZZ}2 album.flac"] * 3, f"{JAZZ}3 single.mp3"]


def by_press(tree, at):
    tree.area.music_tree_ok(tree.rows("stamp")[at])


def by_menu(tree, at):
    assert menu(tree, "55", at + 1)[0]
    tree.area.play_row()


WAYS = pytest.mark.parametrize("play", [by_press, by_menu])
FIRST, SHARED, LAST = (f"{ADDON}play?id={number}" for number in (1, 2, 3))


def asked_of(tree):
    (files, asked), = tree.queued
    return files, asked["first"], asked["source"]


@WAYS
@pytest.mark.parametrize("at,queue", [(2, ([FIRST, SHARED], 1, "A")), (4, ([SHARED, LAST], 0, "B"))])
def test_a_song_that_stands_in_two_folders_plays_the_one_it_was_pressed_in(tree, play, at, queue):
    tree.disk.update({f"{ADDON}a": [song(FIRST, "One"), song(SHARED, "Two")], f"{ADDON}b": [song(SHARED, "Also two"), song(LAST, "Three")]})
    tree.show(["A", f"{ADDON}a", "", ""], ["B", f"{ADDON}b", "", ""])
    tree.press("A")
    tree.press("B")
    assert tree.rows() == ["A", "One", "Two", "B", "Also two", "Three"]
    play(tree, at)
    assert asked_of(tree) == queue


@WAYS
@pytest.mark.parametrize("at,first", [(2, 0), (4, 2)])
def test_a_song_that_stands_twice_in_a_folder_plays_from_where_it_was_pressed(tree, play, at, first):
    tree.disk[f"{ADDON}a"] = [folder(f"{ADDON}inner"), song(SHARED, "Two"), song(FIRST, "One"), song(SHARED, "Two")]
    tree.show(["A", f"{ADDON}a", "", ""])
    tree.press("A")
    play(tree, at)
    assert asked_of(tree) == ([SHARED, FIRST, SHARED], first, "A")


@WAYS
@pytest.mark.parametrize("at,source", [(2, "Evening"), (5, "Morning")])
def test_a_folder_below_two_others_is_named_as_it_was_where_the_song_was_pressed(tree, play, at, source):
    inner = f"{ADDON}inner"
    tree.disk.update({f"{ADDON}a": [{**folder(inner), "label": "Evening"}], f"{ADDON}b": [{**folder(inner), "label": "Morning"}], inner: [song(SHARED, "Two")]})
    tree.show(["A", f"{ADDON}a", "", ""], ["B", f"{ADDON}b", "", ""])
    for name in ("A", "B", "Evening"):
        tree.press(name)
    assert tree.rows() == ["A", "Evening", "Two", "B", "Morning", "Two"]
    play(tree, at)
    assert asked_of(tree) == ([SHARED], 0, source)


@WAYS
def test_a_cue_sheet_that_stands_twice_plays_from_its_first_song_where_it_was_pressed(tree, play):
    sheet, loose = f"{JAZZ}album.flac", f"{JAZZ}loose.mp3"
    tree.disk.update({f"{ADDON}a": [song(loose), song(sheet)], f"{ADDON}b": [song(sheet), song(loose), song(sheet)]})
    tree.library_songs = [{"file": sheet, "disc": 1, "track": track, "songid": 30 + track} for track in (2, 1)]
    tree.true.add("Library.HasContent(music)")
    tree.show(["A", f"{ADDON}a", "", ""], ["B", f"{ADDON}b", "", ""])
    tree.press("A")
    tree.press("B")
    play(tree, 6)
    assert asked_of(tree) == ([sheet, sheet, loose, sheet, sheet], 3, "B") and tree.queued[0][1]["song_ids"] == [31, 32, 0, 31, 32]


def test_the_menu_of_a_song_stays_about_it_while_its_folder_is_read_again(tree):
    tree.disk.update({f"{ADDON}a": [song(SHARED, "Two")], f"{ADDON}b": [song(SHARED, "Two")]})
    tree.show(["A", f"{ADDON}a", "", ""], ["B", f"{ADDON}b", "", ""])
    tree.press("A")
    tree.press("B")
    assert menu(tree, "55", 4)[0]
    tree.disk[f"{ADDON}b"] = [song(FIRST, "One"), song(SHARED, "Two")]
    tree.stamp = b"2"
    tree.area.music_tree()
    tree.area.play_row()
    assert asked_of(tree) == ([FIRST, SHARED], 1, "B")


def test_a_song_that_has_gone_from_its_folder_plays_nothing_from_another_one(tree):
    tree.disk.update({f"{ADDON}a": [song(SHARED, "Two")], f"{ADDON}b": [song(SHARED, "Two"), song(LAST, "Three")]})
    tree.show(["A", f"{ADDON}a", "", ""], ["B", f"{ADDON}b", "", ""])
    tree.press("A")
    tree.press("B")
    assert menu(tree, "55", 4)[0]
    tree.disk[f"{ADDON}b"] = [song(LAST, "Three")]
    tree.stamp = b"2"
    tree.area.music_tree()
    tree.area.play_row()
    assert not tree.queued


def test_the_queue_takes_songs_without_a_number_by_their_file(tree):
    from importlib import reload
    area, queued = reload(tree.area), []
    area.clear_queue = area.keep = area.remember_source = lambda *_, **__: None
    area.queue_size = lambda: 0
    area.queue.begun = lambda add, size, items, *_: queued.extend(items) or (0, len(items))
    area.kodi.call = lambda *_: "OK"
    area.playback.shuffle_options = lambda _: {}
    area.queue_up(["a.mp3", "b.flac", "b.flac"], song_ids=[0, 7, 8], source="Jazz", folder=JAZZ)
    assert queued == [{"file": "a.mp3"}, {"songid": 7}, {"songid": 8}]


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
