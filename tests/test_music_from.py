"""The line "From ..." of the playing screen: where the queue was loaded from."""
import threading
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area

JAZZ, ROCK = "/fixtures/Music/Jazz/", "/fixtures/Music/Rock/"


def source(home):
    return home.getProperty("lm.now.from"), home.getProperty("lm.now.from.folder")


@pytest.mark.parametrize("title,folder,shown", [
    ("Night Jazz", JAZZ, "From Night Jazz"),
    ("All Folders", "/fixtures/Music", "From All Folders"),
    ("Rock", ROCK, "From Jazz"),
    ("Jaz", "/fixtures/Music/Jaz", "From Jazz"),
    ("Evening Mix", "", "From Evening Mix"),
    ("", "", "From Jazz"),
])
def test_a_folder_is_named_only_for_the_songs_inside_it(music_area, monkeypatch, title, folder, shown):
    """A mouse click plays a song without telling the script, so the folder of the queue before it is still kept."""
    area, home = music_area
    monkeypatch.setattr(area, "say", lambda: area.music.texts("en"))
    area.remember_source(title, folder)
    area.now()
    assert home.getProperty("lm.now.source") == shown


@pytest.mark.parametrize("queue,shown", [([f"{ROCK}001.flac", f"{JAZZ}012.flac"], "From Evening Mix"), ([f"{JAZZ}011.flac", f"{JAZZ}012.flac"], "From Jazz")])
def test_a_playlist_is_named_only_while_its_first_song_is_in_the_queue(music_area, monkeypatch, queue, shown):
    """A mouse click in a folder fills the queue anew, also with a song the playlist had."""
    area, home = music_area
    monkeypatch.setattr(area, "say", lambda: area.music.texts("en"))
    monkeypatch.setattr(area, "queued", lambda: queue)
    area.remember_source("Evening Mix", song=f"{ROCK}001.flac")
    area.now()
    assert home.getProperty("lm.now.source") == shown


def test_the_same_song_started_from_another_place_gets_its_new_source(music_area):
    """The skin asks for the source once per song, as long as lm.now.path names another one."""
    area, home = music_area
    home.setProperty("lm.now.path", f"{JAZZ}012.flac")
    area.remember_source("Evening Mix")
    assert home.getProperty("lm.now.path") == ""


@pytest.fixture
def page(music_area, monkeypatch):
    """The page of a folder with the focus on a row of its list."""
    area, home = music_area
    labels, true = {"System.CurrentControlID": "51", "Container.FolderPath": ROCK}, set()
    home.setProperty("lm.page.path", ROCK)
    home.setProperty("lm.page.title", "Rock Page")
    home.setProperty("lm.now.from", "Evening Mix")
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", true.__contains__)
    monkeypatch.setattr(area, "give_focus", lambda control: None)
    return SimpleNamespace(area=area, home=home, labels=labels, true=true)


def test_ok_on_a_song_keeps_the_page_as_its_source(page):
    page.area.select_row()
    assert source(page.home) == ("Rock Page", ROCK)


def test_ok_on_a_song_of_an_add_on_keeps_the_song_with_its_source(page):
    page.labels.update({"Container.FolderPath": "plugin://plugin.audio.sample/list", "Container(51).ListItem.FileNameAndPath": "plugin://plugin.audio.sample/7"})
    page.area.select_row()
    assert source(page.home) == ("Rock Page", "")
    assert page.home.getProperty("lm.now.from.song") == "plugin://plugin.audio.sample/7"


def test_ok_on_a_folder_leaves_the_source_of_what_plays(page):
    page.true.add("Container(51).ListItem.IsFolder")
    page.area.select_row()
    assert source(page.home) == ("Evening Mix", "")


def test_ok_before_the_page_has_its_title_names_the_folder_itself(page):
    page.home.setProperty("lm.page.path", JAZZ)
    page.area.select_row()
    assert source(page.home) == ("Rock", ROCK)


def test_a_list_of_the_library_stands_for_songs_of_any_folder(page):
    path = "plugin://script.lexmedia/tagtracks?albums=7&title=Sample%20Album"
    page.labels["Container.FolderPath"] = path
    page.home.setProperty("lm.page.path", path)
    page.home.setProperty("lm.page.title", "Sample Album")
    page.area.queue_up([f"{JAZZ}001.flac"], song_ids=[1])
    assert source(page.home) == ("Sample Album", "")
    assert page.home.getProperty("lm.now.from.song") == f"{JAZZ}001.flac"


@pytest.mark.parametrize("shuffled", ["ordered", "shuffled"])
def test_a_folder_played_from_its_row_is_the_source(page, shuffled):
    page.labels.update({"Container(51).ListItemNoWrap(0).Label": "Live", "Container(51).ListItemNoWrap(0).FileNameAndPath": f"{ROCK}Live/"})
    page.true.add("Container(51).ListItemNoWrap(0).IsFolder")
    page.area.play_folder(shuffled, "0")
    assert source(page.home) == ("Live", f"{ROCK}Live/")


def test_a_folder_played_from_its_menu_is_the_source(page):
    for name, value in {"kind": "folder", "folder": "1", "title": "Live", "file": f"{ROCK}Live/"}.items():
        page.home.setProperty(f"lm.menu.{name}", value)
    page.area.play_row()
    assert source(page.home) == ("Live", f"{ROCK}Live/")


@pytest.fixture
def elsewhere(area, monkeypatch):
    """The search and the playlists, with a folder kept as the source of what played before."""
    order = []
    monkeypatch.setattr(area.music, "remember_source", lambda title="", folder="", song="": order.append((title, folder, song)))
    call = area.module.kodi.call
    monkeypatch.setattr(area.module.kodi, "call", lambda method, params: order.append(method) or {} if method.startswith(("Player.", "Playlist.")) else call(method, params))
    return SimpleNamespace(module=area.module, props=area.props, order=order, music=area.music)


def test_a_song_from_the_search_forgets_the_source_before_it_plays(elsewhere):
    elsewhere.props.update({"r.0.kind": "song", "r.0.ident": "8"})
    elsewhere.module.result("0")
    assert elsewhere.order == [("", "", ""), "Player.Open"]


def test_a_song_from_the_search_ends_the_list_that_still_goes_into_the_queue(elsewhere, monkeypatch):
    """That list ends once the song has started, and the song does not wait for the part that Kodi looks for."""
    elsewhere.props.update({"r.0.kind": "song", "r.0.ident": "8"})
    music, seen = elsewhere.music, []
    clears = music.WAITING["clears"]
    monkeypatch.setattr(elsewhere.module.kodi, "call", lambda method, params: seen.append((method, music.WAITING["clears"])) or "OK")
    searching = threading.Thread(target=elsewhere.module.result, args=("0",))
    with music.SESSION_LOCK:
        searching.start()
        searching.join(5)
        assert seen == [("Player.Open", clears)] and music.WAITING["clears"] == clears + 1
    searching.join(5)


@pytest.mark.parametrize("command", ["playlist_play", "playlist_shuffle"])
@pytest.mark.parametrize("music", ["1", ""])
def test_a_music_playlist_is_the_source_of_its_songs(elsewhere, monkeypatch, command, music):
    elsewhere.props.update({"pl.name": "Evening Mix", "pl.music": music, "pl.file": "mix.m3u"})
    monkeypatch.setattr(elsewhere.module, "PLAYLIST_READ", ("", [], []))
    monkeypatch.setattr(elsewhere.module, "playlist_items", lambda path, music_files: [{"file": f"{JAZZ}001.flac"}])
    monkeypatch.setattr(elsewhere.module, "once", lambda act: act())
    monkeypatch.setattr(elsewhere.music, "queue_items", lambda files: [{"file": file} for file in files])
    monkeypatch.setattr(elsewhere.music, "clear_queue", lambda: elsewhere.order.append("clear_queue"))
    monkeypatch.setattr(elsewhere.music, "keep", lambda *_: None)
    monkeypatch.setattr(elsewhere.music, "goes_on_from", lambda: 0)
    monkeypatch.setattr(elsewhere.music.xbmc, "PLAYLIST_MUSIC", 0, raising=False)
    monkeypatch.setattr(elsewhere.music.xbmc, "PlayList", lambda _: SimpleNamespace(size=lambda: 0), raising=False)
    getattr(elsewhere.module, command)()
    changes = ("clear_queue", "Playlist.Clear", "Playlist.Add", "Player.Open")
    assert [entry for entry in elsewhere.order if entry in changes] == ["clear_queue" if music else "Playlist.Clear", "Playlist.Add", "Player.Open"]
    assert [entry for entry in elsewhere.order if isinstance(entry, tuple)] == ([("Evening Mix", "", f"{JAZZ}001.flac")] if music else [])
