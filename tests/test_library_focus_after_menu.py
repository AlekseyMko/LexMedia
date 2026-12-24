"""A library that was left through its side menu opens with the focus on its content, not in the folded menu, where Kodi has kept it."""
import re

import pytest
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds

IN_MENU = "ControlGroup(9000).HasFocus"


@pytest.fixture(scope="module")
def library(skin_built):
    return window(skin_built, "xml", "Custom_1140_LexMediaLibrary.xml")


def focus_when_opened(library, left_from, comes_back):
    """Where the focus is: the place Kodi has kept, unless an action of the window that opens moves it. `comes_back`: another window has asked the
    library to stay as it was left."""
    props = {"lm.return": "1"} if comes_back else {}

    def true():
        return ["true", *left_from, *(f"String.IsEmpty(Window(home).Property({name}))" for name in ("lm.return", "lm.library.menu") if name not in props)]

    def run(tag, focus):
        for way in library.findall(tag):
            if not holds(way.get("condition") or "true", *true()):
                continue
            if found := re.fullmatch(r"SetProperty\((lm\.library\.menu),1,home\)", way.text):
                props[found[1]] = "1"
            elif found := re.fullmatch(r"ClearProperty\((lm\.\w+(?:\.\w+)*),home\)", way.text):
                props.pop(found[1], None)
            elif found := re.fullmatch(r"SetFocus\((\d+)\)", way.text):
                focus = found[1]
        return focus

    run("onunload", "")
    left_from.clear()
    focus = run("onload", "as it was left")
    assert "lm.library.menu" not in props and "lm.return" not in props, "it says nothing about the next time"
    return focus


@pytest.mark.parametrize("left_from, comes_back, focus", [
    pytest.param([IN_MENU], True, "5000", id="left through the menu"),
    pytest.param([], True, "as it was left", id="left from a card"),
    pytest.param([IN_MENU], False, "302", id="opened anew"),
    pytest.param([], False, "302", id="opened anew, left from a card"),
])
def test_the_focus_is_never_in_the_folded_menu(library, left_from, comes_back, focus):
    assert focus_when_opened(library, left_from, comes_back) == focus


def test_the_content_takes_the_focus_as_with_right_in_the_menu(library):
    right = {way.text for one in library.iter("control") if one.get("id") in ("9009", "9010", "9022") for way in one.findall("onright") if not way.text.startswith("SetProperty")}
    assert right == {"5000"}
