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


def test_play_is_not_taken_for_a_repeat_of_the_press_that_led_to_it(heard, monkeypatch):
    """With the LexMedia keys OK in Music runs through `once`, and so did the click it makes."""
    area, player = heard
    start_station(area, player)
    stop(area, player)
    monkeypatch.setattr(area.area_library, "once", lambda act: None)
    area.resume()
    assert player.opened == [{"channelid": 5}]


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
    assert area.WAITING["due"] and not area.WAITING["cleared"], "the queue of videos is another one"
    listener.onNotification("xbmc", "Playlist.OnClear", json.dumps({"playlistid": 0}))
    assert area.WAITING["cleared"] and not area.WAITING["due"]


def test_the_service_counts_the_songs_that_kodi_tells_of(heard, monkeypatch):
    """How many had come when a queue ends tells whether a part was in it."""
    area, _ = heard
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()

    def tell(*words, playlist=area.QUEUE):
        for word in words:
            listener.onNotification("xbmc", f"Playlist.{word}", json.dumps({"playlistid": playlist, "position": 0}))

    tell("OnRemove", "OnAdd", "OnAdd", "OnAdd", "OnRemove")
    tell("OnAdd", "OnClear", playlist=1)
    assert area.WAITING["told"] == 3 and not area.WAITING["ended"]
    tell("OnClear", "OnAdd", "OnClear")
    assert area.WAITING["told"] == 0 and area.WAITING["ended"] == [3, 1]
    area.WAITING["echoes"] = 1
    tell("OnAdd", "OnClear")
    assert area.WAITING["told"] == 0 and area.WAITING["ended"] == [3, 1], "the helper emptied that one itself"
    listener.onNotification(area.MARK, "Other.heard", "null")
    assert area.WAITING["heard"] == 1 and not listener.running, "it is no call of the skin"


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


def restart(area, player, monkeypatch, found=lambda file: True, meanwhile=lambda: None):
    """Kodi starts with an empty queue and leaves out files it does not find. It adds what it was given only after the call, when asked again."""
    player.audio = player.radio = False
    player.files, player.properties, added, call = [], {}, [], area.kodi.call

    def answer(method, params):
        if method == "Playlist.Add":
            added.extend(item["file"] for item in params["item"])
            return "OK"
        return call(method, params)

    def settle(check, steps=1):
        player.files += [file for file in added if found(file)]
        added.clear()
        return check()

    items = area.queue_items
    monkeypatch.setattr(area, "queue_items", lambda *asked: (items(*asked), meanwhile())[0])
    monkeypatch.setattr(area.kodi, "call", answer)
    monkeypatch.setattr(area.kodi, "wait_for", settle)
    area.resume_session()


def test_the_bar_and_its_queue_are_back_after_a_restart(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    files = player.files
    restart(area, player, monkeypatch)
    assert player.files == files and not player.opened, "the queue waits, nothing plays"
    assert shown(player)["line"] == "The Sleepers · From Jazz · 1:13"
    assert (player.getProperty("lm.queue.at"), player.getProperty("lm.queue.place")) == ("12", "13")


def test_a_queue_kept_by_an_older_version_brings_the_bar_too(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    area.last_file().unlink()
    restart(area, player, monkeypatch)
    assert (player.getProperty("lm.last"), player.getProperty("lm.last.title")) == ("music", "Night Train")


def test_a_disk_that_is_not_there_at_the_start_costs_nothing(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    kept, last, files = area.session_file().read_text(), area.last_file().read_text(), player.files
    restart(area, player, monkeypatch, found=lambda file: False)
    area.music_wait()
    assert (area.session_file().read_text(), area.last_file().read_text()) == (kept, last)
    assert shown(player)["title"] == "Night Train"
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append(([song["file"] for song in songs], at, seconds, paused)))
    area.resume()
    assert parked == [(files, 12, 73, False)], "Play tries the files again"


def test_files_that_have_gone_do_not_move_the_waiting_song(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    kept, gone = area.session_file().read_text(), {f"/fixtures/Music/Jazz/{n:03}.flac" for n in (2, 5, 7)}
    restart(area, player, monkeypatch, found=lambda file: file not in gone)
    area.music_wait()
    assert player.getProperty("lm.queue.at") == "9" and area.session_file().read_text() == kept
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((player.files[at], seconds)))
    area.resume()
    assert parked == [("/fixtures/Music/Jazz/012.flac", 73)]


def test_the_next_song_waits_when_the_file_of_the_kept_one_has_gone(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    restart(area, player, monkeypatch, found=lambda file: file != "/fixtures/Music/Jazz/012.flac")
    area.music_wait()
    assert shown(player)["title"] == "Late Bus" and shown(player)["time"] == "0:00"
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((player.files[at], seconds)))
    area.resume()
    assert parked == [("/fixtures/Music/Jazz/013.flac", 0)], "the song in the bar is the one that starts"


@pytest.mark.parametrize("gone,opened,second", [((), 12, 73), ((2, 5), 10, 73), ((12,), 12, 0)])
def test_play_opens_the_song_where_kodi_has_it(heard, monkeypatch, gone, opened, second):
    """The disk was not there at the start and is now, but for these files."""
    area, player = heard
    stop(area, player)
    missing = {f"/fixtures/Music/Jazz/{n:03}.flac" for n in gone}
    files, player.files, call = player.files, [], area.kodi.call

    def answer(method, params):
        if method == "Playlist.Add":
            player.files = [item["file"] for item in params["item"] if item["file"] not in missing]
        if method == "Player.Open":
            player.audio, player.at, player.seconds = True, params["item"]["position"], 1
        if method == "Player.GetItem":
            return {"item": {"file": player.files[player.at]}}
        return {} if method.startswith("Application.") else call(method, params)

    monkeypatch.setattr(area.kodi, "call", answer)
    area.resume()
    assert [item["position"] for item in player.opened] == [opened]
    assert player.files[player.at] == (files[13] if 12 in gone else files[12]) and player.seeks == ([second] if second else [])


@pytest.mark.parametrize("press", ["shuffle", "resume"])
def test_a_press_without_the_disk_loses_nothing(heard, monkeypatch, press):
    area, player = heard
    stop(area, player)
    kept, player.files, call = area.session_file().read_text(), [], area.kodi.call
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {} if method.startswith("Application.") else call(method, params))
    getattr(area, press)()
    assert area.session_file().read_text() == kept and not player.opened and player.getProperty("lm.last") == "music"


def in_parts(area, player, monkeypatch, after_first):
    """Kodi starts and takes the kept queue in parts; `after_first` happens after the first of them."""
    player.files, player.properties, call, parts = [], {}, area.kodi.call, []

    def answer(method, params):
        if method != "Playlist.Add":
            return call(method, params)
        player.files += [item["file"] for item in params["item"]]
        parts.append(len(params["item"]))
        if len(parts) == 1:
            after_first()
        return "OK"

    monkeypatch.setattr(area.kodi, "call", answer)
    area.resume_session()
    return parts


def test_a_film_started_right_after_the_start_leaves_the_queue_whole(heard, monkeypatch):
    area, player = heard
    player.at = 100
    area.keep()
    stop(area, player)
    files, visible, film = player.files, area.xbmc.getCondVisibility, []
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: bool(film) if condition == "Player.HasMedia" else visible(condition))
    assert len(in_parts(area, player, monkeypatch, lambda: film.append(True))) == 3
    assert player.files == files and player.getProperty("lm.queue.at") == "100"


def test_a_station_started_right_after_the_start_leaves_the_queue_whole(heard, monkeypatch):
    """It looks like music for a moment."""
    area, player = heard
    stop(area, player)
    files = player.files

    def settle(check, steps=1):
        if not check():
            player.radio = True
        return check()

    monkeypatch.setattr(area.kodi, "wait_for", settle)
    in_parts(area, player, monkeypatch, lambda: setattr(player, "audio", True))
    assert player.files == files and player.getProperty("lm.queue.at") == "12"


def test_play_goes_by_the_kept_song_not_by_an_early_mark(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    area.mark_waiting(0)
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((at, seconds)))
    area.resume()
    assert parked == [(12, 73)]


def test_play_waits_until_the_queue_has_come(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    waited = []
    monkeypatch.setattr(area.kodi, "wait_for", lambda check, steps=1: waited.append(check()) or waited[-1])
    monkeypatch.setattr(area, "resume_last", lambda step: waited.append("pressed"))
    pressed = []

    def press():
        waited.clear()
        area.resume()
        pressed.extend(waited)

    in_parts(area, player, monkeypatch, press)
    assert pressed == [False, "pressed"], "it asked whether the queue has come, and it had not"
    area.resume()
    assert waited[-2:] == [True, "pressed"]


def test_a_playlist_empties_the_queue_as_new_music(heard):
    area, player = heard
    clears = area.WAITING["clears"]
    area.clear_queue()
    assert not player.files and area.WAITING["clears"] == clears + 1 and area.WAITING["cleared"]


def test_an_album_started_while_kodi_takes_the_songs_stays_alone(heard, monkeypatch):
    """Kodi looks up all songs of one call before it adds them."""
    area, player = heard
    stop(area, player)

    def play_an_album():
        area.queue_cleared()
        player.files, player.audio, player.at = ["/fixtures/Music/Rock/1.flac"], True, 0

    in_parts(area, player, monkeypatch, play_an_album)
    assert player.files == ["/fixtures/Music/Rock/1.flac"] and not player.getProperty("lm.queue.at")


def test_what_is_played_while_the_queue_comes_back_keeps_its_own(heard, monkeypatch):
    area, player = heard
    stop(area, player)

    def play_an_album():
        player.files, player.audio, player.at = ["/fixtures/Music/Rock/1.flac", "/fixtures/Music/Rock/2.flac"], True, 0

    restart(area, player, monkeypatch, meanwhile=play_an_album)
    assert player.files == ["/fixtures/Music/Rock/1.flac", "/fixtures/Music/Rock/2.flac"]


def test_the_songs_of_a_cue_sheet_come_back_by_their_numbers(heard, monkeypatch):
    area, _ = heard
    songs = [{"file": "/fixtures/Music/Jazz/live.flac", "songid": number} for number in (31, 32, 33)]
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Library.HasContent(music)")
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {"songs": songs})
    files = [song["file"] for song in songs]
    assert area.queue_items(files, [33, 31, 32]) == [{"songid": 33}, {"songid": 31}, {"songid": 32}]
    assert area.queue_items(files, [99, 31]) == [{"songid": 33}, {"songid": 31}, {"songid": 33}], "a number the library no longer has there"
    kept = area.playback.Kept(files, 1, 5, [33, 31, 32], 7)
    assert area.playback.restored(area.playback.session(kept)) == kept


def test_shuffle_tells_the_songs_of_a_cue_sheet_apart(heard, monkeypatch):
    area, player = heard
    stop(area, player)
    numbers, call = list(range(500, 620)), area.kodi.call
    player.files = ["/fixtures/Music/Jazz/live.flac"] * 120

    def answer(method, params):
        if method == "Playlist.GetItems":
            limits = params.get("limits", {"start": 0, "end": 120})
            return {"items": [{"file": player.files[0], "id": number} for number in numbers[limits["start"]:limits["end"]]]}
        if method == "Player.SetShuffle":
            numbers.sort(reverse=params["shuffle"])
        if method == "Playlist.Swap":
            a, b = params["position1"], params["position2"]
            numbers[a], numbers[b] = numbers[b], numbers[a]
        return call(method, params)

    monkeypatch.setattr(area.kodi, "call", answer)
    song = numbers[12]
    area.shuffle()
    assert numbers[0] == song and player.getProperty("lm.queue.at") == "0"
    area.shuffle()
    assert numbers[12] == song and player.getProperty("lm.queue.at") == "12"


def test_shuffle_changes_nothing_under_a_station(heard):
    """Kodi refuses to shuffle while a station plays."""
    area, player = heard
    before = player.files.copy()
    start_station(area, player)
    area.shuffle()
    assert player.files == before and not player.random and player.getProperty("lm.queue.at") == "12"


def test_a_song_far_down_a_long_queue_is_kept(heard):
    area, player = heard
    player.files = [f"/fixtures/Music/Jazz/{n:04}.flac" for n in range(5000)]
    player.at = 3500
    area.xbmc.getInfoLabel = lambda name, label=area.xbmc.getInfoLabel: "3501" if name == "Playlist.Position(music)" else label(name)
    area.keep()
    files, at, seconds = saved(area)
    assert (len(files), files[at], seconds) == (2000, "/fixtures/Music/Jazz/3500.flac", 73)
    stop(area, player)
    assert player.getProperty("lm.queue.at") == "3500"
    started_by_kodi(area, player, at=3500)
    assert player.seeks == [73]


@pytest.mark.parametrize("at,step,opened", [(0, "-1", 119), (119, "1", 0)])
def test_previous_and_next_go_round_a_queue_that_repeats(heard, monkeypatch, at, step, opened):
    area, player = heard
    player.at = at
    area.keep()
    stop(area, player)
    visible = area.xbmc.getCondVisibility
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Playlist.IsRepeat(music)" or visible(condition))
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append(at))
    area.resume(step)
    assert parked == [opened]


def test_a_song_that_cannot_be_kept_takes_the_station_from_the_bar(heard):
    area, player = heard
    start_station(area, player)
    player.radio, player.files, player.at = False, ["plugin://some.addon/?song=5"], 0
    area.keep()
    assert not player.getProperty("lm.last")


def test_a_song_that_had_all_but_ended_starts_anew(heard):
    area, player = heard
    player.seconds = 236
    area.keep()
    stop(area, player)
    started_by_kodi(area, player)
    assert not player.seeks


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
