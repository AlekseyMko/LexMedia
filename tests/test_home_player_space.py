"""While music plays, the captions of the row with the focus stand above the player bar, wherever Kodi has scrolled the rows of Home."""
import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from test_empty_library import given
from test_listening_bar_skin import holds

from builder.layout import MINI_HEIGHT
from builder.template import SCALE

KINDS = {101: "continue", 102: "poster", 103: "poster", 104: "albums", 105: "square", 106: "poster"}
DENSITIES = (1, 2, 3, 4, 5)
BAR_TOP = (720 - MINI_HEIGHT) * SCALE


def number(node, tag):
    return float(node.findtext(tag) or 0)


class Rows:
    """The list of the rows as Kodi scrolls it: to the start for the first control, to the end for the last one, else just far enough to show the row whole."""

    def __init__(self, skin_built, density, *rows):
        home = ET.parse(skin_built / "xml/Home.xml").getroot()
        includes = ET.parse(skin_built / "xml/Includes_LexMedia_Home.xml").getroot()
        self.list = home.find(".//control[@id='5000']")
        self.top, self.height = number(self.list, "top"), number(self.list, "height")
        footer = number(self.list.find("control[@id='5199']"), "height")
        self.rows, offset = {}, 0
        for row in rows:
            group = includes.find(f"include[@name='LM_Row_{KINDS[row]}_{density}']/definition/control")
            cards = group.find("control[@type='list']")
            captions = max(number(label, "top") + number(label, "height") for label in cards.findall("focusedlayout/control[@type='label']"))
            self.rows[row] = SimpleNamespace(offset=offset, height=number(group, "height"), captions=number(cards, "top") + captions, ways=cards)
            offset += number(group, "height")
        self.end = max(0, offset + footer - self.height)
        shared = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot()
        chip = shared.find("include[@name='LM_Header_home']//include[@content='LM_HeaderChip']")
        definition = shared.find("include[@name='LM_HeaderChip']")
        self.chip_ways, self.chip_values = definition.find("definition/control[@type='button']"), given(definition) | given(chip)
        self.way, self.scroll, self.at = "", 0, None

    def tell(self, ways, key, values):
        for action in ways.findall(f"on{key}"):
            said = re.sub(r"\$PARAM\[(\w+)\]", lambda param: values.get(param[1]) or "", action.text)
            if done := re.fullmatch(r"SetProperty\(lm\.home\.way,(\w+),home\)", said):
                self.way = done[1]
            elif said == "ClearProperty(lm.home.way,home)":
                self.way = ""

    def press(self, key):
        """Down from the header reaches the first row, and each row leads to its neighbour."""
        if self.at is None:
            self.tell(self.chip_ways, key, self.chip_values)
            self.focus([*self.rows][0])
        else:
            self.tell(self.rows[self.at].ways, key, {})
            order = [*self.rows]
            self.focus(order[order.index(self.at) + (1 if key == "down" else -1)])
        return self

    def focus(self, row):
        self.at, order = row, [*self.rows]
        place = self.rows[row]
        if row == order[0]:
            self.scroll = 0
        elif row == order[-1]:
            self.scroll = self.end
        elif place.offset < self.scroll:
            self.scroll = place.offset
        elif place.offset + place.height > self.scroll + self.height:
            self.scroll = place.offset + place.height - self.height
        return self

    @property
    def slide(self):
        whole = [row for row, place in self.rows.items() if place.offset >= self.scroll and place.offset + place.height <= self.scroll + self.height]
        facts = [f"Container(5000).Position({whole.index(self.at) if self.at in whole else 0})", *(["Container(5000).HasPrevious"] if self.scroll > 0 else []),
                 *(["Container(5000).HasNext"] if self.scroll < self.end else []), *([f"String.IsEqual(Window(home).Property(lm.home.way),{self.way})"] if self.way else [])]
        slides = [given(use) for use in self.list.findall("include[@content='LM_PlayerScroll']")]
        return sum(float(slide["offset"]) for slide in slides if holds(slide["when"], *facts))

    @property
    def captions_end(self):
        place = self.rows[self.at]
        return self.top + place.offset - self.scroll + place.captions + self.slide

    @property
    def row_top(self):
        return self.top + self.rows[self.at].offset - self.scroll + self.slide


def test_the_model_knows_the_rows(skin_built):
    rows = Rows(skin_built, 3, 102, 103)
    assert (rows.top, rows.height) == (48 * SCALE, 672 * SCALE)
    assert rows.end > 0 and rows.press("down").at == 102 and rows.press("down").at == 103


@pytest.mark.parametrize("density", DENSITIES)
@pytest.mark.parametrize("above", [(102,), (101, 102), (104,), (101, 102, 103, 104), (105,), (102, 103, 104, 105)])
def test_the_last_row_stands_above_the_bar_whatever_comes_before_it(skin_built, above, density):
    rows = Rows(skin_built, density, *above, 106)
    for _ in (*above, 106):
        rows.press("down")
    assert rows.at == 106
    if rows.scroll:
        assert rows.captions_end <= BAR_TOP + 0.5


@pytest.mark.parametrize("density", DENSITIES)
@pytest.mark.parametrize("before", [(101,), (102,), (104,), (101, 102), (102, 104)])
def test_a_middle_row_reached_with_down_stands_above_the_bar(skin_built, before, density):
    rows = Rows(skin_built, density, *before, 105, 106)
    for _ in (*before, 105):
        rows.press("down")
    assert rows.at == 105
    if rows.scroll:
        assert rows.captions_end <= BAR_TOP + 0.5


@pytest.mark.parametrize("density", DENSITIES)
def test_a_middle_row_reached_with_up_stands_at_the_upper_edge_and_does_not_move(skin_built, density):
    rows = Rows(skin_built, density, 101, 102, 103, 104, 106)
    for _ in range(5):
        rows.press("down")
    rows.press("up").press("up")
    assert rows.at == 103 and rows.scroll == rows.rows[103].offset
    assert rows.slide == 0 and rows.row_top == rows.top


@pytest.mark.parametrize("density", DENSITIES)
def test_the_first_row_never_moves(skin_built, density):
    rows = Rows(skin_built, density, 102, 103, 106).press("down")
    assert rows.scroll == 0 and rows.slide == 0
    rows.press("down").press("up")
    assert rows.at == 102 and rows.slide == 0


@pytest.mark.parametrize("density", DENSITIES)
def test_a_viewer_who_turns_back_finds_the_captions_above_the_bar_again(skin_built, density):
    rows = Rows(skin_built, density, 101, 102, 103, 106)
    for key in ("down", "down", "down", "up", "up", "down", "down", "down"):
        rows.press(key)
        if key == "up":
            assert rows.slide == 0
    assert rows.at == 106 and rows.captions_end <= BAR_TOP + 0.5


def test_rows_that_all_fit_do_not_move(skin_built):
    rows = Rows(skin_built, 1, 105).press("down")
    assert rows.end == 0 and rows.slide == 0
    assert rows.captions_end <= BAR_TOP


def test_the_header_and_the_rows_say_which_way_the_focus_goes_before_it_goes(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Home.xml").getroot()
    for include in includes.findall("include"):
        if include.get("name", "").startswith("LM_Row_"):
            row = include.find("definition/control/control[@type='list']")
            assert [way.text for way in row.findall("onup")] == ["ClearProperty(lm.home.way,home)", "$PARAM[up]"]
            assert [way.text for way in row.findall("ondown")][-2:] == ["SetProperty(lm.home.way,down,home)", "$PARAM[down]"]
    rows = Rows(skin_built, 3, 102, 103)
    rows.press("down")
    assert rows.way == "down"
