"""Kodi starts the helper again with every profile that is loaded and with every update of it. The login screen belongs to the start of Kodi."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

WINDOW, LOG_OFF = "ActivateWindow(loginscreen)", "System.LogOff"
LOOK_S = 0.5


class Kodi:
    """One session: what the helper keeps on the Home window lives as long as Kodi. pvr_after: how many looks later the PVR is ready, None
    without a client; ends_after: how many looks later Kodi stops the helper."""

    def __init__(self, asks=True, skin="skin.lexmedia", login_screen=False, master=True, pvr_after=None, ends_after=1000):
        self.asks, self.skin, self.login_screen, self.master, self.pvr_after, self.ends_after = asks, skin, login_screen, master, pvr_after, ends_after
        self.home, self.done, self.looks = {}, [], 0

    @property
    def logins(self):
        return self.done.count(WINDOW) + self.done.count(LOG_OFF)

    def holds(self, condition):
        facts = {"Skin.HasSetting(ask_profile)": self.asks, "System.HasLoginScreen": self.login_screen, "System.HasPVRAddon": self.pvr_after is not None}
        return all(facts.get(fact.lstrip("!"), False) != fact.startswith("!") for fact in condition.split(" + "))

    def waits(self, seconds):
        """The service itself ends at its first look for a call."""
        if seconds != LOOK_S:
            return True
        self.looks += 1
        return self.looks >= self.ends_after

    def call(self, method, params):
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

    def starts(kodi):
        forget()
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc = sys.modules["xbmc"]
        xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, seconds: kodi.waits(seconds)})
        xbmc.getSkinDir = lambda: kodi.skin
        xbmc.getCondVisibility = kodi.holds
        xbmc.executebuiltin = kodi.done.append
        sys.modules["xbmcgui"].WindowXMLDialog = object
        folder = tmp_path if kodi.master else tmp_path / "profiles/second"
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path if path.startswith("special://masterprofile/") else folder)
        from lexmedia import area_shared, listener, main

        home = SimpleNamespace(getProperty=lambda key: kodi.home.get(key, ""), setProperty=kodi.home.__setitem__, clearProperty=lambda key: kodi.home.pop(key, None))
        monkeypatch.setattr(area_shared.kodi, "home", lambda: home)
        for area, name in ((area_shared.area_settings, "theme_at_start"), (area_shared.library_folders, "publish"), (area_shared.area_music, "resume_session"), (area_shared.area_livetv, "start")):
            monkeypatch.setattr(area, name, lambda *_: None)
        monkeypatch.setattr(listener.own_keys, "Keys", Mock())
        monkeypatch.setattr(area_shared.kodi, "call", kodi.call)
        monkeypatch.setattr(listener.Listener, "start", lambda _, arguments: arguments[0] in ("start", "ask_profile") and main.run(arguments))
        listener.serve()
        starts.music = area_shared.area_music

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
    pytest.param({"pvr_after": 3}, [WINDOW], 0, id="the master"),
    pytest.param({"master": False}, [LOG_OFF], 0, id="another profile without a PVR client"),
    pytest.param({"master": False, "pvr_after": 0}, [LOG_OFF], 0, id="another profile and the PVR is ready"),
    pytest.param({"master": False, "pvr_after": 3}, [LOG_OFF], 3, id="another profile while the PVR starts"),
    pytest.param({"master": False, "pvr_after": 1000}, [WINDOW], 40, id="another profile and the PVR never gets ready"),
    pytest.param({"master": False, "pvr_after": 5, "ends_after": 2}, [], 2, id="Kodi ends before"),
])
def test_the_question_leads_back_into_the_profile_that_is_loaded_and_never_stops_a_pvr_that_starts(helper_starts, kodi, done, looks):
    """From the window alone only the master gets back into the loaded profile, the others need LogOff. That stops the PVR, and Kodi 21.3 hangs
    for good when the PVR is still starting."""
    kodi = Kodi(**kodi)
    helper_starts(kodi)
    assert (kodi.done, kodi.looks) == (done, looks)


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
