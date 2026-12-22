import pytest

from test_kodi_skin_episode_hold import episode


@pytest.mark.parametrize("event, expected", [("tap", ["play"]), ("repeat", []), ("moved", [])])
def test_second_selection_in_repeat_window(episode, monkeypatch, event, expected):
    area, state, actions, events = episode
    monkeypatch.setattr(area, "PRESSES", {"last": -0.65, "acted": -0.65})
    monkeypatch.setattr(area, "put", lambda *args: None)
    if event == "repeat":
        events.append((0.04, lambda: area.once(lambda: actions.append("repeated"))))
    if event == "moved":
        events.append((0.05, lambda: state.update(ident="43")))
    area.once(lambda: actions.append("play"))
    assert actions == expected
