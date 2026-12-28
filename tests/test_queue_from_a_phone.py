"""A remote app on a phone changes the music queue while no song has the player: what stands in Kodi's queue is what plays, and what the bar names."""
import json
import sys
from itertools import count
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_kodi_skin_music_resume import playing  # noqa: F401
from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401
from test_listening_bar import heard, shown  # noqa: F401
from test_queue_during_film import FILM, JAZZ, NOTHING, STATION, move, room, waiting  # noqa: F401

ROCK = [f"/fixtures/Music/Rock/{number}.flac" for number in range(1, 6)]
WITH_IT = [ROCK[0], JAZZ[12], ROCK[1]]


@pytest.fixture
def phone(room, monkeypatch):  # noqa: F811
    """Song 12 of 120 waits at 1:13. Kodi tells the service of all that `phone` does, and `a_moment()` lets the service look around."""
    area, player = room
    module = sys.modules[f"{area.__package__}.listener"]
    listener, call = module.Listener(), area.kodi.call
    listener.started = []

    def start(arguments):
        listener.started.append(arguments[0])
        if arguments[0] in area.COMMANDS and arguments[0] not in ("music_restore", "music_scanned"):
            area.COMMANDS[arguments[0]](*arguments[1:])

    def tell(word, **data):
        listener.onNotification("xbmc", f"Playlist.{word}", json.dumps({"playlistid": area.QUEUE, **data}))

    def clear():
        if player.files:
            player.files = []
            tell("OnClear")

    def add(files, position=None):
        for number, file in enumerate(files):
            at = len(player.files) if position is None else position + number
            player.files.insert(at, file)
            tell("OnAdd", position=at)

    def remove(*places):
        for place in places:
            player.files.pop(place)
            tell("OnRemove", position=place)

    def answer(method, params):
        if method == "Playlist.Clear":
            clear()
            return "OK"
        if method == "Playlist.Add":
            add([item["file"] for item in params["item"]])
            return "OK"
        return call(method, params)

    def a_moment():
        looks = iter((False, False, True))
        listener.waitForAbort = lambda _=0: next(looks)
        module.attend(Mock(to_ask=lambda: False), lambda: False)
        player.look()

    monkeypatch.setattr(area.kodi, "call", answer)
    monkeypatch.setattr(area.kodi, "ask_one_at_a_time", lambda: None, raising=False)
    monkeypatch.setattr(listener, "start", start)
    monkeypatch.setattr(module, "Listener", lambda: listener)
    monkeypatch.setattr(module, "time", Mock(monotonic=count(1).__next__))
    monkeypatch.setattr(module, "guarded", lambda arguments: None)
    monkeypatch.setattr(module, "video_sleep", Mock())
    monkeypatch.setattr(module, "video_scan", Mock())
    monkeypatch.setattr(module, "profile_marks", Mock())
    monkeypatch.setattr(module, "library_folders", Mock())
    monkeypatch.setattr(module, "area_library", Mock())
    monkeypatch.setattr(area, "scan_of_before", lambda: None)
    listener.art = SimpleNamespace(due=None)
    for name in ("area_settings", "next_episode", "parent_items"):
        monkeypatch.setitem(sys.modules, f"{area.__package__}.{name}", Mock())
        monkeypatch.setattr(sys.modules[area.__package__], name, sys.modules[f"{area.__package__}.{name}"], raising=False)
    parked = []

    def park(songs, at, seconds=0, paused=True):
        files = player.files if songs is None else [song["file"] for song in songs]
        if 0 <= at < len(files):
            parked.append((files[at], seconds, "the queue of Kodi" if songs is None else "the kept queue"))

    monkeypatch.setattr(area, "park", park)
    player.has(NOTHING)
    return SimpleNamespace(area=area, player=player, clear=clear, add=add, remove=remove, a_moment=a_moment, parked=parked, listener=listener)


def replace(phone, files):
    phone.clear()
    phone.add(files)


SEEN = pytest.mark.parametrize("seen", [True, False], ids=["a while later", "at once"])


@SEEN
@pytest.mark.parametrize("step, song", [("", ROCK[0]), ("1", ROCK[1]), ("-1", None)])
def test_the_queue_of_a_phone_plays_from_its_first_song(phone, seen, step, song):
    replace(phone, ROCK)
    if seen:
        phone.a_moment()
    phone.area.resume(step)
    assert phone.parked == ([(song, 0, "the queue of Kodi")] if song else [])
    assert phone.player.files == ROCK


@SEEN
@pytest.mark.parametrize("step, song", [("", 13), ("1", 14), ("-1", 11)])
def test_the_next_song_plays_when_a_phone_took_out_the_waiting_one(phone, seen, step, song):
    phone.remove(12)
    if seen:
        phone.a_moment()
    phone.area.resume(step)
    assert phone.parked == [(JAZZ[song], 0, "the queue of Kodi")]


@SEEN
def test_the_waiting_song_in_a_new_queue_is_not_the_one_that_waited(phone, seen):
    replace(phone, WITH_IT)
    if seen:
        phone.a_moment()
    phone.area.resume()
    assert phone.parked == [(ROCK[0], 0, "the queue of Kodi")]


@SEEN
def test_ok_on_a_row_of_a_new_queue_starts_the_song_from_its_beginning(phone, seen):
    replace(phone, WITH_IT)
    if seen:
        phone.a_moment()
    phone.area.resume_waiting("1")
    assert phone.parked == [(JAZZ[12], 0, "the queue of Kodi")]


def test_ok_on_the_waiting_row_still_goes_on_after_a_phone_took_out_another_song(phone):
    phone.remove(3)
    phone.a_moment()
    phone.area.resume_waiting("11")
    assert phone.parked == [(JAZZ[12], 73, "the queue of Kodi")]


@pytest.mark.parametrize("change, title, time, place", [
    pytest.param(lambda phone: replace(phone, ROCK), "1.flac", "0:00", 0, id="another queue"),
    pytest.param(lambda phone: replace(phone, WITH_IT), "1.flac", "0:00", 0, id="another queue with the same song"),
    pytest.param(lambda phone: replace(phone, [JAZZ[12], *ROCK]), "Night Train", "0:00", 0, id="another queue that begins with the same song"),
    pytest.param(lambda phone: (phone.area.close(), phone.player.look(), phone.add(ROCK)), "1.flac", "0:00", 0, id="songs after Close"),
    pytest.param(lambda phone: phone.remove(12), "Late Bus", "0:00", 12, id="the waiting song is gone"),
    pytest.param(lambda phone: phone.remove(3), "Night Train", "1:13", 11, id="another song is gone"),
    pytest.param(lambda phone: phone.add(ROCK, 0), "Night Train", "1:13", 17, id="songs before it")])
def test_the_bar_and_the_queue_name_the_song_that_play_starts(phone, change, title, time, place):
    change(phone)
    phone.a_moment()
    assert (shown(phone.player)["title"], shown(phone.player)["time"]) == (title, time)
    assert waiting(phone.player) == (str(place), str(place + 1))
    phone.area.resume()
    assert phone.parked[0][0] == phone.player.files[place]


@pytest.mark.parametrize("change", [
    pytest.param(lambda phone: replace(phone, ROCK), id="another queue"),
    pytest.param(lambda phone: phone.remove(12), id="the waiting song is gone"),
    pytest.param(lambda phone: phone.remove(3), id="another song is gone"),
    pytest.param(lambda phone: phone.add(ROCK), id="more songs"),
    pytest.param(lambda phone: phone.add([JAZZ[5]]), id="a song twice")])
def test_kodi_started_again_has_the_queue_of_the_phone(phone, change):
    change(phone)
    phone.a_moment()
    files, at = phone.player.files.copy(), phone.player.getProperty("lm.queue.at")
    assert saved(phone.area)[0] == files
    phone.player.files, phone.player.properties = [], {}
    phone.area.resume_session()
    assert phone.player.files == files and phone.player.getProperty("lm.queue.at") == at


def test_songs_that_come_one_after_the_other_are_all_kept(phone):
    replace(phone, ROCK[:1])
    phone.a_moment()
    phone.add(ROCK[1:])
    phone.a_moment()
    assert saved(phone.area) == (ROCK, 0, 0)


@pytest.mark.parametrize("plays", [pytest.param(FILM, id="a TV channel"), pytest.param(STATION, id="a station")])
def test_the_queue_of_a_phone_waits_under_what_plays(phone, plays):
    phone.player.has(plays)
    phone.player.touched.clear()
    phone.area.write_last(kind="radio", station="Cat FM", cover="") if plays == STATION else None
    replace(phone, WITH_IT)
    phone.a_moment()
    assert not phone.player.touched and saved(phone.area) == (WITH_IT, 0, 0) and waiting(phone.player) == ("0", "1")
    assert shown(phone.player)["title"] == ("Cat FM" if plays == STATION else "1.flac")
    phone.player.has(NOTHING)
    assert waiting(phone.player) == ("0", "1")


@SEEN
@pytest.mark.parametrize("edit, files, at", [
    pytest.param(lambda phone: phone.area.enqueue([{"file": JAZZ[50]}], True), [WITH_IT[0], JAZZ[50], *WITH_IT[1:]], 0, id="play next"),
    pytest.param(lambda phone: phone.area.remove_row(0), WITH_IT[1:], 0, id="remove"),
    pytest.param(lambda phone: move(phone.area, phone.player, 0, 1), [WITH_IT[1], WITH_IT[0], WITH_IT[2]], 1, id="move")])
def test_a_change_in_lexmedia_goes_by_the_queue_of_the_phone(phone, seen, edit, files, at):
    replace(phone, WITH_IT)
    if seen:
        phone.a_moment()
    edit(phone)
    assert saved(phone.area) == (files, at, 0) and waiting(phone.player) == (str(at), str(at + 1))
    phone.a_moment()
    assert saved(phone.area) == (files, at, 0)


def test_an_emptied_queue_comes_back_with_play(phone):
    phone.clear()
    phone.a_moment()
    assert shown(phone.player)["title"] == "Night Train"
    phone.area.resume()
    assert phone.parked == [(JAZZ[12], 73, "the kept queue")]


def test_a_kept_queue_that_does_not_start_after_a_phone_emptied_kodis_keeps_its_place(phone, monkeypatch):
    """The disk sleeps: Kodi takes the songs, and none plays."""
    phone.clear()
    monkeypatch.setattr(phone.area, "park", lambda songs, *_, **__: (phone.area.clear_queue(), phone.area.into_queue(songs)))
    phone.area.resume()
    phone.a_moment()
    assert phone.player.files == JAZZ and saved(phone.area) == (JAZZ, 12, 73)


def test_files_missing_at_the_start_stay_in_the_kept_queue(phone, monkeypatch):
    """What Kodi tells of the songs that the helper itself puts there is no change by a phone."""
    kept, gone, call = phone.area.session_file().read_text(), {JAZZ[2], JAZZ[5]}, phone.area.kodi.call
    phone.player.files, phone.player.properties = [], {}
    monkeypatch.setattr(phone.area.kodi, "call", lambda method, params: call(
        method, {**params, "item": [item for item in params["item"] if item["file"] not in gone]} if method == "Playlist.Add" else params))
    phone.area.resume_session()
    phone.a_moment()
    assert len(phone.player.files) == 118 and phone.area.session_file().read_text() == kept
    phone.area.resume()
    assert phone.parked == [(JAZZ[12], 73, "the queue of Kodi")]


def test_play_puts_the_kept_queue_back_while_only_a_part_of_it_has_come(phone):
    """Kodi has not found the waiting song yet, and nobody else changed the queue."""
    phone.player.files = []
    phone.add(JAZZ[:10])
    phone.a_moment()
    phone.area.resume()
    assert phone.parked == [(JAZZ[12], 73, "the kept queue")] and saved(phone.area) == (JAZZ, 12, 73)


def test_the_service_leaves_the_queue_alone_while_it_comes_back(phone):
    replace(phone, ROCK)
    phone.area.WAITING["coming"] = True
    phone.a_moment()
    assert saved(phone.area) == (JAZZ, 12, 73)
    phone.area.WAITING["coming"] = False
    phone.a_moment()
    assert saved(phone.area) == (ROCK, 0, 0)


def test_many_songs_of_a_phone_are_looked_at_together(phone):
    phone.listener.started.clear()
    replace(phone, ROCK * 100)
    assert not phone.listener.started
    phone.a_moment()
    assert phone.listener.started.count("queue_told") == 1
    phone.a_moment()
    assert phone.listener.started.count("queue_told") == 1


def test_songs_that_a_phone_plays_belong_to_the_player(phone):
    replace(phone, ROCK)
    phone.player.has(("Player.HasMedia", "Player.HasAudio"))
    phone.player.at, phone.player.seconds = 2, 9
    phone.area.keep()
    phone.a_moment()
    assert saved(phone.area) == (ROCK, 2, 9) and waiting(phone.player) == ("", "")
    phone.player.has(NOTHING)
    phone.area.resume()
    assert phone.parked == [(ROCK[2], 9, "the queue of Kodi")]
