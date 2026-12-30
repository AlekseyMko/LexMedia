"""The look of the side menu in which a section opens by itself while the focus rests on its icon: the skin tells the helper of each step, the helper opens, and the window that
comes begins in its menu."""
import importlib
import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from test_kodi_skin_next_episode import window
from test_side_menu import Menu, drawn, full, name_of, with_the_menu

SECTIONS = {"Home.xml": "home", "Custom_1140_LexMediaLibrary.xml": "1140", "Custom_1141_LexMediaPage.xml": "1141", "MyMusicNav.xml": "music", "MyPVRChannels.xml": "radiochannels", "MyPVRGuide.xml": "tvguide",
            "Custom_1171_LexMediaLiveTv.xml": "1171", "MyFavourites.xml": "favouritesbrowser"}
STEP, CAME = "NotifyAll(script.lexmedia,menu_step)", "NotifyAll(script.lexmedia,menu_step|came)"
WAITS = ("search", "files", "settings", "power")


def walk(built, file="Home.xml", active="home", look="itself", **more):
    return Menu(built, full(), file, active, look=look, **{"lm_listening": "1", **more})


def act(menu, tag):
    menu.run([(way.get("condition"), way.text) for way in menu.root.findall(tag)])
    return menu


@pytest.mark.parametrize("look, told", [("itself", [STEP]), ("icons", []), ("", [])])
def test_each_step_of_a_key_is_told_to_the_helper_and_the_pointer_tells_nothing(skin_built, look, told):
    menu = walk(skin_built, look=look)
    menu.focus(9009)
    for way, end in (("ondown", "power"), ("onup", "home")):
        while menu.entry() != end:
            menu.done = []
            menu.key(way)
            assert sorted({*menu.done}) == told, (menu.entry(), way)
    menu.done = []
    for number in menu.rows().values():
        menu.point(number)
    assert menu.done == []


def test_an_editor_with_a_change_opens_nothing_by_itself(skin_built):
    for dirty, told in (("1", []), ("", [STEP])):
        menu = walk(skin_built, "Custom_1144_LexMediaEdit.xml", "1144", lm_ed_dirty=dirty)
        menu.focus(9022)
        assert menu.key("ondown").done == told


def test_right_goes_into_the_section_of_the_icon_and_from_what_waits_for_ok_back_to_the_page(skin_built):
    for entry in walk(skin_built).rows():
        menu = walk(skin_built)
        menu.focus(menu.rows()[entry])
        menu.key("onright")
        opens = entry not in ("home", *WAITS)
        assert [text.replace("\ufdd0", "|") for text in menu.done] == ([f"NotifyAll(script.lexmedia,menu_enter|{entry})"] if opens else []), entry
        assert menu.at.startswith("90") == opens, entry
        menu = walk(skin_built)
        assert ([text.replace("\ufdd0", "|") for text in menu.ok(entry)] == [f"NotifyAll(script.lexmedia,menu_enter|{entry})"]) == opens, entry


def test_without_the_helper_ok_opens_as_ever(skin_built):
    menus = [walk(skin_built, look=look, lm_listening="") for look in ("itself", "icons")]
    for entry in menus[0].rows():
        assert menus[0].ok(entry) == menus[1].ok(entry), entry


def test_the_name_goes_once_the_page_says_it(skin_built):
    menu = walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", library="own1")
    menu.focus(9009)
    assert menu.entry() == "own1" and drawn(menu)[0] == []
    menu.key("ondown")
    assert drawn(menu)[0] == [name_of(menu.entry(), full())]
    menu = walk(skin_built, "Custom_1107_SearchDialog.xml", "1107")
    menu.focus(menu.rows()["search"])
    assert drawn(menu)[0] == [name_of("search", full())], "what waits for OK keeps it"


@pytest.mark.parametrize("file, active", SECTIONS.items())
def test_the_window_that_comes_begins_in_its_menu_where_the_keys_have_led(skin_built, file, active):
    left = walk(skin_built, **{"lm_menu_stays": "1", "lm_menu_last": "x"})
    left.focus(9024)
    act(left, "onunload")
    came = walk(skin_built, file, active)
    came.properties.update(left.properties)
    came.focus(came.root.findtext("defaultcontrol"))
    act(came, "onload")
    assert (came.at, came.properties["lm.menu"], came.done.count(CAME)) == ("9024", "open", 1)
    assert "lm.menu.stays" not in came.properties
    came.key("ondown")
    came.focus(came.root.findtext("defaultcontrol"))  # Kodi does this once more when a list of the helper has been read
    if file != "MyMusicNav.xml":
        return
    assert came.at == "9025"
    came.key("onright")
    came.properties["lm.menu.at"] = "9025"  # Kodi writes it down once more after the key
    came.focus(came.root.findtext("defaultcontrol"))
    assert not came.at.startswith("90")


@pytest.mark.parametrize("file, active", SECTIONS.items())
def test_ok_and_any_other_way_in_begins_on_the_page(skin_built, file, active):
    left = act(walk(skin_built, "MyPVRChannels.xml", "radiochannels", lm_menu_at="9023"), "onunload")
    came = walk(skin_built, file, active)
    came.properties.update(left.properties)
    came.focus(9023)  # Kodi gives a window what had its focus last
    assert "lm.menu" not in came.properties
    act(came, "onload")
    assert CAME not in came.done and "lm.menu.at" not in came.properties
    menu = walk(skin_built, lm_menu_stays="1", lm_menu_at="9024")
    menu.focus(9024)
    menu.click()
    assert not {"lm.menu.stays", "lm.menu.at"} & {*menu.properties}


def test_every_window_with_the_menu_takes_part(skin_built):
    for file in with_the_menu(skin_built):
        assert "LM_MenuGoesAlong" in (skin_built / "xml" / file).read_text(encoding="utf-8"), file


@pytest.mark.parametrize("way, passed", [("onup", "Up"), ("ondown", "Down"), ("onright", "Right"), ("onclick", "Right")])
def test_a_key_goes_on_to_the_menu_while_kodi_is_busy(skin_built, way, passed):
    """Kodi shows its dialog over any window, not only over one that reads a list."""
    button = window(skin_built, "DialogBusy.xml").find(".//control[@id='9900']")
    ways = {action.get("condition"): action.text for action in button.findall(way)}
    for name in [*SECTIONS.values(), "settings", *(file[7:11] for file in with_the_menu(skin_built) if file.startswith("Custom_"))]:
        assert ways[f"Window.IsActive({name}) + String.IsEqual(Window(home).Property(lm.menu),open)"] == f"Action({passed},{name})"


# --- the helper


class Kodi:
    """A Kodi whose side menu has the focus on an entry. holds: conditions that are true besides."""

    def __init__(self, monkeypatch):
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, MagicMock())
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            monkeypatch.delitem(sys.modules, name)
        self.shared = shared = importlib.import_module("lexmedia.area_shared")
        self.at, self.section, self.properties, self.opened, self.holds, self.during = "9022", "", {}, [], {"ControlGroup(9000).HasFocus"}, lambda: None
        home = SimpleNamespace(getProperty=lambda name: self.properties.get(name, ""), setProperty=self.properties.__setitem__, clearProperty=lambda name: self.properties.pop(name, None))
        monkeypatch.setattr(shared.kodi, "home", lambda: home)
        monkeypatch.setattr(shared, "xbmc", SimpleNamespace(sleep=lambda _: self.during(), getCondVisibility=self.true, executebuiltin=self.opened.append,
                                                            getInfoLabel=lambda name: self.at if name == "System.CurrentControlID" else {"Skin.String(entry_2)": "own1", "Skin.String(entry_3)": "files", "Skin.String(entry_4)": "radio"}[name]))
        monkeypatch.setattr(shared.kodi, "in_menu", lambda: self.true("ControlGroup(9000).HasFocus"))
        monkeypatch.setattr(shared.kodi, "wait_for", lambda ready, *_: ready())
        monkeypatch.setattr(shared.kodi, "run", self.run)
        monkeypatch.setattr(shared.area_library, "open_library", lambda name: self.open(name))
        monkeypatch.setitem(shared.OPENS_ITSELF, "radio", lambda: self.open("radio"))
        monkeypatch.setattr(shared, "MENU_OPENS", threading.Lock())

    def true(self, condition):
        return condition in self.holds or condition == f"Control.IsVisible({int(self.at) + 200})" and self.section == self.at

    def open(self, name):
        self.opened.append((name, self.properties.get("lm.menu.stays", "")))
        self.section = self.at

    def run(self, command, *_):
        self.properties.pop(command[len("ClearProperty("):-len(",home)")], None)


@pytest.fixture
def helper(monkeypatch):
    return Kodi(monkeypatch)


def test_a_section_opens_once_and_the_focus_stays(helper):
    helper.shared.menu_step()
    assert helper.opened == [("own1", "1")] and "lm.menu.stays" not in helper.properties
    helper.shared.menu_step()
    assert len(helper.opened) == 1, "it is on the screen"


def test_what_was_only_passed_does_not_open(helper):
    def on():
        helper.during, helper.at = lambda: None, "9024"
        helper.shared.menu_step()
    helper.during = on
    helper.shared.menu_step()
    assert helper.opened == [("radio", "1")]


def test_a_step_leaves_it_to_the_one_after(helper):
    helper.during = lambda: setattr(helper.shared, "MENU_STEP", object())
    helper.shared.menu_step()
    assert helper.opened == []


def test_a_key_that_the_helper_has_not_heard_of_yet_is_no_rest(helper):
    steps = iter(["9022", "9024", "9024", "9024"])
    helper.during = lambda: setattr(helper, "at", next(steps))
    helper.shared.menu_step()
    assert helper.opened == [("radio", "1")]


@pytest.mark.parametrize("at, holds", [("9023", ()), ("9006", ()), ("9010", ()), ("9022", ("System.HasActiveModalDialog",))])
def test_what_waits_for_ok_and_a_page_that_asks_open_nothing(helper, at, holds):
    helper.at = at
    helper.holds.update(holds)
    helper.shared.menu_step()
    assert helper.opened == [] and helper.properties == {}


def test_a_focus_that_has_left_the_menu_opens_nothing(helper):
    helper.during = helper.holds.clear
    helper.shared.menu_step()
    assert helper.opened == []


def test_right_opens_at_once_and_leaves_the_menu(helper):
    helper.shared.menu_enter("own1")
    assert helper.opened == [("own1", "")]
    helper.shared.menu_enter("own1")
    assert helper.opened[1:] == ["Action(Right)"], "it had opened by itself in the same moment"
