"""Back that comes as an action (Kodi's own keys, a gamepad, a phone) goes one title page down, as the Back key of LexMedia does.

Kodi asks the control with the focus for its own way back and closes the window when it has none."""
import json
import xml.etree.ElementTree as ET

import pytest
from test_home_focus_after_menu import holds

from builder.check import FOCUSABLE
from builder.ways import filled

PAGE = "Custom_1141_LexMediaPage.xml"
HERE = "Window.IsActive(1141)"
LAST, READY = (f"String.IsEmpty(Window(home).Property(lm.p.{name}))" for name in ("under", "loading"))


@pytest.fixture(scope="module")
def library(skin_built):
    includes = {}
    for file in (skin_built / "xml").glob("Includes*.xml"):
        includes.update({node.get("name"): node for node in ET.parse(file).iter("include") if node.get("name")})
    return ET.parse(skin_built / "xml" / PAGE).getroot(), includes


def opened(node, given, includes):
    """What an include brings, as Kodi resolves it: [(node, its parameters)]."""
    if node.tag != "include" or node.get("name"):
        return [(node, given)]
    brought = includes[node.get("content") or node.text.strip()]
    usual = {param.get("name"): param.text or "" for param in brought.findall("param")}
    passed = {param.get("name"): filled(param.text or "", given) for param in node.findall("param")}
    body = brought.find("definition")
    return [found for one in (body if body is not None else brought) if one.tag != "param" for found in opened(one, {**usual, **passed}, includes)]


def controls(node, given, includes):
    for child in node:
        for one, params in opened(child, given, includes):
            if one.tag == "control" and one.get("type") in FOCUSABLE:
                ways = [(filled(way.get("condition", ""), at), filled(way.text, at)) for inner in one for way, at in opened(inner, params, includes) if way.tag == "onback"]
                yield filled(one.get("id"), params), ways
            yield from controls(one, params, includes)


def test_every_control_of_the_page_steps_down_the_pile(library):
    page, includes = library
    found = [(number, ways) for number, ways in controls(page, {}, includes) if number not in ("9990", "8160")]  # the step itself, and a line that is never focused
    assert {"802", "805", "821", "860", "861", "870", "875", "880", "891", "901", "902", "910", "920", "990", "8000", "9001", "9009", "9010", "9980", "9991"} <= {number for number, _ in found}
    lost = {number for number, ways in found if not any(way == "9990" and condition in ("", HERE) for condition, way in ways)}
    assert not lost
    assert not [(number, way) for number, ways in found for _, way in ways if way.startswith("SetFocus")], "Kodi would do that and step down as well"


def test_a_page_that_still_loads_knows_whether_another_lies_under_it(area, monkeypatch):
    """Back may come before the library has answered: from the second page it must not start another step, from the last one it must leave."""
    module, seen = area.module, []
    monkeypatch.setattr(module, "describe", lambda page, _: seen.append((page["id"], area.props["p.under"])))
    monkeypatch.setattr(module, "give_focus", lambda *_: None)
    area.props["pages"] = json.dumps([{"kind": "movie", "id": number} for number in (1, 2, 3)])
    area.props["p.under"] = "1"
    module.back()
    module.back()
    assert seen == [(2, "1"), (1, "")]
    module.back()
    assert area.builtins[-1] == "Action(Back)" and area.builtins.count("Action(Back)") == 1 and len(seen) == 2


def test_back_while_the_page_below_loads_goes_on_down_and_stays_in_the_window(library):
    """The focus is still on the step then. The helper hears of every Back until the page is ready, also of one from the last page, where nothing
    lies under it any more. For the helper's own Back out of the window neither fact is true, and the step leaves it to the window."""
    page, _ = library
    step = page.find(".//control[@id='9990']")

    def ways(*true):
        return [way.text for way in step.findall("onback") if holds(way.get("condition"), *true)]

    on = ["NotifyAll(script.lexmedia,back)", "9991"]
    assert (ways(), ways(READY), ways(LAST), ways(LAST, READY)) == (on, on, on, [])
