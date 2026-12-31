"""The end of an episode: the page of the next one when it does not play on, the button with its countdown when it does, and nothing at all in a playlist."""
import importlib
import json
import math
import re
import struct
import sys
import threading
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from fake_kodi_library import libraries_are
from test_ready_signal import built_timers

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
LIB = SKIN / "script/resources/lib/lexmedia"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from lexmedia import languages, menu, segments, titles, wrap  # noqa: E402

PACKAGE = "next_episode_fixture"
NEXT_BUTTON = "ActivateWindow(1132)"
PAGE = "ActivateWindow(1133)"
PLAY = 'PlayMedia("/shows/1-2.mkv",noresume)'
NEXT = "/shows/1-2.mkv"
ON, OK = ("over", NEXT), ("OK", NEXT)  # Kodi goes on by itself after the last picture, or the button makes it
LATE = 3


def episode(season, number, show=7):
    ident = season * 10 + number
    return {"episodeid": ident, "tvshowid": show, "season": season, "episode": number, "title": f"Part {number}", "showtitle": "Paper Cities", "type": "episode",
            "file": f"/shows/{season}-{number}.mkv", "runtime": 2520, "plot": "A plan is made.", "art": {"thumb": "image://still/", "tvshow.fanart": "image://fanart/"},
            "playcount": 0, "resume": {"position": 0}, "lastplayed": ""}


class Entry(int):
    """An episode in Kodi's list of videos. What Python notes at an entry stays with it wherever it moves."""

    def __init__(self, _):
        self.notes = {}

    getProperty = lambda self, name: self.notes.get(name, "")
    setProperty = lambda self, name, value: self.notes.__setitem__(name, value)


class Kodi:
    """One film that plays, its playlist, the settings and the windows. Time goes on only while the helper waits.
    The page, its cover and a film started from the page are there a few waits after they were asked for."""

    def __init__(self):
        self.episodes = [episode(1, 1), episode(1, 2), episode(2, 1)]
        self.film = self.episodes[0]
        self.left, self.entries, self.now, self.chapter, self.repeat = 15, 1, 0.0, "", ""
        self.plays_on, self.stored, self.delay, self.credits = [], {}, "", ""
        self.properties, self.windows, self.done, self.asked = {}, {"fullscreenvideo"}, [], []
        self.slow_window, self.later, self.wanted = False, [], {}
        self.coming, self.covered_for, self.covers = {}, 0, []
        self.opens_file, self.start_fails, self.counted_before = False, False, False
        self.pressed = -10
        self.number, self.count, self.ranges, self.clock, self.whole, self.moving, self.waits = "", "", "", 0.0, 0, True, []
        self.queue, self.position = [Entry(11)], 0  # Kodi's list of videos: the episodes in it and the one that plays; entries counts more of the user's own
        self.files = []  # what somebody else has put into it
        self.held = []  # the shows that own libraries hold
        self.length = 2520

    def getProperty(self, name):
        """A film runs from its first moment, unless a test says otherwise."""
        return self.properties.get(name, (self.film or {}).get("file", "") if name == "lm.film.runs" else "")

    setProperty = lambda self, name, value: self.properties.__setitem__(name, value)

    def clearProperty(self, name):
        self.properties.pop(name, None)
        if name == "lm.next.ready":
            self.covered_for = 0

    def sees(self, condition):
        if condition.startswith("!"):
            return not self.sees(condition[1:])
        if " | " in condition:
            return any(self.sees(part) for part in condition.split(" | "))
        if " + " in condition:
            return all(self.sees(part) for part in condition.split(" + "))
        name, _, value = condition.rstrip(")").partition("(")
        if name == "Window.IsActive":
            return self.cover_stands() if value == "1134" else value in self.windows
        if name == "Skin.HasSetting":
            return value in self.stored
        if name in ("Playlist.IsRepeat", "Playlist.IsRepeatOne"):
            return self.repeat == name
        if condition.startswith("Integer.IsGreater(Container(860).NumItems,"):
            return True
        if condition.startswith("String.IsEqual(Container(860).ListItem.Season,"):
            return condition[:-1].rpartition(",")[2] == self.getProperty("lm.season")
        return {"Player.HasVideo": bool(self.film), "Player.HasMedia": bool(self.film) or self.opens_file, "Integer.IsGreater(Playlist.Length(video),1)": self.entries + len(self.queue) > 2,
                "Skin.TimerIsRunning(lm_next_ahead)": bool(self.film) and self.left <= 15 and "fullscreenvideo" in self.windows,
                "Skin.TimerIsRunning(lm_near_end)": bool(self.film) and (self.left <= 5 or self.counted_before) and "fullscreenvideo" in self.windows,
                "System.HasActiveModalDialog": bool(self.windows - {"fullscreenvideo", "1141"}), "System.IdleTime(1)": self.now - self.pressed >= 1,
                "Control.IsVisible(620)": self.windows & {"videoosd", "1131"} == {"videoosd"} and bool(self.getProperty("lm.prompt")),
                "String.IsEmpty(Window(home).Property(lm.next.ready))": not self.getProperty("lm.next.ready")}.get(condition, False)

    def label(self, name):
        film = self.film or {}
        return {"Player.Filenameandpath": film.get("file", ""), "Player.FilenameAndPath": film.get("file", ""), "Player.TimeRemaining(secs)": self.seconds_left(),
                "Player.Chapter": self.number or ("2" if self.chapter else ""), "Player.ChapterName": self.chapter,
                "Playlist.Position(video)": str(self.position + 1) if self.film else "", "Player.ChapterCount": self.count, "Player.Chapters": self.ranges, "Skin.String(next_countdown)": self.delay,
                "Skin.String(skip_credits)": self.credits}.get(name, "")

    def times(self):
        def clock(seconds):
            whole = int(seconds)
            return {"hours": whole // 3600, "minutes": whole // 60 % 60, "seconds": whole % 60, "milliseconds": int(seconds * 1000) % 1000}
        return {"time": clock(self.clock), "totaltime": clock(self.whole)} if self.whole else {}

    def builtin(self, command, wait=False):
        name, _, value = command.rstrip(")").partition("(")
        if name == "ClearProperty":
            self.clearProperty(value.split(",")[0])
            return
        if name == "SetProperty":
            self.setProperty(*value.split(",")[:2])
            return
        self.done.append(command)
        if name == "ActivateWindow" and value == "1133":
            self.coming.update({} if self.slow_window else {value: LATE})
        elif name == "ActivateWindow":
            self.windows.add(value)
        if command == "ActivateWindow(Home)":
            self.covers.append(("Home", self.cover_stands()))
        if name == "Dialog.Close":
            self.windows.discard(value.split(",")[0])
            if value.startswith("1133"):
                self.covers.append(("closes", self.cover_stands()))
        if name == "PlayMedia" and "1133" in self.windows:
            self.opens_file = True
            self.coming["film"] = LATE
        elif name == "PlayMedia":
            self.film = None

    def cover_stands(self):
        return self.cover_is_asked_for() and self.covered_for >= LATE

    def cover_is_asked_for(self):
        return bool(self.getProperty("lm.next.ready")) and not self.film

    def arrives(self, what):
        if what != "film":
            self.windows.add(what)
            self.covers.append(("opens", self.cover_is_asked_for()))
            return
        self.opens_file = False
        if not self.start_fails:
            self.film, self.left = self.episodes[1], 2520
            self.windows = self.windows - {"1133"} | {"fullscreenvideo"}

    def rpc(self, text):
        request = json.loads(text)
        method, asked = request["method"], request["params"]
        self.asked.append(method)
        self.wanted[method] = asked.get("properties", [])
        answer = {"Player.GetItem": {"item": self.film}, "Settings.GetSettingValue": {"value": self.plays_on},
                  "VideoLibrary.GetEpisodes": {"episodes": self.episodes}, "VideoLibrary.GetTVShowDetails": {"tvshowdetails": {"title": "Paper Cities"}},
                  "VideoLibrary.GetSeasons": {"seasons": [{"season": one, "seasonid": 70 + one, "title": f"Season {one}"} for one in sorted({one["season"] for one in self.episodes})]},
                  "VideoLibrary.GetSeasonDetails": {"seasondetails": {"season": asked.get("seasonid", 70) - 70, "tvshowid": 7, "title": "Season"}},
                  "VideoLibrary.GetEpisodeDetails": {"episodedetails": next((one for one in self.episodes if one["episodeid"] == asked.get("episodeid")), None)},
                  "Playlist.GetItems": {"items": self.listed()}, "Player.GetProperties": {"position": self.position, **self.times()}}
        if method == "VideoLibrary.GetTVShows":
            answer[method] = {"tvshows": [{"tvshowid": show} for show in self.held]}
        if method == "Playlist.Insert":
            assert asked["position"] >= 0, "Kodi takes no place before the first"
            self.position += asked["position"] < len(self.queue) and asked["position"] <= self.position
            self.queue.insert(asked["position"], Entry(asked["item"]["episodeid"]))
        if method == "Playlist.Remove":
            assert asked["position"] != self.position, "Kodi refuses to take out the entry that plays"
            self.queue.pop(asked["position"])
            self.position -= asked["position"] < self.position
        if method == "Player.GoTo" and self.film:
            self.goes_to(asked["to"], "OK")
        if method == "Player.Open":
            assert asked["item"]["playlistid"] == 1
            self.goes_to(asked["item"]["position"], "OK")
        return json.dumps({"id": 1, "result": answer.get(method, {})})

    def seconds_left(self):
        """Kodi rounds the length of the film and the time played each for itself, and says nothing once no second is left."""
        whole = round(self.length) - round(self.length - self.left)
        return str(whole) if whole > 0 else ""

    def listed(self):
        """Kodi puts a film it is told to play into the list alone, before it opens it."""
        played = [re.match(r'PlayMedia\("(.*)",', one)[1] for one in self.done if str(one).startswith("PlayMedia")]
        if self.files or played:
            return [{"file": one} for one in self.files or played[-1:]]
        return [{"id": one, "type": "episode"} for one in self.queue]

    def goes_to(self, position, why):
        """Another entry of the list plays, without a moment in which nothing does."""
        self.position = position
        self.film, self.left = next(one for one in self.episodes if one["episodeid"] == self.queue[position]), 2520
        self.done.append((why, self.film["file"]))

    def wait(self, seconds):
        self.now += seconds
        self.waits.append(seconds)
        self.clock += seconds if self.moving else 0
        follows = bool(self.film) and self.position + 1 < len(self.queue)
        self.left = max(0 if follows else 1, self.left - seconds)
        if self.left == 0:
            self.goes_to(self.position + 1, "over")
        self.covered_for = self.covered_for + 1 if self.cover_is_asked_for() else 0
        self.coming = {what: waits - 1 for what, waits in self.coming.items()}
        for what in [what for what, waits in self.coming.items() if waits <= 0]:
            self.coming.pop(what)
            self.arrives(what)
        for event in [event for event in self.later if event[0] <= self.now]:
            self.later.remove(event)
            event[1]()
        return self.now > 60

    def call(self, name, *values):
        """A call of the skin or of Kodi, the way it reaches the helper."""
        return next(area.COMMANDS[name] for area in map(self.module, ("area_player", "area_library")) if name in area.COMMANDS)(*values)


@pytest.fixture
def kodi(monkeypatch, tmp_path):
    state = Kodi()
    package = ModuleType(PACKAGE)
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, PACKAGE, package)
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(
        getInfoLabel=state.label, getCondVisibility=state.sees, executebuiltin=state.builtin, executeJSONRPC=state.rpc, getLanguage=lambda _: "English (UK)",
        getSkinDir=lambda: "skin.lexmedia", Monitor=lambda: SimpleNamespace(waitForAbort=state.wait), ENGLISH_NAME=1, LOGWARNING=2, log=lambda *_: None,
        PLAYLIST_VIDEO=1, PlayList=lambda number: {1: state.queue}[number],
        getLocalizedString=lambda ident: {25010: "Chapter {0:d}"}.get(ident, str(ident))))
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda _: state, WindowXMLDialog=object))
    for name in ("xbmcvfs", "xbmcaddon", "xbmcplugin"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules["xbmcvfs"].translatePath = lambda _: str(tmp_path)
    state.module = lambda name: importlib.import_module(f"{PACKAGE}.{name}")
    monkeypatch.setattr(state.module("wrap"), "faces", lambda: dict.fromkeys(("Regular", "Bold"), state.module("wrap").Face({})))
    monkeypatch.setattr(state.module("prompt"), "time", SimpleNamespace(monotonic=lambda: state.now))
    monkeypatch.setattr(state.module("area_library"), "time", SimpleNamespace(monotonic=lambda: 1000 + state.now))
    state.rows = []
    monkeypatch.setattr(state.module("area_home"), "refresh", lambda what: state.rows.append((what, [*state.done], shown(state, "ready"))))
    yield state
    for name in [name for name in sys.modules if name.startswith(PACKAGE + ".")]:
        sys.modules.pop(name)
    assert "Player.PlayPause" not in state.asked, "nothing pauses the end of an episode"


def shown(state, name):
    return state.getProperty(f"lm.next.{name}")


def ends(state, by_itself=True, told="first"):
    """The player is gone. Kodi tells how it ended before the skin's timer sees it, after that, or never."""
    state.film = None
    state.windows.discard("fullscreenvideo")

    def tell():
        state.call("film_over", "1" if by_itself else "")
    if told == "first":
        tell()
    if told == "late":
        state.later.append((state.now, tell))
    state.call("ended")


def on_the_page(state):
    state.call("next_ahead")
    ends(state)
    assert state.done == [PAGE] and "1133" in state.windows
    state.now += 5


def test_an_episode_that_does_not_play_on_leads_to_the_page_of_the_next_one(kodi):
    kodi.call("next_ahead")
    assert kodi.done == [], "nothing shows over the film"
    ends(kodi)
    assert kodi.done == [PAGE]
    assert (shown(kodi, "label"), shown(kodi, "title"), shown(kodi, "title.count")) == ("Next episode", "Part 2", "1")
    assert (shown(kodi, "info"), shown(kodi, "plot")) == ("Paper Cities · S1 E2 · 42 min", "A plan is made.")
    assert (shown(kodi, "still"), shown(kodi, "fanart")) == ("image://still/", "image://fanart/")
    assert (shown(kodi, "play"), shown(kodi, "open")) == ("Play", "Open TV show")


@pytest.mark.parametrize("show, runtime, line", [
    ("Paper Cities", 0, "Paper Cities · S1 E2"), ("", 2520, "S1 E2 · 42 min"), ("", 0, "S1 E2"), ("Paper " * 30, 2520, "Paper Paper Paper Paper Paper Paper… · S1 E2 · 42 min")])
def test_the_line_below_the_title_has_no_empty_place_and_keeps_the_number_of_the_episode(kodi, show, runtime, line):
    kodi.episodes[1].update(showtitle=show, runtime=runtime)
    kodi.call("next_ahead")
    assert shown(kodi, "info") == line


@pytest.mark.parametrize("hides, seen, plot, still", [
    (True, 0, "", ""), (True, 1, "A plan is made.", "image://still/"), (False, 0, "A plan is made.", "image://still/")])
def test_an_unseen_next_episode_keeps_its_secrets_when_the_library_does(kodi, hides, seen, plot, still):
    kodi.episodes[1]["playcount"] = seen
    if hides:
        kodi.stored["hide_spoilers"] = True
    kodi.call("next_ahead")
    assert shown(kodi, "ready") and (shown(kodi, "plot"), shown(kodi, "still"), shown(kodi, "title")) == (plot, still, "Part 2")
    assert shown(kodi, "plot.count") == ("1" if plot else ""), "an empty plot takes no line"
    assert shown(kodi, "fanart") == "image://fanart/"
    assert "playcount" in kodi.wanted["VideoLibrary.GetEpisodeDetails"]


def test_an_episode_without_a_still_and_a_plot_leaves_nothing_of_another_one(kodi):
    kodi.properties.update({"lm.next.still": "image://old/", "lm.next.plot": "Old.", "lm.next.plot.count": "1", "lm.next.fanart": "image://old/"})
    kodi.episodes[1].update(art={}, plot="")
    kodi.call("next_ahead")
    assert shown(kodi, "ready") and [shown(kodi, name) for name in ("still", "plot", "plot.count", "fanart")] == [""] * 4


def test_the_next_season_follows_the_last_episode_of_one(kodi):
    kodi.film = kodi.episodes[1]
    kodi.call("next_ahead")
    assert shown(kodi, "info").startswith("Paper Cities · S2 E1") and shown(kodi, "season") == "2"


def test_an_episode_with_the_number_zero_is_a_place_to_land_on(kodi):
    kodi.episodes = [episode(1, 1), episode(2, 0)]
    kodi.call("next_ahead")
    assert (shown(kodi, "season"), shown(kodi, "episode")) == ("2", "0")


def test_nothing_pauses_or_shows_in_the_last_seconds_of_an_episode_that_does_not_play_on(kodi):
    kodi.module("prompt").near_end()
    assert kodi.done == []


@pytest.fixture
def counted(kodi, monkeypatch):
    """The numbers on the button, each with the seconds the film still had."""
    numbers = []
    put = kodi.setProperty

    def noted(name, value):
        put(name, value)
        if name == "lm.prompt.text" and (number := re.search(r"  (\d+)$", value)) and (not numbers or numbers[-1][0] != int(number[1])):
            numbers.append((int(number[1]), kodi.left))
    monkeypatch.setattr(kodi, "setProperty", noted)
    return numbers


def test_an_episode_that_plays_on_has_the_next_one_behind_it_before_its_end_and_nothing_shows(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12] and kodi.done == []
    assert not shown(kodi, "ready"), "no page while the next episode plays by itself"
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12], "it is put in once"
    kodi.left = 5
    kodi.call("near_end")
    assert kodi.asked.count("VideoLibrary.GetEpisodes") == 1, "a long show is read once for each film"


@pytest.mark.parametrize("delay, left, numbers", [("", 5, [5, 4, 3, 2, 1]), ("3", 3, [3, 2, 1]), ("20", 20, [*range(20, 0, -1)])])
def test_the_button_counts_the_seconds_that_are_set_and_kodi_goes_on_after_the_last_picture(kodi, counted, delay, left, numbers):
    kodi.plays_on, kodi.left, kodi.delay = [1, 2], left, delay
    kodi.call("near_end")
    assert [number for number, _ in counted] == numbers
    assert all(number - 1 <= left <= number + 1 for number, left in counted)
    assert kodi.done[0] == NEXT_BUTTON and ON in kodi.done and kodi.film["file"] == NEXT
    assert not [one for one in kodi.done if one[0] == "OK" or "PlayMedia" in one], "nobody starts it early"
    assert kodi.getProperty("lm.prompt") == "", "the button goes with its film"


@pytest.mark.parametrize("length", [1440, 1440.1, 1440.4, 1440.5, 1440.6, 1440.9])
def test_the_count_never_goes_up_again_whatever_the_length_of_the_film(kodi, counted, length):
    kodi.plays_on, kodi.length, kodi.left = [1, 2], length, 4.9
    kodi.call("near_end")
    numbers = [number for number, _ in counted]
    assert numbers == sorted(numbers, reverse=True) and numbers[-1] == 1 and ON in kodi.done


def test_a_film_that_changes_between_two_looks_brings_no_number_over_the_next_one(kodi, counted, monkeypatch):
    kodi.plays_on, kodi.left = [1, 2], 5
    label, looks = kodi.label, []

    def goes_on_meanwhile(name):
        said = label(name)
        if name == "Player.Filenameandpath" and kodi.now > 2:
            looks.append(name)
            if len(looks) == 1:
                kodi.goes_to(1, "over")
        return said
    monkeypatch.setattr(sys.modules["xbmc"], "getInfoLabel", goes_on_meanwhile)
    kodi.call("near_end")
    assert [number for number, _ in counted] == [5, 4, 3] and kodi.getProperty("lm.prompt") == ""


CLOSES_PANEL = "Dialog.Close(videoosd,true)"


@pytest.mark.parametrize("over, sheet, closed", [(True, False, True), (True, True, False), (False, False, False)])
def test_the_panel_with_the_button_closes_when_the_next_film_has_come_and_no_sooner(kodi, over, sheet, closed):
    """It is not drawn any more by then: closed after the button was forgotten, it would show for a moment."""
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.windows |= {"videoosd"} | ({"1131"} if sheet else set())
    held = []
    put = kodi.clearProperty

    def cleared(name):
        if name == "lm.prompt" and not held:
            held.append(CLOSES_PANEL in kodi.done)
        put(name)
    kodi.clearProperty = cleared
    if not over:
        kodi.later = [(2, lambda: kodi.call("prompt_dismiss"))]
    kodi.call("near_end")
    assert (ON in kodi.done, CLOSES_PANEL in kodi.done) == (over, closed) and held[-1] == closed


def test_the_panel_stays_drawn_while_its_button_is_put_away_during_the_film(kodi, monkeypatch):
    """The skin draws no panel while the button of the next episode names a film that does not play."""
    kodi.windows |= {"videoosd"}
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.film": kodi.film["file"], "lm.prompt.token": "old"})
    seen, clear = [], kodi.clearProperty

    def cleared(name):
        clear(name)
        seen.append((kodi.getProperty("lm.prompt"), kodi.getProperty("lm.prompt.film") == kodi.film["file"]))
    monkeypatch.setattr(kodi, "clearProperty", cleared)
    kodi.call("prompt_dismiss")
    assert kodi.getProperty("lm.prompt") == "" and seen and ("next", False) not in seen


def test_the_button_pressed_on_the_panel_leaves_the_panel_over_the_next_film(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.windows |= {"videoosd"}
    kodi.later = [(1.5, lambda: kodi.call("prompt"))]
    kodi.call("near_end")
    assert OK in kodi.done and CLOSES_PANEL not in kodi.done


def test_a_pause_holds_the_countdown(kodi, counted, monkeypatch):
    kodi.plays_on, kodi.left = [1, 2], 4
    wait = kodi.wait

    def paused(seconds):
        left = kodi.left
        over = wait(seconds)
        if 1 < kodi.now < 9:
            kodi.left = left
        return over
    monkeypatch.setattr(kodi, "wait", paused)
    monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: SimpleNamespace(waitForAbort=paused))
    kodi.call("near_end")
    assert ON in kodi.done and kodi.now > 11 and [number for number, _ in counted] == [4, 3, 2, 1]


def test_the_played_episode_leaves_the_list_so_that_it_looks_like_a_single_film_again(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.goes_to(1, "over")
    kodi.call("film_started")
    assert (kodi.queue, kodi.position) == ([12], 0)
    kodi.left = 15
    kodi.call("next_ahead")
    assert kodi.queue == [12, 21], "and the next one can follow"


def test_the_end_of_an_episode_takes_nothing_out_of_the_list(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.call("film_over", "1")
    assert kodi.queue == [11, 12], "Kodi is about to go on to it"


def test_a_jump_back_takes_the_next_episode_out_and_the_end_puts_it_in_again(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.left = 300
    kodi.call("next_ahead")  # the skin's timer calls when it stops too
    assert kodi.queue == [11] and not kodi.getProperty("lm.next.waiting")
    kodi.left = 15
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12]


def test_a_jump_far_back_during_the_countdown_takes_the_button_and_the_next_episode_away(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.later = [(1.1, lambda: setattr(kodi, "left", 1500))]
    kodi.call("near_end")
    assert kodi.queue == [11] and kodi.getProperty("lm.prompt") == "" and kodi.now < 2


@pytest.mark.parametrize("delay, credits, left, call", [("30", "", 30, "near_end"), ("", "auto", 60, "chapter")])
def test_an_early_countdown_keeps_the_next_episode_while_the_end_is_far(kodi, delay, credits, left, call):
    kodi.plays_on, kodi.delay, kodi.credits, kodi.left, kodi.chapter = [1, 2], delay, credits, left, "Credits"
    seen = []
    kodi.later = [(1.1, lambda: (kodi.call("next_ahead"), seen.append([*kodi.queue])))]
    kodi.call(call)
    assert seen == [[11, 12]]


def test_the_start_of_the_same_film_told_again_keeps_what_waits(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.call("film_started")
    assert kodi.queue == [11, 12] and kodi.getProperty("lm.next.waiting") == "12"


def test_a_longer_list_of_the_user_loses_nothing(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.queue.append(Entry(21))
    kodi.position, kodi.film = 1, kodi.episodes[1]
    kodi.call("film_started")
    assert kodi.queue == [11, 12, 21] and not kodi.getProperty("lm.next.waiting")


@pytest.mark.parametrize("name", [".stopped", ".cancelled"])
def test_the_same_episode_played_again_is_offered_the_next_one_again(kodi, name):
    kodi.plays_on = [1, 2]
    kodi.setProperty(f"lm.prompt{name}", kodi.film["file"])
    kodi.call("film_started")
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12]


def test_what_follows_is_read_again_for_every_start_of_a_film(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    ends(kodi, by_itself=False)
    kodi.film, kodi.windows = kodi.episodes[0], {"fullscreenvideo"}
    kodi.episodes.pop(1)
    kodi.call("film_started")
    kodi.call("next_ahead")
    assert kodi.queue == [11, 21]


def test_an_episode_stopped_by_the_user_leaves_nothing_behind_in_the_list(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    ends(kodi, by_itself=False)
    assert kodi.queue == [11]


def test_the_word_that_a_replaced_episode_was_stopped_leaves_the_one_that_plays_in_the_list(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.goes_to(1, "OK")
    kodi.call("film_over", "")
    kodi.call("film_started")
    assert (kodi.queue, kodi.position) == ([12], 0)


def test_another_film_started_meanwhile_keeps_its_own_list(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.queue, kodi.position, kodi.film, kodi.entries = [21], 0, kodi.episodes[2], 3
    kodi.call("film_started")
    assert kodi.queue == [21]
    kodi.film = kodi.episodes[0]
    kodi.call("next_ahead")
    assert kodi.queue == [21], "a list of the user stays as he made it"


def test_the_length_of_the_countdown_is_read_once_while_the_button_stands(kodi, monkeypatch, counted):
    prompt, reads = kodi.module("prompt"), []

    def label(name):
        reads.append(name)
        return kodi.label(name)
    monkeypatch.setattr(prompt.xbmc, "getInfoLabel", label)
    kodi.plays_on, kodi.left = [1, 2], 5
    prompt.offer("next", kodi.episodes[1], at_end=True)
    assert [number for number, _ in counted] == [5, 4, 3, 2, 1]
    assert reads.count("Skin.String(next_countdown)") == 1


def test_a_key_stops_the_countdown_and_the_episode_ends_alone(kodi, counted):
    kodi.plays_on, kodi.left = [1, 2], 12
    kodi.call("next_ahead")
    kodi.left = 5
    kodi.later = [(1.1, lambda: kodi.setProperty("lm.prompt.stop", "1"))]
    kodi.call("near_end")
    assert kodi.queue == [11] and ON not in kodi.done and counted[-1][0] >= 3
    kodi.call("next_ahead")
    assert kodi.queue == [11], "nothing brings it back in this end"


def test_a_key_that_comes_while_the_show_is_read_keeps_the_next_episode_out(kodi, monkeypatch):
    kodi.plays_on = [1, 2]
    rpc = kodi.rpc

    def key_meanwhile(text):
        if "VideoLibrary.GetEpisodes" in text:
            kodi.setProperty("lm.prompt.stopped", kodi.film["file"])
        return rpc(text)
    monkeypatch.setattr(sys.modules["xbmc"], "executeJSONRPC", key_meanwhile)
    kodi.call("next_ahead")
    assert kodi.queue == [11]


def test_a_stopped_countdown_still_has_its_button(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.later = [(1.1, lambda: kodi.setProperty("lm.prompt.stop", "1")), (2.1, lambda: kodi.call("prompt"))]
    kodi.call("near_end")
    assert OK in kodi.done


def test_the_button_put_away_takes_the_next_episode_out_and_is_not_offered_again_in_this_film(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.properties["lm.prompt"] = "next"
    kodi.call("prompt_dismiss")
    assert kodi.queue == [11]
    kodi.call("next_ahead")
    kodi.left = 5
    kodi.call("near_end")
    assert kodi.queue == [11] and NEXT_BUTTON not in kodi.done


def test_ok_on_the_button_goes_on_at_once(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.later = [(1.1, lambda: kodi.call("prompt"))]
    kodi.call("near_end")
    assert kodi.done[-1] == OK and kodi.now < 2


def test_no_delay_means_no_button_and_the_next_episode_right_after_the_end(kodi):
    kodi.plays_on, kodi.delay = [1, 2], "0"
    kodi.call("next_ahead")
    kodi.left = 1
    kodi.call("near_end")
    assert kodi.done == [] and kodi.queue == [11, 12]


@pytest.mark.parametrize("plays_on", [[], [1, 2]])
def test_the_button_at_the_credits_goes_after_its_seconds_and_plays_nothing(kodi, counted, plays_on):
    kodi.chapter, kodi.left, kodi.plays_on = "Credits", 90, plays_on
    kodi.call("chapter")
    assert kodi.done == [NEXT_BUTTON, "Dialog.Close(1132)"] and not counted and kodi.queue == [11]
    assert kodi.getProperty("lm.prompt") == "" and kodi.now < segments.SHOWN_S["next"] + 1, "the call ends with the button"


def test_the_button_at_the_credits_plays_the_next_episode_when_pressed(kodi):
    kodi.chapter, kodi.left = "Credits", 90
    kodi.later = [(2, lambda: kodi.call("prompt"))]
    kodi.call("chapter")
    assert kodi.done[-1] == OK


def test_credits_that_are_skipped_by_themselves_count_down_and_go_on(kodi, counted):
    kodi.chapter, kodi.left, kodi.plays_on, kodi.credits = "Credits", 90, [1, 2], "auto"
    kodi.call("chapter")
    assert [number for number, _ in counted] == [5, 4, 3, 2, 1] and kodi.done[-1] == OK and kodi.now < 6


def test_credits_that_are_skipped_by_themselves_without_a_delay_go_on_at_once(kodi):
    kodi.chapter, kodi.left, kodi.plays_on, kodi.credits, kodi.delay = "Credits", 90, [1, 2], "auto", "0"
    kodi.call("chapter")
    assert kodi.done == [OK] and kodi.now == 0


def test_credits_shorter_than_their_countdown_lead_to_the_next_episode_too(kodi):
    kodi.chapter, kodi.left, kodi.plays_on, kodi.credits = "Credits", 3, [1, 2], "auto"
    kodi.call("chapter")
    assert ON in kodi.done and OK not in kodi.done and kodi.getProperty("lm.prompt") == ""


def test_a_countdown_stopped_at_the_credits_comes_again_at_the_end(kodi, counted):
    kodi.chapter, kodi.left, kodi.plays_on, kodi.credits = "Credits", 60, [1, 2], "auto"
    kodi.later = [(1.1, lambda: kodi.setProperty("lm.prompt.stop", "1"))]
    kodi.call("chapter")
    assert kodi.queue == [11] and ON not in kodi.done
    kodi.left, counted[:] = 5, []
    kodi.call("near_end")
    assert [number for number, _ in counted] == [5, 4, 3, 2, 1] and ON in kodi.done


def test_the_countdown_takes_over_from_the_button_of_short_credits(kodi, counted):
    kodi.chapter, kodi.left, kodi.plays_on = "Credits", 7, [1, 2]
    kodi.later = [(2, lambda: kodi.call("near_end"))]
    kodi.call("chapter")
    assert [number for number, _ in counted] == [5, 4, 3, 2, 1] and ON in kodi.done


def test_the_last_seconds_do_not_start_a_countdown_that_runs_again(kodi, counted):
    kodi.chapter, kodi.left, kodi.plays_on, kodi.credits = "Credits", 7, [1, 2], "auto"
    kodi.later = [(2, lambda: kodi.call("near_end"))]
    kodi.call("chapter")
    assert [number for number, _ in counted] == [5, 4, 3, 2, 1] and kodi.done[-1] == OK


@pytest.mark.parametrize("ends_it, left", [("switched off", 10), ("switched off", 40), ("sleep timer", 10), ("sleep timer", 40), ("repeat", 15)])
def test_what_ends_playing_on_takes_the_next_episode_out_again(kodi, monkeypatch, ends_it, left):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player, "sleep_timer", lambda minutes: None)
    monkeypatch.setattr(player.video_sleep, "watch", lambda token: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: setattr(kodi, "plays_on", []))
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.left = left
    if ends_it == "repeat":
        kodi.repeat = "Playlist.IsRepeatOne"
        kodi.call("next_ahead")
    else:
        kodi.call("choose", {"switched off": "toggle:autoplay", "sleep timer": "sleep:video"}[ends_it])
    assert kodi.queue == [11]


@pytest.mark.parametrize("plays_on, chosen", [([0, 3], False), ([0, 2, 3], True)])
def test_the_switch_of_the_sheet_is_on_only_while_episodes_play_on(kodi, plays_on, chosen):
    kodi.plays_on = plays_on
    rows = kodi.module("area_player").panel_rows("settings")
    assert [row["chosen"] for row in rows if row["choice"] == "toggle:autoplay"] == [chosen]


def test_the_sheet_offers_no_list_for_the_next_episode_that_waits(kodi):
    kodi.plays_on = [1, 2]
    player = kodi.module("area_player")
    single = player.panel_rows("settings")
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12] and player.panel_rows("settings") == single
    kodi.entries = 3
    kodi.queue = [11]
    kodi.call("film_started")
    assert len(player.panel_rows("settings")) == len(single) + 1, "a list of the user has its row"


def queue_rows(state):
    return [row for row in state.module("area_player").panel_rows("settings") if row["choice"] == "page:queue"]


def test_what_somebody_adds_behind_the_next_episode_makes_a_list_of_the_user(kodi):
    """Another client, such as a remote app, adds to Kodi's list while the next episode waits in it."""
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.queue.append(Entry(21))
    assert queue_rows(kodi)
    kodi.left = 5
    kodi.call("near_end")
    assert not [one for one in kodi.done if one != ON], "a list goes on without a button"
    kodi.call("film_started")
    assert kodi.queue == [11, 12, 21] and queue_rows(kodi)


def test_only_the_next_episode_leaves_a_list_that_somebody_has_added_to(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.queue.append(Entry(21))
    ends(kodi, by_itself=False)
    assert kodi.queue == [11, 21]


@pytest.mark.parametrize("change", ["next episode", "stop", "jump back"])
@pytest.mark.parametrize("ours", ["removed", "behind it"])
def test_the_same_episode_put_in_by_the_user_is_his(kodi, change, ours):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    his = Entry(12)
    kodi.queue[1:] = [his] if ours == "removed" else [his, kodi.queue[1]]
    assert queue_rows(kodi)
    if change == "next episode":
        kodi.goes_to(1, "over")
        kodi.call("film_started")
    elif change == "stop":
        ends(kodi, by_itself=False)
    else:
        kodi.left = 300
        kodi.call("next_ahead")
    assert kodi.queue[1] is his and kodi.queue[0] == 11 and queue_rows(kodi)


def test_the_next_episode_that_somebody_took_out_is_not_put_in_again_by_itself(kodi):
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    kodi.queue.pop()
    kodi.call("next_ahead")
    assert kodi.queue == [11]


HIS = Entry(21)
IN_THE_PROMPT = {"removed": ([], [11, 12]), "removed for another": ([HIS], [11, 12, 21]), "one before it": ([HIS, None], [11, 12, 21]), "one behind it": ([None, HIS], [11, 12, 21]),
                 "his own": ([Entry(12)], [11, 12]), "his own before it": ([Entry(12), None], [11, 12]), "his own and more": ([Entry(12), HIS], [11, 12, 21])}


@pytest.mark.parametrize("how", IN_THE_PROMPT)
@pytest.mark.parametrize("last_moment", [False, True])
def test_ok_plays_the_episode_of_the_button_whatever_has_become_of_the_list(kodi, how, last_moment):
    behind, after = IN_THE_PROMPT[how]
    kodi.plays_on, kodi.left = [1, 2], 5
    if last_moment:
        kodi.whole = 1000

    def changed():
        kodi.queue[1:] = [one or kodi.queue[1] for one in behind]

    def pressed():
        kodi.clock = 999.5 if last_moment else 0
        kodi.call("prompt")
        assert (kodi.done[-1] == OK) == (not last_moment)
    kodi.later = [(1.1, changed), (2.1, pressed)]
    kodi.call("near_end")
    while last_moment and kodi.film is kodi.episodes[0] and kodi.now < 10:
        kodi.wait(0.25)
    assert kodi.film["file"] == NEXT and kodi.queue == after
    assert not [one for one in behind if one and not any(one is entry for entry in kodi.queue)], "what is his stays"


def test_ok_plays_the_episode_of_the_button_after_the_list_was_emptied(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.later = [(1.1, kodi.queue.clear), (2.1, lambda: kodi.call("prompt"))]
    kodi.call("near_end")
    assert kodi.done[-1] == OK


@pytest.mark.parametrize("listed", [[11], []])
@pytest.mark.parametrize("ends_before", ["it is put in", "Kodi sees it"])
def test_ok_just_as_the_list_has_ended_for_kodi_plays_the_episode_of_the_button(kodi, monkeypatch, listed, ends_before):
    """Kodi has decided that nothing follows, and the episode comes into the list a moment later."""
    kodi.plays_on, kodi.clock, kodi.whole = [1, 2], 99, 100
    kodi.queue[:] = [Entry(one) for one in listed]
    kodi.properties.update({"lm.next.waiting": "12", "lm.prompt": "next", "lm.prompt.episode": "12", "lm.prompt.film": kodi.film["file"]})
    rpc = kodi.rpc

    def is_over():
        kodi.film, kodi.position = None, -1

    def over_meanwhile(text):
        if '"Playlist.Insert"' in text and ends_before == "it is put in":
            is_over()
        return rpc(text)
    monkeypatch.setattr(sys.modules["xbmc"], "executeJSONRPC", over_meanwhile)
    if ends_before == "Kodi sees it":
        monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: SimpleNamespace(waitForAbort=lambda _: is_over()))
    kodi.call("prompt")
    assert kodi.done[-1] == OK and kodi.queue == [*listed, 12]


@pytest.mark.parametrize("after", ["stopped by the user", "went on"])
def test_after_ok_in_the_last_moment_nothing_is_started_a_second_time(kodi, monkeypatch, after):
    kodi.plays_on, kodi.clock, kodi.whole = [1, 2], 99, 100
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.episode": "12", "lm.prompt.film": kodi.film["file"]})

    def then(_):
        if after == "went on":
            kodi.goes_to(1, "over")
        else:
            kodi.film, kodi.position = None, -1
            kodi.call("film_over", "")
    monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: SimpleNamespace(waitForAbort=then))
    kodi.call("prompt")
    assert OK not in kodi.done and not {"Player.Open", "Player.GoTo"} & {*kodi.asked}


FOLDERS = {"shows": ["/chosen/"]}


@pytest.fixture
def folders(kodi, monkeypatch):
    """The second episode of the show lies outside the folders chosen for TV shows, the third inside again."""
    for one, folder in zip(kodi.episodes, ("chosen", "left out", "chosen")):
        one["file"] = f"/{folder}/{one['episodeid']}.mkv"
    listed = SimpleNamespace(library_list=kodi.module("library_list"))
    return lambda own=None, hidden=(): libraries_are(monkeypatch, listed, FOLDERS, listed.library_list.libraries.sound({"own": own or {}, "hidden": [*hidden]}))


@pytest.mark.parametrize("own", [None, {"own1": {"kind": "shows", "by": "genres", "values": ["Drama"]}}])
def test_an_episode_that_the_page_of_its_show_leaves_out_is_not_the_next_one_and_none_takes_its_place(kodi, folders, monkeypatch, own):
    folders(own)
    kodi.held = [8]
    kodi.plays_on, kodi.chapter = [1, 2], "Credits"
    offered = []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, *_, **__: offered.append(kind))
    for call in ("next_ahead", "chapter", "near_end"):
        kodi.call(call)
    assert kodi.queue == [11] and offered == ["credits"]
    kodi.plays_on = []
    kodi.call("next_ahead")
    ends(kodi)
    assert kodi.done == [], "no page either"


def test_an_episode_whose_next_one_stands_on_the_page_of_the_show_goes_on(kodi, folders):
    folders()
    kodi.episodes[1]["file"] = "/chosen/12.mkv"
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12]


def test_an_episode_played_from_outside_the_chosen_folders_goes_on(kodi, folders):
    """Kodi's own window and a remote app play what no page of ours has. The folders say nothing about it then."""
    folders()
    for one in kodi.episodes[:2]:
        one["file"] = f"/left out/{one['episodeid']}.mkv"
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12]



@pytest.mark.parametrize("hidden", [(), ("own1",), ("own1", "shows")])
def test_an_own_library_holds_a_show_as_a_whole_and_so_it_goes_on_also_when_it_is_hidden(kodi, folders, hidden):
    folders({"own1": {"kind": "shows", "by": "genres", "values": ["Drama"]}}, hidden)
    kodi.held, kodi.plays_on, kodi.left = [7], [1, 2], 5
    kodi.call("next_ahead")
    assert kodi.queue == [11, 12]
    kodi.call("near_end")
    assert kodi.asked.count("VideoLibrary.GetTVShows") == 1 and ("over", kodi.episodes[1]["file"]) in kodi.done, "asked once for a film, not every second"


@pytest.mark.parametrize("plays_on", [[], [1, 2]])
@pytest.mark.parametrize("chapter", ["", "Credits"])
def test_a_playlist_plays_on_with_nothing_on_top(kodi, plays_on, chapter):
    kodi.plays_on, kodi.entries, kodi.chapter = plays_on, 3, chapter
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")
    kodi.module("prompt").near_end()
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.prompt") != "next"


@pytest.mark.parametrize("repeat", ["Playlist.IsRepeat", "Playlist.IsRepeatOne"])
@pytest.mark.parametrize("plays_on", [[], [1, 2]])
@pytest.mark.parametrize("chapter", ["", "Credits"])
def test_an_episode_on_repeat_offers_no_next_one(kodi, monkeypatch, repeat, plays_on, chapter):
    kodi.repeat, kodi.plays_on, kodi.chapter = repeat, plays_on, chapter
    offered = []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, after=None: offered.append(kind))
    kodi.call("next_ahead")
    kodi.call("near_end")
    kodi.call("chapter")
    assert not shown(kodi, "ready") and offered == (["credits"] if chapter else [])


def test_a_playlist_keeps_the_button_that_skips_the_credits(kodi, monkeypatch):
    kodi.entries, kodi.chapter = 3, "Credits"
    offered = []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, after=None: offered.append(kind))
    kodi.module("prompt").chapter()
    assert offered == ["credits"]


@pytest.mark.parametrize("why", ["film", "last episode", "outside the library", "sleep timer", "switched off"])
def test_no_page(kodi, why):
    if why == "film":
        kodi.film = {"type": "movie", "title": "A film", "file": "/films/a.mkv"}
    if why == "last episode":
        kodi.film = kodi.episodes[-1]
    if why == "outside the library":
        kodi.film = {**kodi.film, "tvshowid": -1}
    if why == "sleep timer":
        assert kodi.module("video_sleep").arm()
    if why == "switched off":
        kodi.stored["no_next_episode"] = True
    kodi.call("next_ahead")
    ends(kodi)
    assert kodi.done == []


def test_a_sleep_timer_set_in_the_last_seconds_takes_the_page_away(kodi, monkeypatch):
    kodi.call("next_ahead")
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "sleep_timer", lambda minutes: None)
    monkeypatch.setattr(player.video_sleep, "watch", lambda token: None)
    player.choose("sleep:video")
    ends(kodi)
    assert PAGE not in kodi.done


@pytest.mark.parametrize("instead", ["sleep:0", "sleep:30", "sleep:extend"])
def test_a_sleep_timer_taken_back_in_the_last_seconds_brings_the_page(kodi, instead):
    assert kodi.module("video_sleep").arm()
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")
    kodi.call("choose", instead)
    ends(kodi)
    assert kodi.done[-1] == PAGE


@pytest.mark.parametrize("before, after, page", [([], [1, 2], False), ([1, 2], [], True)])
def test_continue_to_next_episode_switched_in_the_last_seconds_decides_about_the_page(kodi, monkeypatch, before, after, page):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: setattr(kodi, "plays_on", after))
    kodi.plays_on = before
    kodi.call("next_ahead")
    assert bool(shown(kodi, "ready")) is not page
    kodi.call("choose", "toggle:autoplay")
    ends(kodi)
    assert (PAGE in kodi.done) is page


@pytest.fixture
def switched_on(kodi, monkeypatch):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: setattr(kodi, "plays_on", [1, 2]))
    return lambda: kodi.call("choose", "toggle:autoplay")


def test_continue_to_next_episode_switched_on_in_the_seconds_of_the_countdown_plays_the_next_one(kodi, switched_on):
    kodi.left = 4
    kodi.call("next_ahead")
    kodi.call("near_end")
    assert kodi.done == []
    switched_on()
    assert kodi.done[0] == NEXT_BUTTON and ON in kodi.done and PAGE not in kodi.done


def test_a_sleep_timer_taken_back_in_the_seconds_of_the_countdown_plays_the_next_one(kodi):
    kodi.left, kodi.plays_on = 4, [1, 2]
    assert kodi.module("video_sleep").arm()
    kodi.call("near_end")
    assert kodi.done == []
    kodi.call("choose", "sleep:0")
    assert NEXT_BUTTON in kodi.done and ON in kodi.done


@pytest.fixture
def in_the_sheet(kodi, switched_on):
    """The sheet stands over the panel, and its keys are pressed at the given moments; the last one is Back, which closes it."""
    kodi.windows |= {"videoosd", "1131"}

    def press(at, closes=False):
        def happens():
            kodi.pressed = kodi.now
            if closes:
                kodi.windows.discard("1131")
        kodi.later.append((at, happens))

    def keys(*moments, then=()):
        for at in moments:
            press(at, closes=at == moments[-1])
        for at in then:
            press(at)
    return keys


def starts_the_countdown(kodi, switched_on, how):
    if how == "switched on in the sheet":
        kodi.pressed = kodi.now
        switched_on()
    else:
        kodi.plays_on = [1, 2]
        kodi.call("near_end")


STARTS = ["switched on in the sheet", "by itself under the sheet"]


@pytest.mark.parametrize("how", STARTS)
@pytest.mark.parametrize("moments", [(0.4, 0.9, 1.4), (0.1,), (2.4,)])
def test_the_keys_of_the_sheet_and_the_one_that_closes_it_leave_the_countdown_alone(kodi, switched_on, in_the_sheet, how, moments):
    kodi.left = 5
    in_the_sheet(*moments)
    starts_the_countdown(kodi, switched_on, how)
    assert ON in kodi.done and kodi.now < 5.5
    assert "SetFocus(620)" in kodi.done, "with the sheet gone OK presses the button on the panel"


@pytest.mark.parametrize("how", STARTS)
def test_a_key_after_the_sheet_was_closed_stops_the_countdown(kodi, switched_on, in_the_sheet, how):
    kodi.left = 5
    in_the_sheet(0.3, then=[0.9])
    starts_the_countdown(kodi, switched_on, how)
    assert ON not in kodi.done and kodi.queue == [11] and kodi.getProperty("lm.prompt") == ""


def test_continue_to_next_episode_switched_off_in_the_sheet_ends_the_countdown_and_brings_the_page(kodi, monkeypatch):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: setattr(kodi, "plays_on", []))
    kodi.plays_on, kodi.left, seen = [1, 2], 5, []
    kodi.windows |= {"videoosd", "1131"}

    def switched_off():
        seen.append(kodi.getProperty("lm.prompt.text"))
        kodi.pressed = kodi.now
        kodi.call("choose", "toggle:autoplay")
    kodi.later = [(1.5, switched_off)]
    kodi.call("next_ahead")
    kodi.call("near_end")
    assert re.search(r"  \d$", seen[0]), "the countdown was running"
    assert ON not in kodi.done and kodi.queue == [11] and kodi.getProperty("lm.prompt") == "" and kodi.now < 2
    kodi.windows -= {"videoosd", "1131"}
    ends(kodi)
    assert kodi.done[-1] == PAGE


@pytest.mark.parametrize("left", [1, 2])
def test_continue_to_next_episode_switched_on_with_the_end_at_hand_puts_the_next_one_behind_it_at_once(kodi, switched_on, left, monkeypatch):
    kodi.left, put_in = left, []
    kodi.windows |= {"videoosd", "1131"}
    rpc = kodi.rpc
    monkeypatch.setattr(sys.modules["xbmc"], "executeJSONRPC", lambda text: ('"Playlist.Insert"' in text and put_in.append(kodi.now)) or rpc(text))
    switched_on()
    assert put_in == [0] and ON in kodi.done and kodi.now <= left + 0.5


@pytest.mark.parametrize("choice", ["sleep:0", "sleep:30", "sleep:extend"])
def test_a_sleep_timer_that_held_nothing_back_starts_no_countdown_that_was_stopped(kodi, choice):
    kodi.left, kodi.plays_on = 4, [1, 2]
    kodi.call("choose", choice)
    assert NEXT_BUTTON not in kodi.done and ON not in kodi.done


@pytest.mark.parametrize("left, counted_before", [(12, False), (40, True)])
def test_continue_to_next_episode_switched_on_before_the_countdown_leaves_it_to_its_time(kodi, switched_on, left, counted_before):
    kodi.left, kodi.counted_before = left, counted_before
    switched_on()
    assert kodi.done == []


@pytest.mark.parametrize("choice", ["toggle:autoplay", "sleep:0"])
def test_nothing_is_decided_before_the_last_seconds(kodi, monkeypatch, choice):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: None)
    kodi.left = 300
    kodi.call("choose", choice)
    assert not shown(kodi, "ready") and "Player.GetItem" not in kodi.asked


def test_a_jump_back_while_the_page_is_written_leaves_nothing_ready(kodi, monkeypatch):
    page = kodi.module("next_episode")
    put = page.put

    def jumped_meanwhile(name, value):
        put(name, value)
        if name == "season":
            kodi.left = 300
    monkeypatch.setattr(page, "put", jumped_meanwhile)
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")


def test_the_playing_episode_is_asked_for_once(kodi):
    kodi.call("next_ahead")
    assert shown(kodi, "ready") and kodi.asked.count("Player.GetItem") == 1


@pytest.mark.parametrize("told", ["first", "late"])
def test_the_page_opens_before_the_row_to_continue_is_read(kodi, told):
    kodi.call("next_ahead")
    ends(kodi, told=told)
    assert kodi.rows == [("marks", [PAGE], "")]


@pytest.fixture
def shows(kodi, monkeypatch):
    """How often the page below was drawn anew and took the focus."""
    drawn = []
    monkeypatch.setattr(kodi.module("area_library"), "show", lambda *_: drawn.append(1))
    kodi.windows.add("1141")
    kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    return drawn


def test_a_page_kodi_is_slow_to_open_keeps_its_focus(kodi, shows):
    kodi.slow_window = True
    kodi.call("next_ahead")
    ends(kodi)
    assert kodi.done == [PAGE] and shows == [] and len(kodi.rows) == 1


def test_the_page_opens_as_soon_as_kodi_tells_the_end_and_the_cover_stands_until_then(kodi):
    kodi.call("next_ahead")
    kodi.film = None
    kodi.call("film_over", "1")
    assert kodi.done == [PAGE] and kodi.covers == [("opens", True)]
    assert not shown(kodi, "ready") and kodi.rows == [], "the row waits for the skin's timer"


def test_the_show_opened_before_the_skin_sees_the_end_keeps_its_focus(kodi, shows, monkeypatch):
    kodi.call("next_ahead")
    kodi.film = None
    kodi.call("film_over", "1")
    monkeypatch.setattr(kodi.module("area_library"), "open_page", lambda *_, **__: None)
    kodi.call("next_show")
    kodi.call("ended")
    assert "1133" not in kodi.windows and shows == [] and len(kodi.rows) == 1


def test_a_film_started_before_the_skin_sees_the_end_has_an_end_of_its_own(kodi, shows):
    kodi.call("next_ahead")
    kodi.film = None
    kodi.call("film_over", "1")
    kodi.now += 5
    kodi.call("next_play")
    assert kodi.film == kodi.episodes[1]
    ends(kodi, told="never")
    assert shows == [1]


MOVIE = {"type": "movie", "title": "A film", "file": "/films/a.mkv"}


def test_a_film_after_the_page_has_an_end_of_its_own_when_the_skin_sees_it_first(kodi, shows):
    on_the_page(kodi)
    kodi.film, kodi.windows = MOVIE, kodi.windows - {"1133"}
    ends(kodi, by_itself=False, told="late")
    assert shows == [1]


def test_a_film_that_kodi_tells_stopped_forgets_the_page_the_skin_never_asked_about(kodi, shows):
    kodi.call("next_ahead")
    kodi.film = None
    kodi.call("film_over", "1")
    kodi.film, kodi.windows = MOVIE, kodi.windows - {"1133"}
    ends(kodi, by_itself=False)
    assert shows == [1]


def test_kodi_tells_the_end_while_the_page_is_written_and_the_page_still_opens(kodi, monkeypatch):
    page = kodi.module("next_episode")
    put, told = page.put, threading.Thread(target=lambda: kodi.call("film_over", "1"))

    def told_meanwhile(name, value):
        put(name, value)
        if name == "season":
            told.start()
            told.join(0.3)
    monkeypatch.setattr(page, "put", told_meanwhile)
    kodi.call("next_ahead")
    told.join()
    assert kodi.done == [PAGE] and not shown(kodi, "ready")


def test_a_film_whose_end_kodi_tells_too_late_leaves_no_cover_and_no_page(kodi):
    kodi.call("next_ahead")
    ends(kodi, told="never")
    assert not shown(kodi, "ready") and len(kodi.rows) == 1
    kodi.call("film_over", "1")
    assert not shown(kodi, "ready") and kodi.done == []


def test_a_stop_by_the_user_or_an_error_opens_no_page(kodi):
    kodi.call("next_ahead")
    assert shown(kodi, "ready")
    ends(kodi, by_itself=False)
    assert kodi.done == [] and not shown(kodi, "ready"), "the cover would stay"


def test_a_film_that_stops_while_the_page_is_written_leaves_no_cover(kodi, monkeypatch):
    page = kodi.module("next_episode")
    put = page.put

    def stopped_meanwhile(name, value):
        put(name, value)
        if name == "season":
            ends(kodi, by_itself=False)
    monkeypatch.setattr(page, "put", stopped_meanwhile)
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")


@pytest.mark.parametrize("data, told", [('{"end": true}', "1"), ('{"end": false, "item": {}}', "")])
def test_kodi_tells_how_a_film_ended(kodi, monkeypatch, data, told):
    sys.modules["xbmc"].Monitor = object
    listener = kodi.module("listener").Listener()
    calls = []
    monkeypatch.setattr(listener, "start", calls.append)
    listener.onNotification("xbmc", "Player.OnStop", data)
    assert calls == [["film_over", told]]


def test_a_film_runs_once_kodi_says_so(kodi, monkeypatch):
    sys.modules["xbmc"].Monitor = object
    listener = kodi.module("listener").Listener()
    monkeypatch.setattr(listener, "start", lambda _: None)
    kodi.properties["lm.film.runs"] = "/shows/before.mkv"
    listener.onNotification("xbmc", "Player.OnPlay", "{}")
    assert kodi.properties["lm.film.runs"] == "/shows/before.mkv"
    listener.onNotification("xbmc", "Player.OnAVStart", "{}")
    assert kodi.properties["lm.film.runs"] == kodi.film["file"]


def test_play_starts_the_next_episode_from_its_beginning_under_the_page(kodi):
    kodi.call("next_ahead")
    ends(kodi)
    kodi.module("next_episode").play()
    assert kodi.done == [PAGE, PLAY]


def test_the_page_goes_with_the_first_picture_and_does_not_wait_for_the_skins_timer(kodi):
    on_the_page(kodi)
    arrives = kodi.arrives
    kodi.arrives = lambda what: (arrives(what), kodi.windows.add("1133"))
    came = []
    kodi.later = [(kodi.now + 0.5, lambda: came.append("the timer"))]
    kodi.call("next_play")
    assert kodi.done == [PAGE, PLAY, "Dialog.Close(1133,true)"] and came == []


def test_play_pressed_again_while_the_film_is_opened_starts_it_once(kodi):
    on_the_page(kodi)
    kodi.later = [(kodi.now + 2, lambda: kodi.call("next_play")), (kodi.now + 4, lambda: kodi.arrives("film"))]
    kodi.builtin = lambda command, wait=False: (kodi.done.append(command), setattr(kodi, "opens_file", True))
    sys.modules["xbmc"].executebuiltin = kodi.builtin
    kodi.call("next_play")
    assert kodi.later == [] and kodi.done == [PAGE, PLAY]


def test_play_works_again_after_a_start_that_failed_but_not_for_the_key_still_held(kodi):
    kodi.start_fails = True
    on_the_page(kodi)
    kodi.call("next_play")
    for _ in range(5):
        kodi.now += 0.03
        kodi.call("next_play")
    assert kodi.done == [PAGE, PLAY]
    kodi.now += 5
    kodi.start_fails = False
    kodi.call("next_play")
    assert kodi.done == [PAGE, PLAY, PLAY] and kodi.film == kodi.episodes[1]


@pytest.mark.parametrize("away", ["next_show", "next_home"])
@pytest.mark.parametrize("when", ["before", "during"])
def test_a_page_whose_film_has_the_screen_is_left_to_it(kodi, monkeypatch, away, when):
    opened = []
    monkeypatch.setattr(kodi.module("area_library"), "open_page", lambda *_, **__: opened.append(1))
    on_the_page(kodi)
    at = kodi.now

    def film_is_there():
        kodi.film = kodi.episodes[1]
        kodi.windows.add("fullscreenvideo")
    if when == "before":
        film_is_there()
    else:
        kodi.later = [(at, film_is_there)]
    kodi.call(away)
    assert kodi.film and opened == [] and kodi.done == [PAGE, "SetFocus(1201)"] and not shown(kodi, "ready")
    assert kodi.now - at < 0.1, "nobody waits for a cover that cannot stand"


STOP = "PlayerControl(Stop)"
AWAY = {"next_show": "the show", "next_home": "ActivateWindow(Home)"}


@pytest.fixture
def leaves(kodi, monkeypatch):
    monkeypatch.setattr(kodi.module("area_library"), "open_page", lambda *_, **__: kodi.done.append("the show"))


@pytest.mark.parametrize("away", AWAY)
def test_a_video_of_somebody_else_that_has_not_the_screen_keeps_nobody_on_the_page(kodi, leaves, away):
    on_the_page(kodi)
    kodi.film, at = MOVIE, kodi.now
    kodi.call(away)
    assert kodi.done == [PAGE, "Dialog.Close(1133,true)", AWAY[away]] and kodi.film == MOVIE
    assert not shown(kodi, "ready") and kodi.now - at < 0.1


@pytest.mark.parametrize("away", AWAY)
@pytest.mark.parametrize("picture", [False, True])
def test_a_film_play_has_started_but_that_does_not_take_the_screen_is_stopped_on_the_way_out(kodi, leaves, shows, monkeypatch, away, picture):
    on_the_page(kodi)
    stalled, on_the_way = threading.Event(), threading.Event()
    builtin, wait = kodi.builtin, kodi.wait

    def arrives(_):
        kodi.film = kodi.episodes[1] if picture else None
        stalled.set()

    def player(command, wait=False):
        builtin(command, wait)
        if command == STOP:
            kodi.film, kodi.opens_file = None, False
            kodi.later = [(kodi.now + 0.1, lambda: kodi.call("film_over", "")), *([(kodi.now + 0.5, lambda: kodi.call("ended"))] if picture else [])]

    def waits(seconds):
        """The clock belongs to the call of Play while that one runs; the way out only gives it time."""
        if threading.current_thread() is not playing and playing.is_alive():
            on_the_way.set()
            playing.join(0.05)
            return False
        if stalled.is_set():
            on_the_way.wait(10)
        return wait(seconds)
    kodi.arrives = arrives
    monkeypatch.setattr(sys.modules["xbmc"], "executebuiltin", player)
    monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: SimpleNamespace(waitForAbort=waits))
    playing = threading.Thread(target=lambda: kodi.call("next_play"))
    playing.start()
    assert stalled.wait(10)
    kodi.call(away)
    on_the_way.set()
    playing.join(10)
    assert not playing.is_alive() and kodi.film is None
    while kodi.later:
        kodi.wait(0.1)
    assert kodi.done == [PAGE, PLAY, STOP, "Dialog.Close(1133,true)", AWAY[away]] and not shown(kodi, "ready")
    assert shows == [], "the end of the stopped film takes no focus from what has opened"


@pytest.mark.parametrize("told_after", [0.1, 1.9, 2.05, 3.0])
def test_the_way_out_waits_for_the_end_of_the_film_it_calls_off_however_long_kodi_takes(kodi, told_after):
    """Kodi may need two seconds to stop a film it has just opened, and its word of that end takes a cover away."""
    on_the_page(kodi)
    page, at, kodi.opens_file = kodi.module("next_episode"), kodi.now, True
    page.starting.acquire()

    def told():
        kodi.opens_file = False
        kodi.call("film_over", "")
    kodi.later = [(at + told_after, told), (at + told_after + 0.1, page.starting.release)]
    kodi.call("next_home")
    assert kodi.done == [PAGE, "Dialog.Close(1133,true)", "ActivateWindow(Home)"] and kodi.covers[1:] == [("closes", True), ("Home", True)]
    assert kodi.now - at < told_after + 0.5 and not shown(kodi, "ready")


@pytest.mark.parametrize("away", AWAY)
@pytest.mark.parametrize("stopped", [True, False])
def test_the_way_out_goes_on_though_the_film_it_calls_off_has_just_taken_the_page_away(kodi, leaves, shows, away, stopped):
    """The film may get the screen in the moment it is called off. Once it is stopped, nothing else would bring the viewer where they wanted to go."""
    on_the_page(kodi)
    page, at = kodi.module("next_episode"), kodi.now
    page.starting.acquire()

    def takes_the_screen():
        kodi.film, kodi.windows = kodi.episodes[1], kodi.windows - {"1133"} | {"fullscreenvideo"}

    def over():
        kodi.film, kodi.windows = None, kodi.windows - {"fullscreenvideo"}
        kodi.call("film_over", "")
        kodi.call("ended")
    kodi.later = [(at + 0.1, takes_the_screen), *([(at + 0.5, over)] if stopped else []), (at + 0.6, page.starting.release)]
    kodi.call(away)
    assert (AWAY[away] in kodi.done) == stopped, "nothing opens over a film that plays on"
    assert not shown(kodi, "ready")
    assert shows == [], "the end of the film takes no focus from what opens"


@pytest.mark.parametrize("first, second", [("next_show", "next_home"), ("next_home", "next_show"), ("next_home", "next_home")])
def test_only_the_first_of_two_ways_out_is_taken_while_kodi_stops_the_film(kodi, leaves, first, second):
    on_the_page(kodi)
    page, at, kodi.opens_file = kodi.module("next_episode"), kodi.now, True
    page.starting.acquire()

    def over():
        kodi.opens_file = False
        kodi.call("film_over", "")
    kodi.later = [(at + 0.3, lambda: kodi.call(second)), (at + 1.5, over), (at + 1.6, page.starting.release)]
    kodi.call(first)
    assert kodi.done == [PAGE, "Dialog.Close(1133,true)", AWAY[first]]
    kodi.windows.add("1133")
    kodi.call(second)
    assert kodi.done[-1] == AWAY[second], "the next page can be left again"


@pytest.mark.parametrize("gone_after, told_after", [(0.1, 0.4), (2.5, 2.6), (3.5, 3.6)])
def test_a_film_called_off_is_over_only_when_kodi_has_told_its_end(kodi, nothing_plays, gone_after, told_after):
    page, over = kodi.module("next_episode"), []
    kodi.opens_file, kodi.files = True, [NEXT]
    page.end_told.set()  # the end of the film that played before

    def told():
        over.append(page.starting.locked())
        kodi.call("film_over", "")
    kodi.later = [(kodi.now + gone_after, lambda: setattr(kodi, "opens_file", False)), (kodi.now + told_after, told)]
    with page.starting:
        page.stop(NEXT)
    assert over == [True]


def test_a_film_that_comes_after_the_page_was_left_is_stopped_all_the_same(kodi):
    on_the_page(kodi)
    page = kodi.module("next_episode")

    def left():
        kodi.windows.discard("1133")
        page.called_off.set()
    kodi.later = [(kodi.now + 1, left), (kodi.now + 3, lambda: setattr(kodi, "opens_file", True))]
    sys.modules["xbmc"].executebuiltin = lambda command, wait=False: (kodi.done.append(command), command == STOP and setattr(kodi, "opens_file", False))
    kodi.call("next_play")
    assert kodi.done == [PAGE, PLAY, STOP] and kodi.later == [] and not kodi.opens_file


@pytest.fixture
def nothing_plays(kodi):
    """Kodi takes the call of Play, and no film comes of it."""
    on_the_page(kodi)
    sys.modules["xbmc"].executebuiltin = lambda command, wait=False: kodi.done.append(command)


@pytest.mark.parametrize("asked, plays, stops", [
    ("/shows/1-2.mkv", "/films/a.mkv", False), ("/shows/1-2.mkv", "/shows/1-2.mkv", True), ("stack:///shows/1-2a.avi , /shows/1-2b.avi", "/shows/1-2a.avi", True),
    ("/archive/shows/1-2.mkv", "/shows/1-2.mkv", False), ("/shows/1-2.mkv", "/archive/shows/1-2.mkv", False),
    ("stack:///archive/shows/1-2a.avi , /archive/shows/1-2b.avi", "/shows/1-2a.avi", False), ("stack:///shows/1,,2a.avi , /shows/1,,2b.avi", "/shows/1,2b.avi", True)])
def test_only_the_film_that_play_asked_for_is_stopped(kodi, nothing_plays, asked, plays, stops):
    kodi.properties["lm.next.file"] = asked
    kodi.later = [(kodi.now + 1, kodi.module("next_episode").called_off.set), (kodi.now + 3, lambda: setattr(kodi, "film", {**MOVIE, "file": plays}))]
    kodi.call("next_play")
    assert kodi.later == [] and (STOP in kodi.done) is stops


@pytest.mark.parametrize("opens, stops", [("/shows/1-2.mkv", True), ("/films/a.mkv", False)])
def test_a_film_that_kodi_has_not_named_yet_is_known_by_its_place_in_the_list(kodi, nothing_plays, opens, stops):
    def somebody_opens():
        kodi.opens_file, kodi.files = True, [opens]
    kodi.later = [(kodi.now + 1, kodi.module("next_episode").called_off.set), (kodi.now + 3, somebody_opens)]
    kodi.call("next_play")
    assert kodi.label("Player.FilenameAndPath") == "" and kodi.later == [] and (STOP in kodi.done) is stops


def test_a_start_that_kodi_tells_failed_is_over_at_once(kodi, nothing_plays):
    at = kodi.now
    kodi.later = [(at + 0.2, lambda: kodi.call("film_over", ""))]
    kodi.call("next_play")
    assert kodi.now - at < 0.5 and not kodi.module("next_episode").starting.locked()


def test_the_end_of_a_video_that_play_replaced_is_no_failed_start(kodi, nothing_plays):
    at, kodi.opens_file = kodi.now, True
    kodi.later = [(at + 0.2, lambda: kodi.call("film_over", "")), (at + 4, lambda: kodi.arrives("film"))]
    kodi.call("next_play")
    assert kodi.now - at >= 4 and kodi.film == kodi.episodes[1]


def test_the_search_reads_its_rows_anew_after_a_film(kodi):
    """Kodi announces the place where a film was left before it has written it, and the results of the search show it."""
    kodi.setProperty("lm.q.stale", "")
    kodi.call("ended")
    assert kodi.getProperty("lm.q.stale") == "1"


def test_a_page_left_while_the_row_to_continue_is_read_keeps_the_focus_of_what_has_opened(kodi, shows, monkeypatch):
    on_the_page(kodi)
    page, told = kodi.module("next_episode"), []
    page.end_seen.clear()

    def slow(_):
        told.append(page.end_seen.is_set())
        kodi.windows.discard("1133")
    monkeypatch.setattr(kodi.module("area_home"), "refresh", slow)
    kodi.call("ended")
    assert shows == [] and told == [True], "the way out does not wait for the row"


def test_a_film_called_off_once_can_be_started_again(kodi):
    on_the_page(kodi)
    kodi.module("next_episode").called_off.set()
    kodi.call("next_play")
    assert kodi.done == [PAGE, PLAY] and kodi.film == kodi.episodes[1]


def test_home_closes_the_page_and_opens_home_under_the_cover(kodi):
    on_the_page(kodi)
    kodi.call("next_home")
    assert kodi.done == [PAGE, "Dialog.Close(1133,true)", "ActivateWindow(Home)"]
    assert kodi.covers == [("opens", True), ("closes", True), ("Home", True)] and not shown(kodi, "ready")


def test_home_held_brings_no_cover_over_home(kodi):
    on_the_page(kodi)
    kodi.call("next_home")
    kodi.call("next_home")
    assert kodi.done.count("ActivateWindow(Home)") == 1


@pytest.mark.parametrize("skins", [["skin.lexmedia"], ["skin.lexmedia", "skin.estuary", "skin.lexmedia"]])
def test_a_cover_left_by_a_helper_or_a_skin_that_went_away_is_taken_down(kodi, monkeypatch, skins):
    sys.modules["xbmc"].Monitor = object
    listener, settings = kodi.module("listener"), kodi.module("area_settings")
    looks, seen = iter(skins), []

    def waits(seconds):
        seen.append(shown(kodi, "ready"))
        if len(seen) == 1:
            kodi.properties["lm.next.ready"] = "1" if len(skins) > 1 else shown(kodi, "ready")
        return len(seen) > len(skins)
    monkeypatch.setattr(listener, "Listener", lambda: SimpleNamespace(start=lambda _: None, waitForAbort=waits, art=SimpleNamespace(due=None), worker=None, running=[]))
    monkeypatch.setattr(listener, "time", SimpleNamespace(monotonic=lambda: 10 * len(seen)))
    monkeypatch.setattr(sys.modules["xbmc"], "getSkinDir", lambda: "skin.lexmedia" if not seen else next(looks))
    for name in ("expect_theme_reset", "ask_after_queue"):
        monkeypatch.setattr(settings, name, lambda *_: None)
    monkeypatch.setattr(settings, "skin_in_question", lambda: True)
    monkeypatch.setattr(listener.own_keys, "Keys", lambda: SimpleNamespace(settle=lambda: None, to_ask=lambda: False, leave=lambda: None))
    kodi.properties.update({"lm.next.ready": "1", "lm.film.runs": "/shows/before.mkv"})
    listener.serve()
    assert seen[0] == "" and shown(kodi, "ready") == ""
    assert kodi.properties["lm.film.runs"] == kodi.film["file"], "a helper that starts while a film plays would give it no names"


def test_the_keys_go_before_the_service_waits_for_its_last_work(kodi, monkeypatch):
    """OK in Music and Videos goes through the service, which hears nothing any more while it waits."""
    sys.modules["xbmc"].Monitor = object
    listener, order = kodi.module("listener"), []
    keys = SimpleNamespace(settle=lambda: None, leave=lambda: order.append("keys"))
    monkeypatch.setattr(listener.own_keys, "Keys", lambda: keys)
    working = SimpleNamespace(join=lambda _: order.append("work"))
    monkeypatch.setattr(listener, "Listener", lambda: SimpleNamespace(start=lambda _: None, waitForAbort=lambda _: True, art=None, worker=working, running=[working]))
    listener.serve()
    assert order[:3] == ["keys", "work", "work"]


def test_the_show_opens_on_the_next_episode_under_the_cover(kodi, monkeypatch):
    kodi.call("next_ahead")
    ends(kodi)
    opened = []
    monkeypatch.setattr(kodi.module("area_library"), "open_page", lambda *where, **on: opened.append((*where, on, bool(shown(kodi, "ready")), "1133" in kodi.windows)))
    kodi.module("next_episode").open_show()
    assert opened == [("tvshow", "7", {"season": 1, "episode": 2, "name": "Paper Cities"}, True, False)] and not shown(kodi, "ready")
    assert kodi.covers == [("opens", True), ("closes", True)]


def test_a_show_that_cannot_be_read_leaves_no_cover(kodi, monkeypatch):
    def broken(*_, **__):
        raise KeyError("season")
    monkeypatch.setattr(kodi.module("area_library"), "open_page", broken)
    on_the_page(kodi)
    with pytest.raises(KeyError):
        kodi.module("next_episode").open_show()
    assert not shown(kodi, "ready")


SHOW, OF_AN_EPISODE = {"kind": "tvshow", "id": 7}, {"kind": "episode", "id": 13}
PILES = {"nothing": [], "the show": [SHOW], "an episode over the show": [SHOW, OF_AN_EPISODE], "another show": [{"kind": "tvshow", "id": 8}]}


@pytest.fixture
def library(kodi, monkeypatch):
    """The page of a show with S1 E1 seen: by itself it lands on S1 E2, the first unseen one."""
    area = kodi.module("area_library")
    libraries_are(monkeypatch, area)
    monkeypatch.setattr(area, "describe_title",lambda *_: None)
    monkeypatch.setattr(area, "describe_similar", lambda *_: None)
    kodi.episodes = [{**episode(1, 1), "playcount": 1}, episode(1, 2), episode(1, 3), episode(2, 1), episode(2, 2)]
    return area


def lies_below(kodi, pile, season="1"):
    if pile:
        kodi.windows.add("1141")
        kodi.properties.update({"lm.pages": json.dumps(pile), "lm.season": season, "lm.season.of": str(pile[0]["id"])})


@pytest.mark.parametrize("below", PILES)
@pytest.mark.parametrize("number, focus", [(1, "SetFocus(860,0,absolute)"), (2, "SetFocus(860,1,absolute)")])
def test_the_page_of_a_show_lands_on_the_asked_episode_whatever_lies_below(kodi, library, below, number, focus):
    lies_below(kodi, PILES[below])
    kodi.film, kodi.windows = None, kodi.windows - {"fullscreenvideo"} | {"1133"}
    kodi.properties.update({"lm.next.show.ident": "7", "lm.next.season": "2", "lm.next.episode": str(number)})
    kodi.call("next_show")
    assert (kodi.getProperty("lm.season"), kodi.getProperty("lm.season.of"), kodi.done[-1]) == ("2", "7", focus)
    pile = [{key: page[key] for key in ("kind", "id")} for page in json.loads(kodi.getProperty("lm.pages"))]
    assert pile == (PILES[below] if below == "the show" else [*PILES[below], SHOW])


@pytest.mark.parametrize("below", PILES)
def test_a_season_opens_its_own_page_whatever_lies_below(kodi, library, below):
    lies_below(kodi, PILES[below])
    library.open_season(72)
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == ("2", "SetFocus(860,0,absolute)")


@pytest.mark.parametrize("below, season, row", [("nothing", "1", 1), ("an episode over the show", "2", 0), ("another show", "1", 1)])
def test_a_show_opened_without_a_season_keeps_the_one_last_left_on_a_page_below(kodi, library, below, season, row):
    lies_below(kodi, PILES[below], season="2")
    kodi.properties.setdefault("lm.season", "2")
    kodi.properties.setdefault("lm.season.of", "7")
    kodi.call("open", "tvshow", "7")
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == (season, f"SetFocus(860,{row},absolute)")


def test_a_show_opened_over_its_own_page_without_a_season_changes_nothing(kodi, library):
    lies_below(kodi, [SHOW], season="2")
    before = {**kodi.properties}
    kodi.call("open", "tvshow", "7")
    assert (kodi.properties, kodi.done) == (before, [])


def test_the_asked_episode_is_forgotten_with_its_call(kodi, library):
    library.open_page("tvshow", 7, season=1, episode=3)
    assert kodi.done[-1] == "SetFocus(860,2,absolute)"
    library.describe_again()
    assert kodi.done[-1] == "SetFocus(860,1,absolute)"


def test_an_asked_episode_that_is_not_shown_gives_way_to_the_next_unseen_one(kodi, library):
    kodi.episodes = [one for one in kodi.episodes if one["season"] == 1]
    library.open_page("tvshow", 7, season=2, episode=1)
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == ("1", "SetFocus(860,1,absolute)"), "S1 E1 has the number of S2 E1, not its season"


@pytest.mark.parametrize("page_open", [True, False])
def test_the_page_below_takes_no_focus_from_the_page_of_the_next_episode(kodi, monkeypatch, page_open):
    library = kodi.module("area_library")
    shows, lists = [], []
    monkeypatch.setattr(kodi.module("area_home"), "refresh", lists.append)
    monkeypatch.setattr(library, "show", lambda *_: shows.append(1))
    kodi.windows.add("1141")
    kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    if page_open:
        kodi.windows.add("1133")
    kodi.call("ended")
    assert lists == ["marks"] and shows == ([] if page_open else [1])


# what the skin does without the helper

@lru_cache(maxsize=1)
def includes_of(built):
    """Only to read: every window is made of copies of them."""
    return {node.get("name"): node for file in (built / "xml").glob("Includes*.xml") for node in ET.parse(file).getroot().findall("include") if node.get("name")}


def window(built, name, loads=lambda condition: condition != "$EXP[lm_queue_beside]"):
    """The window with its includes in place, as Kodi has it once it has read the skin. Kodi fills <nested/> among the controls of an include and right
    inside one of them, and leaves a deeper one alone. loads: whether an include with this condition is read, when nothing is said all but the second layout of
    Now playing."""
    includes = includes_of(built)

    def filled(text, given):
        return re.sub(r"\$PARAM\[(\w+)\]", lambda found: given.get(found[1], ""), text) if text and "$PARAM[" in text else text or ""

    def brought(include, given):
        return includes.get(filled(include.get("content") or include.text, given).strip())

    def resolved(node, given, nested, depth=0):
        out = []
        for one in node:
            if one.tag == "nested":
                out += nested if depth < 2 else []
            elif one.tag == "include" and one.get("condition") and not loads(filled(one.get("condition"), given)):
                continue
            elif one.tag == "include" and (body := brought(one, given)) is not None:
                own = {**{param.get("name"): param.text for param in body.findall("param")}, **{param.get("name"): filled(param.text, given) for param in one.findall("param")}}
                inside = resolved([child for child in one if child.tag != "param"], given, nested, depth)
                defined = body.find("definition")
                out += resolved(body if defined is None else defined, own, inside)
            else:
                copy = ET.Element(one.tag, {name: filled(value, given) for name, value in one.attrib.items()})
                copy.text = filled(one.text, given)
                copy.extend(resolved(one, given, nested, depth + 1))
                out.append(copy)
        return out
    return resolved([ET.parse(built / "xml" / name).getroot()], {}, [])[0]


def test_the_cover_stands_from_the_frame_the_film_is_gone_and_takes_no_key(skin_built):
    root = window(skin_built, "Custom_1134_LexMediaNextCover.xml")
    assert root.findtext("visible") == "!String.IsEmpty(Window(home).Property(lm.next.ready)) + !Player.HasVideo"
    assert root.get("type") == "dialog" and root.get("modality") is None, "Kodi makes a dialog with a condition modeless unless it says modal"
    picture = root.find("controls/control")
    assert picture.find("texture").get("background") is None, "a picture loaded in the background would come too late"
    assert root.findall(".//animation") == []


def test_the_page_has_two_buttons_and_back_goes_to_the_show(skin_built):
    root = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml")
    buttons = {node.get("id"): node for node in root.iter("control") if node.get("type") == "button"}
    assert root.findtext("defaultcontrol") == "1201" and set(buttons) == {"1201", "1202", "9990"}
    assert [buttons[ident].findtext("onclick") for ident in ("1201", "1202")] == ["NotifyAll(script.lexmedia,next_play)", "NotifyAll(script.lexmedia,next_show)"]
    assert [buttons[ident].findtext("onback") for ident in ("1201", "1202")] == ["9990", "9990"]
    assert buttons["9990"].findtext("onfocus") == "NotifyAll(script.lexmedia,next_show)"
    icons = [picture.text for picture in root.iter("texture") if picture.text and "/icons/" in picture.text]
    assert set(icons) == {"lexmedia/icons/PlayArrow.png", "lexmedia/icons/SetListAll.png"} and all((skin_built / "media" / icon).exists() for icon in icons)
    assert not re.search(r"\[\[|\{\{", ET.tostring(root, encoding="unicode"))


def box(node):
    return [float(node.findtext(side, "0")) for side in ("left", "top", "width", "height")]


def shows_property(root, name):
    return [node for node in root.iter("control") if f"$INFO[Window(home).Property(lm.next.{name})]" in (node.findtext("texture"), node.findtext("label"))]


def test_the_texts_end_right_above_the_buttons_and_the_still_stands_beside_them(skin_built, scale):
    root = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml")
    lists = {node.findtext("orientation"): node for node in root.iter("control") if node.get("type") == "grouplist"}
    texts, buttons = lists["vertical"], lists["horizontal"]
    assert texts.findtext("align") == "bottom", "with a line less the others move down"
    assert not [node for node in texts.iter("control") if node.get("type") == "button"]
    x, y, width, height = box(texts)
    row = box(buttons)
    pill = row[1] + 8 * scale
    assert (x, row[0] + 8 * scale, pill) == (88 * scale, 88 * scale, 564 * scale)
    assert 0 < pill - (y + height) <= 24 * scale
    [still] = shows_property(root, "still")
    left, top, wide, high = box(still)
    assert (left + wide, wide, high) == (1192 * scale, 376 * scale, 212 * scale) and x + width < left
    assert abs(top + high - (pill + 48 * scale)) <= 12 * scale
    mask = (skin_built / "media" / still.find("texture").get("diffuse")).read_bytes()
    assert struct.unpack(">II", mask[16:24]) == (wide, high)


def test_every_line_of_the_page_has_room_for_the_tails_of_its_letters(skin_built):
    """Kodi sets the first baseline a whole ascender below the top of the box and cuts a text box off at its height. Font.xml gives its sizes in the units of the windows."""
    from fontTools.ttLib import TTFont
    root = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml")
    fonts = {font.findtext("name"): font for font in ET.parse(skin_built / "xml/Font.xml").getroot().iter("font")}
    short = {}
    for name in ("label", "title", "info", "plot"):
        for lines, node in enumerate(shows_property(root, name), 1):
            font = fonts[node.findtext("font")]
            size, metrics = float(font.findtext("size")), TTFont(skin_built / "fonts" / font.findtext("filename"))["hhea"]
            ascent, descent = (math.ceil(size * value / 1000) for value in (metrics.ascent, -metrics.descent))
            line = size * (metrics.ascent - metrics.descent) / 1000 * float(font.findtext("linespacing", "1"))
            missing = ascent + descent + (lines - 1) * line - float(node.findtext("height"))
            if missing > 0.1:
                short[name, lines] = missing
    assert short == {}


def test_the_room_below_the_title_moves_no_line(skin_built, scale):
    root = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml")
    texts = next(node for node in root.iter("control") if node.findtext("align") == "bottom")
    gap = float(texts.findtext("itemgap"))
    [info] = shows_property(root, "info")
    row = next(node for node in texts if info in list(node))
    for lines, title in enumerate(shows_property(root, "title"), 1):
        assert box(title)[3] + gap + box(info)[1] == (40 * lines + 6) * scale, "from the top of the title to the line below it"
        assert box(title)[3] + gap + box(row)[3] == (40 * lines + 36) * scale, "from the top of the title to the end of that line"


def test_the_page_shows_its_texts_once_and_only_the_shades_of_the_show_page_over_the_backdrop(skin_built):
    root = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml")
    fonts = {name: [node.findtext("font") for node in shows_property(root, name)] for name in ("label", "title", "info", "plot", "seen", "show", "length")}
    assert fonts == {"label": ["lm_menu"], "title": ["lm_display"] * 2, "info": ["lm_body"], "plot": ["lm_text"] * 2, "seen": [], "show": [], "length": []}
    pictures = [texture.text for texture in root.find("controls").iter("texture") if texture.text]
    behind = pictures[:pictures.index("$INFO[Window(home).Property(lm.next.still)]")]
    assert behind == ["lexmedia/white.png", "$INFO[Window(home).Property(lm.next.fanart)]", "lexmedia/page_left.png", "lexmedia/page_bottom.png"]


@pytest.mark.parametrize("code", languages.CODES)
def test_the_buttons_end_before_the_still_in_every_language(skin_out, code):
    widths = json.loads((skin_out / "script.lexmedia/resources/lib/lexmedia/widths.json").read_text())
    bold = wrap.Face(widths["Bold"])
    texts = (titles.texts(code)["play"], menu.texts(code)["series"])
    assert 88 + sum(max(150, 50 + bold.width(text, 14, 1.013) + 54) for text in texts) < 816


def test_the_keys_that_leave_the_page_go_to_the_show_or_home(skin_out):
    keymap = ET.parse(skin_out / "lexmedia.xml").getroot()

    def keys(window, does):
        return {(section.tag, key.tag, key.get("mod")) for section in keymap.find(window) for key in section if key.text == does}
    back, home = keys("window1133", "SetFocus(9990)"), keys("window1133", "NotifyAll(script.lexmedia,next_home)")
    assert back == {("mouse", "rightclick", None), ("keyboard", "browser_back", None), ("keyboard", "escape", None), ("keyboard", "backspace", None),
                    ("keyboard", "f4", "alt"), ("remote", "back", None), ("remote", "contentsmenu", None), ("remote", "rootmenu", None), ("remote", "start", None)}
    assert home == {("keyboard", "browser_home", None), ("keyboard", "homepage", None), *keys("window1141", "ActivateWindow(Home)")}
    assert len(back | home) == sum(len(section) for section in keymap.find("window1133"))


def test_the_buttons_of_the_page_grow_with_the_focus_as_the_one_of_the_show_page_does(skin_built):
    def grows(root, number):
        return [(node.get("id"), ET.tostring(node.find("animation"), encoding="unicode").replace(f"HasFocus({number})", "HasFocus()"))
                for node in root.iter("control") if node.find("animation") is not None and f"HasFocus({number})" in node.find("animation").get("condition", "")]
    page, show = window(skin_built, "Custom_1133_LexMediaNextEpisode.xml"), window(skin_built, "Custom_1141_LexMediaPage.xml")
    usual = [animation for _, animation in grows(show, 802)]
    assert len(usual) == 2 and 'effect="zoom"' in usual[0]
    for number in (1201, 1202):
        assert grows(page, number) == list(zip((str(number + 10), str(number)), usual))


def test_the_last_seconds_of_an_episode_call_the_helper_which_knows_what_follows(skin_built):
    ahead = built_timers(skin_built)["lm_next_ahead"]
    assert ahead.findtext("start") == ("Window.IsActive(fullscreenvideo) + !String.IsEmpty(VideoPlayer.TVShowTitle)"
                                       " + Integer.IsGreater(Player.TimeRemaining(secs),0) + Integer.IsLessOrEqual(Player.TimeRemaining(secs),15)")
    assert ahead.findtext("stop") == ("!Window.IsActive(fullscreenvideo) | Integer.IsGreater(Player.TimeRemaining(secs),15)"
                                      " | [!String.IsEmpty(Player.FilenameAndPath) + !String.IsEqual(Player.FilenameAndPath,Window(home).Property(lm.next_ahead.path))]")
    assert [one.text for one in ahead.findall("onstart")] == ["SetProperty(lm.next_ahead.path,$ESCINFO[Player.FilenameAndPath],home)", "NotifyAll(script.lexmedia,next_ahead)"]
    assert [(one.get("condition"), one.text) for one in ahead.findall("onstop")] == [
        ("Player.HasVideo", "ClearProperty(lm.next.ready,home)"), ("Player.HasVideo", "NotifyAll(script.lexmedia,next_ahead)")], "at the end of the film the cover needs the property"


def test_the_countdown_is_asked_for_only_in_an_episode(skin_built):
    near = built_timers(skin_built)["lm_near_end"]
    assert near.findtext("start").startswith("Window.IsActive(fullscreenvideo) + !String.IsEmpty(VideoPlayer.TVShowTitle) + Integer.IsGreater(Player.TimeRemaining(secs),0) + [")
    assert [one.text for one in near.findall("onstart")] == ["SetProperty(lm.near_end.path,$ESCINFO[Player.FilenameAndPath],home)", "NotifyAll(script.lexmedia,near_end)"]
    assert near.findtext("stop").endswith("| [!String.IsEmpty(Player.FilenameAndPath) + !String.IsEqual(Player.FilenameAndPath,Window(home).Property(lm.near_end.path))]"), \
        "the next episode has a countdown of its own, however short it is"


def test_the_helper_hears_of_the_next_episode_when_kodi_goes_on_without_a_break(skin_built):
    gone = built_timers(skin_built)["lm_prompt_gone"]
    stop = gone.findtext("stop")
    assert stop.startswith("!Player.HasVideo | [!String.IsEmpty(Player.FilenameAndPath) + [!String.IsEmpty(Window(home).Property(lm.next.waiting)) | ")
    assert stop.endswith("+ !String.IsEqual(Player.FilenameAndPath,Window(home).Property(lm.film.path))]")
    assert gone.findall("onstart")[-1].text == "NotifyAll(script.lexmedia,film_started)"
    assert 'WAITING = "lm.next.waiting"' in (LIB / "up_next.py").read_text()


@pytest.mark.parametrize("name", ["play_next_countdown", "auto_skip_delay", "rewind_on_resume", "display_switch_delay"])
def test_a_delay_says_what_it_is_for_in_every_language(skin_built, name):
    from builder.areas import settings
    from PIL import ImageFont
    row = next(row for row in settings.page_rows("video_playback") if row["id"] == name)
    said = [row["description"][code] for code in languages.CODES]
    assert all(said) and len(set(said)) == len(said), "every language has its own words"
    small = next(font for font in ET.parse(skin_built / "xml/Font.xml").iter("font") if font.findtext("name") == "lm_title")
    drawn = ImageFont.truetype(str(skin_built / "fonts" / small.findtext("filename")), int(small.findtext("size")))
    room = [float(label.findtext("width")) for file in (skin_built / "xml").glob("*Settings*.xml") for label in ET.parse(file).iter("control")
            if label.findtext("label") == settings.text_label(settings.text_below(row["opens"]))]
    assert room, "no line for the small print"
    wide = {text: drawn.getlength(text) * float(small.findtext("aspect")) for text in said}
    assert not {text: width for text, width in wide.items() if width > min(room) - 12}, "Kodi would end it with dots"


@pytest.mark.parametrize("name, unset", [("play_next_countdown", "5 $LOCALIZE"), ("rewind_on_resume", "$LOCALIZE"), ("display_switch_delay", "$INFO")])
def test_zero_is_shown_as_off(name, unset):
    from builder.areas import settings
    off = settings.text_label(settings.off_label())
    shown = ET.fromstring(f"<all>{settings.value_variables()}</all>").find(f"variable[@name='LMV_{name}']")
    first, *_, last = shown.findall("value")
    assert first.get("condition").endswith(",0)") and first.text == off
    assert last.text.startswith(unset) and (last.text == off) == (name == "rewind_on_resume")


def test_the_page_goes_when_a_film_has_the_screen(skin_built):
    gone = built_timers(skin_built)["lm_next_gone"]
    assert gone.findtext("start") == "Window.IsActive(1133) + Window.IsActive(fullscreenvideo) + Player.HasVideo"
    assert gone.findtext("onstart") == "Dialog.Close(1133)"


def test_kodi_reads_every_timer(skin_built):
    assert "$EXP[" not in (skin_built / "xml/Timers.xml").read_text(), "Kodi replaces no expressions in Timers.xml"


# the switch and the words

def test_the_switch_follows_continue_to_next_episode_and_is_on_until_switched_off():
    from builder.areas import settings
    rows = settings.page_rows("video_playback")
    order = [row["id"] for row in rows]
    row = rows[order.index("next_episode")]
    assert order[order.index("next_episode") - 1] == "auto_play_next_episode" and row["section"] == rows[order.index("auto_play_next_episode")]["section"]
    assert row["shape"] == "switch" and row["state"] == "!Skin.HasSetting(no_next_episode)" and row["click"] == "Skin.ToggleSetting(no_next_episode)"
    assert [one["control"] for one in rows] == list(range(142, 142 + len(rows)))
    assert 'flag("no_next_episode")' in (LIB / "next_episode.py").read_text()


def test_the_table_of_settings_says_when_the_countdown_offers_the_next_episode(skin_built):
    said = json.loads((SKIN / "src/areas/settings/mapping.json").read_text())["entries"]["play_next_countdown"]["effect"]
    start = built_timers(skin_built)["lm_near_end"].findtext("start")
    assert "next_countdown),0)" not in start and "none when it is Off (0)" in said and "with Auto-Play Next Episode on" in said and "with it off" in said
    assert said in (SKIN / "SETTINGS.md").read_text()


@pytest.mark.parametrize("code", languages.CODES)
def test_the_words_of_the_page_and_the_switch_are_there_in_every_language(code):
    from builder.areas import settings
    assert segments.PAGE[code]["next"]
    assert settings.own("next_episode")[code]
    assert settings.entries()["auto_play_next_episode"]["title"][code] in settings.HELP["next_episode"][code]


ARRIVES_AT = 10 - 0.3


def read_ahead(kodi, number="2", name="Credits and more", clock=4.0):
    """Kodi has read the chapter that begins at 10 s of 100; the picture is still before it."""
    kodi.number, kodi.count, kodi.ranges, kodi.chapter = number, "3", "0,10,10,50", name
    kodi.clock, kodi.whole = clock, 100
    kodi.properties["lm.chapter.name"] = "Prologue"


def named(kodi):
    return kodi.getProperty("lm.chapter.name")


def test_the_name_of_the_chapter_is_written_when_the_picture_arrives_and_not_before(kodi):
    read_ahead(kodi)
    seen = []
    kodi.later = [(5, lambda: seen.append(named(kodi)))]
    kodi.module("prompt").chapter()
    assert seen == ["Prologue"] and named(kodi) == "Credits and more"
    assert ARRIVES_AT <= kodi.clock < ARRIVES_AT + 0.11
    assert all(0.1 <= nap <= 1 for nap in kodi.waits) and len(kodi.waits) < 10, "it sleeps towards the start"


def test_a_jump_back_while_waiting_leaves_the_name_of_the_older_chapter(kodi):
    read_ahead(kodi)
    kodi.later = [(2, lambda: kodi.setProperty("lm.chapter", "1"))]
    kodi.module("prompt").chapter()
    assert named(kodi) == "Prologue" and kodi.now < 3.1


def test_a_long_pause_before_a_chapter_keeps_its_name_waiting(kodi):
    read_ahead(kodi)
    kodi.moving = False
    kodi.later = [(50, lambda: setattr(kodi, "moving", True))]
    kodi.module("prompt").chapter()
    assert named(kodi) == "Credits and more"


@pytest.mark.parametrize("instead", [None, "another film"])
def test_the_wait_for_a_chapter_ends_with_its_film(kodi, instead):
    read_ahead(kodi)
    kodi.moving = False
    kodi.later = [(5, lambda: setattr(kodi, "film", instead and {**kodi.film, "file": "/films/a.mkv"}))]
    kodi.module("prompt").chapter()
    assert named(kodi) == "Prologue" and kodi.now < 6.1


def test_the_same_chapter_number_of_the_next_film_in_a_playlist_is_another_chapter(kodi, skin_built):
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.chapter.path") == kodi.film["file"]
    timer = built_timers(skin_built)["lm_chapter"]
    same = ("String.IsEqual(Player.Chapter,Window(home).Property(lm.chapter))", "String.IsEqual(Player.FilenameAndPath,Window(home).Property(lm.chapter.path))")
    assert timer.findtext("start").endswith(f" + [!{same[0]} | !{same[1]}]")
    assert timer.findtext("stop").endswith(f" | [{same[0]} + {same[1]}] | Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(lm_chapter),2)")
    assert timer.find("start").get("reset") == "true", "a film that went on while the helper took its notes is told again two seconds later"


def test_an_unnamed_chapter_gets_its_number(kodi):
    read_ahead(kodi, name="")
    kodi.module("prompt").chapter()
    assert named(kodi) == "Chapter 2" and kodi.done == []


def test_the_button_of_the_chapter_before_goes_before_the_wait_of_one_with_nothing_to_skip(kodi):
    read_ahead(kodi)
    kodi.properties["lm.prompt"], seen = "intro", []
    kodi.later = [(1, lambda: seen.append(kodi.getProperty("lm.prompt")))]
    kodi.module("prompt").chapter()
    assert seen == [""]


@pytest.mark.parametrize("name, number, offered", [("Intro", "2", ["intro"]), ("Intro", "3", []), ("Credits", "2", []), ("Credits", "3", ["credits"])])
def test_the_usual_names_are_taken_only_where_such_a_chapter_can_be(kodi, monkeypatch, name, number, offered):
    read_ahead(kodi, number=number, name=name, clock=90)
    kodi.ranges, kodi.entries, seen = "0,10,10,80", 3, []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, after=None: seen.append(kind))
    kodi.module("prompt").chapter()
    assert seen == offered and named(kodi) == name


def test_the_word_that_a_film_is_gone_takes_only_its_own_button_away(kodi):
    read_ahead(kodi, number="1", name="Intro", clock=1)
    kodi.film, seen = kodi.episodes[1], []
    kodi.later = [(1, lambda: (kodi.call("prompt_away"), seen.append(kodi.getProperty("lm.prompt")))),
                  (2, lambda: (setattr(kodi, "film", None), kodi.call("prompt_away"), seen.append(kodi.getProperty("lm.prompt"))))]
    kodi.module("prompt").chapter()
    assert seen == ["intro", ""]


def test_the_button_of_the_next_film_is_not_lost_while_the_old_one_goes(kodi, monkeypatch):
    """Both words of the skin reach the helper in the same moment, each in a thread of its own."""
    prompt, refocus, threads = kodi.module("prompt"), kodi.module("prompt").refocus, []
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.film": kodi.film["file"], "lm.prompt.token": "old"})
    kodi.film = kodi.episodes[1]

    def meanwhile():
        if not threads:
            threads.append(threading.Thread(target=prompt.offer, args=("intro",)))
            threads[0].start()
            threads[0].join(.3)
        refocus()

    monkeypatch.setattr(prompt, "refocus", meanwhile)
    prompt.film_gone()
    threads[0].join(10)
    assert not threads[0].is_alive() and kodi.getProperty("lm.prompt") == "intro" and kodi.getProperty("lm.prompt.film") == kodi.film["file"]


def test_a_film_has_no_chapter_yet_in_its_first_moment(kodi):
    read_ahead(kodi, number="00", name="", clock=0)
    kodi.later = [(.5, lambda: (setattr(kodi, "number", "01"), setattr(kodi, "chapter", "Intro")))]
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.chapter") == "01" and named(kodi) == "Intro" and kodi.getProperty("lm.prompt") == "intro"


def test_a_film_whose_first_chapter_begins_later_is_not_waited_for_long(kodi):
    read_ahead(kodi, number="00", name="", clock=0)
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.chapter") == "00" and named(kodi) == "" and .9 < kodi.now < 1.5


def test_what_kodi_still_tells_of_the_old_film_is_not_taken_for_the_new_one(kodi):
    """Told to go on from the credits it names their chapter for half a second more, already with the name of the next file."""
    read_ahead(kodi, number="3", name="Credits", clock=90)
    kodi.properties.update({"lm.film.runs": kodi.film["file"], "lm.chapter": "3", "lm.chapter.path": kodi.film["file"]})
    kodi.film = kodi.episodes[1]
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.prompt") == "" and kodi.getProperty("lm.chapter.path") != kodi.film["file"], "the skin has to ask again"
    kodi.later = [(kodi.now + .5, lambda: (read_ahead(kodi, number="1", name="Intro", clock=0), kodi.properties.pop("lm.film.runs")))]
    kodi.module("prompt").chapter()
    assert named(kodi) == "Intro" and kodi.getProperty("lm.prompt") == "intro" and kodi.getProperty("lm.chapter.path") == kodi.film["file"]


def counting_to_the_end(kodi, events):
    """The countdown of 15 s before the end of an episode with chapters, and what happens to it meanwhile."""
    kodi.plays_on, kodi.delay, kodi.left = ["2"], "15", 15
    read_ahead(kodi, number="2", name="Credits", clock=85)
    kodi.ranges = "0,10,10,80"
    kodi.properties.update({"lm.chapter": "2", "lm.chapter.path": kodi.film["file"]})
    seen = []
    kodi.later = [(at, lambda change=change: (change(), kodi.call("chapter"), seen.append((kodi.getProperty("lm.prompt"), kodi.getProperty("lm.prompt.counts"), named(kodi)))))
                  for at, change in events]
    kodi.call("near_end")
    return seen


def test_the_countdown_stays_when_kodi_has_read_the_whole_file(kodi):
    """Its chapter is 0 then, some nine seconds before the end."""
    assert counting_to_the_end(kodi, [(6, lambda: (setattr(kodi, "number", "00"), setattr(kodi, "chapter", "")))]) == [("next", "1", "Prologue")]
    assert ("over", kodi.episodes[1]["file"]) in kodi.done


def test_credits_that_are_skipped_still_count_down_when_kodi_has_read_the_whole_file(kodi):
    kodi.plays_on, kodi.stored, kodi.credits, kodi.left = ["2"], {}, "auto", 9
    read_ahead(kodi, number="3", name="Credits", clock=91)
    kodi.ranges, seen = "0,10,10,80", []
    kodi.properties.update({"lm.chapter": "3", "lm.chapter.path": kodi.film["file"]})
    kodi.later = [(2, lambda: (setattr(kodi, "number", "00"), setattr(kodi, "chapter", ""), kodi.call("chapter"), seen.append((kodi.getProperty("lm.prompt"), named(kodi)))))]
    kodi.call("chapter")
    assert seen == [("next", "Credits")] and kodi.done[-1] == ("OK", kodi.episodes[1]["file"])


def test_a_gap_after_an_intro_ends_its_name_and_its_button(kodi):
    """The file may give the intro an end of its own, and no chapter follows at once. OK would then take a big step."""
    read_ahead(kodi, number="00", name="", clock=40)
    kodi.left = 60
    kodi.properties.update({"lm.prompt": "intro", "lm.prompt.film": kodi.film["file"], "lm.chapter": "1", "lm.chapter.path": kodi.film["file"], "lm.chapter.name": "Intro"})
    kodi.call("chapter")
    assert (kodi.getProperty("lm.prompt"), named(kodi), kodi.getProperty("lm.chapter")) == ("", "", "00")


@pytest.mark.parametrize("name", ["Preview", "Credits"])
def test_the_countdown_stays_when_another_chapter_begins(kodi, name):
    def preview():
        kodi.number, kodi.chapter, kodi.clock = "3", name, 95
        kodi.properties["lm.chapter"] = "3"
    assert counting_to_the_end(kodi, [(6, preview)]) == [("next", "1", name)]
    assert ("over", kodi.episodes[1]["file"]) in kodi.done


def test_the_button_of_the_credits_goes_when_the_story_goes_on(kodi):
    read_ahead(kodi, number="3", name="Epilogue", clock=48)
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.film": kodi.film["file"], "lm.chapter.path": kodi.film["file"]})
    seen = []
    kodi.later = [(1, lambda: seen.append(kodi.getProperty("lm.prompt")))]
    kodi.module("prompt").chapter()
    assert seen == ["next"] and kodi.getProperty("lm.prompt") == ""


@pytest.mark.parametrize("clock, told", [(97, True), (98.5, False), (99.8, False)])
def test_in_the_last_moment_kodi_goes_on_by_itself(kodi, clock, told):
    """Told to play the next one while it closes the file, it closes that one too and plays nothing."""
    kodi.clock, kodi.whole = clock, 100
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.episode": "12", "lm.prompt.film": kodi.film["file"]})
    kodi.module("prompt").press()
    assert ("Player.GoTo" in kodi.asked) == told and kodi.queue == [11, 12] and kodi.getProperty("lm.prompt") == ""


def test_ok_in_the_last_moment_of_a_paused_episode_goes_on(kodi, monkeypatch):
    kodi.clock, kodi.whole = 99, 100
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.episode": "12", "lm.prompt.film": kodi.film["file"]})
    monkeypatch.setattr(kodi.module("video_sleep"), "paused", lambda: True)
    kodi.module("prompt").press()
    assert kodi.done[-1] == ("OK", kodi.episodes[1]["file"])


def test_no_page_follows_the_last_moment_once_ok_was_pressed(kodi):
    kodi.call("next_ahead")
    assert shown(kodi, "ready") == "1"
    kodi.clock, kodi.whole = 99, 100
    kodi.properties.update({"lm.prompt": "next", "lm.prompt.episode": "12", "lm.prompt.film": kodi.film["file"]})
    kodi.module("prompt").press()
    assert not shown(kodi, "ready")


def test_a_countdown_that_was_replaced_does_not_take_the_new_button_with_it(kodi, monkeypatch):
    kodi.plays_on, kodi.left = ["2"], 5
    prompt, blocks = kodi.module("prompt"), kodi.module("video_sleep").blocks_next

    def replaced_meanwhile():
        if kodi.now > 1 and kodi.getProperty("lm.prompt.token") != "new":
            kodi.properties.update({"lm.prompt.token": "new", "lm.prompt": "intro", "lm.prompt.film": kodi.film["file"]})
            return True
        return blocks()
    monkeypatch.setattr(kodi.module("video_sleep"), "blocks_next", replaced_meanwhile)
    prompt.near_end()
    assert kodi.getProperty("lm.prompt") == "intro"


def test_the_name_goes_with_its_film(skin_built):
    gone = built_timers(skin_built)["lm_prompt_gone"]
    assert "ClearProperty(lm.chapter.name,home)" in [action.text for action in gone.findall("onstop")]


def test_the_player_names_the_chapter_between_its_buttons(skin_built):
    window = ET.parse(skin_built / "xml" / "VideoOSD.xml").getroot()
    label = "$INFO[Window(home).Property(lm.chapter.name)]"
    hint = next(group for group in window.iter("control") if group.get("type") == "grouplist" and group.findtext("control/label") == label)
    assert hint.findtext("visible") == "Integer.IsGreater(Player.ChapterCount,1) + !String.IsEmpty(Window(home).Property(lm.chapter.name))"
    text, arrow = hint.findall("control")
    assert (text.get("type"), arrow.get("type")) == ("label", "image") and hint.get("id") is None
    assert arrow.findtext("texture") == "lexmedia/icons/KeyboardArrowDown.png"
    buttons = {node.findtext("param[@name='id']"): {param.get("name"): param.text for param in node.findall("param")}
               for node in window.iter("include") if node.get("content") == "LM_PlayerButton"}
    widest = float(text.find("width").get("max")) + float(hint.findtext("itemgap")) + float(arrow.findtext("width"))
    assert widest <= float(hint.findtext("width"))
    assert float(hint.findtext("left")) + float(hint.findtext("width")) < float(buttons["608"]["x"])
    assert (buttons["607"]["next"], buttons["608"]["prev"]) == ("608", "607")


def test_an_entry_of_another_client_that_comes_first_to_the_place_is_not_marked_as_ours(kodi, monkeypatch):
    """It can come between the insert and the mark. A mark on it would have it taken out one day."""
    rpc, his = sys.modules["xbmc"].executeJSONRPC, Entry(21)

    def meanwhile(text):
        answer = rpc(text)
        if '"Playlist.Insert"' in text:
            kodi.queue.insert(1, his)
        return answer

    monkeypatch.setattr(sys.modules["xbmc"], "executeJSONRPC", meanwhile)
    kodi.plays_on = [1, 2]
    kodi.call("next_ahead")
    assert kodi.queue == [11, 21, 12] and not his.notes
    ends(kodi, by_itself=False)
    assert his in kodi.queue
