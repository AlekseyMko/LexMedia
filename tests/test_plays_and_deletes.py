"""What played, deleted or did nothing against the word of the viewer."""
from types import SimpleNamespace

import pytest

from lexmedia import menu, segments, titles
from test_kodi_skin_file_safety import area  # noqa: F401
from test_kodi_skin_queue_edits import music_area  # noqa: F401

FILE = "/shows/Paper Cities/S01E01E02.mkv"
TWO = [{"episodeid": 1, "title": "First", "season": 1, "episode": 1, "file": FILE}, {"episodeid": 2, "title": "Second", "season": 1, "episode": 2, "file": FILE}]
OTHER = {"episodeid": 9, "title": "Elsewhere", "season": 1, "episode": 1, "file": "/shows/Other/S01E01E02.mkv"}


@pytest.fixture
def mixed(music_area, monkeypatch):
    """Kodi mixes the whole queue and finds the song that plays again: here it is the last of what was there."""
    area, player = music_area
    player.random, call, visible, put = False, player.call, player.visible, []

    def rpc(method, params):
        if method == "Playlist.GetProperties":
            return {"size": len(player.files)}
        if method == "Playlist.Add":
            put.append(player.random)
            player.files += [item["file"] for item in params["item"]]
        elif method == "Player.Open":
            player.at, player.audio = params["item"]["position"], True
        elif method == "Player.SetShuffle":
            player.random = params["shuffle"]
            if player.random:
                player.files.append(player.files.pop(player.at))
                player.at = len(player.files) - 1
        else:
            return call(method, params)
        return "OK"

    monkeypatch.setattr(area.kodi, "call", rpc)
    monkeypatch.setattr(area, "current_place", lambda: player.at)
    monkeypatch.setattr(area, "heard_all", lambda: True)
    monkeypatch.setattr(area, "queue_items", lambda files, numbers=(): [{"file": file} for file in files])
    monkeypatch.setattr(area, "wait_for", lambda ready: ready())
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: player.random if condition == "Playlist.IsRandom(music)" else visible(condition))
    return area, player, put


@pytest.mark.parametrize("count", [12, 700])
def test_a_shuffled_list_plays_every_song_from_its_first_place_on(mixed, count):
    area, player, _ = mixed
    songs = [f"/fixtures/Music/{number}.flac" for number in range(count)]
    area.queue_up(songs, shuffled=True)
    assert sorted(player.files) == sorted(songs) and player.random
    assert player.at == 0, "Kodi never plays what stands before the song it began with"


@pytest.fixture
def pressed(music_area, monkeypatch):
    """The page of a folder with its songs, below a sheet that fades out: Kodi gives an action to nobody until it has gone."""
    area, player = music_area
    self = SimpleNamespace(area=area, parent=False, fading=3, selected=[], row=None)
    songs = ["one", "two", "three"]

    def label(name):
        rows = [*([".."] if self.parent else []), *songs]
        return {"Container(51).ListItemAbsolute(0).Label": rows[0], "Container(51).NumItems": str(len(songs)), "Container.FolderPath": "/fixtures/Music/Jazz/"}.get(name, "")

    def visible(condition):
        if condition == f"Window.IsVisible({area.SHEET})":
            self.fading -= 1
            return self.fading >= 0
        return False

    def builtin(command, wait=False):
        if command.startswith("SetFocus(51,"):
            self.row = int(command.split(",")[1])
        if command == "Action(Select)" and self.fading < 0:
            self.selected.append([*([".."] if self.parent else []), *songs][self.row])

    monkeypatch.setattr(area, "label", label)
    monkeypatch.setattr(area, "remember_page", lambda *_: None)
    monkeypatch.setattr(area, "give_focus", lambda _: None)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", visible)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)

    def wait_for(ready):
        return any(ready() for _ in range(10))
    monkeypatch.setattr(area, "wait_for", wait_for)
    return self


@pytest.mark.parametrize("parent", [False, True])
@pytest.mark.parametrize("row, song", [(1, "one"), (3, "three")])
def test_play_in_the_menu_of_a_song_plays_that_song(pressed, parent, row, song):
    pressed.parent = parent
    pressed.area.tell(menu_kind="track", menu_row=str(row))
    pressed.area.play_row()
    assert pressed.selected == [song]


def test_play_in_the_menu_of_a_page_waits_for_the_sheet_as_well(pressed):
    pressed.area.tell(menu_kind="page")
    pressed.area.play_row()
    assert pressed.selected == ["one"]


def library(area, episodes):
    def call(method, params):
        if method == "Settings.GetSettingValue":
            return {"value": True}
        return {"episodes": episodes} if method == "VideoLibrary.GetEpisodes" else "OK"
    area.kodi.call.side_effect = call


def removed(area):
    return [args[1]["episodeid"] for args, _ in area.kodi.call.call_args_list if args[0] == "VideoLibrary.RemoveEpisode"]


def test_deleting_a_file_of_two_episodes_names_and_removes_both(area):
    library(area, [*TWO, OTHER])
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    question = area.xbmcgui.Dialog().yesno.call_args.args[1]
    assert "First" in question and "Second" in question and "Elsewhere" not in question
    area.xbmcvfs.delete.assert_called_once_with(FILE)
    assert removed(area) == [1, 2]


def test_a_file_of_two_episodes_that_stays_keeps_both(area):
    library(area, TWO)
    area.xbmcvfs.delete.return_value = False
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    assert not removed(area)


def test_the_page_of_a_show_is_read_again_after_its_episode_was_deleted(area, monkeypatch):
    library(area, TWO[:1])
    told = []
    monkeypatch.setattr(area, "changed", lambda titles=False: told.append(titles))
    monkeypatch.setattr(area, "stack", lambda: [{"kind": "tvshow", "id": 5}])
    monkeypatch.setattr(area, "page_is_open", lambda: True)
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    assert told == [True]


@pytest.mark.parametrize("path, can", [
    ("/films/Dusk.mkv", True), (r"C:\Films\Dusk.mkv", True), ("", False), ("stack:///films/a.avi , /films/b.avi", False),
    ("/films/Dusk/VIDEO_TS/VIDEO_TS.IFO", False), ("/films/Dusk/video_ts.ifo", False), (r"C:\Films\Dusk\VIDEO_TS\VIDEO_TS.IFO", False),
    ("/films/Dusk/VIDEO_TS/VTS_01_1.VOB", False), ("/films/Dusk/BDMV/index.bdmv", False), ("/films/Dusk/BDMV/STREAM/00001.m2ts", False)])
def test_a_disc_is_no_single_file(path, can):
    assert menu.deletable(path) is can


def seen(season, number, times=0):
    return {"season": season, "episode": number, "playcount": times}


@pytest.mark.parametrize("episodes, wanted", [
    ([seen(1, 1, 1), seen(1, 2), seen(0, 1, 1), seen(0, 2)], (1, 2)),
    ([seen(1, 1), seen(0, 1, 1), seen(0, 2)], (1, 1)),
    ([seen(1, 1, 1), seen(0, 1, 1), seen(0, 2)], (0, 2)),
    ([seen(1, 1, 1), seen(0, 1, 1)], (1, 1))])
def test_a_special_waits_until_the_seasons_are_seen(episodes, wanted):
    found = titles.next_episode(episodes)
    assert (found["season"], found["episode"]) == wanted


def test_the_other_episode_of_the_file_that_plays_is_not_the_next_one():
    third = {"season": 1, "episode": 3, "file": "/shows/Paper Cities/S01E03.mkv"}
    assert segments.following([*TWO, third], 1, 1, FILE) is third
    assert segments.following(TWO, 1, 1, FILE) is None


def test_view_details_opens_the_page(area, monkeypatch):
    opened = []
    monkeypatch.setattr(area, "open_page", lambda kind, ident, name="": opened.append((kind, ident, name)))
    area.act("details", {"title": "Dusk"}, "movie", 4)
    area.act("details", {"title": "First", "showtitle": "Paper Cities"}, "episode", 1)
    assert opened == [("movie", 4, "Dusk"), ("episode", 1, "Paper Cities")]


@pytest.mark.parametrize("entry", menu.entries({"playcount": 0, "trailer": "x", "setid": 1, "resume": {"position": 9}}, "movie", "home"))
def test_every_entry_of_the_menu_does_something(area, monkeypatch, entry):
    done = []
    for name in ("start_rating", "start_add", "remove_from_set", "fix_match", "delete_item", "play_title", "mark", "changed", "open_page", "file_info"):
        monkeypatch.setattr(area, name, lambda *_, **more: done.append(entry))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *_: done.append(entry))
    from lexmedia import area_edit
    monkeypatch.setattr(area_edit, "open_editor", lambda *_: done.append(entry))
    monkeypatch.setattr(area_edit, "quick_tag", lambda *_: done.append(entry))
    area.act(entry, {"title": "Dusk", "trailer": "x", "setid": 1}, "movie", 4)
    assert done


@pytest.mark.parametrize("music", [False, True])
def test_a_playlist_with_one_entry_holds_it(area, tmp_path, music):
    """Kodi opens a playlist as a folder from two entries on and refuses the question for less."""
    folder = area.PLAYLIST_MUSIC_FOLDER if music else area.PLAYLIST_FOLDER
    path = tmp_path / "playlists" / ("music" if music else "video") / "One.m3u"
    path.write_text("#EXTM3U\n#EXTINF:0,Dusk\n/media/Dusk.mkv\n")

    def call(method, params):
        if method == "Files.GetFileDetails":
            assert params["file"] == "/media/Dusk.mkv" and params["media"] == ("music" if music else "video")
            return {"filedetails": {"file": "/media/Dusk.mkv", "label": "Dusk", "type": "movie", "id": 3}}
        return {}
    area.kodi.call.side_effect = call
    (item,) = area.playlist_items(folder + "One.m3u", music)
    assert (item["file"], item["label"]) == ("/media/Dusk.mkv", "Dusk")


def test_a_lone_entry_that_kodi_does_not_know_keeps_its_file(area, tmp_path):
    (tmp_path / "playlists/video/One.m3u").write_text("/asleep/Dusk.mkv\n")
    area.kodi.call.side_effect = lambda *_: {}
    (item,) = area.playlist_items(area.PLAYLIST_FOLDER + "One.m3u")
    assert (item["file"], item["label"]) == ("/asleep/Dusk.mkv", "Dusk.mkv")


@pytest.mark.parametrize("held", ["", "#EXTM3U\n", "/a.mkv\n/b.mkv\n"])
def test_an_empty_or_a_longer_playlist_is_what_kodi_says(area, tmp_path, held):
    (tmp_path / "playlists/video/List.m3u").write_text(held)
    area.kodi.call.side_effect = lambda *_: {}
    assert area.playlist_items(area.PLAYLIST_FOLDER + "List.m3u") == []
