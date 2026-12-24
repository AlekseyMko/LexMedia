import importlib
import sys
from types import ModuleType, SimpleNamespace

from test_kodi_skin_queue_edits import music_area, saved

import pytest


@pytest.fixture
def playing(music_area, monkeypatch):
    area, player = music_area
    monkeypatch.setattr(area.xbmc, "log", lambda *args: None, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGWARNING", 2, raising=False)
    player.seconds = 73
    original = player.call

    def call(method, params):
        result = original(method, params)
        if method == "Player.GetProperties":
            result.update(time={"hours": 0, "minutes": player.seconds // 60, "seconds": player.seconds % 60},
                          totaltime={"hours": 0, "minutes": 4, "seconds": 0})
        return result

    monkeypatch.setattr(area.kodi, "call", call)
    area.keep()
    return area, player


def test_seek_just_below_a_second_boundary_keeps_the_same_bookmark(playing):
    area, _ = playing
    assert area.playback.clock_seconds({"seconds": 30, "milliseconds": 987}) == 31
    assert area.playback.clock_seconds({"seconds": 30, "milliseconds": 16}) == 30


def test_progress_checkpoint_updates_same_track(playing):
    area, player = playing
    assert saved(area) == (player.files, player.at, 73)
    player.seconds = 91
    area.keep()
    assert saved(area) == (player.files, player.at, 91)
    stamp = area.session_file().stat().st_mtime_ns
    area.keep()
    assert area.session_file().stat().st_mtime_ns == stamp


def test_rewound_track_updates_bookmark(playing):
    area, player = playing
    player.seconds = 14
    area.keep()
    assert saved(area) == (player.files, player.at, 14)


def test_radio_queue_edits_keep_position_on_waiting_song(playing):
    area, player = playing
    player.radio = True
    area.music_wait()
    area.remove_row(0)
    assert saved(area) == (player.files, 11, 73)
    area.enqueue([{"file": "/fixtures/Music/New.flac"}], True)
    assert saved(area) == (player.files, 11, 73)
    area.remove_row(11)
    assert saved(area) == (player.files, 11, 0)


def test_new_track_does_not_inherit_position(playing):
    area, player = playing
    player.at += 1
    player.seconds = 0
    area.keep()
    assert saved(area) == (player.files, player.at, 0)


def test_removing_waiting_duplicate_resets_offset(playing):
    area, player = playing
    player.files[13] = player.files[12]
    area.keep("queue")
    player.radio = True
    area.music_wait()
    area.remove_row(12)
    assert saved(area) == (player.files, 12, 0)


def test_radio_resume_only_seeks_waiting_song(playing, monkeypatch):
    area, player = playing
    player.radio = True
    area.music_wait()
    opens = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: opens.append((at, seconds, paused)))
    area.resume_waiting("12")
    area.resume_waiting("30")
    assert opens == [(12, 73, False), (30, 0, False)]


@pytest.mark.parametrize("wrong_song,switched_during_seek", [(False, False), (True, False), (False, True)])
def test_park_seeks_and_pauses_only_the_arrived_song(playing, monkeypatch, wrong_song, switched_during_seek):
    area, player = playing
    player.audio = False
    speed = 1
    calls = []
    original = area.kodi.call

    def call(method, params):
        nonlocal speed
        calls.append((method, params))
        if method == "Player.GetProperties" and "time" in params["properties"] and not player.seconds:
            player.seconds = 1
        if method == "Player.GetItem":
            return {"item": {"file": player.files[player.at]}}
        if method == "Player.PlayPause":
            speed = 0 if not params["play"] else 1
            return {"speed": speed}
        if method == "Player.Open":
            player.audio = True
            player.at = params["item"]["position"] + int(wrong_song)
            player.seconds = 0
            speed = 1
            return "OK"
        if method == "Application.GetProperties":
            return {"muted": False}
        if method == "Player.Seek":
            player.seconds = area.playback.clock_seconds(params["value"]["time"])
            speed = 1
            if switched_during_seek:
                player.at += 1
                player.seconds = 0
            return "OK"
        return original(method, params)

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "wait_for", lambda check, steps: check(), raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: speed == 0 if name == "Player.Paused" else player.visible(name))
    area.park(None, 12, 73)
    seeks = [params for method, params in calls if method == "Player.Seek"]
    pauses = [params for method, params in calls if method == "Player.PlayPause"]
    if wrong_song:
        assert not seeks and not pauses
    else:
        assert any(method == "Player.GetProperties" and "time" in params["properties"]
                   for method, params in calls[:calls.index(("Player.Seek", seeks[0]))])
        assert seeks == [{"playerid": 0, "value": {"time": {"hours": 0, "minutes": 1, "seconds": 13, "milliseconds": 0}}}]
        if switched_during_seek:
            assert not pauses and player.at == 13 and speed == 1
        else:
            assert pauses == [{"playerid": 0, "play": False}]
            assert player.at == 12 and player.seconds == 73 and speed == 0
            assert saved(area) == (player.files, 12, 73)
    assert calls[-1] == ("Application.SetMute", {"mute": False})


def test_legacy_and_invalid_bookmarks(playing):
    area, player = playing
    assert area.playback.restored(area.playback.session(player.files, player.at, -2))[2] == 0
    assert area.playback.restored(area.playback.session(player.files, player.at, float("nan")))[2] == 0


def test_native_seek_checkpoints_a_paused_song(playing, monkeypatch):
    area, player = playing
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()
    monkeypatch.setattr(listener, "start", lambda arguments: area.COMMANDS[arguments[0]]())
    player.seconds = 43
    listener.onNotification("xbmc", "Player.OnSeek", "{}")
    assert saved(area) == (player.files, player.at, 43)


@pytest.mark.parametrize("indexed", [False, True])
def test_restore_submits_file_queue_before_opening_saved_index(playing, monkeypatch, indexed):
    area, player = playing
    songs = [{"file": name} for name in player.files[:4]]
    calls = []

    def call(method, params):
        if method == "Playlist.GetItems":  # the look at what Kodi has taken
            limits = params.get("limits", {})
            return {"items": songs[limits.get("start", 0):limits.get("end")]}
        calls.append((method, params))
        if method == "AudioLibrary.GetSongs":
            return {"songs": [{"file": song["file"], "songid": 100 + at} for at, song in enumerate(songs)]}
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "wait_for", lambda check, steps: False, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: indexed if condition == "Library.HasContent(music)" else player.visible(condition))
    area.park(songs, 2, 30)
    first = calls.index(("Playlist.Clear", {"playlistid": 0}))
    folder = {"field": "path", "operator": "is", "value": [songs[0]["file"].rpartition("/")[0] + "/"]}
    expected = [("AudioLibrary.GetSongs", {"properties": ["file"], "filter": folder, "limits": {"start": 0, "end": 5000}})] if indexed else []
    expected += [
        ("Playlist.Add", {"playlistid": 0, "item": [{"songid": 100 + at} for at in range(len(songs))] if indexed else songs}),
        ("Player.Open", {"item": {"playlistid": 0, "position": 2}, "options": {"shuffled": False}}),
    ]
    assert calls[first + 1:first + 1 + len(expected)] == expected


def test_service_restores_saved_song_and_position(playing, monkeypatch):
    area, player = playing
    stored = player.files.copy(), player.at, 73
    player.audio = False
    player.files = []
    monkeypatch.setattr(area.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGINFO", 1, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Skin.HasSetting(resume_music)")
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0: parked.append(([song["file"] for song in songs], at, seconds)))
    area.resume_session()
    assert parked == [stored]
