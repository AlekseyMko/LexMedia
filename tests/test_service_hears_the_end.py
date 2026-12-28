"""Kodi tells a script once that it has to stop, and only the monitors that are there hear it. A helper that misses it runs on, answers beside its
successor after an update, and Kodi waits for it without end when it closes."""
import runpy
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "kodi-skin/script"
LOOKS = 50


@pytest.fixture
def kodi(monkeypatch, tmp_path):
    """The helper's modules over a pretended Kodi, and what tells every monitor that is there to stop."""
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.syspath_prepend(str(SCRIPT / "resources/lib"))
    for name in ("xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    monitors = []

    class Monitor:
        def __init__(self):
            self.told, self.looks = False, 0
            monitors.append(self)

        def abortRequested(self):
            return self.told

        def waitForAbort(self, _=0):
            self.looks += 1
            assert self.looks < LOOKS, "the helper runs on"
            return self.told

    monkeypatch.setitem(sys.modules, "xbmc", Mock(Monitor=Monitor, getSkinDir=lambda: "skin.estuary", getCondVisibility=lambda _: False))
    sys.modules["xbmcgui"].WindowXMLDialog = object
    sys.modules["xbmcgui"].Window = lambda _: Mock(getProperty=lambda _: "")
    sys.modules["xbmcvfs"].translatePath = lambda _: str(tmp_path)
    from lexmedia import listener

    def tell():
        for monitor in monitors:
            monitor.told = True

    yield SimpleNamespace(listener=listener, tell=tell)
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        del sys.modules[name]


@pytest.mark.parametrize("moment", ["while the modules load", "before the listener is there", "later"])
def test_a_stop_at_any_moment_of_the_start_ends_the_helper(kodi, monkeypatch, moment):
    loaded = sys.modules["lexmedia"]

    class Package(ModuleType):
        """Loading the modules takes a while on a slow device."""

        def __getattr__(self, name):
            if name == "odd_names":
                return SimpleNamespace(let_in=lambda: None)
            sys.modules["lexmedia"] = loaded
            if moment == "while the modules load":
                kodi.tell()
            return kodi.listener

    keys = Mock()
    keys.settle.side_effect = kodi.tell if moment == "later" else None

    def made():
        if moment == "before the listener is there":
            kodi.tell()
        return keys

    monkeypatch.setattr(kodi.listener.own_keys, "Keys", made)
    monkeypatch.setitem(sys.modules, "lexmedia", Package("lexmedia"))
    runpy.run_path(str(SCRIPT / "service.py"), run_name="__main__")
    keys.leave.assert_called()
    if moment == "later":
        assert kodi.listener.area_music.WAITING["clears"] == 1, "a long list would still go into the queue"
