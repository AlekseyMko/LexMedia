import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from xml.etree import ElementTree

import pytest
from test_kodi_skin_queue_edits import music_area


SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))
sys.path.insert(0, str(SKIN / "script/resources/lib"))
from lexmedia import panel


def test_back_icon_exits_the_player_when_clicked(skin_built):
    root = ElementTree.parse(skin_built / "xml/VideoOSD.xml")
    arrow = next(group for group in root.findall('.//control[@type="group"]')
                 if group.findtext('control[@type="image"]/texture') == "lexmedia/icons/ArrowBack.png")
    assert arrow.findtext('control[@type="button"]/onclick') == "PlayerControl(Stop)"


def test_back_icon_is_reachable_from_timeline(skin_built):
    root = ElementTree.parse(skin_built / "xml/VideoOSD.xml")
    timeline = root.find('.//control[@id="700"]')
    assert any(node.text == "SetFocus(621)" for node in timeline.findall("onup"))


def test_extended_duration_is_present_and_marked_in_sleep_sheet():
    rows = panel.sleep_rows(30, "en", left=52, running_minutes=52)
    assert [row["choice"] for row in rows if row["chosen"]] == ["sleep:52"]


@pytest.mark.parametrize("replacement", [0, 52])
def test_timer_callback_from_cancelled_alarm_cannot_pause(music_area, monkeypatch, replacement):
    area, player = music_area
    alarms = []
    calls = []
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: alarms.append(command))
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)) or [{"playerid": 0}])

    def callback():
        alarm = next(alarm for alarm in reversed(alarms) if alarm.startswith("AlarmClock"))
        return alarm.split("sleep_end", 1)[1].split(")", 1)[0].removeprefix("|")

    area.sleep_timer(37)
    old_callback = callback()
    area.sleep_timer(replacement)
    area.sleep_end(old_callback)
    assert calls == []
    assert player.getProperty("lm.sleep.minutes") == (str(replacement) if replacement else "")
    if replacement:
        current_callback = callback()
        area.sleep_end(current_callback)
        assert calls[-1] == ("Player.PlayPause", {"playerid": 0, "play": False})
        assert not player.getProperty("lm.sleep.minutes")
        calls.clear()
        area.sleep_end(current_callback)
        assert calls == []


def test_sleep_sheet_offers_and_marks_end_of_video_without_extension():
    rows = panel.sleep_rows(30, "en")
    assert next(row for row in rows if row["choice"] == "sleep:video")["label"] == "End of video"
    assert panel.command("sleep:video") == ("sleep_video",)
    rows = panel.sleep_rows(30, "en", at_end=True)
    assert rows[0]["detail"] == "Pause when this video ends"
    assert rows[1]["choice"] == "sleep:0"
    assert [row["choice"] for row in rows if row["chosen"]] == ["sleep:video"]
    assert not any(row["choice"] == "sleep:extend" for row in rows)


@pytest.fixture
def sleep(monkeypatch):
    for name in ("xbmc", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    module = importlib.import_module("lexmedia.video_sleep")
    state = SimpleNamespace(file="/fixtures/Video/TV Shows/Favorites/S01E07.mkv", left=540, playing=True, paused=False)
    calls = []
    monkeypatch.setattr(module, "playing_file", lambda: state.file if state.playing else "")
    monkeypatch.setattr(module, "remaining", lambda: state.left)
    monkeypatch.setattr(module, "paused", lambda: state.paused)
    monkeypatch.setattr(module, "pause", lambda: calls.append(state.file))
    module.cancel()
    yield module, state, calls
    module.cancel()


def test_end_pauses_one_time_and_keeps_next_episode_blocked(sleep):
    module, state, calls = sleep
    token = module.arm()
    assert module.blocks_next()
    assert module.check(token)
    state.left = 1
    assert not module.check(token)
    assert not module.active()
    assert module.blocks_next()
    assert not module.check(token)
    assert calls == [state.file]


@pytest.mark.parametrize("transition", ["stop", "next", "cancel", "rearm"])
def test_armed_end_is_not_applied_to_manual_stop_or_replacement(sleep, transition):
    module, state, calls = sleep
    token = module.arm()
    state.left = 1
    if transition == "stop":
        state.playing = False
    elif transition == "next":
        state.file = "/fixtures/Video/TV Shows/Favorites/S01E08.mkv"
    elif transition == "cancel":
        module.cancel()
    else:
        module.arm()
    assert not module.check(token)
    assert calls == []
    assert module.active() == (transition == "rearm")


def test_pausing_manually_before_end_does_not_consume_the_timer(sleep):
    module, state, calls = sleep
    token = module.arm()
    state.left = 1
    state.paused = True
    assert module.check(token)
    assert calls == []
    state.paused = False
    assert not module.check(token)
    assert calls == [state.file]
