"""The mouse that moves over the letters of a library or over the seasons of a show changes nothing. A click does, and so do the keys and a finger."""
import xml.etree.ElementTree as ET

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


def filters(skin_built, walk, letter):
    """Whether the first step along the letters is taken for one now that the list stands on this letter: the timer that starts to filter."""
    timer = next(one for one in ET.parse(skin_built / "xml/Timers.xml").iter("timer") if one.findtext("name") == "lm_letter")
    label = f"String.IsEqual(Container(60).ListItem.Label,{letter})"
    return decided(timer.findtext("start"), lambda fact: fact == label or walk.fact(fact))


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
        x, y, wide, high = (float(button.find("hitrect").get(side)) for side in "xywh")
        assert (x, y, x + wide, y + high) == pytest.approx((left, top + place * row, right, top + (place + 1) * row), abs=0.01), "without a gap that leads to the list"
        circle = ends(button)
        assert circle[2] - circle[0] == circle[3] - circle[1], "round"
        assert circle[0] + circle[2] == pytest.approx(left + right, abs=1) and circle[1] + circle[3] == pytest.approx(y + y + high, abs=1), "around its letter"
    group = next(one for one in root.iter("control") if buttons[0] in list(one))
    assert [one for one in group.findall("control")] == buttons, "one control for each letter"
    assert [(slide.get("end"), slide.get("condition")) for slide in group.findall("animation")] == [(slide.get("end"), slide.get("condition")) for slide in bar.findall("animation")]


@pytest.mark.parametrize("letter", ["", "L"])
def test_the_pointer_over_the_letters_filters_nothing_and_a_click_does(skin_built, library, letter):
    walk = library({"lm.lettered": "1"} if letter else {}, POINTER)
    before = walk.properties.get("lm.lettered")
    for place in (3, 12, 26):
        walk.point(str(OVER + place))
        assert walk.properties.get("lm.lettered") == before and walk.at != "60" and not filters(skin_built, walk, LETTERS[place])
    walk.facts.discard(POINTER)
    assert not filters(skin_built, walk, "L"),"nor when the pointer has rested so long that Kodi hides it"
    button = walk.one(str(OVER + 12))
    assert [way.text for way in button.findall("onclick")] == ["SetFocus(60,12,absolute)", "SetProperty(lm.lettered,1,home)"]
    walk.click(str(OVER + 12))
    assert walk.properties["lm.lettered"] == "1" and walk.at == "60"


def test_the_letter_under_the_pointer_is_marked(library):
    button = library({}, POINTER).one(str(OVER + 12))
    assert (button.findtext("texturefocus"), button.find("texturefocus").get("colordiffuse")) == ("lexmedia/circle.png", "$VAR[LM_FocusFill]")
    assert not button.findtext("texturenofocus") and button.findtext("textcolor") == "00FFFFFF"
    assert button.findtext("label") == LETTERS[12]


@pytest.mark.parametrize("over, key, letter", [("M", "onup", "L"), ("M", "ondown", "N"), ("M", "onright", "M"), ("#", "ondown", "A"), ("A", "onup", "#"), ("#", "onup", "#"), ("Z", "ondown", "Z")])
def test_the_keys_go_on_from_the_letter_under_the_pointer(skin_built, library, over, key, letter):
    walk = library()
    walk.point(str(OVER + LETTERS.index(over)))
    way, = [way.text for way in walk.one(walk.at).findall(key) if walk.holds(way.get("condition"))]
    assert way == f"SetFocus(60,{LETTERS.index(letter)},absolute)"
    assert walk.key(key).at == "60"
    assert filters(skin_built, walk, letter) is (letter != "#"), "the first step with a key starts to filter, and # alone does not"


def test_down_from_the_last_letter_leads_to_the_player(library):
    walk = library({}, "Player.HasAudio")
    bar, pointed = (walk.one(number) for number in ("60", str(OVER + 26)))
    to_bar = lambda one: [(way.get("condition"), way.text) for way in one.findall("ondown") if way.get("condition")]
    assert to_bar(pointed) == to_bar(bar) != []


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


@pytest.mark.parametrize("facts", [(POINTER,), ()])
def test_a_season_that_gets_the_focus_is_left_to_the_helper_and_a_click_chooses_it(page, facts):
    """As the focus comes, the skin cannot tell a key from the mouse: Kodi shows the pointer one picture after its first movement, and hides it one after a key."""
    walk = page({}, *facts)
    for number in ("822", "823"):
        walk.point(number)
        assert chosen(walk) == ("0", "1") and walk.done[-1] == f"NotifyAll(script.lexmedia,season_focus|{int(number) - 821})"
    walk.click("823")
    assert chosen(walk) == ("2", "3") and walk.properties["lm.season.of"] == "7"
    cards = lambda: [call for call in walk.done if "season_card" in call]
    assert cards() == ["NotifyAll(script.lexmedia,season_card|2)"]
    before = len(walk.done)
    walk.click()
    assert len(walk.done) == before, "it is not opened twice"


def test_down_from_a_season_leads_to_its_own_episodes_before_the_helper_has_looked(page):
    walk = page()
    walk.point("821")
    walk.key("onright")
    walk.facts.add("Integer.IsGreater(Container(860).NumItems,0)")
    walk.key("ondown")
    assert walk.at == "860" and chosen(walk) == ("1", "2")


@pytest.fixture
def helper(show, monkeypatch):  # noqa: F811
    show.pointer, show.focus = True, "823"
    show.props.update(SEASONS_OF_HELPER)
    monkeypatch.setattr(show.module.xbmc, "sleep", lambda _: None, raising=False)
    monkeypatch.setattr(show.module.xbmc, "getCondVisibility", lambda asked: show.pointer if asked == POINTER else True)
    monkeypatch.setattr(show.module.xbmc, "getInfoLabel", lambda asked: show.focus if asked == "System.CurrentControlID" else "", raising=False)
    return show


SEASONS_OF_HELPER = {"p.id": "7", "season.at": "0", "season": "1", "season.2.number": "3"}


def looks(helper):
    helper.module.COMMANDS["season_focus"]("2")
    return helper.props["season.at"], helper.props["season"]


def test_the_helper_chooses_the_season_of_a_key_or_a_finger(helper):
    helper.pointer = False
    assert looks(helper) == ("2", "3") and helper.props["season.of"] == "7"
    assert helper.builtins == ["SetFocus(860,0,absolute)", "SetFocus(823)"]
    assert looks(helper) == ("2", "3") and len(helper.builtins) == 2, "a season that a click has chosen meanwhile is not opened again"


def test_the_first_movement_of_a_hidden_pointer_chooses_nothing(helper, monkeypatch):
    """The pointer is not there as the season gets the focus, but in the next picture. The helper waits for that before it looks."""
    helper.pointer, waited = False, []

    def sleep(ms):
        waited.append(ms)
        helper.pointer = True
    monkeypatch.setattr(helper.module.xbmc, "sleep", sleep)
    assert looks(helper) == ("0", "1") and sum(waited) >= 50 and not helper.builtins


def test_a_season_that_is_passed_with_a_held_key_is_not_loaded(helper):
    helper.pointer, helper.focus = False, "824"
    assert looks(helper) == ("0", "1") and not helper.builtins


def test_the_season_after_load_more_is_chosen_though_the_mouse_did_it(helper):
    """The helper has taken the mark away and given the focus to the first new season. The pointer is still there."""
    helper.props["season.at"] = ""
    assert looks(helper) == ("2", "3")
