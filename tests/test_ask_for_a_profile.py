"""Kodi starts the helper again with every profile that is loaded and with every update of it. The login screen belongs to the start of Kodi."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

LOGIN = "System.LogOff"  # the window alone lets nobody back into the profile that is loaded, unless it is the master's


class Kodi:
    """One session: what the helper keeps on the Home window lives as long as Kodi."""

    def __init__(self, asks=True, skin="skin.lexmedia", login_screen=False):
        self.asks, self.skin, self.login_screen, self.home, self.logins = asks, skin, login_screen, {}, 0

    def holds(self, condition):
        facts = {"Skin.HasSetting(ask_profile)": self.asks, "System.HasLoginScreen": self.login_screen}
        return all(facts.get(fact.lstrip("!"), False) != fact.startswith("!") for fact in condition.split(" + "))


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
        done = []
        xbmc = sys.modules["xbmc"]
        xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, _: True})
        xbmc.getSkinDir = lambda: kodi.skin
        xbmc.getCondVisibility = kodi.holds
        xbmc.executebuiltin = done.append
        sys.modules["xbmcgui"].WindowXMLDialog = object
        sys.modules["xbmcvfs"].translatePath = lambda _: str(tmp_path)
        from lexmedia import area_shared, listener, main

        home = SimpleNamespace(getProperty=lambda key: kodi.home.get(key, ""), setProperty=kodi.home.__setitem__, clearProperty=lambda key: kodi.home.pop(key, None))
        monkeypatch.setattr(area_shared.kodi, "home", lambda: home)
        for area, name in ((area_shared.area_settings, "theme_at_start"), (area_shared.library_folders, "publish"), (area_shared.area_music, "resume_session"), (area_shared.area_livetv, "start")):
            monkeypatch.setattr(area, name, lambda *_: None)
        monkeypatch.setattr(listener.own_keys, "Keys", Mock())
        monkeypatch.setattr(listener.Listener, "start", lambda _, arguments: arguments[0] == "start" and main.run(arguments))
        listener.serve()
        kodi.logins += done.count(LOGIN)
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
