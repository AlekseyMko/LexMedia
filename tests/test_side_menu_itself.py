"""The look of the side menu in which a section opens by itself while the focus rests on its icon: the skin tells the helper of each step, the helper opens, and the window that
comes begins in its menu."""
import importlib
import sys
import threading
import xml.etree.ElementTree as ET
from random import Random
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from kodi_walk import Walk, decided
from test_kodi_skin_next_episode import window
from test_side_menu import CIRCLE, Menu, drawn, full, name_of, with_the_menu

SECTIONS = {"Home.xml": "home", "Custom_1140_LexMediaLibrary.xml": "1140", "Custom_1141_LexMediaPage.xml": "1141", "MyMusicNav.xml": "music", "MyPVRChannels.xml": "radiochannels", "MyPVRGuide.xml": "tvguide",
            "Custom_1171_LexMediaLiveTv.xml": "1171", "MyFavourites.xml": "favouritesbrowser"}
EACH_SECTION = pytest.mark.parametrize("file, active", SECTIONS.items())
OTHER_LOOKS = pytest.mark.parametrize("look", ["", "icons"], ids=["unfolds", "icons"])
STEP = "NotifyAll(script.lexmedia,menu_step)"
WAITS = ("search", "files", "settings", "power")


def walk(built, file="Home.xml", active="home", look="itself", facts=(), **more):
    return Menu(built, full(), file, active, look=look, facts=facts, **{"lm_listening": "1", **more})


def act(menu, tag):
    menu.run([(way.get("condition"), way.text) for way in menu.root.findall(tag)])
    return menu


def first_focus(menu):
    menu.focus(menu.root.findtext("defaultcontrol"))
    return menu


def lit(menu):
    """The entries with the filled circle, and those whose icon has the colour that goes on it."""
    rows = menu.rows()
    circles = [entry for entry, number in rows.items() if any((menu.value(one.findtext("texture", "")), menu.value(one.find("texture").get("colordiffuse"))) == (CIRCLE, "lm_focusFill")
                                                             for one in menu.one(int(number) + 100).iter("control") if one.get("type") == "image" and menu.shown(one))]
    return circles, [entry for entry, number in rows.items() if menu.variable(f"LM_MenuColour_{number}") == "lm_onFocusFill"]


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


@pytest.mark.parametrize("look, told", [("itself", [STEP]), ("icons", []), ("", [])])
def test_back_in_the_menu_of_home_is_a_step_too(skin_built, look, told):
    menu = walk(skin_built, look=look)
    menu.focus(9024)
    assert menu.key("onback").at == "9001" and menu.done == told
    playlist = walk(skin_built, "Custom_1143_LexMediaPlaylist.xml", "1143", look=look)
    playlist.focus(9009)
    assert (playlist.at, playlist.done) == ("9001", []), "a page that is no section keeps standing when the keys only come into its menu"


def test_an_editor_with_a_change_opens_nothing_by_itself(skin_built):
    for dirty, told in (("1", []), ("", [STEP])):
        menu = walk(skin_built, "Custom_1144_LexMediaEdit.xml", "1144", lm_ed_dirty=dirty)
        menu.focus(9022)
        assert menu.key("ondown").done == told


def test_right_and_ok_go_into_the_section_of_the_icon_and_right_on_what_waits_for_ok_back_to_the_page(skin_built):
    for entry, number in walk(skin_built).rows().items():
        opens = entry not in ("home", *WAITS)
        for press in ("onright", "ok"):
            menu = walk(skin_built)
            menu.focus(number)
            if press == "ok":
                menu.click()
            else:
                menu.key(press)
                assert menu.at.startswith("90") == opens, entry
            assert ([text.replace("\ufdd0", "|") for text in menu.done] == [f"NotifyAll(script.lexmedia,menu_enter|{number})"]) == opens, (entry, press)
            assert menu.properties["lm.menu.left"] == "1", "so that no later key takes its place"
            menu.focus(9009)
            assert "lm.menu.left" not in menu.properties, "a key is in the menu again"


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


@EACH_SECTION
def test_the_window_that_comes_begins_in_its_menu_where_the_keys_have_led(skin_built, file, active):
    left = walk(skin_built, **{"lm_menu_stays": "1", "lm_menu_last": "x"})
    left.focus(9024)
    act(left, "onunload")
    came = walk(skin_built, file, active)
    came.properties.update(left.properties)
    act(first_focus(came), "onload")
    assert (came.at, came.properties["lm.menu"]) == ("9024", "open")
    assert "lm.menu.stays" not in came.properties
    came.key("ondown")
    assert came.at == "9025" and came.properties["lm.menu.at"] == "9025"


@EACH_SECTION
@pytest.mark.parametrize("before", ["9030", "", "9010"], ids=["left in the menu", "left on the page", "left on power"])
def test_the_first_picture_lights_the_entry_where_the_keys_are(skin_built, file, active, before):
    """Kodi draws it with what held before the onload of the window, when the focus is still where the window was left."""
    came = walk(skin_built, file, active, library="movies", lm_menu_stays="1", lm_menu_at="9024")
    came.at = before or first_focus(came).at
    entry = came.entry("9024")
    assert lit(came) == ([entry], [entry])
    assert came.variable("LM_MenuColour_9010") == "lm_text"
    act(came, "onload")
    assert lit(came) == ([entry], [entry])


@pytest.mark.parametrize("asked, following, back", [("music", "home", True), ("home", "home", False), ("music", "music", False), ("", "home", False)])
def test_a_section_that_comes_after_back_has_led_to_home_leads_there_again(skin_built, asked, following, back):
    movies = walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", lm_menu_stays=asked, facts=(f"Window.Next({following})",))
    movies.focus(9022)
    home, music = walk(skin_built), walk(skin_built, "MyMusicNav.xml", "music")
    for left, came in ((movies, home), (home, music)):
        act(left, "onunload")
        came.properties.update({name: text for name, text in left.properties.items() if name.startswith("lm.")})
        act(came, "onload")
        assert ("NotifyAll(script.lexmedia,menu_back|home)" in [text.replace("\ufdd0", "|") for text in came.done]) == (back and came is music)


def test_music_keeps_the_keys_in_its_menu_when_its_list_has_been_read(skin_built):
    """Kodi gives the window its first focus once more then: to what had it as Music was left, or to the default control the first time."""
    left = act(first_focus(walk(skin_built, "MyMusicNav.xml", "music")), "onunload")
    assert left.at == "9011" and "lm.music.leaves" not in left.properties
    for last in ("9011", ""):
        came = act(walk(skin_built, "MyMusicNav.xml", "music", lm_menu_stays="1", lm_menu_at="9024"), "onload")
        came.key("ondown")
        came.at = "9011"
        assert lit(came) == ([came.entry("9025")], [came.entry("9025")]), "also in the picture in between"
        came.focus(last) if last else first_focus(came)
        assert came.at == "9025"
        came.key("onright")
        came.properties["lm.menu.at"] = "9025"  # Kodi writes it down once more after the key
        came.focus(last) if last else first_focus(came)
        assert not came.at.startswith("90")


def test_the_icon_stays_while_a_dialog_has_the_focus(skin_built):
    menu = walk(skin_built, "MyMusicNav.xml", "music", lm_menu="open", lm_menu_at="9024", facts=("System.HasActiveModalDialog",))
    assert lit(menu)[1] == [menu.entry("9024")]


def test_music_comes_back_to_what_had_the_focus_on_its_page(skin_built):
    for last in ("8001", "512"):
        left = walk(skin_built, "MyMusicNav.xml", "music")
        left.at = last
        act(left, "onunload")
        came = walk(skin_built, "MyMusicNav.xml", "music")
        came.properties.update(left.properties)
        texts = [way.text for way in came.numbered["9011"][0].findall("onfocus") if came.holds(way.get("condition"))]
        assert texts == ["SetFocus($INFO[Window(home).Property(lm.music.focus)])"] and came.properties["lm.music.focus"] == last


@OTHER_LOOKS
def test_the_other_looks_know_nothing_of_it(skin_built, look):
    music = first_focus(walk(skin_built, "MyMusicNav.xml", "music", look=look))
    page = music.at
    assert page and not page.startswith("90")
    assert not any(music.can_focus(one) for one in music.numbered["9011"] if one.get("type") == "button")
    act(music, "onunload")
    assert music.at == page and "lm.music.focus" not in music.properties
    for file in with_the_menu(skin_built):
        menu = walk(skin_built, file, look=look, facts=("Player.HasAudio",))
        for number in (*menu.rows().values(), "9010"):
            for way in ("ondown", "onup", "onright", "ok"):
                menu.focus(9009)
                menu.focus(number)
                menu.click() if way == "ok" else menu.key(way)
                assert not {"lm.menu.left", "lm.menu.at", "lm.menu.stays"} & {*menu.properties}, (file, number, way)
                assert not any("menu_" in text for text in menu.done), (file, number, way)
    busy = walk(skin_built, "MyMusicNav.xml", "music", look=look, lm_menu="open")
    assert [way.text for way in window(skin_built, "DialogBusy.xml").findall("onload") if busy.holds(way.get("condition"))] == []


@EACH_SECTION
def test_ok_and_any_other_way_in_begins_on_the_page(skin_built, file, active):
    for noted in ({"lm_menu_at": "9023"}, {"lm_menu_at": "9023", "lm_menu_stays": "1", "lm_menu_left": "1"}):
        left = walk(skin_built, "MyPVRChannels.xml", "radiochannels", **noted)
        left.focus(9023)
        act(left, "onunload")
        came = walk(skin_built, file, active)
        came.properties.update(left.properties)
        came.focus(9023)  # Kodi gives a window what had its focus last
        act(came, "onload")
        assert not {"lm.menu", "lm.menu.at", "lm.menu.stays"} & {*came.properties}


def test_every_window_with_the_menu_takes_part(skin_built):
    for file in with_the_menu(skin_built):
        assert "LM_MenuGoesAlong" in (skin_built / "xml" / file).read_text(encoding="utf-8"), file


@pytest.mark.parametrize("way, passed", [("onup", "Up"), ("ondown", "Down"), ("onright", "Right"), ("onclick", "Right")])
def test_a_key_goes_on_to_the_menu_while_kodi_is_busy(skin_built, way, passed):
    """Kodi shows its dialog over any window, not only over one that reads a list."""
    dialog, menu = window(skin_built, "DialogBusy.xml"), walk(skin_built, lm_menu="open")
    assert [one.text for one in dialog.findall("onload") if menu.holds(one.get("condition"))] == ["SetFocus(9900)"]
    for number in ("9900", "9901"):
        ways = {action.get("condition"): action.text for action in dialog.find(f".//control[@id='{number}']").findall(way)}
        for name in [*SECTIONS.values(), "settings", *(file[7:11] for file in with_the_menu(skin_built) if file.startswith("Custom_"))]:
            assert ways[f"Window.IsActive({name})"] == f"Action({passed},{name})"


@pytest.mark.parametrize("holds, given, seen", [
    ({"lm_menu_stays": "1"}, (), True), ({"lm_menu": "open"}, ("Window.IsVisible(busydialog)",), True), ({"lm_menu_stays": "1"}, ("Integer.IsGreater(Container(50).NumItems,0)",), False), ({"lm_menu": "open"}, (), False),
    ({"lm_menu": "open", "look": "icons"}, ("Window.IsVisible(busydialog)",), False), ({"lm_menu_stays": "1"}, ("Skin.HasSetting(music_tree)",), False)])
def test_empty_covers_stand_in_music_until_its_list_is_there(skin_built, holds, given, seen):
    """Not in a window that goes, which still has its list, nor in a library without albums."""
    albums = ("String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)", "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums)")
    music = walk(skin_built, "MyMusicNav.xml", "music", facts=(*albums, *given), **holds)
    covers = [group for group in music.one(5000).findall("control") if len(group.findall("control[@type='image']")) > 4]
    assert covers and any(music.shown(group) for group in covers) == seen


def test_back_does_not_end_the_reading_of_a_list(skin_built):
    """Kodi asks the dialog itself, which ends it, unless Back leads from the control with the focus to another one."""
    dialog = Walk(skin_built, "DialogBusy.xml")
    dialog.focus(9900)
    assert [dialog.key("onback").at for _ in range(3)] == ["9901", "9900", "9901"]
    assert {*dialog.done} == {"NotifyAll(script.lexmedia,menu_back)"}
    first = dialog.root.find("defaultcontrol")
    assert (first.text, first.get("always")) == ("0", "true"), "else Kodi gives the focus to 9901 again as the dialog opens the next time, and that would be Back"


def test_the_list_of_another_library_is_not_seen(skin_built):
    fades = [one.get("condition") for one in walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140").one(50).findall("animation") if one.get("end") == "0"]
    for anew, facts, hidden in (("1", ("Container(50).IsUpdating",), True), ("1", (), False), ("", ("Container(50).IsUpdating",), False)):
        assert any(walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", lm_library_anew=anew, facts=facts).holds(when) for when in fades) == hidden


# --- the helper


class Kodi:
    """A Kodi whose side menu has the focus on an entry. holds: conditions that are true besides. during: what happens while the helper waits."""

    def __init__(self, monkeypatch):
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, MagicMock())
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            monkeypatch.delitem(sys.modules, name)
        self.shared = shared = importlib.import_module("lexmedia.area_shared")
        self.at, self.section, self.in_menu, self.dialog, self.window = "9022", "", True, False, 10000
        self.properties, self.opened, self.holds, self.during = {"lm.menu": "open"}, [], set(), lambda: None
        home = SimpleNamespace(getProperty=lambda name: self.properties.get(name, ""), setProperty=self.properties.__setitem__, clearProperty=lambda name: self.properties.pop(name, None))
        monkeypatch.setattr(shared.kodi, "home", lambda: home)
        monkeypatch.setattr(shared, "xbmc", SimpleNamespace(sleep=lambda _: self.during(), getCondVisibility=self.true, executebuiltin=self.opened.append,
                                                            getInfoLabel=lambda name: self.at if name == "System.CurrentControlID" else {"Skin.String(entry_2)": "own1", "Skin.String(entry_3)": "files", "Skin.String(entry_4)": "radio"}[name]))
        monkeypatch.setattr(shared.kodi, "wait_for", lambda ready, *_: ready())
        monkeypatch.setattr(shared.kodi, "run", self.run)
        monkeypatch.setattr(shared.kodi, "menu_walks", lambda besides: self.true(besides) and self.properties.get("lm.menu") == "open" and not self.properties.get("lm.menu.left"))
        monkeypatch.setattr(shared, "xbmcgui", SimpleNamespace(getCurrentWindowId=lambda: self.window))
        monkeypatch.setattr(shared.area_library, "open_library", lambda name: self.open(name))
        monkeypatch.setitem(shared.OPENS_ITSELF, "radio", lambda: self.open("radio"))
        monkeypatch.setattr(shared, "MENU_OPENS", threading.Lock())

    def true(self, condition):
        if condition == "ControlGroup(9000).HasFocus + !System.HasActiveModalDialog":
            return self.in_menu and not self.dialog
        return condition in self.holds or condition == f"Control.IsVisible({int(self.at) + 200})" and self.section == self.at

    def open(self, name):
        self.opened.append((name, self.properties.get("lm.menu.at", ""), self.properties.get("lm.menu.stays", ""), self.properties.get("lm.menu.left", "")))
        self.section, self.in_menu, self.window = self.at, not self.properties.get("lm.menu.left"), self.window + 1

    def run(self, command, *_):
        self.properties.pop(command[len("ClearProperty("):-len(",home)")], None)


@pytest.fixture
def helper(monkeypatch):
    return Kodi(monkeypatch)


OWN, RADIO = ("own1", "9022", "own1", ""), ("radio", "9024", "radio", "")


def test_a_section_opens_once_and_the_focus_stays(helper):
    helper.properties["lm.menu.late"] = "1"
    helper.shared.menu_step()
    assert helper.opened == [OWN] and not {"lm.menu.stays", "lm.menu.late"} & {*helper.properties}
    helper.shared.menu_step()
    assert len(helper.opened) == 1, "it is on the screen"


def test_what_was_only_passed_does_not_open(helper):
    def on():
        helper.during, helper.at = lambda: None, "9024"
        helper.shared.menu_step()
    helper.during = on
    helper.shared.menu_step()
    assert helper.opened == [RADIO]


def test_a_step_leaves_it_to_the_one_after(helper):
    helper.during = lambda: setattr(helper.shared, "MENU_STEP", object())
    helper.shared.menu_step()
    assert helper.opened == []


def test_a_key_that_the_helper_has_not_heard_of_yet_is_no_rest(helper):
    steps = iter(["9022", "9024", "9024", "9024"])
    helper.during = lambda: setattr(helper, "at", next(steps))
    helper.shared.menu_step()
    assert helper.opened == [RADIO]


@pytest.mark.parametrize("at, dialog", [("9023", False), ("9006", False), ("9010", False), ("9009", False), ("9002", False), ("9022", True)])
def test_what_waits_for_ok_and_a_page_that_asks_open_nothing(helper, at, dialog):
    helper.at, helper.dialog = at, dialog
    helper.shared.menu_step()
    assert helper.opened == [] and helper.properties == {"lm.menu": "open"}


def test_back_waits_until_the_list_has_been_read(helper, monkeypatch):
    seen = iter([False, False, True, True, True, False])  # Kodi says of its dialog that it is there a picture late
    monkeypatch.setattr(helper.shared, "busy", lambda: next(seen, False))
    monkeypatch.setattr(helper.shared.kodi, "wait_for", lambda ready, *_: any(ready() for _ in range(9)))
    helper.shared.menu_back()
    assert next(seen, "gone") == "gone" and helper.opened == ["Action(Back)"]
    helper.shared.menu_back("home")
    assert helper.opened[1:] == ["ActivateWindow(Home)"]


def test_home_after_back_opens_nothing(helper):
    """It comes up with the focus on the entry where the keys have left it, before it gives it to the page."""
    helper.during = lambda: helper.properties.pop("lm.menu", None)
    helper.shared.menu_step()
    assert helper.opened == []


def test_a_section_that_back_has_left_at_once_is_not_opened_again(helper):
    """Home comes up with the focus on the entry where the keys have left it, and Kodi may still say there that they walk."""
    helper.window = 11140

    def back(name):
        helper.opened.append(name)
        helper.at, helper.window = "9024", 10000
    helper.shared.area_library.open_library = back
    helper.shared.menu_step()
    assert helper.opened == ["own1"]


def test_a_section_that_kodi_has_refused_is_asked_for_again(helper):
    helper.shared.area_library.open_library = lambda name: helper.opened.append(name) or setattr(helper.shared.area_library, "open_library", helper.open)
    helper.shared.menu_step()
    assert helper.opened == ["own1", OWN]


def test_a_focus_that_has_left_the_menu_opens_nothing(helper):
    helper.during = lambda: setattr(helper, "in_menu", False)
    helper.shared.menu_step()
    assert helper.opened == []


def test_right_opens_at_once_and_goes_into_the_page(helper):
    helper.shared.menu_enter("9022")
    assert helper.opened == [("own1", "", "own1", "1")] and not {"lm.menu.stays", "lm.menu.left"} & {*helper.properties}
    helper.in_menu = True
    helper.shared.menu_enter("9022")
    assert helper.opened[1:] == ["SetFocus(5000)"], "it had opened by itself in the same moment"


def test_a_key_after_right_does_not_take_its_place(helper):
    def right():
        helper.during = lambda: None
        helper.shared.menu_enter("9022")
    helper.during = right
    helper.shared.menu_step()
    assert helper.opened == [("own1", "", "own1", "1")], "nor does the step before it"
    helper.at = "9024"
    helper.shared.menu_step()
    assert len(helper.opened) == 1


def test_a_key_after_right_waits_until_the_section_of_that_is_open(helper, monkeypatch):
    """The helper may come to the later key first when the box has much to do. The skin has noted Right at once."""
    helper.properties["lm.menu.left"] = "1"

    def wait(ready, *_):
        if not ready() and helper.properties.get("lm.menu.left"):
            helper.shared.menu_enter("9022")
        return ready()
    monkeypatch.setattr(helper.shared.kodi, "wait_for", wait)
    helper.shared.menu_step()
    assert helper.opened == [("own1", "", "own1", "1")]


def test_a_key_after_a_right_that_came_to_nothing_walks_on(helper):
    helper.properties["lm.menu.left"] = "1"
    helper.shared.menu_step()
    assert helper.opened == [OWN]


def test_the_list_before_is_hidden_until_the_new_one_is_there(helper):
    seen = []
    helper.shared.area_library.open_library = lambda name: seen.append(helper.properties.get("lm.library.anew"))
    helper.shared.menu_enter("9022")
    assert seen == ["1"] and "lm.library.anew" not in helper.properties
    helper.shared.area_library.opened = lambda name: seen.append(helper.properties.get("lm.library.anew"))
    helper.holds.add("Window.IsActive(1140)")
    helper.shared.menu_enter("9022")
    assert seen == ["1", None], "in the same window the page before stays until then"


@pytest.mark.parametrize("stays, at_home, opened", [("1", False, "ReplaceWindow(Music,x,return)"), ("1", True, "ActivateWindow(Music,x,return)"), ("", False, "ActivateWindow(Music,x,return)")])
def test_sections_on_the_way_do_not_pile_up(helper, monkeypatch, stays, at_home, opened):
    done, kodi = [], helper.shared.kodi
    monkeypatch.setattr(kodi, "xbmc", SimpleNamespace(executebuiltin=done.append, getCondVisibility=lambda condition: at_home and condition == "Window.IsActive(home)"))
    helper.properties["lm.menu.stays"] = stays
    kodi.open_window("ActivateWindow(Music,x,return)")
    assert done == [opened]


# --- what a page does for its first focus


@pytest.fixture
def pages(helper, monkeypatch):
    """The pages of the helper with one Kodi under them. done: what it was asked for; helper.properties: those of Home."""
    done = []
    kodi = SimpleNamespace(executebuiltin=lambda command, *_: done.append(command), getCondVisibility=lambda _: False, getInfoLabel=lambda name: "",
                           sleep=lambda _: None)
    for area in (helper.shared.area_library, helper.shared.area_music, helper.shared.kodi):
        monkeypatch.setattr(area, "xbmc", kodi)
    return SimpleNamespace(done=done, library=helper.shared.area_library, music=helper.shared.area_music, properties=helper.properties)


@pytest.mark.parametrize("menu, given", [("open", []), ("", ["SetFocus(601)"])])
def test_the_first_focus_of_a_page_stays_out_of_the_menu(pages, monkeypatch, menu, given):
    pages.properties["lm.menu"] = menu
    monkeypatch.setattr(pages.library.kodi, "menu_walks", lambda: menu == "open")
    pages.music.focus_head("/a/", 601)
    assert pages.done == given
    pages.done.clear()
    monkeypatch.setattr(pages.library, "wait_for", lambda *_: True)
    monkeypatch.setattr(pages.library, "landing", lambda page, focus: 601)
    monkeypatch.setattr(pages.library, "page_is_open", lambda: True)
    pages.library.give_focus({"kind": "movie"}, None, lambda act, *told: act(*told))
    assert pages.done == given


@pytest.mark.parametrize("stays, left, given", [("1", "", False), ("1", "1", True), ("", "", True)])
def test_another_library_in_the_same_window_takes_the_focus_only_for_a_key_that_goes_into_it(pages, monkeypatch, stays, left, given):
    pages.properties.update({"lm.menu.stays": stays, "lm.menu.left": left})
    for name in ("enter_folder", "bring_tab", "fill_tab"):
        monkeypatch.setattr(pages.library, name, lambda: None)
    pages.library.opened("movies")
    assert ("SetFocus(301)" in pages.done) == given


def test_a_folder_of_music_that_kodi_brings_back_by_itself_is_not_opened_once_more(pages, monkeypatch):
    pages.properties["lm.left.music"] = "/music/a/b/"
    asked = []
    monkeypatch.setattr(pages.music, "music_roots", lambda: ["/music/"])
    monkeypatch.setattr(pages.music.music, "folder_chain", lambda path, roots: ["/music/", "/music/a/", path])
    monkeypatch.setattr(pages.music, "label", lambda name: "/music/a/b/")
    monkeypatch.setattr(pages.music, "wait_for", lambda ready, *_: asked.append(ready) or True)
    pages.music.restore("music")
    assert pages.done == ['ActivateWindow(Music,"plugin://script.lexmedia/albums",return)'] and len(asked) == 1


@pytest.mark.parametrize("timer, gives", [("lm_page", 3), ("lm_albums", 3), ("lm_tv_view", 1)])
def test_no_timer_takes_the_focus_out_of_the_menu(skin_built, timer, gives):
    """Whatever else holds."""
    random, ways = Random(8), [one.get("condition") for one in ET.parse(skin_built / "xml/Timers.xml").findall(f"timer[name='{timer}']/onstart") if one.text.startswith("SetFocus")]
    assert len(ways) == gives
    for menu, given in (("open", 0), ("", gives)):
        kodi = walk(skin_built, lm_menu=menu)
        found = {way for way in ways for _ in range(400) if decided(way, lambda fact: kodi.fact(fact) if any(name in fact for name in ("menu_look", "Property(lm.menu)", "Property(lm.menu.left)")) else random.random() < .5)}
        assert len(found) == given
