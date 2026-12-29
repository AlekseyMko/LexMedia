"""Kodi opens Home of the profile it has just loaded before the service is there, and the window still holds what was written for the profile before."""
import re
import xml.etree.ElementTree as ET

import pytest
import test_empty_library
import test_home_focus_after_menu
from test_empty_library import FRESH, opens
from test_home_focus_after_menu import ALBUMS_KNOWN, AS_EVER, CONTINUE_EMPTY, HOME, NO_ALBUMS, NOT_LISTED, OURS, filled, left_on, value
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds as holds_alone
from test_profile_switch import helper, kodi  # noqa: F401
from test_ready_signal import built_timers, pending_condition, source_timers

NO_NAME, OPENED = "String.IsEmpty(Window(home).Property(lm.profile.name))", "!String.IsEmpty(Window(home).Property(lm.home.opened))"
WAITS = "Control.HasFocus(5291)"
ROWS = (101, 104)


def holds(condition, *true):
    return holds_alone(condition, *AS_EVER, *true)


@pytest.fixture(autouse=True)
def nothing_taken_for_granted(monkeypatch):
    for module in (test_home_focus_after_menu, test_empty_library):
        monkeypatch.setattr(module, "holds", holds)


@pytest.mark.parametrize("row", ROWS)
def test_a_row_of_the_helper_shows_nothing_until_the_window_holds_its_profile(skin_built, row):
    """Kodi builds the cards as Home opens and counts them, also in a group that is hidden from then on."""
    group = window(skin_built, "Home.xml", lambda condition: holds(condition, "String.IsEmpty(Skin.String(density))")).find(f".//control[@id='{row + 5000}']")
    for part in (group, group.find(f"control[@id='{row}']")):
        assert not holds(part.findtext("visible"), "true", filled(row)), "the row of the profile before"
        assert holds(part.findtext("visible"), "true", filled(row), OURS)


def test_nothing_leads_to_a_row_of_the_profile_before_and_home_is_not_called_empty(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Home.xml")
    empty = includes.findtext("expression[@name='lm_home_empty']")
    known = ALBUMS_KNOWN, CONTINUE_EMPTY, NO_ALBUMS
    assert holds(empty, *known, OURS) and not holds(empty, *known) and not holds(empty, ALBUMS_KNOWN)
    assert value(skin_built, "Home", "LM_HomeBelow_110", filled(103)) == "103" and value(skin_built, "Home", "LM_HomeBelow_110", filled(103), OURS) == "101"
    assert value(skin_built, "Home", "LM_HomeBelow_103", filled(106)) == "106" and value(skin_built, "Home", "LM_HomeBelow_103", filled(106), OURS) == "104"
    for row in ROWS:
        assert value(skin_built, "Home", "LM_HomeBack", left_on(row)) == "110"


def test_the_first_focus_waits_for_the_rows_as_at_the_start_of_kodi(skin_built):
    timer, known = built_timers(skin_built)["lm_first_focus"], (HOME, *FRESH, WAITS, filled(101))
    assert not holds(timer.findtext("start"), *known) and holds(pending_condition(source_timers()["lm_first_focus"]), *known)
    assert holds(timer.findtext("start"), *known, OURS) and value(skin_built, "Home", "LM_HomeFirst", OURS) == "101,0,absolute"
    assert not holds(timer.findtext("start"), *known, OURS, CONTINUE_EMPTY, NOT_LISTED), "Kodi has counted the cards before the row was hidden, and the new ones are still to come"


def test_home_of_another_profile_opens_like_the_first_one(skin_built):
    """The profile before has moved the focus on it. A helper that never came leaves no name, and then Home opens as ever."""
    header = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").find("include[@name='LM_Header_home']")
    ways = header.find("control[@id='5291']").findall("onfocus")
    assert {way.text for way in ways} == {"ClearProperty(lm.row,home)", "ClearProperty(lm.home.row,home)", "ClearProperty(lm.home.moved,home)", "SetProperty(lm.home.opened,1,home)"}
    for known, first in (((), True), ((OURS,), False), ((NO_NAME,), False)):
        assert ("SetFocus(5291)" in opens(skin_built, *known)) == first
        assert {holds(way.get("condition"), "true", *known) for way in ways} == {first}
    lit = [(way.get("condition").replace("$EXP[lm_header_lit]", "true"), way.text) for way in ET.parse(skin_built / "xml/Home.xml").getroot().findall("onload") if way.text.startswith("SetFocus")]
    assert [text for condition, text in lit if holds(condition, "true")] == ["SetFocus(5291)"], "nothing else asks for the focus then"
    assert [text for condition, text in lit if holds(condition, "true", OURS)] == ["SetFocus($VAR[LM_HomeHeader])"]


def test_the_window_gets_the_name_of_the_profile_last(kodi, helper):  # noqa: F811
    helper.serves()
    assert kodi.home["lm.profile.name"] == "anna"
    kodi.loads("boris")
    kodi.changes.clear()
    helper.serves()
    names = [name for name, _ in kodi.changes]
    at = kodi.changes.index(("lm.profile.name", "boris"))
    assert max(place for place, change in enumerate(kodi.changes) if change[1] is None and change[0] in ("lm.albums", "lm.continue", "lm.albums.listed")) < at
    assert names.index("lm.albums.0.label") > at


def test_a_profile_that_gets_another_name_keeps_its_rows(kodi, helper):  # noqa: F811
    lexmedia = helper.serves()
    kodi.name = "hanna"
    lexmedia.home.refresh()
    assert kodi.home["lm.profile.name"] == "hanna"


def test_a_call_of_the_service_before_does_not_name_the_profile_that_is_loaded_meanwhile(kodi, helper):  # noqa: F811
    lexmedia = helper.serves()
    kodi.loads("boris")
    lexmedia.home.refresh("list")
    assert kodi.home["lm.profile.name"] == "anna"


@pytest.mark.parametrize("name", ["albums", "continue"])
def test_the_cards_of_home_show_only_by_the_number_of_their_row(skin_built, name):
    """So what else stands there of the profile before is never seen: the helper writes all of a card before that number, see show_row."""
    row = {"continue": 101, "albums": 104}[name]
    cards = window(skin_built, "Home.xml").findall(f".//control[@id='{row}']/content/item")
    cards = cards[:21]
    assert len(cards) == 21
    assert [card.findtext("visible") for card in cards] == [f"Integer.IsGreater(Window(home).Property(lm.{name}),{at})" for at in range(21)]
    for path in (skin_built / "xml").glob("*.xml"):
        used = set(re.findall(rf"lm\.{name}\.\d+\.\w+", path.read_text(encoding="utf-8")))
        assert not used or path.name == "Includes_LexMedia_Home.xml"


def test_a_card_is_written_whole_before_the_number_of_its_row(kodi, helper):  # noqa: F811
    helper.serves()
    kodi.loads("boris")
    kodi.changes.clear()
    helper.serves()
    number = kodi.changes.index(("lm.albums", "2"))
    assert max(at for at, (name, _) in enumerate(kodi.changes) if name.startswith("lm.albums.0.")) < number
    slept = kodi.changes.index(("sleep", 1100))
    assert slept < number, "Kodi reads what a card says once a second"
