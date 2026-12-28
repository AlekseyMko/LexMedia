"""The music queue while a film has the player: as under a station it waits with its song and second, and what plays goes on."""
import importlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from test_kodi_skin_music_resume import playing  # noqa: F401
from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401
from test_listening_bar import heard  # noqa: F401
from test_listening_bar_skin import holds

TIMERS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/timers.xml"
SONGS = "Integer.IsGreater(Playlist.Length(music),0)"
SONG, NOTHING = ("Player.HasMedia", "Player.HasAudio"), ()
FILM, OPENING = ("Player.HasMedia", "Player.HasVideo"), ("Player.HasMedia",)
STATION = ("Player.HasMedia", "Player.HasAudio", "PVR.IsPlayingRadio")
OTHERS = {"a film": FILM, "a station": STATION}
NEW, PHONE = "/fixtures/Music/New.flac", "/fixtures/Music/From a phone.flac"
JAZZ = [f"/fixtures/Music/Jazz/{number:03}.flac" for number in range(120)]


@pytest.fixture
def room(heard, monkeypatch):  # noqa: F811
    """Song 12 of the queue plays at 1:13. `has(facts)` gives the player to something else: the service hears that the old one stopped, and the timer
    of the skin sees the new one."""
    area, player = heard
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()
    monkeypatch.setattr(listener, "start", lambda arguments: arguments == ["music_wait"] and area.music_wait())
    timer = ET.parse(TIMERS).find("timer[name='lm_radio_on']")
    call, visible = area.kodi.call, area.xbmc.getCondVisibility
    player.facts, player.touched, player.timer_runs = SONG, [], False

    def told(condition):
        return condition in player.facts if condition.startswith(("Player.Has", "PVR.")) else visible(condition)

    def answer(method, params):
        if method in ("Player.GetItem", "Application.GetProperties"):
            return {}
        if method.startswith("Player.") and method != "Player.GetProperties":
            player.touched.append(method)
            return call(method, params) if method == "Player.SetShuffle" else "OK"
        return call(method, params)

    def look():
        facts = (*player.facts, *([SONGS] if player.files else []))
        if not player.timer_runs and holds(timer.findtext("start"), *facts):
            player.timer_runs = True
            area.music_wait()
        elif player.timer_runs and holds(timer.findtext("stop"), *facts):
            player.timer_runs = False
            for action in timer.findall("onstop"):
                player.clearProperty(action.text[len("ClearProperty("):-len(",home)")])

    def has(facts):
        stopped, player.facts = player.facts != NOTHING, facts
        player.audio, player.radio = "Player.HasAudio" in facts, "PVR.IsPlayingRadio" in facts
        if stopped:
            listener.onNotification("xbmc", "Player.OnStop", json.dumps({"end": False}))
        look()

    monkeypatch.setattr(area.xbmc, "getCondVisibility", told)
    monkeypatch.setattr(area.kodi, "call", answer)
    player.has, player.look = has, look
    return area, player


def waiting(player):
    return player.getProperty("lm.queue.at"), player.getProperty("lm.queue.place")


def add(area, after_current=False):
    area.enqueue([{"file": NEW, "title": "New"}], after_current)


def move(area, player, row, delta):
    player.row = row
    area.move_row(delta)


@pytest.mark.parametrize("after_current", [False, True])
@pytest.mark.parametrize("facts, last", [pytest.param(FILM, "music", id="a film"), pytest.param(OPENING, "music", id="a film that still opens"),
                                         pytest.param(STATION, "", id="a station")])
def test_a_song_added_to_an_empty_queue_waits_and_what_plays_goes_on(room, facts, last, after_current):
    area, player = room
    area.close()
    player.has(facts)
    player.touched.clear()
    add(area, after_current)
    player.look()
    assert not player.touched and player.files == [NEW]
    assert saved(area) == ([NEW], 0, 0) and waiting(player) == ("0", "1")
    player.has(NOTHING)
    assert not player.touched and waiting(player) == ("0", "1")
    assert player.getProperty("lm.last") == last, "under a station the bar keeps the station"


def test_with_nothing_playing_a_song_added_to_an_empty_queue_still_waits_in_the_player(room):
    area, player = room
    area.close()
    player.has(NOTHING)
    player.touched.clear()
    add(area)
    assert player.touched == ["Player.Open"]


EDITS = {
    "add": (lambda area, player: add(area), [*JAZZ, NEW], 12),
    "play next": (lambda area, player: add(area, True), [*JAZZ[:13], NEW, *JAZZ[13:]], 12),
    "remove a song before": (lambda area, player: area.remove_row(3), [*JAZZ[:3], *JAZZ[4:]], 11),
    "remove a song behind": (lambda area, player: area.remove_row(50), [*JAZZ[:50], *JAZZ[51:]], 12),
    "move another song": (lambda area, player: move(area, player, 50, 1), [*JAZZ[:50], JAZZ[51], JAZZ[50], *JAZZ[52:]], 12),
    "move the song up": (lambda area, player: move(area, player, 12, -1), [*JAZZ[:11], JAZZ[12], JAZZ[11], *JAZZ[13:]], 11),
    "move the song down": (lambda area, player: move(area, player, 12, 1), [*JAZZ[:12], JAZZ[13], JAZZ[12], *JAZZ[14:]], 13),
}


@pytest.mark.parametrize("edit", EDITS)
@pytest.mark.parametrize("plays", OTHERS)
def test_the_waiting_song_and_its_second_outlive_every_change_of_the_queue(room, monkeypatch, plays, edit):
    area, player = room
    act, files, at = EDITS[edit]
    player.has(OTHERS[plays])
    act(area, player)
    assert not player.touched and player.files == files
    assert saved(area) == (files, at, 73) and waiting(player) == (str(at), str(at + 1))
    player.has(NOTHING)
    assert not player.touched and saved(area) == (files, at, 73) and waiting(player) == (str(at), str(at + 1))
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((at, seconds, paused)))
    area.resume()
    assert parked == [(at, 73, False)]


@pytest.mark.parametrize("plays", OTHERS)
def test_the_next_song_waits_from_its_beginning_when_the_waiting_one_is_removed(room, plays):
    area, player = room
    player.has(OTHERS[plays])
    area.remove_row(12)
    assert not player.touched and saved(area) == ([*JAZZ[:12], *JAZZ[13:]], 12, 0) and waiting(player) == ("12", "13")


@pytest.mark.parametrize("plays", OTHERS)
def test_a_cleared_queue_is_forgotten_and_what_plays_goes_on(room, plays):
    area, player = room
    player.has(OTHERS[plays])
    area.queue_clear()
    player.look()
    assert not player.touched and not player.files and not area.session_file().exists() and waiting(player) == ("", "")


@pytest.mark.parametrize("plays", OTHERS)
def test_shuffle_waits_for_nothing_that_kodi_refuses(room, monkeypatch, plays):
    area, player = room
    player.has(OTHERS[plays])
    monkeypatch.setattr(area, "wait_for", lambda ready: pytest.fail("Kodi shuffles the music queue only when it is the one that plays"))
    area.shuffle()
    assert player.files == JAZZ and saved(area) == (JAZZ, 12, 73)


def from_a_phone(player, change):
    if change == "adds":
        player.files.insert(3, PHONE)
    else:
        player.files.pop(3 if change == "removes" else 12)


@pytest.mark.parametrize("change, at", [("adds", 13), ("removes", 11)])
@pytest.mark.parametrize("plays", OTHERS)
def test_the_right_song_is_marked_after_what_played_when_a_phone_changed_the_queue(room, plays, change, at):
    area, player = room
    player.has(OTHERS[plays])
    from_a_phone(player, change)
    player.has(NOTHING)
    assert waiting(player) == (str(at), str(at + 1)) and player.files[at] == JAZZ[12]


@pytest.mark.parametrize("change, at", [("adds", 13), ("removes", 11)])
@pytest.mark.parametrize("edit", ["add", "play next", "remove", "move"])
@pytest.mark.parametrize("plays", [*OTHERS, "nothing"])
def test_a_change_after_one_from_a_phone_keeps_the_song_and_its_second(room, plays, edit, change, at):
    area, player = room
    player.has(OTHERS.get(plays, NOTHING))
    from_a_phone(player, change)
    act = {"remove": lambda area, player: area.remove_row(50), "move": lambda area, player: move(area, player, 50, 1)}.get(edit) or EDITS[edit][0]
    act(area, player)
    assert saved(area) == (player.files, at, 73) and player.files[at] == JAZZ[12] and waiting(player) == (str(at), str(at + 1))
    if edit == "play next":
        assert player.files[at + 1] == NEW


@pytest.mark.parametrize("plays", OTHERS)
def test_the_next_song_waits_when_a_phone_removed_the_waiting_one(room, plays):
    area, player = room
    player.has(OTHERS[plays])
    from_a_phone(player, "removes it")
    player.has(NOTHING)
    assert waiting(player) == ("12", "13")
    add(area, True)
    assert player.files[12:14] == [JAZZ[13], NEW] and saved(area) == (player.files, 12, 0)


def test_shuffle_after_a_change_from_a_phone_begins_with_the_waiting_song(room):
    area, player = room
    player.has(NOTHING)
    from_a_phone(player, "adds")
    area.shuffle()
    assert player.files[0] == JAZZ[12] and saved(area) == (player.files, 0, 73) and waiting(player) == ("0", "1")


def test_of_two_the_same_the_song_that_waited_goes_on_waiting(room, monkeypatch):
    area, player = room
    player.files[2] = JAZZ[12]
    area.keep()
    player.has(FILM)
    player.files.pop(5)
    player.has(NOTHING)
    assert waiting(player) == ("11", "12")
    parked = []
    monkeypatch.setattr(area, "park", lambda songs, at, seconds=0, paused=True: parked.append((at, seconds)))
    area.resume()
    area.resume_waiting("2")
    assert parked == [(11, 73), (2, 0)]


@pytest.mark.parametrize("songs, place", [
    pytest.param([("a", 1), ("b", 2), ("c", 3), ("d", 4), ("b", 2), ("e", 5)], 4, id="the nearest of two the same"),
    pytest.param([("a", 1), ("b", 2), ("c", 3), ("d", 4), ("b", 9), ("e", 5)], 1, id="its number before the nearest file"),
    pytest.param([("a", 1), ("b", 1), ("b", 9), ("b", 2), ("b", 3), ("b", 4)], 3, id="its number before another part of the file in its old place"),
    pytest.param([("a", 1), ("b", 7), ("c", 3), ("d", 4), ("b", 9), ("e", 5)], 4, id="the nearest file without its number"),
    pytest.param([("a", 1), ("c", 3)], -1, id="gone")])
def test_the_kept_song_is_found_where_it_most_likely_went(room, monkeypatch, songs, place):
    area, _ = room
    monkeypatch.setattr(area, "queue_songs", lambda start=0, end=None: songs[start:end])
    files, numbers = ["a", "f", "c", "d", "g", "b"], [1, 6, 3, 4, 8, 2]
    assert area.kept_place(area.playback.Kept(files, 5, 73, numbers)) == place


def test_a_second_film_finds_the_song_that_was_heard_before_it(room):
    area, player = room
    player.has(FILM)
    add(area)
    player.has(SONG)
    assert waiting(player) == ("", "")
    player.at, player.seconds = 20, 40
    area.keep()
    player.has(FILM)
    add(area, True)
    assert player.files == [*JAZZ[:21], NEW, *JAZZ[21:], NEW] and saved(area) == (player.files, 20, 40)


def test_the_song_goes_on_from_its_second_whoever_starts_it_after_the_film(room):
    area, player = room
    player.has(FILM)
    player.has(NOTHING)
    player.has(SONG)
    player.seconds = 0
    area.keep()
    assert player.touched == ["Player.Seek"]
