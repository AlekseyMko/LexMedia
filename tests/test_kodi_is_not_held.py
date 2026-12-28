"""The helper does not wait inside a builtin: `executebuiltin(command, True)` keeps Python's lock until Kodi is done with it. Kodi then hangs when it needs
that lock meanwhile, for the add-on that looks up the address of a song or to stop the helper at a change of the profile and at its end."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from test_kodi_skin_file_safety import area  # noqa: F401
from test_kodi_skin_next_episode import episode, kodi, on_the_page  # noqa: F401
from test_kodi_skin_queue_edits import music_area  # noqa: F401
from test_kodi_skin_shortcuts import settings  # noqa: F401
from test_music_tree import opened_tree, tree  # noqa: F401

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"

# Each comes at once after a press or the opening of a window, Kodi does it in its next picture without Python, and the next line reads what it has changed.
WAITED_FOR = {
    ("area_library", "skin_set"), ("area_library", "grouping_to_tab"), ("area_library", "opened"), ("area_library", "folder_view"), ("area_library", "info"),
    ("area_library", "page_restore"), ("area_library", "menu_command"),
    ("area_music", "move_row"), ("area_music", "radio_choose"), ("area_music", "sleep_timer"), ("area_music", "pick")}


def waiting_calls():
    for path in sorted(LIB.glob("**/*.py")):
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(function, ast.FunctionDef):
                for call in ast.walk(function):
                    if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "executebuiltin" and len(call.args) + len(call.keywords) > 1:
                        yield path.stem, function.name


def test_only_the_calls_that_were_looked_at_wait_for_kodi():
    assert set(waiting_calls()) == WAITED_FOR


class Screen:
    """The Music page. Kodi does what it was told at its next picture. A song of an add-on takes it some pictures, behind a dialog that gets every SetFocus."""

    def __init__(self, area, player, focus, looks_up=0):
        self.area, self.player, self.focus, self.looks_up = area, player, focus, looks_up
        self.row, self.busy, self.pictures, self.told, self.played, self.shown = 0, 0, 0, [], [], []

    def builtin(self, command, wait=False):
        assert not wait, f"{command} keeps Python's lock"
        self.told.append(command)

    def label(self, name):
        return {"System.CurrentControlID": "" if self.busy else self.focus, "Container.FolderPath": "plugin://plugin.audio.sample/"}.get(name, "")

    def picture(self, _=0):
        self.pictures += 1
        self.busy = max(0, self.busy - 1)
        while self.told:
            name, _, value = self.told.pop(0)[:-1].partition("(")
            if name == "SetFocus" and not self.busy:
                self.focus, _, row = value.partition(",")
                self.row = int(row.partition(",")[0]) if row else self.row
            elif name == "SetProperty":
                self.player.setProperty(*value.split(",")[:2])
            elif name == "Action":
                self.played.append((self.focus, self.row))
                self.busy = self.looks_up
        self.shown.append((self.focus, bool(self.player.getProperty("lm.starting"))))
        return False


@pytest.fixture
def screen(music_area, monkeypatch):
    area, player = music_area

    def wait_for(ready, steps=80):
        return any(ready() or screen.picture() for _ in range(steps))
    screen = Screen(area, player, "601")
    monkeypatch.setattr(area, "label", screen.label)
    monkeypatch.setattr(area.kodi, "wait_for", wait_for)
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=screen.picture))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "System.HasActiveModalDialog" and screen.busy > 0)
    monkeypatch.setattr(area.xbmc, "executebuiltin", screen.builtin)
    return screen


def test_ok_on_a_song_of_the_queue_leaves_kodi_free_to_ask_the_add_on_of_the_song(screen, monkeypatch):
    monkeypatch.setattr(screen.area, "music_plays", lambda: True)
    screen.focus = "50"
    screen.area.select_queue_row()
    assert screen.told == ["Action(Select)"]


@pytest.mark.parametrize("button", ["601", "51"])
@pytest.mark.parametrize("looks_up", [0, 1, 40, 900])
def test_play_presses_the_row_and_the_focus_comes_back_however_long_the_add_on_takes(screen, button, looks_up):
    screen.focus, screen.looks_up = button, looks_up
    screen.area.press_row(3, button)
    assert screen.played == [("51", 3)] and screen.focus == button
    assert all(starting for focus, starting in screen.shown if focus != button), "the row shows no focus on the way"
    assert not screen.player.getProperty("lm.starting")


def test_play_gives_up_on_an_add_on_that_never_answers(screen):
    screen.looks_up = 10 ** 6
    screen.area.press_row(3, "601")
    assert not screen.player.getProperty("lm.starting") and screen.pictures < 5000


def later(kodi, monkeypatch, does=lambda command: None):
    """Kodi does what it was told at its next picture."""
    def told(command, wait=False):
        assert not wait, f"{command} keeps Python's lock"
        kodi.later.append((kodi.now, lambda: (kodi.builtin(command), does(command))))
    monkeypatch.setattr(sys.modules["xbmc"], "executebuiltin", told)


def test_the_panel_is_gone_before_the_button_that_stood_on_it_is_forgotten(kodi, monkeypatch):
    prompt = kodi.module("prompt")
    kodi.windows = {"fullscreenvideo", "videoosd", "1132"}
    prompt.put("", "next")
    prompt.put(".film", "the film before")
    forget, seen = kodi.clearProperty, []
    monkeypatch.setattr(kodi, "clearProperty", lambda name: (seen.append("videoosd" in kodi.windows) if name == "lm.prompt" else None, forget(name)))
    later(kodi, monkeypatch)
    prompt.film_gone()
    assert seen == [False] and kodi.windows == {"fullscreenvideo"}


def test_the_button_has_gone_when_the_call_that_puts_it_away_is_over(kodi, monkeypatch):
    kodi.windows = {"fullscreenvideo", "1132"}
    later(kodi, monkeypatch)
    kodi.module("prompt").close(at_once=True)
    assert kodi.windows == {"fullscreenvideo"} and kodi.done == ["Dialog.Close(1132,true)"]


def test_the_cover_stands_until_home_has_opened(kodi, monkeypatch):
    on_the_page(kodi)
    later(kodi, monkeypatch)
    kodi.call("next_home")
    assert kodi.covers[1:] == [("closes", True), ("Home", True)] and not kodi.getProperty("lm.next.ready")


def test_what_opens_after_the_page_finds_it_gone(kodi, monkeypatch):
    """A page of the library notes where the focus is, for the way back."""
    on_the_page(kodi)
    later(kodi, monkeypatch)
    there = []
    kodi.module("next_episode").leave(lambda: there.append("1133" in kodi.windows))
    assert there == [False]


def test_the_panel_tells_what_the_press_has_made_of_the_card(kodi, monkeypatch):
    panel, setting, told = kodi.module("area_player"), "Skin.HasSetting(playback_info)", []

    def turn(command):
        if command == "Skin.ToggleSetting(playback_info)":
            kodi.stored = [] if kodi.stored else ["playback_info"]
    later(kodi, monkeypatch, turn)
    monkeypatch.setattr(panel, "show", lambda *_: told.append(kodi.sees(setting)))
    panel.toggle_setting("info")
    panel.toggle_setting("info")
    assert told == [True, False]


class Skin:
    """The settings of the skin change at the next picture."""

    def __init__(self, change, xbmc):
        self.change, self.told, self.sent = change, [], []
        xbmc.executebuiltin = self.builtin
        xbmc.Monitor = lambda: SimpleNamespace(waitForAbort=self.picture)

    def builtin(self, command, wait=False):
        assert not wait, f"{command} keeps Python's lock"
        self.told.append(command)
        self.sent.append(command)

    def picture(self, _=0):
        while self.told:
            self.change(self.told.pop(0))
        return False


@pytest.fixture
def skin(settings, monkeypatch):
    area, _, builtin, *_ = settings
    skin = Skin(builtin.side_effect, area.xbmc)
    monkeypatch.setattr(area.own_keys.kodi, "xbmc", area.xbmc)
    return area, skin


def test_a_choice_of_the_keys_is_in_the_settings_when_the_next_one_may_come(skin):
    """The service lays the keys by what the settings hold, and would take the new file for an old one."""
    area, _ = skin
    assert area.own_keys.change(ok_menu=True, player_arrows="volume")
    now = area.own_keys.choices()
    assert now["ok_menu"] and now["player_arrows"] == "volume"


def test_reset_all_forgets_only_the_buttons_that_were_set(skin):
    area, kodi = skin
    area.rebind("mute_toggle")
    kodi.picture()
    names = {command[len("Skin.SetString("):].partition(",")[0] for command in kodi.sent if command.startswith("Skin.SetString(key_")}
    kodi.sent.clear()
    area.keys_reset()
    kodi.picture()
    assert names and {command for command in kodi.sent if command.startswith("Skin.")} == {f"Skin.Reset({name})" for name in names}
    assert not any(area.skin_string(name) for name in names)


def test_the_next_writing_of_the_tree_finds_the_selection_on_its_row(tree):
    opened_tree(tree)
    tree.at, told = 1, []

    def builtin(command, wait=False):
        assert not wait, f"{command} keeps Python's lock"
        told.append(command)

    def picture(_):
        while told:
            tree.builtin(told.pop(0))
        return False
    tree.area.xbmc.executebuiltin = builtin
    tree.area.xbmc.Monitor = lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=picture)
    tree.show(["Rock", "/music/Rock/", "", ""], ["Jazz", "/music/Jazz/", "", ""])
    assert tree.at == 0 and not told


@pytest.mark.parametrize("shown_first", ["sources://music/", "/music/Rock/"])
def test_files_gives_the_focus_to_the_list_once_the_folder_is_open(shown_first):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_shared
        xbmc, folder, focused = area_shared.xbmc, [shown_first], []

        def change(command):
            if command.startswith("Container.Update("):
                folder[:] = [command[len("Container.Update("):].partition(",")[0]]
        kodi = Skin(change, xbmc)
        xbmc.getCondVisibility.side_effect = lambda condition: condition == "Window.IsActive(Music)"
        xbmc.getInfoLabel.side_effect = lambda name: folder[0] if name == "Container.FolderPath" else ""
        area_shared.xbmcgui.Dialog.return_value.select.return_value = 1
        builtin = xbmc.executebuiltin
        xbmc.executebuiltin = lambda command, wait=False: (builtin(command, wait), focused.append(folder[0]) if command == "SetFocus(52)" else None)
        area_shared.files()
        kodi.picture()
        assert focused == ["sources://music/"]


@pytest.mark.parametrize("back_to", ["another window", "the folder above"])
def test_the_page_of_a_show_opens_after_kodi_has_gone_back_from_its_own_list(area, monkeypatch, back_to):
    """The folder above may be the list of an add-on, which needs Python to load."""
    address, opened = "videodb://tvshows/titles/5/", []
    window = {"path": address, "videos": True}

    def change(command):
        window.update({"path": "", "videos": False} if back_to == "another window" else {"path": "plugin://plugin.video.sample/"})
    Skin(change, area.xbmc)
    area.xbmc.getInfoLabel = lambda name: window["path"]
    area.xbmc.getCondVisibility = lambda condition: condition == "Window.IsActive(videos)" and window["videos"]
    monkeypatch.setattr(area.kodi, "xbmc", area.xbmc)
    monkeypatch.setattr(area, "open_page", lambda kind, ident: opened.append((kind, ident, window["path"])))
    area.instead(address)
    assert opened == [("tvshow", "5", window["path"])] and window["path"] != address


@pytest.fixture
def stations(screen, monkeypatch):
    """The page of the stations as a grid. The skin wants the list."""
    area, view = screen.area, {"now": 50}
    labels = {"Skin.String(radio_sort)": "name", "Container.SortMethod": "551", "Container(51).NumItems": "3", "Container(50).NumItems": "3", "Container(50).CurrentItem": "2"}
    true = {"Window.IsActive(radiochannels)", "Skin.HasSetting(radio_list)"}
    done = []

    def change(command):
        done.append(command)
        if command.startswith("Container.SetViewMode("):
            view["now"] = int(command[len("Container.SetViewMode("):-1])
    kodi = Skin(change, area.xbmc)
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in true or condition == "Control.IsVisible(51)" and view["now"] == 51)
    monkeypatch.setattr(area.xbmc, "getLocalizedString", str, raising=False)
    return area, view, kodi, done


def test_the_stations_are_sorted_in_the_view_that_the_skin_wants(stations):
    area, view, _, _ = stations
    area.radio_sort_apply()
    assert view["now"] == 51


def test_another_view_of_the_stations_keeps_the_station(stations):
    area, _, kodi, done = stations
    area.radio_view("51")
    kodi.picture()
    assert done == ["Container.SetViewMode(51)", "Skin.SetBool(radio_list)", "SetFocus(51,1,absolute)"]


def test_the_visualisation_is_hidden_before_it_is_shown_again(screen, monkeypatch):
    area, seen = screen.area, {"now": True}
    done = []

    def change(command):
        done.append(command)
        seen["now"] = "SetVisible" in command
        assert not kodi.told, "both in one picture would leave the old one on the screen"
    kodi = Skin(change, area.xbmc)
    monkeypatch.setattr(area, "dialog_seen", lambda: False)
    monkeypatch.setattr(area.kodi, "save_kodi", lambda: None, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == f"Control.IsVisible({area.VISUAL_CONTROL})" and seen["now"])
    area.draw_visual("visualization.sample")
    kodi.picture()
    assert done == [f"Control.SetHidden({area.VISUAL_CONTROL})", f"Control.SetVisible({area.VISUAL_CONTROL})"]
