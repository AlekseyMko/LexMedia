"""Kodi starts the helper again with every profile that is loaded and with every update of it. The login screen belongs to the start of Kodi."""
import sys
import threading
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_helper_python_3_8 import Properties

WINDOW, LOG_OFF = "ActivateWindow(loginscreen)", "System.LogOff"
LOOK_S, STOP_LOOK_S = 0.5, 0.025
STOP, STOPPED = "PlayerControl(Stop)", "Kodi tells that it has stopped"


class Kodi:
    """One session: what the helper keeps on the Home window lives as long as Kodi. pvr_after: how many looks later the PVR is ready, None
    without a client; ends_after: how many looks later Kodi stops the helper. stops_after: how many looks after the stop Kodi tells of it, None
    when nothing plays. plays_after: how many looks later something starts to play; video, paused: what it is and how. opens: the channel Kodi opens by itself, 1 for TV and 2 for radio."""

    def __init__(self, asks=True, skin="skin.lexmedia", login_screen=False, master=True, pvr_after=None, ends_after=1000, stops_after=None, runs_out=False, plays_after=0,
                 video=False, paused=False, opens=0):
        self.asks, self.skin, self.login_screen, self.master, self.pvr_after, self.ends_after = asks, skin, login_screen, master, pvr_after, ends_after
        self.stops_after, self.runs_out, self.told, self.meanwhile = stops_after, runs_out, None, None
        self.plays_after, self.video, self.paused, self.opens = plays_after, video, paused, opens
        self.home, self.done, self.looks = Properties(), [], 0

    @property
    def logins(self):
        return self.done.count(WINDOW) + self.done.count(LOG_OFF)

    @property
    def has_media(self):
        return self.stops_after is not None and STOP not in self.done and self.looks >= self.plays_after

    def holds(self, condition):
        facts = {"Skin.HasSetting(ask_profile)": self.asks, "System.HasLoginScreen": self.login_screen, "System.HasPVRAddon": self.pvr_after is not None,
                 "Player.HasMedia": self.has_media, "Player.HasVideo": self.has_media and self.video, "Player.Paused": self.has_media and self.paused}
        return any(all(facts.get(fact.lstrip("!"), False) != fact.startswith("!") for fact in way.split(" + ")) for way in condition.split(" | "))

    def waits(self, seconds):
        """The service itself ends at its first look for a call."""
        if seconds not in (LOOK_S, STOP_LOOK_S):
            return True
        self.looks += 1
        if self.meanwhile:
            self.meanwhile()
        if self.told and self.looks == self.stops_after:
            self.done.append(STOPPED)
            self.told()
        return self.looks >= self.ends_after

    def builtin(self, command):
        if command != "NotifyAll(script.lexmedia,libraries)":  # test_library_list has it
            self.done.append(command)
        if command == STOP:
            self.told = self.player.onPlayBackEnded if self.runs_out else self.player.onPlayBackStopped

    def call(self, method, params):
        if (method, params) == ("Settings.GetSettingValue", {"setting": "lookandfeel.startupaction"}):
            return {"value": self.opens}
        assert (method, params) == ("PVR.GetProperties", {"properties": ["available"]})
        return {"available": self.looks >= self.pvr_after}


@pytest.fixture
def helper_starts(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

    def loaded():
        return [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]

    def forget():
        for name in loaded():
            del sys.modules[name]

    for name in loaded():
        monkeypatch.delitem(sys.modules, name)  # the ones of other tests come back afterwards

    def starts(kodi, serves=True):
        forget()
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc = sys.modules["xbmc"]
        xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, seconds: kodi.waits(seconds)})
        # it has no stop(): that keeps Python's lock until Kodi is done
        xbmc.Player = type("Player", (), {"__init__": lambda self: setattr(kodi, "player", self), "isPlaying": lambda self: kodi.has_media})
        xbmc.getSkinDir = lambda: kodi.skin
        xbmc.getCondVisibility = kodi.holds
        xbmc.executebuiltin = kodi.builtin
        sys.modules["xbmcgui"].WindowXMLDialog = object
        folder = tmp_path if kodi.master else tmp_path / "profiles/second"
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path if path.startswith("special://masterprofile/") else folder)
        from lexmedia import area_shared, listener, main

        monkeypatch.setattr(area_shared.kodi, "home", lambda: kodi.home)
        for area, name in ((area_shared.area_settings, "theme_at_start"), (area_shared.area_music, "resume_session"), (area_shared.area_livetv, "start")):
            monkeypatch.setattr(area, name, lambda *_: None)
        monkeypatch.setattr(listener.own_keys, "Keys", Mock())
        monkeypatch.setattr(area_shared.kodi, "call", kodi.call)
        monkeypatch.setattr(listener.Listener, "start", lambda _, arguments: arguments[0] in ("start", "ask_profile") and main.run(arguments))
        starts.music, starts.switch_profile, starts.ask_profile = area_shared.area_music, area_shared.COMMANDS["switch_profile"], area_shared.COMMANDS["ask_profile"]
        if serves:
            listener.serve()

    yield starts
    forget()


def test_the_login_screen_opens_once_in_a_session_and_again_in_the_next(helper_starts):
    first, second = Kodi(), Kodi()
    helper_starts(first)
    assert first.logins == 1
    helper_starts(first)
    helper_starts(first)
    assert first.logins == 1, "a profile that was just chosen asks for a profile"
    helper_starts(second)
    assert second.logins == 1


@pytest.mark.parametrize(("kodi", "done", "looks"), [
    pytest.param({}, [WINDOW], 0, id="the master without a PVR client"),
    pytest.param({"pvr_after": 3}, [WINDOW], 3, id="the master while the PVR starts"),
    pytest.param({"pvr_after": 1000}, [WINDOW], 40, id="the master and the PVR never gets ready"),
    pytest.param({"pvr_after": 1000, "stops_after": 1, "plays_after": 40}, [], 40, id="the master, no PVR, and something starts at the last moment"),
    pytest.param({"pvr_after": 1000, "opens": 1}, [], 0, id="the master, and Kodi would open a TV channel"),
    pytest.param({"pvr_after": 0, "opens": 1}, [], 0, id="the master and Kodi opens a TV channel"),
    pytest.param({"master": False, "pvr_after": 0, "opens": 2}, [], 0, id="another profile and Kodi opens a station"),
    pytest.param({"opens": 1}, [WINDOW], 0, id="there is no PVR client to open a channel"),
    pytest.param({"master": False}, [LOG_OFF], 0, id="another profile without a PVR client"),
    pytest.param({"master": False, "pvr_after": 0}, [LOG_OFF], 0, id="another profile and the PVR is ready"),
    pytest.param({"master": False, "pvr_after": 3}, [LOG_OFF], 3, id="another profile while the PVR starts"),
    pytest.param({"master": False, "pvr_after": 1000}, [], 40, id="another profile and the PVR never gets ready"),
    pytest.param({"master": False, "pvr_after": 5, "ends_after": 2}, [], 2, id="Kodi ends before"),
    pytest.param({"stops_after": 1}, [], 0, id="the master while something plays"),
    pytest.param({"master": False, "stops_after": 1}, [], 0, id="another profile while something plays"),
    pytest.param({"master": False, "pvr_after": 5, "stops_after": 1, "plays_after": 2}, [], 2, id="something starts before the PVR is ready"),
    pytest.param({"master": False, "pvr_after": 5, "stops_after": 1, "plays_after": 2, "video": True, "paused": True}, [], 2, id="a film that is paused"),
])
def test_the_question_leads_back_into_the_profile_that_is_loaded_and_never_stops_what_starts_or_plays(helper_starts, kodi, done, looks):
    """From the window alone only the master gets back into the loaded profile, the others need LogOff. That stops the player and the PVR, and
    Kodi 21.3 hangs for good when the PVR is still starting. A PVR that is ready opens its channel only after that."""
    kodi = Kodi(**kodi)
    helper_starts(kodi)
    assert (kodi.done, kodi.looks) == (done, looks)


@pytest.mark.parametrize(("kodi", "done", "looks"), [
    pytest.param({}, [LOG_OFF], 0, id="nothing plays"),
    pytest.param({"stops_after": 3}, [STOP, STOPPED, LOG_OFF], 3, id="something plays"),
    pytest.param({"stops_after": 3, "runs_out": True}, [STOP, STOPPED, LOG_OFF], 3, id="it runs out at that moment"),
    pytest.param({"stops_after": 1000}, [STOP, LOG_OFF], 200, id="Kodi never tells of the stop"),
])
def test_a_profile_is_left_only_after_kodi_is_done_with_the_stop(helper_starts, kodi, done, looks):
    """System.LogOff stops the player and the PVR in one go. Kodi 21.3 hears of the stopped station after that and crashes over its channels,
    which the PVR has let go of (CPVRPlaybackState::UpdateLastWatched)."""
    kodi = Kodi(**kodi)
    helper_starts(kodi, serves=False)
    helper_starts.switch_profile()
    assert (kodi.done, kodi.looks) == (done, looks)


def test_a_second_press_does_not_leave_before_the_stop_is_through(helper_starts):
    kodi = Kodi(stops_after=3)
    helper_starts(kodi, serves=False)
    kodi.meanwhile = helper_starts.switch_profile
    helper_starts.switch_profile()
    assert kodi.done == [STOP, STOPPED, LOG_OFF]
    helper_starts.switch_profile()
    assert kodi.done[3:] == [LOG_OFF], "the next time it works again"


def test_the_question_at_the_start_waits_for_the_stop_too(helper_starts):
    """The helper can bring the last song back at the start, paused. That keeps nobody from the question."""
    kodi = Kodi(master=False, stops_after=2, paused=True)
    helper_starts(kodi)
    assert kodi.done == [STOP, STOPPED, LOG_OFF]


def test_the_song_that_comes_back_at_the_start_plays_for_a_moment_and_does_not_count(helper_starts):
    kodi = Kodi(stops_after=1)
    helper_starts(kodi, serves=False)
    asking = threading.Thread(target=helper_starts.ask_profile)
    with helper_starts.music.SESSION_LOCK:
        asking.start()
        asking.join(0.2)
        kodi.paused = True
    asking.join(5)
    assert kodi.done == [WINDOW]


def test_a_music_queue_put_away_between_two_starts_brings_no_question(helper_starts):
    kodi = Kodi()
    helper_starts(kodi)
    helper_starts.music.music_forget()
    helper_starts(kodi)
    assert kodi.logins == 1
    assert "lm.session" not in kodi.home, "it names the song of the queue"


def test_kodis_own_login_screen_is_the_only_question(helper_starts):
    kodi = Kodi(login_screen=True)
    helper_starts(kodi)
    helper_starts(kodi)
    assert kodi.logins == 0


@pytest.mark.parametrize("change",[{"asks": False}, {"skin": "skin.estuary"}])
def test_a_profile_loaded_later_does_not_ask_what_the_start_did_not(helper_starts, change):
    kodi = Kodi(**change)
    helper_starts(kodi)
    kodi.asks, kodi.skin = True, "skin.lexmedia"
    helper_starts(kodi)
    assert kodi.logins == 0
