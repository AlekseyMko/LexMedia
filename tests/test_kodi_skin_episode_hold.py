import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest


@pytest.fixture
def episode(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_library as area

        now = [0.0]
        state = {"page": "1", "active": True, "focus": True, "modal": False, "ident": "42"}
        actions, events = [], []

        def wait(seconds):
            deadline = now[0] + seconds
            while events and events[0][0] <= deadline:
                now[0], event = events.pop(0)
                event()
            now[0] = deadline
            return False

        monitor = SimpleNamespace(waitForAbort=wait)
        kodi = SimpleNamespace(Monitor=lambda: monitor, getInfoLabel=lambda name: state["ident"],
                               getCondVisibility=lambda condition: state["focus"] and not state["modal"])
        monkeypatch.setattr(area, "xbmc", kodi)
        monkeypatch.setattr(area, "time", SimpleNamespace(monotonic=lambda: now[0]))
        monkeypatch.setattr(area, "page_is_open", lambda: state["active"])
        monkeypatch.setattr(area, "place", lambda name: state["page"])
        monkeypatch.setattr(area, "menu_command", lambda *args: actions.append((now[0], "menu", args)))
        monkeypatch.setattr(area, "card_action", lambda *args: actions.append((now[0], "card", args)))
        monkeypatch.setattr(area, "EPISODE_PRESS", None)
        yield area, state, actions, events


@pytest.mark.parametrize("taps", [(), (0.08,), (0.65,), (0.94,)])
def test_episode_ok_or_double_tap_plays_once(episode, taps):
    area, _, actions, events = episode
    events.extend((at, lambda: area.episode_ok("42")) for at in taps)
    area.episode_ok("42")
    [(at, action, args)] = actions
    assert at >= area.FIRST_REPEAT_MS[1] / 1000
    assert (action, args) == ("card", ("episode", "42", "play"))
    assert area.EPISODE_PRESS is None


@pytest.mark.parametrize("repeats", [(0.60, 0.64, 0.68), (0.90, 0.94, 1.1, 1.14, 1.18)])
def test_episode_hold_opens_menu_while_still_pressed(episode, repeats):
    area, _, actions, events = episode
    events.extend((at, lambda: area.episode_ok("42")) for at in repeats)
    area.episode_ok("42")
    [(at, action, args)] = actions
    assert repeats[1] <= at < repeats[-1]
    assert (action, args) == ("menu", ("", "episode", "42"))
    assert area.EPISODE_PRESS is None


@pytest.mark.parametrize("change", [{"active": False}, {"focus": False}, {"modal": True}, {"ident": "43"}, {"page": "2"}])
def test_episode_pending_action_cancelled_if_target_drifts(episode, change):
    area, state, actions, events = episode
    events.append((0.3, lambda: state.update(change)))
    area.episode_ok("42")
    assert not actions
    assert area.EPISODE_PRESS is None


def test_episode_hold_cancelled_if_focus_leaves_before_second_repeat(episode):
    area, state, actions, events = episode
    events.extend([(0.6, lambda: area.episode_ok("42")), (0.62, lambda: state.update(focus=False)),
                   (0.64, lambda: area.episode_ok("42"))])
    area.episode_ok("42")
    assert not actions


def test_native_long_select_opens_episode_menu_before_release(episode):
    area, _, actions, events = episode
    events.append((0.66, lambda: area.episode_hold("")))
    area.episode_ok("42")
    [(at, action, args)] = actions
    assert 0.66 <= at < 0.8
    assert (action, args) == ("menu", ("", "episode", "42"))


def test_native_long_select_without_short_select_opens_episode_menu(episode):
    area, _, actions, _ = episode
    area.episode_hold("")
    assert actions == [(0.0, "menu", ("", "episode", "42"))]
    assert area.EPISODE_PRESS is None


def test_native_long_select_off_an_episode_opens_the_page_menu(episode):
    area, state, actions, _ = episode
    state["focus"] = False
    area.episode_hold("")
    assert actions == [(0.0, "menu", ())]


def test_native_long_select_after_focus_left_skips_the_episode_menu(episode):
    area, state, actions, events = episode
    events.extend([(0.6, lambda: state.update(focus=False)), (0.66, area.episode_hold)])
    area.episode_ok("42")
    area.episode_hold()
    assert [args for _, action, args in actions if action == "menu"] == [()]


def test_native_long_select_does_not_menu_a_different_pending_episode(episode):
    area, state, actions, events = episode

    def move_and_hold():
        state["ident"] = "43"
        area.episode_hold("")

    events.append((0.66, move_and_hold))
    area.episode_ok("42")
    assert not actions
    assert area.EPISODE_PRESS is None


def test_fresh_native_long_select_after_cancelled_short_press(episode):
    area, state, actions, events = episode
    events.append((0.3, lambda: state.update(ident="43")))
    area.episode_ok("42")
    assert not actions
    assert area.EPISODE_PRESS is None
    area.xbmc.Monitor().waitForAbort(.66)
    area.episode_hold("")
    [(_, action, args)] = actions
    assert (action, args) == ("menu", ("", "episode", "43"))


def test_native_menu_long_select_ignores_release_and_allows_next_tap(episode, monkeypatch):
    area, _, actions, events = episode
    select = Mock()
    monkeypatch.setattr(area.xbmc, "executebuiltin", select, raising=False)

    def menu(*args):
        for _ in range(25):
            area.xbmc.Monitor().waitForAbort(.04)
            area.context_ok("hold")
        area.context_ok("")
        select.assert_not_called()
        area.xbmc.Monitor().waitForAbort(.3)
        area.context_ok("")

    monkeypatch.setattr(area, "menu_command", menu)
    area.episode_hold("")
    select.assert_called_once_with("Action(Select)")
    area.context_ok("hold")
    select.assert_called_once_with("Action(Select)")


def test_new_episode_replaces_pending_selection(episode):
    area, state, actions, events = episode

    def select_another():
        state["ident"] = "43"
        area.episode_ok("43")

    events.append((0.3, select_another))
    area.episode_ok("42")
    [(_, action, args)] = actions
    assert (action, args) == ("card", ("episode", "43", "play"))


def test_menu_ignores_held_select_until_released(episode, monkeypatch):
    area, _, actions, events = episode
    select = Mock()
    monkeypatch.setattr(area.xbmc, "executebuiltin", select, raising=False)
    def menu(*args):
        for _ in range(25):
            area.xbmc.Monitor().waitForAbort(.04)
            area.context_ok("")
        select.assert_not_called()
        area.xbmc.Monitor().waitForAbort(.3)
        area.context_ok("")
    monkeypatch.setattr(area, "menu_command", menu)
    events.extend((at, lambda: area.episode_ok("42")) for at in (.6, .64))
    area.episode_ok("42")
    select.assert_called_once_with("Action(Select)")
    area.context_ok("")
    assert select.call_count == 2
