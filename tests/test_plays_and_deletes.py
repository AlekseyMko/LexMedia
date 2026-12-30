"""What played, deleted or did nothing against the word of the viewer."""
import contextlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_kodi_library import libraries_are
from lexmedia import menu, playlists, segments
from test_kodi_skin_file_safety import area  # noqa: F401
from test_kodi_skin_queue_edits import music_area  # noqa: F401

FILE = "/shows/Paper Cities/S01E01E02.mkv"
TWO = [{"episodeid": 1, "title": "First", "season": 1, "episode": 1, "file": FILE}, {"episodeid": 2, "title": "Second", "season": 1, "episode": 2, "file": FILE}]
OTHER = {"episodeid": 9, "title": "Elsewhere", "season": 1, "episode": 1, "file": "/shows/Other/S01E01E02.mkv"}


@pytest.fixture
def pressed(music_area, monkeypatch):
    """The page of a folder with its songs, below a sheet that fades out: until it has gone Kodi finds no list of the page and gives an action to nobody."""
    area, player = music_area
    self = SimpleNamespace(area=area, parent=False, fading=True, selected=[], row=None)
    def rows():
        return [*([".."] if self.parent else []), "one", "two", "three"]

    def label(name):
        page = {"Container(51).ListItemAbsolute(0).Label": rows()[0], "Container(51).NumItems": "3"}
        return "" if self.fading and name in page else {**page, "Container.FolderPath": "/fixtures/Music/Jazz/"}.get(name, "")

    def builtin(command, wait=False):
        if command.startswith("SetFocus(51,"):
            self.row = int(command.split(",")[1])
        if command == "Action(Select)" and not self.fading:
            self.selected.append(rows()[self.row])

    monkeypatch.setattr(area, "label", label)
    monkeypatch.setattr(area, "remember_page", lambda *_: None)
    monkeypatch.setattr(area, "give_focus", lambda _: None)
    monkeypatch.setattr(area, "play_directory", lambda _: self.selected.append("the folder"))
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: setattr(self, "fading", False))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    return self


@pytest.mark.parametrize("parent", [False, True])
@pytest.mark.parametrize("row, song", [(1, "one"), (3, "three")])
def test_play_in_the_menu_of_a_song_plays_that_song(pressed, parent, row, song):
    pressed.parent = parent
    pressed.area.tell(menu_kind="track", menu_row=str(row))
    pressed.area.queue_choice("play")
    assert pressed.selected == [song]


def test_play_in_the_menu_of_a_page_waits_for_the_sheet_as_well(pressed):
    pressed.area.tell(menu_kind="page")
    pressed.area.queue_choice("play")
    assert pressed.selected == ["one"]


@pytest.mark.parametrize("what", ["next", "end"])
def test_the_songs_of_a_page_are_read_once_the_sheet_has_gone(pressed, monkeypatch, what):
    queued = []
    monkeypatch.setattr(pressed.area, "menu_songs", lambda: "nothing" if pressed.fading else "the songs")
    monkeypatch.setattr(pressed.area, "enqueue", lambda songs, after: queued.append((songs, after)))
    pressed.area.queue_choice(what)
    assert queued == [("the songs", what == "next")]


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


def test_nothing_is_deleted_when_kodi_does_not_say_what_the_file_holds(area):
    library(area, [])
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    area.xbmcgui.Dialog().yesno.assert_not_called()
    area.xbmcvfs.delete.assert_not_called()
    assert not removed(area)


def test_nothing_is_asked_when_the_file_no_longer_holds_the_pressed_episode(area):
    library(area, TWO[1:])
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    area.xbmcgui.Dialog().yesno.assert_not_called()
    area.xbmcvfs.delete.assert_not_called()
    area.playlist_notice.assert_called_once_with("First", area.menu.texts("en")["delete_failed"])


@pytest.mark.parametrize("held, asked", [(TWO[:1], 1), (TWO, 2)], ids=["its title is not in the question", "its title is in the question"])
def test_the_question_comes_again_only_when_what_it_names_has_changed(area, held, asked):
    now = [dict(one) for one in held]
    library(area, now)

    def answer(*_, **__):
        now[0] = {**now[0], "title": "Renamed"}
        return True
    area.xbmcgui.Dialog().yesno.side_effect = answer
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    assert len(questions(area)) == asked
    area.xbmcvfs.delete.assert_called_once_with(FILE)


@pytest.mark.parametrize("sure", [True, False])
@pytest.mark.parametrize("before, after, named", [
    (TWO[:1], TWO, ["First", "Second"]),
    (TWO, TWO[:1], []),
    (TWO[:1], TWO[1:], ["Second"])], ids=["one more", "one less", "another one"])
def test_the_question_comes_again_when_the_file_holds_other_episodes_by_then(area, before, after, named, sure):
    """Another client may write to the library while the question is open."""
    held = [*before]
    library(area, held)

    def answer(*_, **buttons):
        held[:] = after
        return sure or area.xbmcgui.Dialog().yesno.call_count == 1
    area.xbmcgui.Dialog().yesno.side_effect = answer
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    assert len(questions(area)) == 2
    assert [name for name in ("First", "Second") if name in questions(area)[1][1]] == named
    assert area.xbmcvfs.delete.call_count == sure
    assert removed(area) == ([one["episodeid"] for one in after] if sure else [])


@pytest.mark.parametrize("answer", [{}, "OK"], ids=["refused", "said to be done"])
@pytest.mark.parametrize("kind, ident, item", [("episode", 1, TWO[0]), ("movie", 12, {"file": "/films/Dusk.mkv", "title": "Dusk"})])
def test_a_file_that_is_gone_is_told_and_the_screen_read_again_whatever_the_library_does(area, monkeypatch, kind, ident, item, answer):
    """Kodi says OK also for an entry that it could not take out, and an error only when it cannot open its library."""
    library(area, TWO)
    usual = area.kodi.call.side_effect
    area.kodi.call.side_effect = lambda method, params: answer if method.startswith("VideoLibrary.Remove") else files(item["file"]) if method == "Files.GetDirectory" else usual(method, params)
    told = []
    monkeypatch.setattr(area, "changed", lambda titles=False: told.append(titles))
    area.delete_item(kind, ident, item, area.menu.texts("en"))
    area.xbmcvfs.delete.assert_called_once_with(item["file"])
    assert removed(area) == ([1, 2] if kind == "episode" else [])
    area.playlist_notice.assert_called_once_with(item["title"], "File deleted")
    assert told == [True]
    area.xbmc.executebuiltin.assert_called_once_with("Container.Refresh")


def test_the_page_of_a_deleted_file_closes_though_its_entry_stays(area, monkeypatch):
    library(area, TWO)
    usual = area.kodi.call.side_effect
    area.kodi.call.side_effect = lambda method, params: {} if method == "VideoLibrary.RemoveEpisode" else usual(method, params)
    closed = []
    monkeypatch.setattr(area, "back", lambda: closed.append(True))
    monkeypatch.setattr(area, "stack", lambda: [{"kind": "episode", "id": 1}])
    monkeypatch.setattr(area, "page_is_open", lambda: True)
    area.delete_item("episode", 1, TWO[0], area.menu.texts("en"))
    assert closed == [True]
    area.area_home.refresh.assert_called_once_with("list")


FILM, OTHER_CUT = "/films/Dusk/Dusk.mkv", "/films/Dusk/Dusk directors cut.mkv"


def delete_film(area, *answers):
    """`answers` are what Kodi says of the versions of the film, each time it is asked."""
    told = iter(answers)

    def call(method, params):
        if method == "Files.GetDirectory":
            assert params["directory"] == "videodb://movies/videoversions/0/?mediaid=12"
            return next(told)
        return {"value": True} if method == "Settings.GetSettingValue" else "OK"
    area.kodi.call.side_effect = call
    area.delete_item("movie", 12, {"file": FILM, "title": "Dusk"}, area.menu.texts("en"))
    return any(args[0] == "VideoLibrary.RemoveMovie" for args, _ in area.kodi.call.call_args_list)


def files(*paths):
    return {"files": [{"file": path} for path in paths]}


def questions(area):
    return [asked.args for asked in area.xbmcgui.Dialog().yesno.call_args_list]


def of_one(area):
    return area.menu.texts("en")["delete_movie_title"], "Dusk.mkv\n/films/Dusk"


def of_more(area, *others):
    say = area.menu.texts("en")
    return say["delete_movie"], "\n".join([say["delete_file"], "Dusk.mkv", "/films/Dusk", "", say["delete_others"], *others])


def test_a_film_with_one_version_is_deleted_as_ever(area):
    assert delete_film(area, files(FILM), files(FILM))
    area.xbmcvfs.delete.assert_called_once_with(FILM)
    assert questions(area) == [of_one(area)]


def test_the_question_names_what_leaves_the_library_with_the_file(area):
    old = "/films/Dusk/Dusk old.mkv"
    assert delete_film(area, files(old, OTHER_CUT, FILM), files(FILM, OTHER_CUT, old))
    area.xbmcvfs.delete.assert_called_once_with(FILM)
    assert questions(area) == [of_more(area, "Dusk directors cut.mkv", "Dusk old.mkv")]


def test_a_film_with_more_versions_stays_after_cancel(area):
    area.xbmcgui.Dialog().yesno.return_value = False
    assert not delete_film(area, files(FILM, OTHER_CUT))
    area.xbmcvfs.delete.assert_not_called()
    area.playlist_notice.assert_not_called()


@pytest.mark.parametrize("sure", [True, False])
def test_the_question_comes_again_when_the_versions_changed_under_it(area, sure):
    area.xbmcgui.Dialog().yesno.side_effect = [True, sure]
    assert delete_film(area, files(FILM), files(FILM, OTHER_CUT), files(FILM, OTHER_CUT)) is sure
    assert area.xbmcvfs.delete.called is sure
    assert questions(area) == [of_one(area), of_more(area, "Dusk directors cut.mkv")]


@pytest.mark.parametrize("path, others, told", [
    ("/films/Dusk/HD/Dusk.mkv", ["/films/Dusk/4K/Dusk.mkv"], ["4K/Dusk.mkv"]),
    ("/films/Dusk/Dusk.mkv", ["/films/Dusk 4K/BDMV/index.bdmv", "/films/Dusk HD/BDMV/index.bdmv"], ["Dusk 4K/BDMV/index.bdmv", "Dusk HD/BDMV/index.bdmv"]),
    ("/films/Dusk/Dusk.mkv", ["stack:///films/Dusk/Dusk,, old cd1.avi , /films/Dusk/Dusk,, old cd2.avi"], ["Dusk, old cd1.avi"]),
    (r"C:\Films\Dusk.mkv", [r"C:\Films\Dusk cut.mkv"], ["Dusk cut.mkv"]),
    (r"C:\Films\Dusk.mkv", [r"D:\Films\Dusk.mkv", "smb://nas/films/Dusk.mkv"], [r"D:\Films\Dusk.mkv", "smb://nas/films/Dusk.mkv"]),
    ("/films/Dusk.mkv", ["/archive/Dusk.mkv"], ["/archive/Dusk.mkv"]),
    (r"C:\Films\Dusk.mkv", [r"C:\Archive\Dusk.mkv"], [r"C:\Archive\Dusk.mkv"]),
    (r"\\nas\films\Dusk.mkv", [r"\\attic\films\Dusk.mkv"], [r"\\attic\films\Dusk.mkv"]),
    ("/films/Dusk.mkv", ["smb://user:secret@nas/films/Dusk.mkv", "stack://ftp://user:secret@nas/Dusk cd1.avi , ftp://user:secret@nas/Dusk cd2.avi"],
     ["smb://nas/films/Dusk.mkv", "ftp://nas/Dusk cd1.avi"])])
def test_versions_are_named_so_that_they_differ(area, path, others, told):
    assert area.names_beside(path, others) == told


@pytest.mark.parametrize("answer", [{}, files(), files(OTHER_CUT), files(OTHER_CUT, "/films/Dusk/Dusk old.mkv")])
@pytest.mark.parametrize("before", [[], [files(FILM)]])
def test_a_film_stays_when_kodi_does_not_name_its_file(area, before, answer):
    assert not delete_film(area, *before, answer)
    area.xbmcvfs.delete.assert_not_called()
    assert area.xbmcgui.Dialog().yesno.called is bool(before)
    area.playlist_notice.assert_called_once_with("Dusk", area.menu.texts("en")["delete_failed"])


def test_a_file_of_two_episodes_stands_once_in_a_queue(area, monkeypatch):
    monkeypatch.setattr(area.library, "scoped_episodes", lambda *_, **more: [dict(one) for one in TWO])
    libraries_are(monkeypatch, area)
    assert area.show_files(5) == area.season_files({"tvshowid": 5, "season": 1}, 7) == [FILE]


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
    path.write_text("#EXTM3U\n/media/Dusk.mkv\n")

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


def test_the_cards_count_a_playlist_without_asking_for_its_files(area, tmp_path):
    (tmp_path / "playlists/video/One.m3u").write_text("#EXTM3U\n#EXTINF:-1,Dusk Radio\nhttp://asleep/stream\n")
    asked = []

    def call(method, params):
        asked.append(params["directory"])
        return {"files": [{"file": area.PLAYLIST_FOLDER + "One.m3u"}]}
    area.kodi.call.side_effect = call
    assert [card["count"] for card in area.playlist_cards()] == ["1"] and asked == [area.PLAYLIST_FOLDER]


@pytest.mark.parametrize("music", [False, True])
@pytest.mark.parametrize("line, inside", [("media/Dusk.mkv", "media/Dusk.mkv"), ("./media/Dusk.mkv", "media/Dusk.mkv"), ("media\\Dusk.mkv", "media/Dusk.mkv"), ("../../Dusk.mkv", "../../Dusk.mkv")])
def test_a_lone_relative_entry_is_a_file_beside_its_playlist(area, tmp_path, music, line, inside):
    folder = tmp_path / "playlists" / ("music" if music else "video")
    (folder / "One.m3u8").write_text(f"#EXTM3U\n{line}\n")
    wanted, asked = os.path.normpath(folder / inside), []

    def call(method, params):
        if method == "Files.GetFileDetails":
            asked.append(params["file"])
            return {"filedetails": {"file": params["file"], "label": "Dusk", "type": "movie", "id": 3}}
        return {}
    area.kodi.call.side_effect = call
    (item,) = area.playlist_items((area.PLAYLIST_MUSIC_FOLDER if music else area.PLAYLIST_FOLDER) + "One.m3u8", music)
    assert (item["file"], item["id"]) == (wanted, 3) and asked == [wanted]


@pytest.mark.parametrize("folder, line, whole", [
    ("/home/me/playlists/video", "media/Dusk.mkv", "/home/me/playlists/video/media/Dusk.mkv"),
    ("/home/me/playlists/video", "/films/Dusk.mkv", "/films/Dusk.mkv"),
    ("/home/me/playlists/video", "smb://nas/films/../Dusk.mkv", "smb://nas/films/../Dusk.mkv"),
    ("/home/me/playlists/video", "http://asleep/stream?a=../b", "http://asleep/stream?a=../b"),
    ("/home/me/playlists/video", "plugin://plugin.video.example/?id=1", "plugin://plugin.video.example/?id=1"),
    ("/home/me/playlists/video", r"C:\Films\Dusk.mkv", r"C:\Films\Dusk.mkv"),
    ("/home/me/playlists/video", r"\\nas\films\Dusk.mkv", r"\\nas\films\Dusk.mkv"),
    (r"C:\Users\me\playlists\video", r"media\Dusk.mkv", r"C:\Users\me\playlists\video\media\Dusk.mkv"),
    (r"C:\Users\me\playlists\video", "../media/Dusk.mkv", r"C:\Users\me\playlists\media\Dusk.mkv"),
    (r"C:\Users\me\playlists\video", r"\media\Dusk.mkv", r"C:\Users\me\playlists\video\media\Dusk.mkv"),
    (r"C:\Users\me\playlists\video", r"D:\Films\Dusk.mkv", r"D:\Films\Dusk.mkv"),
    (r"C:\Users\me\playlists\video", "smb://nas/films/Dusk.mkv", "smb://nas/films/Dusk.mkv"),
    (r"\\nas\kodi\playlists\video", "media/Dusk.mkv", r"\\nas\kodi\playlists\video\media\Dusk.mkv")])
def test_a_line_of_a_playlist_leads_where_kodi_goes(folder, line, whole):
    assert playlists.whole(folder, line) == whole


@pytest.mark.parametrize("text, alone", [
    ("#EXTM3U\n# made by hand\nmedia/Dusk.mkv\n", ("", "media/Dusk.mkv")),
    ("#EXTM3U\r\n#PLAYLIST:Mine\r\n#EXTINF:12,Dusk, late\r\n#EXTVLCOPT:network-caching=1000\r\n  media/Dusk.mkv  \r\n", ("Dusk, late", "media/Dusk.mkv")),
    ("#EXTINF:12,Gone\n# and nothing after it\n", None), ("a.mkv\n# two\nb.mkv\n", None), ("", None)])
def test_a_lone_entry_is_read_past_what_kodi_passes_over(text, alone):
    assert playlists.lone(text) == alone


def test_comments_hide_no_entry_and_still_keep_the_playlist_from_being_edited(area, tmp_path):
    (tmp_path / "playlists/video/One.m3u").write_text("#EXTM3U\n# made by hand\n/media/Dusk.mkv\n")
    area.kodi.call.side_effect = lambda *_: {}
    path = area.PLAYLIST_FOLDER + "One.m3u"
    assert [item["file"] for item in area.playlist_items(path)] == ["/media/Dusk.mkv"]
    assert area.playlist_entries(path) is None and not area.playlist_store(path, [])


@pytest.mark.parametrize("line", ["media/Dusk.mkv", "media\\Dusk.mkv"])
def test_a_relative_line_is_shown_whole_and_kept_as_it_stands(area, monkeypatch, tmp_path, line):
    target = tmp_path / "playlists/video/One.m3u8"
    target.write_text(f"#EXTM3U\n{line}\n")
    props = {"pl.file": area.PLAYLIST_FOLDER + "One.m3u8", "pl.0.file": str(tmp_path / "playlists/video/media/Dusk.mkv"), "pl.count": "1"}
    monkeypatch.setattr(area, "place", lambda name: props.get(name, ""))
    path = props["pl.file"]
    entries = area.playlist_entries(path)
    assert entries == [line] and area.playlist_matches_rows(path, entries)
    props["pl.0.file"] = area.PLAYLIST_FOLDER + "media/Dusk.mkv"  # as Kodi gives it in a playlist of two entries or more
    assert area.playlist_matches_rows(path, entries)
    props["pl.0.file"] = area.PLAYLIST_FOLDER + "media/Dawn.mkv"
    assert not area.playlist_matches_rows(path, entries)
    area.xbmcvfs.File = lambda name, mode: contextlib.closing(SimpleNamespace(write=lambda data: Path(name).write_bytes(data), close=lambda: None))
    assert area.playlist_store(path, [*entries, "/media/b.mkv"], entries)
    assert target.read_text() == f"#EXTM3U\n{line}\n/media/b.mkv\n"


@pytest.mark.parametrize("known", [{}, {"filedetails": {"file": "http://asleep/stream", "label": "stream"}}])
def test_a_lone_entry_has_the_name_from_the_list(area, tmp_path, known):
    (tmp_path / "playlists/video/One.m3u").write_text("#EXTINF:-1,Dusk, late\nhttp://asleep/stream\n")
    area.kodi.call.side_effect = lambda method, _: known if method == "Files.GetFileDetails" else {}
    (item,) = area.playlist_items(area.PLAYLIST_FOLDER + "One.m3u")
    assert item["label"] == "Dusk, late"
