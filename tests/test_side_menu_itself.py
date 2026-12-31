"""The look of the side menu in which a section opens by itself while the focus rests on its icon: the skin tells the helper of each step, the helper opens, and the window that
comes begins in its menu."""
import importlib
import json
import re
import sys
import threading
import xml.etree.ElementTree as ET
from itertools import product
from random import Random
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from kodi_walk import Walk, decided
from test_kodi_skin_next_episode import window
from test_side_menu import CIRCLE, Menu, drawn, full, inks, name_of, with_the_menu

SECTIONS = {"Home.xml": "home", "Custom_1140_LexMediaLibrary.xml": "1140", "Custom_1141_LexMediaPage.xml": "1141", "MyMusicNav.xml": "music", "MyPVRChannels.xml": "radiochannels", "MyPVRGuide.xml": "tvguide",
            "Custom_1171_LexMediaLiveTv.xml": "1171", "MyFavourites.xml": "favouritesbrowser"}
EACH_SECTION = pytest.mark.parametrize("file, active", SECTIONS.items())
OTHER_LOOKS = pytest.mark.parametrize("look", ["", "icons"], ids=["unfolds", "icons"])
STEP = "NotifyAll(script.lexmedia,menu_step)"
# what Kodi calls the windows of a file; one of ours goes by its number
KODI_NAMES = {"Home.xml": ["home"], "MyMusicNav.xml": ["music"], "MyVideoNav.xml": ["videos"], "MyPVRChannels.xml": ["tvchannels", "radiochannels"], "MyPVRGuide.xml": ["tvguide", "radioguide"], "MyFavourites.xml": ["favouritesbrowser"],
              "FileManager.xml": ["filemanager"], "AddonBrowser.xml": ["addonbrowser"], "EventLog.xml": ["eventlog"], "SettingsSystemInfo.xml": ["systeminfo"], "SettingsProfile.xml": ["profiles"], "Settings.xml": ["settings"], "SkinSettings.xml": ["skinsettings"],
              "SettingsCategory.xml": ["playersettings", "mediasettings", "pvrsettings", "servicesettings", "interfacesettings", "systemsettings", "gamesettings"]}
WAITS = ("search", "files", "settings", "power")
BUSY = "Window.IsVisible(busydialog)"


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
    return circles, [entry for entry, number in rows.items() if inks(menu, number) == {"lm_onFocusFill"}]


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
    assert inks(came, "9010") == {"lm_text"}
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


def test_music_comes_back_to_what_had_the_focus_on_its_page(skin_built):
    for last in ("8001", "512"):
        left = walk(skin_built, "MyMusicNav.xml", "music")
        left.at = last
        act(left, "onunload")
        came = walk(skin_built, "MyMusicNav.xml", "music")
        came.properties.update(left.properties)
        texts = [way.text for way in came.numbered["9011"][0].findall("onfocus") if came.holds(way.get("condition"))]
        assert texts == ["SetFocus($INFO[Window(home).Property(lm.music.focus)])"] and came.properties["lm.music.focus"] == last
        came.at = "9024"
        assert "lm.music.focus" not in act(came, "onunload").properties, "left in the menu, another page of Music may come next, without that control"


@EACH_SECTION
@pytest.mark.parametrize("stays, on", [("home", "9021"), ("own1", "9001")], ids=["down from Home", "up"])
def test_now_playing_is_passed_over_in_a_window_that_does_not_have_it(skin_built, file, active, stays, on):
    for facts, at in (((), on), (("Player.HasAudio",), "9002")):
        came = act(first_focus(walk(skin_built, file, active, lm_menu_stays=stays, lm_menu_at="9002", facts=facts)), "onload")
        assert (came.at, came.properties["lm.menu.at"], lit(came)[1]) == (at, at, [came.entry(at)])


def test_with_no_place_taken_settings_come_after_home(skin_built):
    came = first_focus(walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", lm_menu_stays="home", lm_menu_at="9002"))
    for name in [name for name in came.properties if name.startswith("Skin.String(entry_")]:
        came.properties[name] = ""
    assert act(came, "onload").at == "9006"


def test_a_key_for_no_window_goes_nowhere(skin_built):
    """An action without the name of a window is given to the dialog on top, which is the one that sends it, and so on without end."""
    assert walk(skin_built, active="startup").value("$VAR[LM_MenuWindow]") == "9999"


@OTHER_LOOKS
def test_the_pointer_unfolds_nothing_after_another_look_has_been_chosen(skin_built, look):
    menu = walk(skin_built, look=look, lm_menu_at="9022")
    menu.point("9024")
    assert "lm.menu" not in menu.properties


@pytest.mark.parametrize("number", ["9024", "9010"])
def test_the_pointer_brings_the_keys_back_into_the_menu(skin_built, number):
    """Else the first key after it waits for a section that nobody goes into."""
    menu = walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", library="own1", facts=("Window.IsVisible(99)",))
    menu.focus(9009)
    menu.key("onright")
    assert menu.properties["lm.menu.left"] == "1" and not menu.at.startswith("90")
    menu.point(number)
    assert "lm.menu.left" not in menu.properties
    came = walk(skin_built, "MyPVRChannels.xml", "radiochannels", lm_menu_left="1", lm_menu_stays="radio", facts=("Window.IsVisible(99)",))
    came.focus(9023)
    assert came.properties["lm.menu.left"] == "1", "Kodi gives a window what had its focus last"


def test_a_key_after_right_leaves_the_section_that_was_asked_for(skin_built):
    """The section may still be on its way, so the keys are on the icon: the helper goes into it all the same."""
    for start, way in (("9024", "ondown"), ("9010", "onup"), ("9006", "ondown")):
        menu = walk(skin_built, "Custom_1140_LexMediaLibrary.xml", "1140", library="own1", lm_menu="open", lm_menu_left="1")
        menu.at = start
        menu.key(way)
        assert menu.at not in ("", start) and menu.at.startswith("90") and menu.properties["lm.menu.left"] == "1", (start, menu.at)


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
                assert not {"lm.menu.left", "lm.menu.at", "lm.menu.stays"} & {*act(menu, "onunload").properties}, (file, number, way)
                assert not any("menu_" in text for text in menu.done), (file, number, way)
    busy = walk(skin_built, "MyMusicNav.xml", "music", look=look, lm_menu="open")
    assert [way.text for way in window(skin_built, "DialogBusy.xml").findall("onload") if busy.holds(way.get("condition"))] == []


MUSIC = ("Window.IsActive(music)", "Player.HasAudio")
ALBUMS = (*MUSIC, "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)", "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums)")


@OTHER_LOOKS
@pytest.mark.parametrize("facts, stood, left_at", [
    *(((*ALBUMS, f"Window.Next({section})"), stood, "512") for section in ("home", "videos", "radiochannels") for stood in ("512", "511", "50")),
    *(((*ALBUMS, "Window.Next(settings)"), stood, stood) for stood in ("512", "511", "50")), (MUSIC, "601", "601"), ((*MUSIC, "Window.Next(home)"), "51", "51")])
def test_music_is_never_left_in_its_menu(skin_built, look, facts, stood, left_at):
    """Kodi gives it what had the focus then a second time once its list has been read, whether or not the timer lm_albums has gone to the chip of the tab in between.
    That timer goes there after another section only, so after Settings the place on the page is kept."""
    music = walk(skin_built, "MyMusicNav.xml", "music", look=look, facts=facts)
    music.focus(stood)
    assert act(music, "onunload").at == stood
    for number in ("9023", "9010"):
        music.focus(stood)
        music.focus(number)
        assert act(music, "onunload").at == left_at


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
    dialog = window(skin_built, "DialogBusy.xml")
    for file in with_the_menu(skin_built):
        for name in KODI_NAMES.get(file) or [ET.parse(skin_built / "xml" / file).getroot().get("id")]:
            menu = walk(skin_built, active=name, lm_menu="open")
            assert [one.text for one in dialog.findall("onload") if menu.holds(one.get("condition"))] == ["SetFocus(9900)"]
            for number in ("9900", "9901"):
                actions = dialog.find(f".//control[@id='{number}']").findall(way)
                assert [menu.value(one.text) for one in actions if menu.holds(one.get("condition"))] == [f"Action({passed},{name})"], file


@EACH_SECTION
def test_a_section_that_opens_by_itself_does_not_fade_in(skin_built, file, active):
    for noted, fades in (({"lm_menu_stays": "1"}, False), ({"lm_menu_stays": "1", "lm_menu_left": "1"}, True), ({}, True)):
        came = walk(skin_built, file, active, **noted)
        assert any(came.holds(one.get("condition")) for one in came.root.findall("animation") if one.text == "WindowOpen") == fades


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
        self.at, self.section, self.in_menu, self.dialog, self.window, self.look = "9022", "", True, False, 10000, "itself"
        self.properties, self.opened, self.holds, self.during = {"lm.menu": "open"}, [], set(), lambda: None
        home = SimpleNamespace(getProperty=lambda name: self.properties.get(name, ""), setProperty=self.properties.__setitem__, clearProperty=lambda name: self.properties.pop(name, None))
        monkeypatch.setattr(shared.kodi, "home", lambda: home)
        kodi = SimpleNamespace(sleep=lambda _: self.during(), getCondVisibility=self.true, executebuiltin=self.opened.append,
                               getInfoLabel=lambda name: self.at if name == "System.CurrentControlID" else {"Skin.String(entry_2)": "own1", "Skin.String(entry_3)": "files", "Skin.String(entry_4)": "radio"}[name])
        for module in (shared, shared.kodi):
            monkeypatch.setattr(module, "xbmc", kodi)
        monkeypatch.setattr(shared.kodi, "wait_for", lambda ready, *_: ready())
        monkeypatch.setattr(shared.kodi, "run", self.run)
        monkeypatch.setattr(shared, "xbmcgui", SimpleNamespace(getCurrentWindowId=lambda: self.window))
        self.opens = shared.area_library.open_library, shared.area_music.radio
        monkeypatch.setattr(shared.area_library, "open_library", lambda name: self.open(name))
        monkeypatch.setattr(shared.area_music, "radio", lambda: self.open("radio"))
        monkeypatch.setattr(shared, "MENU_OPENS", threading.Lock())

    def true(self, condition):
        return decided(condition, self.fact)

    def fact(self, fact):
        if found := re.fullmatch(r"String\.Is(?:Empty|Equal)\(Window\(home\)\.Property\(([\w.]+)\)(?:,(.*))?\)", fact):
            return self.properties.get(found[1], "") == (found[2] or "")
        return {"true": True, "ControlGroup(9000).HasFocus": self.in_menu, "System.HasActiveModalDialog": self.dialog, "String.IsEqual(Skin.String(menu_look),itself)": self.look == "itself",
                f"Control.IsVisible({int(self.at) + 200})": self.section == self.at}.get(fact, fact in self.holds)

    def open(self, name):
        self.opened.append((name, self.properties.get("lm.menu.at", ""), self.properties.get("lm.menu.stays", ""), self.properties.get("lm.menu.left", "")))
        self.section, self.in_menu, self.window = self.at, not self.properties.get("lm.menu.left"), self.window + 1

    def run(self, command, *_):
        self.properties.pop(command[len("ClearProperty("):-len(",home)")], None)


@pytest.fixture
def helper(monkeypatch):
    return Kodi(monkeypatch)


OWN, RADIO = ("own1", "9022", "own1", ""), ("radio", "9024", "radio", "")


def test_the_helper_and_the_skin_mean_the_same_by_keys_in_the_menu(helper, skin_built):
    for look, menu, left in product(("itself", "icons", ""), ("open", ""), ("", "1")):
        helper.look = look
        helper.properties.update({"lm.menu": menu, "lm.menu.left": left})
        skin = walk(skin_built, look=look, lm_menu=menu, lm_menu_left=left).holds("$EXP[lm_menu_walks]")
        assert helper.shared.kodi.menu_walks() == skin == ((look, menu, left) == ("itself", "open", ""))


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


@pytest.mark.parametrize("ask", [lambda shared: shared.menu_step(), lambda shared: shared.menu_enter("9022")], ids=["a rest", "Right"])
def test_a_section_opens_once_the_list_before_has_been_read_and_nothing_else_opens_meanwhile(helper, monkeypatch, ask):
    """Kodi refuses a window until then."""
    helper.in_menu, seen = False, []
    helper.holds.add(BUSY)

    def wait(ready, steps=0):
        if steps == helper.shared.MENU_WAITS:
            helper.holds.discard(BUSY)
            helper.in_menu = True
        return ready()
    monkeypatch.setattr(helper.shared.kodi, "wait_for", wait)
    helper.shared.area_library.open_library = lambda name: seen.append((name, helper.true(BUSY), helper.shared.MENU_OPENS.locked())) or helper.open(name)
    ask(helper.shared)
    assert seen == [("own1", False, True)]


def test_a_step_that_was_overtaken_waits_for_nothing(helper, monkeypatch):
    helper.properties["lm.menu.left"] = "1"
    helper.during = lambda: setattr(helper.shared, "MENU_STEP", object())
    monkeypatch.setattr(helper.shared, "wait_out_a_list", lambda: pytest.fail("the later step waits for that"))
    helper.shared.menu_step()
    assert helper.properties["lm.menu.left"] == "1" and helper.opened == []


def test_only_a_library_that_opens_anew_is_waited_for(helper, monkeypatch):
    """Steady questions make Kodi draw fewer pictures."""
    asked = []
    monkeypatch.setattr(helper.shared.kodi, "wait_for", lambda ready, *_: asked.append(ready()))
    helper.shared.list_has_come()
    assert asked == []
    helper.properties["lm.library.anew"] = "1"
    helper.shared.list_has_come()
    assert asked == [True] and "lm.library.anew" not in helper.properties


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
    kodi = SimpleNamespace(executebuiltin=lambda command, *_: done.append(command), getCondVisibility=helper.true, getInfoLabel=lambda name: "",
                           sleep=lambda _: None)
    shared = helper.shared
    for area in (shared.area_library, shared.area_music, shared.kodi):
        monkeypatch.setattr(area, "xbmc", kodi)
    shared.area_library.open_library, shared.area_music.radio = helper.opens
    return SimpleNamespace(done=done, library=shared.area_library, music=shared.area_music, properties=helper.properties, open_section=shared.open_section)


@pytest.mark.parametrize("menu, given", [("open", []), ("", ["SetFocus(601)"])])
def test_the_first_focus_of_a_page_stays_out_of_the_menu(pages, monkeypatch, menu, given):
    pages.properties["lm.menu"] = menu
    pages.music.focus_head("/a/", 601)
    assert pages.done == given
    pages.done.clear()
    landed = []
    monkeypatch.setattr(pages.library, "wait_for", lambda *_: True)
    monkeypatch.setattr(pages.library, "landing", lambda page, focus: landed.append(page) or 601)
    monkeypatch.setattr(pages.library, "page_is_open", lambda: True)
    pages.library.give_focus({"kind": "movie"}, None, lambda act, *told: act(*told))
    assert pages.done == given and len(landed) == len(given), "a page waits for its rows only when it takes the focus"
    pages.done.clear()
    monkeypatch.setattr(pages.library, "landing", lambda page, focus: pages.properties.update({"lm.menu": "open"}) or 601)
    pages.library.give_focus({"kind": "movie"}, None, lambda act, *told: act(*told))
    assert pages.done == [], "a key has gone into the menu meanwhile"


@pytest.mark.parametrize("path, control", [("/music/", 50), ("plugin://script.lexmedia/station?name=x", 604)], ids=["folder of folders", "station"])
def test_the_head_of_a_page_that_music_was_left_on_leaves_the_keys_in_the_menu(pages, monkeypatch, path, control):
    """It asks Kodi again until the page has the focus, and a key may go into the menu meanwhile."""
    monkeypatch.setattr(pages.music, "label", {"Container.FolderPath": path}.get)
    for name, said in {"folder_grid": path == "/music/", "station_overrides": {}, "station_roots": (), "channel": {}, "say": {}}.items():
        monkeypatch.setattr(pages.music, name, lambda *_, said=said: said)
    pages.properties["lm.page.asked"] = path
    asked = []

    def wait(ready):
        asked.append([ready() for _ in range(3)])
        pages.properties["lm.menu"] = "open"
        pages.done.append("menu")
        assert ready()
    monkeypatch.setattr(pages.music, "wait_for", wait)
    pages.music.write_head()
    assert pages.done == ["menu"]
    pages.done.clear()
    pages.properties["lm.menu"] = ""
    pages.music.write_head()
    assert pages.done == [f"SetFocus({control})"] * 3 + ["menu"] and asked[-1] == [False] * 3


PAGE = json.dumps([{"kind": "movie", "id": 7}])


@pytest.mark.parametrize("entry, kept, opened, origin", [
    ("own1", {"lm.pages.kept": "shows own1", "lm.pages.own1": PAGE}, "ReplaceWindow(1141)", "library"), ("home", {"lm.pages.kept": "home", "lm.pages.home": PAGE}, "ReplaceWindow(1141)", "home"),
    ("own1", {"lm.pages.kept": "shows"}, "ReplaceWindow(1140)", ""), ("home", {}, "ReplaceWindow(Home)", ""),
    ("music", {"lm.left.music": "/a/"}, 'ReplaceWindow(Music,"/a/",return)', ""), ("music", {"lm.left.radio": "/x/"}, "ReplaceWindow(Music,plugin://script.lexmedia/albums,return)", ""),
    ("radio", {"lm.left.radio": "/x/"}, 'ReplaceWindow(Music,"/x/",return)', ""), ("radio", {}, "ReplaceWindow(RadioChannels)", "")])
def test_a_section_opens_on_what_it_was_left_on_in_place_of_the_one_before(pages, monkeypatch, entry, kept, opened, origin):
    for area, name, said in ((pages.library, "describe", None), (pages.library, "give_focus", None), (pages.library, "keep_name", None), (pages.music, "station_overrides", {}), (pages.music, "station_roots", ()), (pages.music, "music_roots", ())):
        monkeypatch.setattr(area, name, lambda *_, said=said: said)
    pages.properties.update({"lm.from": "search", "lm.menu.last": "x", "lm.before.bar": "50", **kept})
    pages.open_section(entry)
    assert [text for text in pages.done if "Window(" in text] == [opened]
    assert pages.properties.get("lm.from", "") == origin
    assert (pages.properties.get("lm.home.pick") == "1") == (entry == "home")
    assert not {"lm.menu.last", "lm.before.bar"} & {*pages.properties}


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
