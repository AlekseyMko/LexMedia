"""The button of the next episode, and the player panel it stands on, are gone with the last picture of the film they belong to.

The helper takes the button away a look later. On a slow machine Kodi draws a picture or two before that: black, or the first one of the next film."""
import xml.etree.ElementTree as ET

import pytest
from test_home_focus_after_menu import holds

PLAYS, SAME = "Player.HasVideo", "String.IsEqual(Player.FilenameAndPath,Window(home).Property(lm.prompt.film))"
NONE, NEXT = "String.IsEmpty(Window(home).Property(lm.prompt))", "String.IsEqual(Window(home).Property(lm.prompt),next)"


@pytest.fixture(scope="module")
def buttons(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Player.xml").getroot()
    lists = includes.find("include[@name='LM_Prompt']").findall(".//control[@type='grouplist']")
    return [one.findtext("visible") for one in lists]


@pytest.fixture(scope="module")
def panel(skin_built):
    """Whether the panel is drawn, by the animation without a duration that takes all of it away."""
    window = ET.parse(skin_built / "xml/VideoOSD.xml").getroot()
    gone = [one.get("condition") for one in window.findall("animation") if one.text == "Conditional" and one.get("end") == "0" and one.get("time") == "0"]
    return lambda *true: not any(holds(condition, *true) for condition in gone)


@pytest.mark.parametrize(("kind", "shown"), [((NEXT,), [True, False]), ((), [False, True]), ((NONE,), [False, False])])
def test_the_button_stands_while_its_film_runs(buttons, kind, shown):
    assert [holds(condition, PLAYS, SAME, *kind) for condition in buttons] == shown
    assert [holds(condition, PLAYS, *kind) for condition in buttons] == [False, False], "another film runs"
    assert [holds(condition, SAME, *kind) for condition in buttons] == [False, False], "nothing plays"


def test_the_panel_goes_with_the_film_that_the_next_one_follows_and_stays_in_every_other_case(panel):
    assert panel(PLAYS, SAME, NEXT) and panel(PLAYS, NONE)
    assert not panel(PLAYS, NEXT) and not panel(NEXT)
    assert panel(PLAYS), "a button to skip something says nothing about the end of the film"
