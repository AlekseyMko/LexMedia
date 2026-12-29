"""Back that comes as an action does the same as the Back key, in every window where the keymap sends the key to a step of the window.

The list of these windows comes from the keymap. Kodi asks the control with the focus for its own way back and closes the window when it has none."""
import itertools
import random
import re
import xml.etree.ElementTree as ET

import pytest
from kodi_walk import asked, decided
from test_kodi_skin_next_episode import window

from builder.areas import home
from builder.check import FOCUSABLE

BACK_KEYS = ("browser_back", "escape", "backspace", "back")
NEVER_FOCUSED = "8160"
AGAIN = "9991"
CLOSES = ["the window closes"]
STATES = 200


def holds(condition, true):
    return decided(condition, lambda fact: fact == "true" or fact in true)


class Page:
    def __init__(self, built, section, file, step):
        self.name, self.step = section, step
        self.here = f"Window.IsActive({section.removeprefix('window').lower()})"
        self.tree = window(built, file)
        self.controls = {one.get("id"): one for one in self.tree.iter("control") if one.get("id")}
        self.focusable = [number for number, one in self.controls.items() if one.get("type") in FOCUSABLE and number != NEVER_FOCUSED]

    def ways(self, number, tag, true):
        return [way.text for way in self.controls[number].findall(tag) if holds(way.get("condition"), {self.here, *true})]

    def focused(self, number, true):
        """What is done once this control gets the focus. The group of the side menu gives it to its default control."""
        number = self.controls[number].findtext("defaultcontrol") or number if self.controls[number].get("type") == "group" else number
        done = []
        for way in self.ways(number, "onfocus", true):
            done += self.focused(self.step, true) if way == f"SetFocus({self.step})" else [way]
        return done

    def key(self, *true):
        return self.focused(self.step, true)

    def action(self, number, *true):
        ways = self.ways(number, "onback", true)
        to = next((way for way in ways if way.isdigit()), None)
        return [way for way in ways if not way.isdigit()] + (self.focused(to, true) if to in self.controls else CLOSES)

    def states(self):
        """Every combination of the facts that the ways ask for, or many of them. The window itself is always the open one."""
        conditions = [way.get("condition") for number in self.controls for way in self.controls[number].findall("onback")]
        conditions += [way.get("condition") for number in {self.step, "9009"} & set(self.controls) for way in self.controls[number].findall("onfocus")]
        facts = sorted({name for condition in conditions for name in asked(condition)[0] if name != "true" and not name.startswith("Window.IsActive")
                        and ((seen := re.fullmatch(r"Control\.IsVisible\((\d+)\)", name)) is None or seen[1] in self.controls)})
        if 2 ** len(facts) <= STATES:
            return [set(some) for size in range(len(facts) + 1) for some in itertools.combinations(facts, size)]
        chance = random.Random(1)
        return [set(), set(facts), *({one} for one in facts), *({one for one in facts if chance.random() < 0.5} for _ in range(STATES))]


@pytest.fixture(scope="module")
def pages(skin_out, skin_built):
    files = {}
    for file in sorted((skin_built / "xml").glob("*.xml")):
        root = ET.parse(file).getroot()
        files[file.stem.lower()] = file.name
        if root.tag == "window" and root.get("id"):
            files[f"window{root.get('id')}"] = file.name
    found = {}
    for section in ET.parse(skin_out / "lexmedia.xml").getroot():
        steps = {step[1] for keys in section for key in keys if key.tag in BACK_KEYS and not key.get("mod") and (step := re.fullmatch(r"SetFocus\((\d+)\)", key.text or ""))}
        if steps:
            assert len(steps) == 1, section.tag
            found[section.tag] = Page(skin_built, section.tag, files[section.tag.lower()], steps.pop())
    return found


def test_the_keymap_names_the_windows_with_a_step(pages):
    assert {"Home", "VideoOSD", "window1107", "window1133", "window1140", "window1141", "window1143", "window1144"} <= set(pages)


def test_back_as_an_action_does_what_the_key_does_from_every_control(pages):
    wrong = {}
    for name, page in pages.items():
        alike = {}
        for number in page.focusable:
            if number not in (page.step, AGAIN):
                alike.setdefault(tuple((way.get("condition"), way.text) for way in page.controls[number].findall("onback")), []).append(number)
        states = page.states()
        for numbers in alike.values():
            for true in states:
                if page.action(numbers[0], *true) != page.key(*true):
                    wrong.setdefault(name, []).extend(numbers)
                    break
    assert not wrong


def test_a_second_back_while_the_helper_works_does_not_close_the_window(pages):
    """The focus is on the step then. Once the step itself sends Back, it has to let it out."""
    wrong, waited, let_out = [], set(), set()
    for name, page in pages.items():
        for true in page.states() if page.step in page.focusable else ():
            does = page.key(*true)
            if does and all(way.startswith("NotifyAll") for way in does):
                waited.add(name)
                if page.action(page.step, *true) != does:
                    wrong.append((name, does))
            elif "Action(Back)" in does:
                let_out.add(name)
                if page.action(page.step, *true) != CLOSES:
                    wrong.append((name, does))
    assert not wrong
    assert waited == {"window1107", "window1133", "window1140", "window1141", "window1143", "window1144"} and let_out == {"window1141", "window1143", "window1144"}


def test_no_control_answers_back_with_back(skin_built):
    """For Kodi "close" and "back" are one action, and it goes to the control with the focus first: that one would send it to itself until Kodi has no memory left for it and ends."""
    loops = [(file.name, way.text) for file in sorted((skin_built / "xml").glob("*.xml")) for way in ET.parse(file).iter("onback")
             if re.fullmatch(r"(Action\()?(back|close|parentdir)\)?", way.text or "", re.I)]
    assert loops == []


def prop(name, value=None):
    return f"String.IsEmpty(Window(home).Property(lm.{name}))" if value is None else f"String.IsEqual(Window(home).Property(lm.{name}),{value})"


OUT_OF_BAR, READ_ONLY = prop("bar.in"), prop("pl.edit")


@pytest.mark.parametrize("true, wanted", [
    pytest.param([], ["NotifyAll(script.lexmedia,playlist_edit|back)"], id="rows are edited"),
    pytest.param([prop("menu", "open")], ["NotifyAll(script.lexmedia,playlist_edit|back)"], id="rows are edited, menu open"),
    pytest.param([READ_ONLY], ["Action(Back)"], id="playlist"),
    pytest.param([READ_ONLY, prop("menu", "open")], ["ActivateWindow(Home)"], id="menu open"),
])
def test_back_ends_the_editing_of_a_playlist_before_it_leaves_the_page(pages, true, wanted):
    page = pages["window1143"]
    assert {"1301", "1303", "1305", "1350", "1351", "1352", "1353", "1360", "9001", "9980"} <= set(page.focusable)
    assert page.key(OUT_OF_BAR, *true) == wanted
    assert not {number: does for number in page.focusable if number not in (page.step, AGAIN) and (does := page.action(number, OUT_OF_BAR, *true)) != wanted}


NO_TEXT = "String.IsEmpty(Control.GetLabel(2).index(1))"
MENU, FIELD, CLEARED = "SetFocus(9000)", "SetFocus(2)", "NotifyAll(script.lexmedia,clear)"


@pytest.mark.parametrize("number, true, wanted", [
    pytest.param("2", [prop("row", "field")], CLEARED, id="text in the field"),
    pytest.param("2", [prop("row", "field"), NO_TEXT], MENU, id="empty field"),
    pytest.param("3", [prop("row", "clear")], MENU, id="button that clears"),
    pytest.param("322", [prop("row", "chips")], MENU, id="kinds"),
    pytest.param("1000", [prop("row", "result"), prop("result.at", "0")], MENU, id="first result"),
    pytest.param("1007", [prop("row", "result")], FIELD, id="result further down"),
    pytest.param("1007", [prop("row", "result"), "Skin.HasSetting(no_quick_jumps)"], MENU, id="result without quick jumps"),
    pytest.param("9021", [prop("row", "result"), prop("menu", "open")], "ActivateWindow(Home)", id="menu open"),
])
def test_back_steps_through_the_search(pages, number, true, wanted):
    page = pages["window1107"]
    assert page.key(OUT_OF_BAR, *true) == [wanted] == page.action(number, OUT_OF_BAR, *true)


def test_back_in_a_dialog_over_such_a_window_closes_only_the_dialog(pages, skin_built):
    """The menu of an item, the question for a name and the sheet stand over the window, which stays the open one for the conditions. On a page of the sections of Home
    and on the looks of the side menu Back leads one level up in the sheet, see test_home_sections_sheet and test_side_menu_list."""
    windows = {page.here for page in pages.values()}
    files = {file.name for file in (skin_built / "xml").glob("*.xml") if file.name in ("DialogContextMenu.xml", "DialogKeyboard.xml", "DialogConfirm.xml")
             or ET.parse(file).getroot().get("type") == "dialog"} - {"Custom_1133_LexMediaNextEpisode.xml"}
    assert {"DialogContextMenu.xml", "DialogKeyboard.xml", "DialogConfirm.xml", "Custom_1142_LexMediaSheet.xml"} <= files
    for file in files:
        controls = {one.get("id"): one for one in window(skin_built, file).iter("control") if one.get("id")}
        for number, one in controls.items():
            if any("sections_back" in (way.text or "") or way.text == str(home.LOOK_LEFT) for way in one.findall("onback")):
                continue
            assert not [way.text for way in one.findall("onback") if way.text in controls and any(holds(way.get("condition"), {here}) for here in windows)], (file, number)
