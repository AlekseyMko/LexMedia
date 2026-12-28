"""Kodi's page about a video that is not in the library has the header of the other pages, and only the buttons that do something."""
import pytest
from kodi_walk import Walk
from test_page_header import box, control, number_of, stands_at

FILE = "DialogVideoInfo.xml"
ARROW, PILL, PLAY, TRAILER, REFRESH = "9980", "5290", "8", "11", "6"
NO_TRAILER, REFRESHES, CLOCK = "String.IsEmpty(ListItem.Trailer)", "Control.IsEnabled(6)", "!Skin.HasSetting(no_clock)"
BEHIND = ["Window.IsActive(videos)", "Window.IsActive(home)", *(f"Window.IsActive({number})" for number in (1107, 1140, 1141, 1143))]


@pytest.fixture
def page(skin_built):
    return lambda *facts: Walk(skin_built, FILE, (), facts)


def reached(walk, key, *starts):
    walk.focus(starts[0])
    seen = [walk.at]
    while walk.key(key).at != seen[-1]:
        seen.append(walk.at)
    return seen


def test_the_arrow_stands_where_it_does_on_the_other_pages_and_closes_the_page(page):
    walk = page()
    assert stands_at(walk.root, ARROW) == (88, 8)
    assert box(control(walk.root, ARROW))[2:] == (40, 40)
    assert walk.click(ARROW).done == ["Action(close)"]


def test_the_name_of_the_video_is_in_the_header_and_nowhere_else(page):
    named, = (one for one in page().root.iter("control") if "ListItem.Title" in (one.findtext("label") or ""))
    assert (named.findtext("font"), number_of(named, "left"), number_of(named, "top")) == ("lm_page_name", 140, 8)


@pytest.mark.parametrize("behind", BEHIND)
def test_back_closes_the_page_from_everything_on_it_whatever_is_behind(page, behind):
    """Kodi closes a dialog on Back when the control with the focus has no way for it, or one to a control that is not there."""
    walk = page(behind, REFRESHES)
    for number in (ARROW, PILL, PLAY, TRAILER, REFRESH, "5291"):
        ways = walk.due(walk.ways(walk.one(number), "onback"))
        assert walk.can_focus(walk.one(number)) and [way for way in ways if not way.isdigit() or way in walk.numbered] == [], number


@pytest.mark.parametrize("facts, buttons", [
    ((NO_TRAILER,), [PLAY]), ((), [PLAY, TRAILER]), ((NO_TRAILER, REFRESHES), [PLAY, REFRESH]), ((REFRESHES,), [PLAY, TRAILER, REFRESH])])
def test_only_buttons_that_do_something_are_there_and_the_remote_goes_through_them(page, facts, buttons):
    walk = page(*facts)
    assert [number for number in (PLAY, TRAILER, REFRESH) if walk.shown(walk.one(number))] == buttons
    assert reached(walk, "onright", PLAY) == buttons
    assert reached(walk, "onleft", buttons[-1]) == buttons[::-1]
    assert not walk.refused


@pytest.mark.parametrize("facts", [(NO_TRAILER,), (REFRESHES,)])
def test_up_leads_to_the_arrow_and_down_back_to_the_buttons(page, facts):
    walk = page(*facts)
    for number in (PLAY, TRAILER, REFRESH):
        if walk.can_focus(walk.one(number)):
            walk.focus(number)
            assert walk.key("onup").at == ARROW
    assert walk.key("onup").at == ARROW and walk.key("onleft").at == ARROW
    assert walk.key("onright").at == PILL and walk.key("ondown").at == PLAY
    walk.focus(PILL)
    assert walk.key("onleft").at == ARROW and walk.key("ondown").at == PLAY


def test_the_page_begins_as_high_as_the_page_of_a_film_and_nothing_overlaps(page):
    root = page().root
    facts = next(one for one in root.iter("control") if "LM_VideoInfoFacts" in (one.findtext("label") or ""))
    plot, row = control(root, "400"), next(one for one in root.iter("control") if one.get("type") == "grouplist" and one.find(f".//control[@id='{PLAY}']") is not None)
    assert (number_of(facts, "top"), number_of(plot, "top")) == (72, 108)
    assert stands_at(root, PLAY)[1] == pytest.approx(number_of(plot, "top") + number_of(plot, "height") + 20, abs=1)
    first = [child for child in row.findall("control")][0]
    assert number_of(row, "left") + number_of(first, "width") == 88 and first.find(".//control[@id]") is None, "a button that grows is not cut at the left edge"


def test_the_numbers_are_kodis_and_each_is_there_once(page):
    numbers = [one.get("id") for one in page().root.iter("control") if one.get("id") not in (None, "0")]
    assert len(numbers) == len(set(numbers)) and {PLAY, TRAILER, REFRESH} <= set(numbers)
