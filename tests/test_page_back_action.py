"""Back that comes as an action (Kodi's own keys, a gamepad, a phone) goes one title page down, as the Back key of LexMedia does.

Kodi asks the control with the focus for its own way back and closes the window when it has none."""
import json

import pytest
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds

from builder.check import FOCUSABLE

HERE = "Window.IsActive(1141)"
LAST, READY = (f"String.IsEmpty(Window(home).Property(lm.p.{name}))" for name in ("under", "loading"))


@pytest.fixture(scope="module")
def page(skin_built):
    return window(skin_built, "xml", "Custom_1141_LexMediaPage.xml")


def test_every_control_of_the_page_steps_down_the_pile(page):
    """Some of them are in other windows too, where Back stays as it is."""
    found = [(one.get("id"), [(way.get("condition"), way.text) for way in one.findall("onback")]) for one in page.iter("control")
             if one.get("type") in FOCUSABLE and one.get("id") not in ("9990", "8160")]  # the step itself, and a line that is never focused
    assert {"802", "805", "821", "860", "861", "870", "875", "880", "891", "901", "902", "910", "920", "990", "8000", "9001", "9009", "9010", "9980", "9991"} <= {number for number, _ in found}
    lost = {number for number, ways in found if (HERE, "9990") not in ways}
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


def test_back_while_the_page_below_loads_goes_on_down_and_stays_in_the_window(page):
    """The focus is still on the step then. The helper hears of every Back until the page is ready, also of one from the last page, where nothing
    lies under it any more. For the helper's own Back out of the window neither fact is true, and the step leaves it to the window."""
    step = page.find(".//control[@id='9990']")

    def ways(*true):
        return [way.text for way in step.findall("onback") if holds(way.get("condition"), *true)]

    on = ["NotifyAll(script.lexmedia,back)", "9991"]
    assert (ways(), ways(READY), ways(LAST), ways(LAST, READY)) == (on, on, on, [])
