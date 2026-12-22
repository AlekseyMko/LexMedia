import importlib
import io
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"


@pytest.fixture
def keyboard(monkeypatch):
    package = ModuleType("keys_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    labels = {"System.CurrentControlId": "50", "Container.Content": "episodes", "Playlist.Length(music)": "3"}
    visible, actions, calls, opened, waits = set(), [], [], [], []

    def builtin(action):
        actions.append(action)
        if action == "PlayerControl(Stop)":
            visible.discard("Player.HasMedia")

    def file(path):
        opened.append(path)
        return io.StringIO("<window><views>50, 51,\n 53</views></window>")

    xbmc = SimpleNamespace(getInfoLabel=lambda name: labels.get(name, ""), getCondVisibility=lambda condition: condition in visible,
                           executebuiltin=builtin, sleep=waits.append)
    kodi = SimpleNamespace(call=lambda method, params: calls.append((method, params)), spoken=lambda: "ru")
    monkeypatch.setitem(sys.modules, "xbmc", xbmc)
    monkeypatch.setitem(sys.modules, "xbmcgui", ModuleType("xbmcgui"))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(File=file))
    monkeypatch.setitem(sys.modules, f"{package.__name__}.kodi", kodi)
    for submodule in ("area_music", "area_settings"):
        monkeypatch.setitem(sys.modules, f"{package.__name__}.{submodule}", ModuleType(submodule))
    keys = importlib.import_module(f"{package.__name__}.keys")
    shared = importlib.import_module(f"{package.__name__}.area_shared")
    yield SimpleNamespace(keys=keys, handle=shared.COMMANDS["keys"], labels=labels, visible=visible, actions=actions,
                          calls=calls, opened=opened, waits=waits)
    for name in list(sys.modules):
        if name.startswith(package.__name__ + "."):
            sys.modules.pop(name)


def test_key_command_dispatches_directly_and_plays_an_episode(keyboard):
    assert keyboard.handle is keyboard.keys.handle
    keyboard.visible.add("Player.HasMedia")
    keyboard.handle("select")
    assert keyboard.opened == ["special://skin/xml/MyVideoNav.xml"]
    assert keyboard.actions == ["PlayerControl(Stop)", "Action(Play)"]
    assert keyboard.waits == []


def test_select_outside_the_episode_list_stays_native(keyboard):
    keyboard.labels["System.CurrentControlId"] = "70"
    keyboard.visible.add("Player.HasMedia")
    keyboard.handle("select")
    assert keyboard.actions == ["Action(Select)"]


def test_radio_selection_only_ignores_the_current_station(keyboard):
    keyboard.visible.add("ListItem.IsPlaying")
    keyboard.handle("radio_select")
    assert keyboard.opened == ["special://skin/xml/MyPVRChannels.xml"]
    assert keyboard.actions == []
    keyboard.visible.clear()
    keyboard.handle("radio_select")
    assert keyboard.actions == ["Action(Select)"]


def test_now_playing_uses_shared_language_and_rpc(keyboard):
    keyboard.handle("now_playing")
    assert keyboard.calls == [("GUI.ShowNotification", {"title": "Нет активного воспроизведения", "message": " ", "displaytime": 3000})]


@pytest.mark.parametrize("condition,target", [("PVR.IsPlayingRadio", "radiochannels"), ("Player.HasAudio", "musicplaylist")])
def test_now_playing_closes_an_overlay_and_opens_audio_window(keyboard, condition, target):
    keyboard.visible.update((condition, keyboard.keys.COVERED))
    keyboard.handle("now_playing")
    assert keyboard.calls == [("Input.ExecuteAction", {"action": "close"}), ("GUI.SetFullscreen", {"fullscreen": False}),
                              ("GUI.ActivateWindow", {"window": target})]


def test_now_playing_video_opens_fullscreen_without_closing_overlay(keyboard):
    keyboard.visible.update(("Player.HasVideo", keyboard.keys.COVERED))
    keyboard.handle("now_playing")
    assert keyboard.calls == [("GUI.SetFullscreen", {"fullscreen": True})]


def test_shuffle_uses_the_music_player_even_while_idle(keyboard):
    keyboard.handle("shuffle")
    assert keyboard.calls == [("Player.SetShuffle", {"playerid": 0, "shuffle": "toggle"})]
