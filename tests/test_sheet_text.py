"""A long text in the sheet from the right is read with the remote, the mouse and the finger alike."""
import xml.etree.ElementTree as ET

import pytest
from kodi_walk import Walk
from test_page_header import control, number_of, stands_at

SHEET = "Custom_1142_LexMediaSheet.xml"
KEYS, TEXT, BAR = "760", "762", "761"
# what Kodi 21 lets answer the pointer, the wheel, a finger that is drawn along and the mouse that is drawn along with its button held
MOVE, WHEEL, PAN, HELD = ("button", "scrollbar"), ("scrollbar",), ("scrollbar", "grouplist"), ("scrollbar", "slider")


@pytest.fixture
def sheet(skin_built):
    return Walk(skin_built, SHEET, {"lm.sheet": "text"})


def reach(walk, one):
    """(left, top, right, bottom) of what answers a hand, on the screen."""
    x, y = stands_at(walk.root, one.get("id"))
    hit = one.find("hitrect")
    if hit is None:
        return x, y, x + number_of(one, "width"), y + number_of(one, "height")
    left, top, width, height = (float(hit.get(side)) / 1.5 for side in "xywh")
    left, top = x - number_of(one, "left") + left, y - number_of(one, "top") + top
    return left, top, left + width, top + height


def answers(walk, kinds, x, y):
    """The control that gets it: Kodi asks what was drawn last first."""
    for one in reversed(list(walk.root.iter("control"))):
        if one.get("type") in kinds and one.get("id") and walk.shown(one):
            left, top, right, bottom = reach(walk, one)
            if left <= x <= right and top <= y <= bottom:
                return one.get("id")


def places(walk):
    left, top, right, bottom = reach(walk, control(walk.root, TEXT))
    return [(x, y) for x in (left + 1, (left + right) / 2, right - 1) for y in (top + 1, (top + bottom) / 2, bottom - 1)]


def test_the_wheel_over_the_text_turns_its_pages(sheet):
    assert {answers(sheet, WHEEL, *place) for place in places(sheet)} == {BAR}


def test_a_finger_on_the_text_does_not_draw_the_bar_along(sheet):
    """The text would jump to where the finger is and then go against it."""
    assert BAR not in {answers(sheet, PAN, *place) for place in places(sheet)}
    row = control(sheet.root, answers(sheet, PAN, *places(sheet)[0]))
    child, = row.findall("control")
    assert [number_of(row, side) for side in ("width", "height")] == [number_of(child, side) for side in ("width", "height")], "nothing to scroll in it, so it leaves the wheel to the bar"


def test_the_mouse_with_its_button_held_over_the_text_draws_the_bar_along(sheet):
    """Known and accepted: Kodi lets nothing but a bar answer it, and the wheel needs the bar under the text. The text jumps to the place of the pointer."""
    assert {answers(sheet, HELD, *place) for place in places(sheet)} == {BAR}


def test_the_bar_is_as_wide_as_a_finger_and_drawn_as_before(sheet):
    bar = control(sheet.root, BAR)
    x, y = stands_at(sheet.root, BAR)
    assert (x, y, number_of(bar, "width"), number_of(bar, "height")) == (1248, 92, 4, 600)
    for height in (93, 400, 691):
        taken = [place for place in range(768, 1280) if answers(sheet, PAN, place, height) == BAR]
        assert taken == list(range(taken[0], taken[-1] + 1)) and len(taken) >= 40 and taken[0] <= x <= taken[-1]


@pytest.mark.parametrize("key, does", [("onup", "PageUp(761)"), ("ondown", "PageDown(761)")])
def test_what_a_hand_has_touched_goes_on_with_the_remote(sheet, key, does):
    touched, = {answers(sheet, MOVE, *place) for place in places(sheet)}
    for at in (KEYS, touched):
        assert sheet.focus(at) is None and sheet.key(key).done.pop() == does and sheet.at == at


def test_a_tap_on_the_text_leaves_it_open_and_ok_closes_it_as_before(sheet):
    touched = answers(sheet, MOVE, *places(sheet)[0])
    assert sheet.click(touched).done == [] and sheet.at == KEYS
    assert sheet.click().done == ["Action(close)"]


def test_nothing_of_it_is_seen(sheet):
    touched = control(sheet.root, answers(sheet, MOVE, *places(sheet)[0]))
    assert [touched.findtext(name) or "" for name in ("texturefocus", "texturenofocus", "label")] == [""] * 3


def test_it_is_in_no_other_sheet(skin_built, sheet):
    touched = control(sheet.root, answers(sheet, MOVE, *places(sheet)[0]))
    assert not Walk(skin_built, SHEET, {"lm.sheet": "sort"}).shown(touched)


def test_every_number_is_there_once(sheet):
    numbers = [one.get("id") for one in sheet.root.iter("control") if one.get("id") in (KEYS, TEXT, BAR, "763", "764")]
    assert sorted(numbers) == sorted(set(numbers)) and len(numbers) == 5


def test_a_swipe_turns_the_page_the_finger_goes_from(skin_built):
    swipes = {one.get("direction"): one.text for one in ET.parse(skin_built.parent / "lexmedia.xml").iterfind("window1142/touch/swipe")}
    assert swipes == {"up": "NotifyAll(script.lexmedia,turn_page|Down)", "down": "NotifyAll(script.lexmedia,turn_page|Up)"}


@pytest.mark.parametrize("way", ["Up", "Down"])
def test_the_helper_turns_the_page_only_when_the_finger_is_on_the_text(area, monkeypatch, sheet, way):
    touched = "764"
    assert {answers(sheet, MOVE, *place) for place in ((900, 400), (1000, 100))} == {touched}
    done = []
    monkeypatch.setattr(area.module.xbmc, "executebuiltin", done.append, raising=False)
    for on in (True, False):
        monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda asked, on=on: on and asked == f"Control.HasFocus({touched})", raising=False)
        area.module.COMMANDS["turn_page"](way)
    assert done == [f"Page{way}(761)"], "a quick pull at the bar, or a swipe over another sheet, is no swipe over the text"
