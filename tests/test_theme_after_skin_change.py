import json
import sys
from itertools import count
from pathlib import Path
from threading import Thread
from unittest.mock import Mock

import pytest

LEXMEDIA, ESTUARY = "skin.lexmedia", "skin.estuary"
THEMES = [("forest", "forest"), ("system", "dark"), ("custom", "custom")]
QUESTION = "Window.IsActive(yesnodialog)"


class Kodi:
    """How Kodi 21.3 changes a skin: the setting and the colours at once, the load and the question later on its own thread, behind what is queued there."""

    def __init__(self, theme, colours):
        self.skin = self.loaded = LEXMEDIA
        self.theme = theme
        self.colours = self.saved_colours = colours
        self.asking = self.stopped = self.reloaded_under_question = False
        self.queue = []
        self.notify = Mock()

    def work(self):
        """Kodi's own thread goes through its queue; what a notification makes the helper queue waits for the next time."""
        queued, self.queue = self.queue, []
        for run in queued:
            run()

    def change_skin(self, skin):
        self.skin, self.colours = skin, "SKINDEFAULT"
        self.queue.append(self.load_skin)

    def load_skin(self):
        self.loaded, self.asking = self.skin, True

    def leave(self):
        self.change_skin(ESTUARY)

    def come_back(self):
        self.change_skin(LEXMEDIA)

    def confirm(self):
        self.work()
        self.asking = False

    def pick(self, colours):
        self.colours = colours

    def quit(self):
        self.saved_colours, self.stopped = self.colours, True
        self.queue.clear()

    def start_again(self):
        self.colours, self.loaded = self.saved_colours, self.skin
        self.stopped = self.asking = False
        self.queue.clear()

    def set_theme(self, theme):
        if self.loaded == LEXMEDIA:
            self.theme = theme
        self.saved_colours = self.colours

    def info_label(self, name):
        return self.theme if name == "Skin.String(k_theme)" and self.loaded == LEXMEDIA else ""

    def builtin(self, text, *_):
        name, _, arguments = text.rstrip(")").partition("(")
        first, _, value = arguments.partition(",")
        if self.stopped:
            return
        if name == "Skin.SetString" and first == "k_theme":
            self.queue.append(lambda: self.set_theme(value))
        elif name == "NotifyAll":
            self.queue.append(lambda: self.notify(first, f"Other.{value}", "null"))

    def json_rpc(self, text):
        request = json.loads(text)
        if isinstance(request, list):  # one setting of the skin is asked in a batch, and this Kodi tells none
            return json.dumps([{"id": one["id"], "error": {"code": -32602, "message": "Invalid params."}} for one in request])
        result = {}
        if request["method"] == "Settings.GetSettingValue":
            result = {"value": self.colours}
        elif request["method"] == "Settings.SetSettingValue":
            self.colours = request["params"]["value"]
            self.reloaded_under_question |= self.asking
        return json.dumps({"id": 1, "result": result})


@pytest.fixture
def helper(monkeypatch, tmp_path):
    """Runs the service from its start to its end: every step happens in Kodi just before the service looks."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    (tmp_path / "custom_theme.json").write_text(json.dumps(dict.fromkeys(
        ("background", "surface", "outline", "text", "textMuted", "accent"), "FF101010")))

    def run(kodi, *steps):
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            monkeypatch.delitem(sys.modules, name)
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc = sys.modules["xbmc"]
        ahead = iter(steps)

        class Monitor:
            def __init__(self):
                if hasattr(self, "onNotification"):  # the service, not one that only waits
                    kodi.notify = self.onNotification

            def waitForAbort(self, _):
                step = next(ahead, None)
                if step is None:
                    return True
                step()
                return False

        xbmc.Monitor = Monitor
        xbmc.getSkinDir = lambda: kodi.skin
        xbmc.getInfoLabel = kodi.info_label
        xbmc.getCondVisibility = lambda condition: condition == QUESTION and kodi.asking
        xbmc.executebuiltin = kodi.builtin
        xbmc.executeJSONRPC = lambda text: kodi.json_rpc(text)
        sys.modules["xbmcgui"].WindowXMLDialog = object
        sys.modules["xbmcgui"].Window = lambda _: Mock(getProperty=lambda _: "1")  # it has run before
        sys.modules["xbmcvfs"].translatePath = lambda _: str(tmp_path)
        from lexmedia import area_home, area_settings, listener

        monkeypatch.setitem(area_home.COMMANDS, "libraries", lambda *_: None)  # test_library_list has it
        monkeypatch.setattr(area_settings, "desktop_theme", lambda: "dark")
        monkeypatch.setattr(listener, "time", Mock(monotonic=count().__next__))
        commands = {**area_settings.COMMANDS, "start": area_settings.theme_at_start, "refresh": lambda: None, "libraries": lambda: None, "key_offer": lambda: run.asked.append(area_settings.theme_pending().exists())}
        monkeypatch.setattr(listener.Listener, "start", lambda _, arguments: commands[arguments[0]]())
        run.settings, run.keys, run.asked = area_settings, Mock(), []
        monkeypatch.setattr(listener.own_keys, "Keys", lambda: run.keys)
        listener.serve()
        kodi.notify = Mock()

    run.open_settings = lambda: run.settings.sync_theme()
    return run


def test_the_question_about_the_keys_waits_until_the_theme_is_back(helper):
    """A change of the theme loads the skin anew, which would take the question away."""
    kodi = Kodi(*THEMES[0])
    helper(kodi, *round_trip(kodi))
    assert helper.asked and not any(helper.asked)


def test_the_tick_is_on_the_last_of_two_themes_chosen_at_once(helper):
    """Kodi keeps the name of a theme a moment after its colours. Compared with the old name, going back looked like no change."""
    kodi = Kodi("forest", "forest")
    helper(kodi, lambda: helper.settings.theme("plum"), lambda: helper.settings.theme("forest"), kodi.work)
    assert_kept(kodi, "forest", "forest")


def test_an_own_colour_set_right_after_a_theme_was_chosen_has_the_tick(helper):
    kodi = Kodi("custom", "custom")
    helper(kodi, lambda: helper.settings.theme("forest"), lambda: helper.settings.apply_custom(helper.settings.saved_six()), kodi.work)
    assert_kept(kodi, "custom", "custom")


@pytest.mark.parametrize("before", ["forest", "dark"])
def test_the_settings_page_does_not_take_system_for_dark_before_kodi_has_its_name(helper, before):
    kodi = Kodi(before, before)
    helper(kodi, lambda: helper.settings.theme("system"), helper.open_settings, kodi.work, helper.open_settings, kodi.work)
    assert_kept(kodi, "system", "dark")


def test_a_theme_chosen_in_kodis_own_settings_gets_the_tick(helper):
    kodi = Kodi("forest", "forest")
    helper(kodi, lambda: helper.settings.theme("system"), kodi.work, lambda: kodi.pick("plum"), helper.open_settings, kodi.work)
    assert_kept(kodi, "plum", "plum")


def test_a_theme_chosen_while_another_one_is_written_comes_after_it(helper, monkeypatch):
    kodi, second = Kodi("forest", "forest"), []

    def first():
        write = helper.settings.write_kodi

        def interrupted(*given):
            write(*given)
            if not second:
                second.append(Thread(target=helper.settings.theme, args=("nord",)))
                second[0].start()
                second[0].join(0.2)

        monkeypatch.setattr(helper.settings, "write_kodi", interrupted)
        helper.settings.theme("plum")
        second[0].join(5)

    helper(kodi, first, kodi.work)
    assert_kept(kodi, "nord", "nord")


def round_trip(kodi):
    return [kodi.leave, kodi.work, kodi.confirm, kodi.work, kodi.come_back, kodi.work, kodi.confirm, kodi.work, kodi.work, kodi.work]


def settings_page(kodi, helper):
    return [kodi.work, kodi.work, kodi.work, helper.open_settings, kodi.work]


def assert_kept(kodi, theme, colours):
    assert (kodi.theme, kodi.colours) == (theme, colours)
    assert not kodi.reloaded_under_question


@pytest.mark.parametrize("theme,colours", THEMES)
def test_return_noticed_before_the_skin_is_loaded_keeps_the_choice(helper, theme, colours):
    kodi = Kodi(theme, colours)
    helper(kodi, *round_trip(kodi), *settings_page(kodi, helper))
    assert_kept(kodi, theme, colours)


@pytest.mark.parametrize("missed", [0, 1])
@pytest.mark.parametrize("cut", range(11))
@pytest.mark.parametrize("theme,colours", THEMES)
def test_helper_restart_at_any_step_keeps_the_choice(helper, theme, colours, cut, missed):
    kodi = Kodi(theme, colours)
    steps = round_trip(kodi)
    helper(kodi, *steps[:cut])
    for step in steps[cut:cut + missed]:
        step()
    helper(kodi, *steps[cut + missed:], kodi.confirm, *settings_page(kodi, helper))
    assert_kept(kodi, theme, colours)


@pytest.mark.parametrize("cut", range(11))
@pytest.mark.parametrize("theme,colours", THEMES)
def test_kodi_restart_at_any_step_keeps_the_choice(helper, theme, colours, cut):
    kodi = Kodi(theme, colours)
    helper(kodi, *round_trip(kodi)[:cut], kodi.quit)
    kodi.start_again()
    helper(kodi, kodi.work)
    if kodi.skin == ESTUARY:
        helper(kodi, *round_trip(kodi)[4:])
    helper(kodi, *settings_page(kodi, helper))
    assert_kept(kodi, theme, colours)


@pytest.mark.parametrize("theme,colours", THEMES)
def test_power_cut_after_the_theme_is_back_keeps_the_choice(helper, theme, colours):
    kodi = Kodi(theme, colours)
    helper(kodi, *round_trip(kodi)[:6])
    kodi.confirm()
    kodi.quit()
    kodi.start_again()
    helper(kodi, kodi.work, kodi.work, kodi.work)
    assert_kept(kodi, theme, colours)
    kodi.start_again()
    helper(kodi, *settings_page(kodi, helper))
    assert_kept(kodi, theme, colours)


@pytest.mark.parametrize("theme,colours", THEMES)
def test_kodi_quitting_during_the_restore_keeps_the_choice(helper, theme, colours):
    kodi = Kodi(theme, colours)
    answer = kodi.json_rpc

    def quit_before_the_colours_are_written(text):
        if "SetSettingValue" in text and not kodi.stopped:
            kodi.quit()
        return answer(text)

    kodi.json_rpc = quit_before_the_colours_are_written
    helper(kodi, *round_trip(kodi))
    kodi.json_rpc = answer
    kodi.start_again()
    helper(kodi, *settings_page(kodi, helper))
    assert_kept(kodi, theme, colours)


def test_leaving_again_before_the_theme_is_saved_keeps_the_choice(helper):
    kodi = Kodi("forest", "forest")
    helper(kodi, *round_trip(kodi)[:8], *round_trip(kodi), *settings_page(kodi, helper))
    assert_kept(kodi, "forest", "forest")


def test_settings_opened_under_the_question_wait_for_the_answer(helper):
    kodi = Kodi("forest", "forest")
    helper(kodi, *round_trip(kodi)[:6], helper.open_settings, kodi.work)
    assert_kept(kodi, "forest", "SKINDEFAULT")
    helper(kodi, kodi.confirm, *settings_page(kodi, helper))
    assert_kept(kodi, "forest", "forest")


@pytest.mark.parametrize("picked,theme", [("paper", "paper"), ("SKINDEFAULT", "oled")])
@pytest.mark.parametrize("restart", [False, True])
def test_colours_picked_in_kodi_win_after_a_return(helper, picked, theme, restart):
    kodi = Kodi("forest", "forest")
    steps = [*round_trip(kodi), lambda: kodi.pick(picked)]
    if restart:
        helper(kodi, *steps)
        steps = []
    helper(kodi, *steps, *settings_page(kodi, helper))
    assert_kept(kodi, theme, picked)


def test_chosen_oled_stays_oled(helper):
    kodi = Kodi("oled", "SKINDEFAULT")
    helper(kodi, *round_trip(kodi))
    helper(kodi, *settings_page(kodi, helper))
    assert_kept(kodi, "oled", "SKINDEFAULT")



def test_the_service_looks_after_the_keys_and_takes_them_away_at_its_end(helper):
    kodi = Kodi("forest", "forest")
    helper(kodi, lambda: None, lambda: None)
    calls = [call[0] for call in helper.keys.mock_calls if call[0] in ("settle", "leave")]
    assert calls[:4] == ["settle"] * 3 + ["leave"] and "settle" not in calls[4:]


def test_the_keys_go_too_when_the_service_breaks(helper):
    with pytest.raises(ZeroDivisionError):
        helper(Kodi("forest", "forest"), lambda: 1 / 0)
    assert helper.keys.leave.called
