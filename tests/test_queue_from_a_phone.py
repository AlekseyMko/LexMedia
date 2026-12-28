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
    """Song 12 of 120 waits at 1:13. Kodi tells the service of every change in its order, but only later, on another thread: while the helper waits for
    something or when the service looks around, which it does `looks` times in `a_moment()`. `silent` holds all of it back. Kodi leaves out the files
    in `gone` and mixes the queue with every part when `mixed`."""
    area, player = room
    module = sys.modules[f"{area.__package__}.listener"]
    listener, call = module.Listener(), area.kodi.call
    listener.started, words = [], []
    self = SimpleNamespace(area=area, player=player, listener=listener, parked=[], words=words, gone=set(), mixed=False, silent=False)

    def hear():
        while words and not self.silent:
            listener.onNotification(*words.pop(0))

    def start(arguments):
        listener.started.append(arguments[0])
        if arguments[0] in area.COMMANDS and arguments[0] not in ("music_restore", "music_scanned"):
            area.COMMANDS[arguments[0]](*arguments[1:])

    def tell(word, **data):
        words.append(("xbmc", f"Playlist.{word}", json.dumps({"playlistid": area.QUEUE, **data})))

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
            add([item["file"] for item in params["item"] if item["file"] not in self.gone])
            if self.mixed:
                player.files.reverse()
            return "OK"
        if method == "JSONRPC.NotifyAll":
            words.append((params["sender"], f"Other.{params['message']}", json.dumps(params["data"])))
            return "OK"
        return call(method, params)

    def wait_for(check, steps=1):
        if not check():
            hear()
        return check()

    def builtin(command, wait=False):
        if command.startswith("NotifyAll("):
            sender, message = command[len("NotifyAll("):-1].split(",")
            words.append((sender, f"Other.{message}", "null"))
            return
        do(command, wait)

    def a_moment(looks=3, between=lambda: None):
        left = iter(range(looks))

        def aborted(_=0):
            if next(left, None) is None:
                return True
            between()
            hear()
            return False

        listener.waitForAbort = aborted
        module.attend(Mock(to_ask=lambda: False), lambda: False)
        player.look()

    do = area.xbmc.executebuiltin
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    monkeypatch.setattr(area.kodi, "wait_for", wait_for)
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
    monkeypatch.setattr(area, "end_filling", lambda: None)  # the service goes on after `a_moment`
    listener.art = SimpleNamespace(due=None)
    for name in ("area_settings", "next_episode", "parent_items"):
        monkeypatch.setitem(sys.modules, f"{area.__package__}.{name}", Mock())
        monkeypatch.setattr(sys.modules[area.__package__], name, sys.modules[f"{area.__package__}.{name}"], raising=False)
    self.park = area.park

    def park(songs, at, seconds=0, paused=True):
        files = player.files if songs is None else [song["file"] for song in songs]
        if 0 <= at < len(files):
            self.parked.append((files[at], seconds, "the queue of Kodi" if songs is None else "the kept queue"))

    monkeypatch.setattr(area, "park", park)
    player.has(NOTHING)
    self.clear, self.add, self.remove, self.a_moment, self.hear = clear, add, remove, a_moment, hear
    return self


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
    phone.hear()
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
    phone.hear()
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


def start_kodi(phone):
    phone.player.files, phone.player.properties = [], {}
    phone.area.resume_session()


@pytest.mark.parametrize("mixed", [False, True], ids=["in order", "shuffled"])
def test_files_missing_at_the_start_stay_in_the_kept_queue(phone, mixed):
    """What Kodi tells of the songs that the helper itself puts there is no change by a phone."""
    kept = phone.area.session_file().read_text()
    phone.gone, phone.mixed = {JAZZ[2], JAZZ[5]}, mixed
    start_kodi(phone)
    phone.a_moment()
    assert len(phone.player.files) == 118 and phone.area.session_file().read_text() == kept
    phone.area.resume()
    assert phone.parked == [(JAZZ[12], 73, "the queue of Kodi")]


def test_files_missing_at_the_start_stay_also_when_kodi_tells_of_the_others_late(phone):
    kept, phone.gone = phone.area.session_file().read_text(), {JAZZ[2], JAZZ[5]}
    phone.silent = True
    start_kodi(phone)
    assert phone.words
    told = phone.words.copy()
    phone.words[:], phone.silent = told[:50], False
    phone.a_moment()
    phone.words[:] = told[50:]
    phone.a_moment()
    assert len(phone.player.files) == 118 and phone.area.session_file().read_text() == kept
    phone.remove(20)
    phone.a_moment()
    assert saved(phone.area) == (phone.player.files, 10, 73), "the next word is from others"


def test_files_missing_when_play_puts_the_kept_queue_back_stay_in_it(phone, monkeypatch):
    """The disk with the others sleeps: Kodi takes the songs that it finds, and none plays."""
    kept, phone.gone = phone.area.session_file().read_text(), {JAZZ[2], JAZZ[5]}
    phone.clear()
    monkeypatch.setattr(phone.area, "park", phone.park)
    phone.area.resume()
    phone.a_moment()
    assert "Player.Open" in phone.player.touched and len(phone.player.files) == 118
    assert phone.area.session_file().read_text() == kept


def test_a_word_of_the_service_before_does_not_stop_this_one(phone):
    """After an update the new service hears that the queue of the old one has come."""
    phone.words.append((phone.area.MARK, "Other.loaded", "null"))
    phone.a_moment()
    replace(phone, ROCK)
    phone.a_moment()
    assert saved(phone.area) == (ROCK, 0, 0)
    start_kodi(phone)
    phone.a_moment()
    phone.remove(0)
    phone.a_moment()
    assert saved(phone.area)[0] == ROCK[1:]


def test_a_queue_that_others_began_is_kept_also_when_the_word_of_the_kept_one_is_lost(phone):
    phone.area.WAITING["loading"] = 1
    replace(phone, WITH_IT)
    phone.a_moment()
    assert saved(phone.area) == (WITH_IT, 0, 0)


def test_a_new_queue_heard_while_a_change_is_looked_at_waits_with_its_first_song(phone, monkeypatch):
    find, late = phone.area.waiting_now, [WITH_IT]

    def slowly(length):
        at = find(length)
        if late:
            replace(phone, late.pop())
            phone.hear()
        return at

    monkeypatch.setattr(phone.area, "waiting_now", slowly)
    phone.remove(3)
    phone.a_moment()
    phone.a_moment()
    assert not late and saved(phone.area) == (WITH_IT, 0, 0) and waiting(phone.player) == ("0", "1")


def test_a_queue_that_a_phone_begins_while_the_kept_one_comes_is_the_one_that_stays(phone, monkeypatch):
    items = phone.area.queue_items
    monkeypatch.setattr(phone.area, "queue_items", lambda *asked: (items(*asked), phone.player.files.append(JAZZ[0]), replace(phone, WITH_IT))[0])
    start_kodi(phone)
    phone.a_moment()
    assert phone.player.files[:3] == WITH_IT and saved(phone.area) == (phone.player.files, 0, 0)


def test_the_service_leaves_the_queue_alone_while_it_comes_back(phone, monkeypatch):
    kept, add_part, seen = phone.area.session_file().read_text(), phone.area.add_part, []

    def add(*part):
        size = add_part(*part)
        phone.a_moment()
        seen.append(phone.area.session_file().read_text() == kept)
        return size

    monkeypatch.setattr(phone.area, "add_part", add)
    start_kodi(phone)
    assert seen == [True, True, True]


def test_songs_that_come_while_the_queue_is_written_are_kept_too(phone, monkeypatch):
    write, late = phone.area.write_session, [ROCK[3:]]

    def slowly(*kept):
        write(*kept)
        if late:
            phone.add(late.pop())
            phone.hear()

    monkeypatch.setattr(phone.area, "write_session", slowly)
    replace(phone, ROCK[:3])
    phone.a_moment()
    phone.a_moment()
    assert not late and saved(phone.area) == (ROCK, 0, 0)


@pytest.mark.parametrize("slow", [False, True], ids=["at once", "one after the other"])
def test_a_queue_that_came_under_a_song_waits_after_it(phone, slow):
    phone.player.has(("Player.HasMedia", "Player.HasAudio"))
    label = phone.area.xbmc.getInfoLabel
    plays = {"Player.FilenameAndPath": JAZZ[12], "MusicPlayer.Title": "Night Train"}
    phone.area.xbmc.getInfoLabel = lambda name: plays[name] if name in plays and phone.player.audio else label(name)
    phone.clear()
    phone.player.at = -1
    if slow:
        phone.a_moment()
        phone.area.keep()
    phone.add(ROCK)
    phone.a_moment()
    phone.area.keep()
    phone.player.has(NOTHING)
    phone.a_moment()
    assert (shown(phone.player)["title"], waiting(phone.player)) == ("1.flac", ("0", "1")) and saved(phone.area) == (ROCK, 0, 0)


def test_a_queue_emptied_long_before_the_new_songs_come(phone):
    phone.clear()
    phone.a_moment()
    phone.a_moment()
    phone.add(WITH_IT)
    phone.a_moment()
    assert saved(phone.area) == (WITH_IT, 0, 0) and shown(phone.player)["title"] == "1.flac"


def test_a_queue_changed_under_another_skin_is_kept_when_this_one_is_back(phone, monkeypatch):
    monkeypatch.setattr(phone.area.xbmc, "getSkinDir", lambda: "skin.estuary")
    replace(phone, WITH_IT)
    phone.a_moment()
    assert saved(phone.area) == (JAZZ, 12, 73)
    monkeypatch.setattr(phone.area.xbmc, "getSkinDir", lambda: "skin.lexmedia")
    phone.a_moment()
    assert saved(phone.area) == (WITH_IT, 0, 0)


def test_many_songs_of_a_phone_are_looked_at_once_the_last_has_come(phone):
    phone.clear()
    phone.listener.started.clear()
    phone.a_moment(10, lambda: phone.add(ROCK[:1]))
    assert "queue_told" not in phone.listener.started
    phone.a_moment()
    phone.a_moment()
    assert phone.listener.started.count("queue_told") == 1 and len(saved(phone.area)[0]) == 10


@pytest.mark.parametrize("numbers, second", [
    pytest.param((31, 32, 33), 0, id="the next song of a cue sheet"),
    pytest.param((0, 0, 0), 73, id="numbers that nobody knows")])
def test_the_songs_of_one_file_are_told_apart_by_their_numbers(phone, monkeypatch, numbers, second):
    one, songs, call = "/fixtures/Music/Jazz/live.flac", list(numbers), phone.area.kodi.call

    def answer(method, params):
        found = call(method, params)
        if method == "Playlist.GetItems":
            start = params.get("limits", {}).get("start", 0)
            for at, item in enumerate(found["items"], start):
                item["id"] = songs[at]
        return found

    monkeypatch.setattr(phone.area.kodi, "call", answer)
    phone.player.files, phone.player.at = [one] * 3, 1
    phone.player.has(("Player.HasMedia", "Player.HasAudio"))
    phone.area.keep()
    phone.player.has(NOTHING)
    assert saved(phone.area) == ([one] * 3, 1, 73)
    songs.pop(1)
    phone.remove(1)
    phone.a_moment()
    assert saved(phone.area)[2] == second
    phone.area.resume()
    assert phone.parked == [(one, second, "the queue of Kodi")]


def test_the_next_song_waits_and_not_another_one_of_the_same_file(phone, monkeypatch):
    one, call = "/fixtures/Music/Jazz/live.flac", phone.area.kodi.call
    files, numbers = [one, *ROCK[:3], one, ROCK[3]], [31, 1, 2, 3, 32, 4]

    def answer(method, params):
        found = call(method, params)
        for at, item in enumerate(found["items"] if method == "Playlist.GetItems" else (), params.get("limits", {}).get("start", 0)):
            item["id"] = numbers[at]
        return found

    monkeypatch.setattr(phone.area.kodi, "call", answer)
    phone.player.files = files
    phone.area.write_session(phone.area.playback.Kept(files.copy(), 4, 73, numbers.copy()))
    phone.area.mark_waiting(4)
    numbers.pop(4)
    phone.remove(4)
    phone.area.resume()
    assert phone.parked == [(ROCK[3], 0, "the queue of Kodi")]


def test_a_number_from_a_library_built_anew_is_still_the_song(phone, monkeypatch):
    phone.area.write_session(phone.area.read_session()._replace(numbers=list(range(1, 121))))
    call = phone.area.kodi.call

    def answer(method, params):
        found = call(method, params)
        for item in found["items"] if method == "Playlist.GetItems" else ():
            item["id"] = 1000 + int(item["file"][-8:-5])
        return found

    monkeypatch.setattr(phone.area.kodi, "call", answer)
    phone.remove(3)
    phone.a_moment()
    assert saved(phone.area) == (phone.player.files, 11, 73)


def test_the_row_the_bar_and_play_skip_a_song_whose_address_cannot_be_kept(phone):
    replace(phone, ["http://radio.example/song?key=5", *ROCK])
    phone.a_moment()
    assert shown(phone.player)["title"] == "1.flac" and waiting(phone.player) == ("1", "2")
    phone.area.resume()
    assert phone.parked == [(ROCK[0], 0, "the queue of Kodi")]


def test_with_only_songs_that_cannot_be_kept_the_queue_still_plays_from_its_rows(phone):
    files = ["http://radio.example/song?key=5", "http://radio.example/song?key=6"]
    replace(phone, files)
    phone.a_moment()
    assert not shown(phone.player)[""]
    phone.listener.started.clear()
    phone.a_moment()
    assert "queue_told" not in phone.listener.started
    phone.area.resume_waiting("1")
    assert phone.parked == [(files[1], 0, "the queue of Kodi")]


def test_songs_that_a_phone_plays_belong_to_the_player(phone):
    replace(phone, ROCK)
    phone.hear()
    phone.player.has(("Player.HasMedia", "Player.HasAudio"))
    phone.player.at, phone.player.seconds = 2, 9
    phone.area.keep()
    phone.a_moment()
    assert saved(phone.area) == (ROCK, 2, 9) and waiting(phone.player) == ("", "")
    phone.player.has(NOTHING)
    phone.area.resume()
    assert phone.parked == [(ROCK[2], 9, "the queue of Kodi")]
