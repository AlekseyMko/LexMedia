"""A title in the grid stands whole on one line or on two. A longer one has one line that ends in "..." and moves under the focus, as on Home."""
import xml.etree.ElementTree as ET

import pytest
from test_listening_bar_skin import holds

FOCUSED = ("Control.HasFocus($PARAM[id])",)


@pytest.mark.parametrize("density, two", [("1", "The Long Way Down to the Mill"), ("2", "The Long Slow Way Down to the Bottom of the Garden")])
def test_only_a_title_that_fits_into_two_lines_takes_two(area, monkeypatch, density, two):
    module = area.module
    longer = f"{two} and {two}"
    titles = {"GetMovies": ("movies", [{"title": title, "file": f"/films/{name}.mkv"} for name, title in (("short", "Lantern Row"), ("two", two), ("long", longer))]),
              "GetTVShows": ("tvshows", [{"title": two}, {"title": longer}]), "GetMovieSets": ("sets", [])}
    monkeypatch.setattr(module, "skin_string", lambda name: density)
    monkeypatch.setattr(module.kodi, "call", lambda method, params: dict([titles[method.partition(".")[2]]]))
    module.two_lines()
    assert (area.props["two.rail"], area.props["two.wide"], area.props["two.density"]) == (f"two.mkv|{two}", f"two.mkv|{two}", density)


@pytest.mark.parametrize("density", range(1, 6))
@pytest.mark.parametrize("rail", [0, 1])
def test_a_title_on_one_line_moves_under_the_focus(skin_built, density, rail):
    layout = next(one for one in ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").iter("include") if one.get("name") == f"LM_GridLayout_{density}_{rail}")
    for look, moves in (("itemlayout", False), ("focusedlayout", True)):
        line = next(one for one in layout.find(f".//{look}").iter("control") if one.get("type") == "label" and one.findtext("label") == "$VAR[LM_LibraryTitle]")
        assert holds(line.findtext("scroll"), "true", *FOCUSED) == moves
        assert not holds(line.findtext("scroll"), "true")
