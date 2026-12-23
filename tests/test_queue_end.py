"""A queue that has run out waits at its last song; one that somebody stops in its last seconds stays stopped."""
import importlib
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from test_kodi_skin_queue_edits import music_area
from test_ready_signal import built_timers

TAIL = "lm.queue.tail"


@pytest.mark.parametrize(("ran_out", "parked"), [("1", True), ("", False)])
def test_only_a_queue_that_ran_out_waits_at_its_last_song(music_area, monkeypatch, ran_out, parked):
    area, home = music_area
    calls = []
    home.setProperty(TAIL, "1")
    monkeypatch.setattr(area, "label", lambda name: "4" if name == "Playlist.Length(music)" else "")
    monkeypatch.setattr(area, "park", lambda songs, at: calls.append(at))
    area.park_last(ran_out)
    assert calls == ([3] if parked else [])
    assert not home.getProperty(TAIL)


@pytest.mark.parametrize("end", [True, False])
@pytest.mark.parametrize("tail", ["1", ""])
def test_kodi_says_whether_the_music_ran_out(music_area, monkeypatch, end, tail):
    area, home = music_area
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()
    started = []
    monkeypatch.setattr(listener, "start", started.append)
    home.setProperty(TAIL, tail)
    listener.onNotification("xbmc", "Player.OnStop", json.dumps({"end": end}))
    assert [arguments for arguments in started if arguments[0] == "music_park"] == ([["music_park", "1" if end else ""]] if tail else [])


def test_the_timer_leaves_the_end_of_the_music_to_kodi(skin_built):
    """The timer cannot tell the last note from the Stop button: both are music that is gone."""
    timer = built_timers(skin_built)["lm_queue_tail"]
    assert [(action.text, action.get("condition")) for action in timer.findall("onstop")] == [("ClearProperty(lm.queue.tail,home)", "Player.HasAudio")]
