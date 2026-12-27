"""The place that the focus goes back to when the player bar goes. The mouse can stop the music at any time, so a place noted on another way would be the wrong one."""
import random
import re

import pytest

from kodi_walk import asked, decided, drawn, variables

NOTE = "SetProperty(lm.before.bar,"
WINDOWS = {"Home.xml": 9, "Custom_1140_LexMediaLibrary.xml": 7, "Custom_1141_LexMediaPage.xml": 6, "Custom_1143_LexMediaPlaylist.xml": 4, "Custom_1144_LexMediaEdit.xml": 1,
           "Custom_1107_SearchDialog.xml": 1}
STATES = 3000


def noted_ways(built, file):
    """(id, the condition of the note, the variable that says where Down leads) of the controls that ask a variable."""
    found = []
    for one in drawn(built, file).iter("control"):
        ways = one.findall("ondown")
        note = [way for way in ways if (way.text or "").startswith(NOTE)]
        to = [name[1] for way in ways if (name := re.fullmatch(r"SetFocus\(\$VAR\[(\w+)\]\)", way.text or ""))]
        if note and to:
            found.append((one.get("id"), note[0].get("condition") or "true", to[0]))
    return found


@pytest.mark.parametrize("file", WINDOWS)
def test_down_notes_its_place_only_on_the_way_to_the_bar(skin_built, file):
    ways = noted_ways(skin_built, file)
    assert len({control for control, _, _ in ways}) >= WINDOWS[file]
    chance = random.Random(1)
    for condition, name in sorted({(condition, name) for _, condition, name in ways}):
        values = [(value.get("condition"), value.text) for value in variables(skin_built)[name].findall("value")]
        facts = sorted({fact for when in (condition, *(when for when, _ in values)) for fact in asked(when)[0]} - {"true", "false"})
        seen = set()
        for _ in range(STATES):
            share = chance.random()
            state = {"true"} | {fact for fact in facts if chance.random() < share}
            to = next(text for when, text in values if decided(when, state.__contains__))
            assert decided(condition, state.__contains__) == (to == "8000"), (name, to, state)
            seen.add(to == "8000")
        assert seen == ({False} if condition == "false" else {True, False}), name
