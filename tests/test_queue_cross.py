"""The round cross of a row of the music queue, which removes its song."""
import xml.etree.ElementTree as ET

import pytest
from kodi_walk import Walk

FIRST_ROW = "Integer.IsEqual(Container(50).CurrentItem,1)"
MORE = "Integer.IsGreater(Container(50).NumItems,1)"


@pytest.fixture
def window(skin_built):
    return ET.parse(skin_built / "xml/MyPlaylist.xml").getroot()


@pytest.fixture
def queue_keys(skin_built):
    def walk(*facts):
        found = Walk(skin_built, "MyPlaylist.xml", {"lm.queue.open": "1"}, ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Container(50).NumItems,0)", *facts))
        return found.point("50")
    return walk


@pytest.mark.parametrize("facts,chain", [
    ((FIRST_ROW, MORE), ["813", "812"]),
    ((MORE,), ["813", "811", "812"]),
    ((FIRST_ROW,), ["813"]),
])
def test_right_and_left_walk_the_buttons_of_a_row(queue_keys, facts, chain):
    walk = queue_keys(*facts)
    assert [walk.key("onright").at for _ in chain] == chain
    assert walk.key("onright").at == chain[-1]
    assert [walk.key("onleft").at for _ in chain] == [*reversed(chain[:-1]), "50"]


def test_the_cross_behaves_as_the_arrows_of_its_row(window, queue_keys):
    cross, up = (next(one for one in window.iter("control") if one.get("id") == number) for number in ("813", "811"))
    for tag in ("onup", "ondown", "include"):
        assert [node.text for node in cross.findall(tag)] == [node.text for node in up.findall(tag)]
    assert [node.text for node in cross.findall("onfocus")] == ["SetProperty(lm.queue.open,1,home)", "SetProperty(lm.queue.last,813,home)"]
    walk = queue_keys(MORE).key("onright")
    assert walk.click().done == ["NotifyAll(script.lexmedia,queue_remove|813)"] and walk.at == "813"


def test_a_row_draws_a_cross_left_of_its_arrows_and_never_dims_it(window, scale):
    rows = next(one for one in window.iter("control") if one.get("id") == "50")
    for look in ("itemlayout", "focusedlayout"):
        pictures = [(round(float(one.findtext("left", "0")) / scale), round(float(one.findtext("width")) / scale), one.findtext("texture"), one.findtext("visible"))
                    for one in rows.find(look).iter("control") if one.get("type") == "image"]
        assert [width for _, width, texture, _ in pictures if texture == "lexmedia/xml/box4.png"] == [878, 878]
        crosses = [left for left, _, texture, visible in pictures if texture == "lexmedia/icons/Close.png" and visible != "false"]
        assert crosses == [902], "drawn whatever the row is"
        assert {round(float(one.findtext("width")) / scale) for one in rows.find(look).iter("control") if one.get("type") == "label"} == {700}


@pytest.mark.parametrize("place", range(9))
def test_the_pointer_has_a_cross_over_each_place_of_the_list(window, scale, place):
    controls = {one.get("id"): one for one in window.iter("control")}
    cross, up = controls[str(5430 + place)], controls[str(5410 + place)]
    assert (float(up.findtext("left")) - float(cross.findtext("left"))) / scale == pytest.approx(60, abs=0.01)
    assert [cross.findtext(tag) for tag in ("top", "width", "height", "visible")] == [up.findtext(tag) for tag in ("top", "width", "height", "visible")]
    clicks = lambda one: [(way.get("condition"), way.text.replace("queue_move|-1", "queue_remove")) for way in one.findall("onclick")]
    assert clicks(cross) == clicks(up)


@pytest.mark.parametrize("first, command", [(5430, "queue_remove"), (5410, "queue_move|-1"), (5420, "queue_move|1")])
@pytest.mark.parametrize("place, selected", [(3, 3), (3, 1), (0, 7), (8, 2), (1, 8)])
def test_one_click_or_tap_acts_on_the_row_it_hits(window, first, command, place, selected):
    """Kodi picks the actions whose conditions hold before it does the first of them."""
    button = next(one for one in window.iter("control") if one.get("id") == str(first + place))
    done = [way.text for way in button.findall("onclick") if way.get("condition") in (None, f"Integer.IsEqual(Container(50).Position,{selected})")]
    assert done == [*([f"Control.Move(50,{place - selected})"] if place != selected else []), "SetFocus(50)", f"NotifyAll(script.lexmedia,{command})"]


def test_an_empty_queue_shows_no_row(window):
    """Kodi puts an entry of its own into an empty list. The list only fades, because one that hides would lose the focus."""
    rows = next(one for one in window.iter("control") if one.get("id") == "50")
    message = next(one for one in window.iter("control") if one.findtext("label") == "$LOCALIZE[31413]")
    assert [(one.get("effect"), one.get("end"), one.get("time"), one.get("condition")) for one in rows.findall("animation[@effect='fade']")] == [("fade", "0", "0", message.findtext("visible"))]
