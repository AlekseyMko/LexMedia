"""The bar without a player: what was heard last waits in Music and Radio (issue 71)."""
import importlib
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest

from test_kodi_skin_music_resume import playing  # noqa: F401
from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401

TITLES = {"/fixtures/Music/Jazz/012.flac": "Night Train", "/fixtures/Music/Jazz/013.flac": "Late Bus"}


@pytest.fixture
def heard(playing, monkeypatch):  # noqa: F811
    """Song 12 of the queue plays at 1:13 of 4:00."""
    area, player = playing
    player.station, player.random, player.seeks, player.opened = "", False, [], []
    call, label = area.kodi.call, area.xbmc.getInfoLabel

    def answer(method, params):
        if method == "Player.Seek":
            player.seconds = area.playback.clock_seconds(params["value"]["time"])
            player.seeks.append(player.seconds)
            return "OK"
        if method == "Playlist.GetItems" and "title" in params["properties"]:
            at = params["limits"]["start"]
            return {"items": [{"file": file, "title": TITLES.get(file, ""), "artist": ["The Sleepers"], "duration": 200} for file in player.files[at:at + 1]]}
        if method == "PVR.GetChannels":
            return {"channels": [{"label": "Cat FM", "channelid": 5}]}
        if method == "Player.Open":
            player.opened.append(params["item"])
        if method == "Player.SetShuffle":
            player.random = params["shuffle"]
            player.files.sort(reverse=player.random)
        if method == "Player.Stop":
            player.audio = player.radio = False
            return "OK"
        return call(method, params)

    def text(name):
        if name in ("MusicPlayer.Title", "Player.Title"):
            return TITLES.get(label("Player.FilenameAndPath"), "")
        return {"MusicPlayer.Artist": "The Sleepers", "MusicPlayer.ChannelName": player.station, "Player.Icon": "cat.png"}.get(name) or label(name)

    def visible(condition):
        if condition == "Player.HasMedia":
            return player.audio
        if condition == "!Player.HasMedia":
            return not player.audio
        return player.random if condition == "Playlist.IsRandom(music)" else player.visible(condition)

    monkeypatch.setattr(area.kodi, "call", answer)
    monkeypatch.setattr(area.xbmc, "getInfoLabel", text)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", visible)
    monkeypatch.setattr(area.xbmc, "getLocalizedString", {31411: "Radio"}.get, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGINFO", 1, raising=False)
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    monkeypatch.setattr(area.area_library, "once", lambda act: act(), raising=False)
    area.keep()
    return area, player


def shown(player):
    return {name: player.getProperty(f"lm.last{name and '.' + name}") for name in ("", "title", "line", "time", "left", "percent")}


def stop(area, player):
    """The player goes, after a film or with Stop."""
    player.audio = player.radio = False
    area.music_wait()


def start_station(area, player, name="Cat FM"):
    player.audio = player.radio = True
    player.station = name
    area.music_wait()
    area.keep_station()


def test_the_song_waits_with_its_place(heard):
    area, player = heard
    stop(area, player)
    assert shown(player) == {"": "music", "title": "Night Train", "line": "The Sleepers · From Jazz · 1:13", "time": "1:13", "left": "–2:47", "percent": "30"}
    assert (player.getProperty("lm.queue.at"), player.getProperty("lm.queue.place")) == ("12", "13")


def test_the_station_heard_last_waits_in_place_of_the_song(heard):
    area, player = heard
    start_station(area, player)
    stop(area, player)
    assert (player.getProperty("lm.last"), player.getProperty("lm.last.title"), player.getProperty("lm.last.line")) == ("radio", "Cat FM", "Radio")
    assert saved(area) == (player.files, 12, 73), "the queue waits under the station"
    area.resume()
    assert player.opened == [{"channelid": 5}]


def test_a_song_after_the_station_is_the_last_thing_heard_again(heard):
    area, player = heard
    start_station(area, player)
    player.radio, player.station = False, ""
    area.keep()
    assert (player.getProperty("lm.last"), player.getProperty("lm.last.title")) == ("music", "Night Train")


@pytest.mark.parametrize("step,opened", [("", (12, 73)), ("1", (13, 0)), ("-1", (11, 0))])
def test_play_next_and_previous_without_a_player(heard, monkeypatch, step, opened):
    area, player = heard
    stop(area, player)
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((songs, at, seconds, paused)))
    area.resume(step)
    assert parked == [(None, *opened, False)]


def test_play_brings_back_a_queue_that_kodi_has_lost(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    songs, player.files = [{"file": file} for file in player.files], []
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((songs, at, seconds, paused)))
    area.resume()
    assert parked == [(songs, 12, 73, False)]


def test_nothing_is_resumed_over_what_plays(heard):
    area, player = heard
    area.resume()
    assert not player.opened and not player.seeks


def started_by_kodi(area, player, at=12):
    """Kodi's own OK in the queue, or a phone, starts a song from its beginning."""
    player.audio, player.radio, player.at, player.seconds = True, False, at, 0
    area.keep()


@pytest.mark.parametrize("station", [False, True])
def test_the_waiting_song_goes_on_whoever_starts_it(heard, station):
    area, player = heard
    if station:
        start_station(area, player)
    else:
        stop(area, player)
    started_by_kodi(area, player)
    assert player.seeks == [73]
    area.keep()
    assert saved(area)[1:] == (12, 73) and player.seeks == [73]


def test_another_song_of_the_queue_starts_at_its_beginning(heard):
    area, player = heard
    stop(area, player)
    started_by_kodi(area, player, at=13)
    started_by_kodi(area, player)
    assert not player.seeks, "the kept second belongs to the first song that starts"


def test_the_same_songs_played_anew_start_at_the_beginning(heard):
    area, player = heard
    stop(area, player)
    area.queue_cleared()
    area.music_wait()
    started_by_kodi(area, player)
    assert not player.seeks


def test_a_song_that_repeats_starts_at_the_beginning(heard, monkeypatch):
    """Between two songs there is no player for a moment."""
    area, player = heard
    player.audio = False

    def next_song(check, steps=1):
        if not check():
            player.audio = True
        return check()

    monkeypatch.setattr(area.kodi, "wait_for", next_song)
    area.music_wait()
    started_by_kodi(area, player)
    assert not player.seeks


def test_an_emptied_queue_is_heard_by_the_service(heard, monkeypatch):
    area, player = heard
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()
    stop(area, player)
    listener.onNotification("xbmc", "Playlist.OnClear", json.dumps({"playlistid": 1}))
    assert area.WAITING == {"due": True, "cleared": False}, "the queue of videos is another one"
    listener.onNotification("xbmc", "Playlist.OnClear", json.dumps({"playlistid": 0}))
    assert area.WAITING == {"due": False, "cleared": True}


@pytest.mark.parametrize("state", ["song", "station", "waiting"])
def test_close_forgets_the_queue_and_the_station(heard, state):
    area, player = heard
    if state == "station":
        start_station(area, player)
    if state == "waiting":
        stop(area, player)
    area.close()
    assert not player.audio and not player.files
    assert not player.getProperty("lm.last") and not area.session_file().exists() and not area.last_file().exists()
    area.keep()
    area.music_wait()
    area.resume()
    assert not player.getProperty("lm.last") and not player.opened


def test_the_bar_and_its_queue_are_back_after_a_restart(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    files, player.files, player.properties = player.files, [], {}
    added = []

    def add(method, params):
        if method == "Playlist.Add":
            added.append(params["item"])
            player.files = files
        return area_call(method, params)

    area_call = area.kodi.call
    monkeypatch.setattr(area.kodi, "call", add)
    area.resume_session()
    assert added == [[{"file": file} for file in files]] and not player.opened, "the queue waits, nothing plays"
    assert shown(player)["line"] == "The Sleepers · From Jazz · 1:13"
    assert player.getProperty("lm.queue.at") == "12"


def test_a_station_heard_last_waits_after_a_restart_also_when_paused_music_would_come_back(heard, monkeypatch):
    area, player = heard
    start_station(area, player)
    stop(area, player)
    visible = area.xbmc.getCondVisibility
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Skin.HasSetting(resume_music)" or visible(condition))
    monkeypatch.setattr(area, "park", lambda *_: pytest.fail("the paused song would take the place of the station"))
    player.properties = {}
    area.resume_session()
    assert player.getProperty("lm.last") == "radio"


def test_songs_join_the_queue_that_waits(heard):
    area, player = heard
    stop(area, player)
    before = player.files.copy()
    area.enqueue([{"file": "/fixtures/Music/New.flac"}], True)
    assert player.files == [*before[:13], "/fixtures/Music/New.flac", *before[13:]] and not player.audio
    assert saved(area) == (player.files, 12, 73)


def test_removing_the_waiting_song_brings_the_next_one_to_the_bar(heard):
    area, player = heard
    stop(area, player)
    area.remove_row(12)
    assert shown(player) == {"": "music", "title": "Late Bus", "line": "The Sleepers · From Jazz · 0:00", "time": "0:00", "left": "–3:20", "percent": "0"}


def test_clearing_the_waiting_queue_takes_the_bar_away(heard):
    area, player = heard
    stop(area, player)
    area.queue_clear()
    assert not player.getProperty("lm.last") and not player.getProperty("lm.queue.place")


def test_clearing_the_queue_under_a_station_leaves_the_station(heard):
    area, player = heard
    start_station(area, player)
    stop(area, player)
    area.queue_clear()
    assert player.getProperty("lm.last") == "radio"


def test_shuffle_keeps_the_waiting_song_and_its_second(heard):
    area, player = heard
    stop(area, player)
    song = player.files[12]
    area.shuffle()
    assert player.files[0] == song and saved(area) == (player.files, 0, 73)
    area.shuffle()
    assert not player.random and player.files[12] == song and saved(area) == (player.files, 12, 73)


def test_the_playing_screen_names_what_waits(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    monkeypatch.setattr(area, "blur", lambda picture: f"blurred {picture}")
    area.now()
    assert (player.getProperty("lm.now.path"), player.getProperty("lm.now.source"), player.getProperty("lm.now.blur")) == ("idle", "From Jazz", "")


@pytest.mark.parametrize("seconds,text", [(0, "0:00"), (59.6, "0:59"), (247, "4:07"), (3725, "1:02:05")])
def test_clock_text(music_area, seconds, text):  # noqa: F811
    area, _ = music_area
    assert area.playback.clock_text(seconds) == text
