"""The mouse that moves over the letters of a library or over the seasons of a show changes nothing. A click does, and so do the keys and a finger."""
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from kodi_walk import Walk, decided, drawn
from test_long_lists import folders, show  # noqa: F401 - fixtures

POINTER = "Window.IsVisible(99)"
LIBRARY, PAGE = "Custom_1140_LexMediaLibrary.xml", "Custom_1141_LexMediaPage.xml"
LETTERS = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MANY, OPEN = "Integer.IsGreater(Container(50).NumItems,79)", "Window.IsActive(1140)"
OVER = 6000


@pytest.fixture
def library(skin_built):
    def walk(properties=(), *facts):
        return Walk(skin_built, LIBRARY, properties, (OPEN, MANY, *facts))
    return walk


def ends(one):
    """(left, top, right, bottom)"""
    left, top, width, height = (float(one.findtext(side, "0")) for side in ("left", "top", "width", "height"))
    return left, top, left + width, top + height


def filters(skin_built, walk):
    """Whether the first step along the letters is taken for one now: the timer that starts to filter."""
    timer = next(one for one in ET.parse(skin_built / "xml/Timers.xml").iter("timer") if one.findtext("name") == "lm_letter")
    walk.facts.discard("String.IsEqual(Container(60).ListItem.Label,#)")
    return decided(timer.findtext("start"), walk.fact)


def test_the_pointer_finds_a_button_over_each_letter_and_never_the_list(skin_built, library):
    """Kodi gives the focus to the letter under the pointer, and the filter is the letter that has it. So the pointer must not get to the list."""
    root = drawn(skin_built, LIBRARY)
    order, bar = list(root.iter("control")), library().one("60")
    left, top, right, bottom = ends(bar)
    buttons = [library().one(str(OVER + place)) for place in range(len(LETTERS))]
    assert [button.get("type") for button in buttons] == ["button"] * len(LETTERS)
    assert all(order.index(button) > order.index(bar) for button in buttons), "Kodi asks the last one drawn first"
    row = (bottom - top) / len(LETTERS)
    for place, button in enumerate(buttons):
        assert ends(button) == pytest.approx((left, top + place * row, right, top + (place + 1) * row), abs=0.01)
    group = next(one for one in library().above(buttons[0]) if one.find("animation") is not None)
    assert all(group in library().above(button) for button in buttons)
    assert [(slide.get("end"), slide.get("condition")) for slide in group.findall("animation")] == [(slide.get("end"), slide.get("condition")) for slide in bar.findall("animation")]


@pytest.mark.parametrize("letter", ["", "L"])
def test_the_pointer_over_the_letters_filters_nothing_and_a_click_does(skin_built, library, letter):
    walk = library({"lm.lettered": "1"} if letter else {}, POINTER)
    before = walk.properties.get("lm.lettered")
    for place in (3, 12, 26):
        walk.point(str(OVER + place))
        assert walk.properties.get("lm.lettered") == before and walk.at != "60" and not filters(skin_built, walk)
    walk.facts.discard(POINTER)
    assert not filters(skin_built, walk), "nor when the pointer has rested so long that Kodi hides it"
    button = walk.one(str(OVER + 12))
    assert [way.text for way in button.findall("onclick")] == ["SetFocus(60,12,absolute)", "SetProperty(lm.lettered,1,home)"]
    walk.click(str(OVER + 12))
    assert walk.properties["lm.lettered"] == "1" and walk.at == "60"


def test_the_letter_under_the_pointer_is_marked(library):
    walk = library({}, POINTER)
    walk.point(str(OVER + 12))
    group = next(iter(walk.above(walk.one(str(OVER + 12)))))
    marks = [one for one in group.findall("control") if one.get("type") == "image" and walk.shown(one)]
    assert len(marks) == 1 and marks[0].find("texture").get("colordiffuse") == "$VAR[LM_FocusFill]"
    assert walk.one(str(OVER + 12)).findtext("label") == LETTERS[12]


@pytest.mark.parametrize("key, to", [("onup", "60"), ("ondown", "60"), ("onright", "60")])
def test_the_keys_go_on_from_the_letters(skin_built, library, key, to):
    walk = library()
    walk.point(str(OVER + 5))
    assert walk.key(key).at == to
    assert filters(skin_built, walk), "the first step with a key starts to filter, as before"


def test_left_and_back_leave_the_letters_as_they_do_from_the_list(library):
    for key in ("onleft", "onback"):
        done = []
        for number in ("60", str(OVER + 5)):
            walk = library({"lm.at": "rail"})
            walk.point(number)
            walk.key(key)
            done.append(walk.done)
        assert done[0] == done[1] != []


SEASONS = {"lm.p.kind": "tvshow", "lm.p.id": "7", "lm.season.at": "0", "lm.season": "1", **{f"lm.season.{n}.name": f"Season {n + 1}" for n in range(4)},
           **{f"lm.season.{n}.number": str(n + 1) for n in range(4)}}


@pytest.fixture
def page(skin_built):
    def walk(properties=(), *facts):
        return Walk(skin_built, PAGE, {**SEASONS, **dict(properties)}, facts)
    return walk


def chosen(walk):
    return walk.properties.get("lm.season.at"), walk.properties.get("lm.season")


def test_the_pointer_over_the_seasons_changes_nothing_and_a_click_does(page):
    walk = page({}, POINTER)
    for number in ("822", "823"):
        walk.point(number)
        assert chosen(walk) == ("0", "1")
        assert not [call for call in walk.done if "season_card" in call]
    walk.click("823")
    assert chosen(walk) == ("2", "3") and walk.properties["lm.season.of"] == "7"
    assert [call for call in walk.done if "season_card" in call] == ["NotifyAll(script.lexmedia,season_card|2)"]


def test_a_key_and_a_finger_choose_the_season_that_gets_the_focus(page):
    """Kodi hides the pointer for a key, and a finger has none."""
    walk = page()
    walk.point("821")
    walk.key("onright")
    assert walk.at == "822" and chosen(walk) == ("1", "2") and walk.done == ["NotifyAll(script.lexmedia,season_card|1)"]
    walk.click()
    assert chosen(walk) == ("1", "2") and len(walk.done) == 1, "a tap gives the focus and clicks: the season is not opened twice"


def test_the_season_after_load_more_is_chosen_though_the_mouse_did_it(page):
    """The helper takes the mark away and gives the focus to the first new season. The pointer is still there."""
    walk = page({"lm.season.at": ""}, POINTER)
    walk.focus("822")
    assert chosen(walk) == ("1", "2")


@pytest.fixture
def helper(show, monkeypatch):  # noqa: F811
    show.pointer, show.focus = True, "823"
    show.props.update(SEASONS_OF_HELPER)
    monkeypatch.setattr(show.module.xbmc, "sleep", lambda _: None, raising=False)
    monkeypatch.setattr(show.module.xbmc, "getCondVisibility", lambda asked: show.pointer if asked == POINTER else True)
    monkeypatch.setattr(show.module.xbmc, "getInfoLabel", lambda asked: show.focus if asked == "System.CurrentControlID" else "", raising=False)
    return show


SEASONS_OF_HELPER = {"p.id": "7", "season.at": "0", "season": "1", "season.2.number": "3"}


def test_the_first_key_after_the_mouse_still_chooses(page, helper):
    """Kodi takes the pointer away only with the next picture, so to the skin the first key looks like the mouse. It asks the helper, which looks again."""
    walk = page({}, POINTER)
    walk.point("823")
    assert walk.done == ["NotifyAll(script.lexmedia,season_focus|2)"]
    helper.module.COMMANDS["season_focus"]("2")
    assert helper.props["season.at"] == "0", "the pointer is there: it only passes"
    helper.pointer, helper.focus = False, "824"
    helper.module.COMMANDS["season_focus"]("2")
    assert helper.props["season.at"] == "0", "the focus has gone on"
    helper.focus = "823"
    helper.module.COMMANDS["season_focus"]("2")
    assert (helper.props["season.at"], helper.props["season"], helper.props["season.of"]) == ("2", "3", "7")
    assert helper.builtins[-2:] == ["SetFocus(860,0,absolute)", "SetFocus(823)"]
