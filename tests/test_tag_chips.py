"""A press on a chip of a tag list means the name that is drawn on it. Kodi hides and shows the items of such a list at once but reads their labels anew only
about once a second (StaticProvider.cpp), and Container(n).ListItem.Label gives the label that is drawn, not the property it comes from."""
import re
import threading

import pytest
from test_edit_unsaved import editor  # noqa: F401
from test_kodi_skin_calls import arrives
from test_kodi_skin_next_episode import window

CHIPS, ROWS = "852", "853"
SUGGESTED = ["Action", "Comedy", "Drama", "Horror"]
ODD_NAMES = ("Smith|Jones", 'a "nick" b', '"whole"', "back\\slash", "end\\", "Action, Adventure", "a) (b", "[c]", "100 % #1", "Ж né 猫", "$INFO[x]", "7", "A" * 90,
             b"Caf\xe9".decode("utf-8", "surrogateescape"))


class List:
    """A list with <item> entries as Kodi holds it: `drawn` are its labels as they were read last."""

    def __init__(self, control, properties):
        self.number, self.properties = control.get("id"), properties
        self.items = [(self.name(item.findtext("label")), [way.text for way in item.findall("onclick")]) for item in control.iter("item")]
        self.read_labels()

    @staticmethod
    def name(info):
        return re.fullmatch(r"\$INFO\[Window\(home\)\.Property\((.+)\)\]", info)[1]

    def read_labels(self):
        self.drawn = [self.properties.getProperty(name) for name, _ in self.items]

    def seen(self):
        return [label for (name, _), label in zip(self.items, self.drawn) if self.properties.getProperty(name)]

    def said(self, info, place):
        if info == f"Container({self.number}).ListItem.Label":
            return self.drawn[place]
        return self.properties.getProperty(re.fullmatch(r"Window\(home\)\.Property\((.+)\)", info)[1])

    def press(self, label):
        """What the press sends to the helper."""
        place = next(at for at, (name, _) in enumerate(self.items) if self.drawn[at] == label and self.properties.getProperty(name))
        call = next(way for way in self.items[place][1] if way.startswith("NotifyAll("))
        return arrives(call, *(self.said(info, place) for info in re.findall(r"\$(?:ESC)?INFO\[([^]]*)\]", call)))


@pytest.fixture
def sheet(editor, skin_built, monkeypatch):  # noqa: F811
    page = window(skin_built, "Custom_1142_LexMediaSheet.xml")

    def opened(suggested=SUGGESTED, current=()):
        monkeypatch.setattr(editor.edit, "load_recent", lambda: {"director": list(suggested)})
        editor.edit.open_tags("editor", "movie", 7, "director", list(current), 1431)
        editor.done.clear()
        editor.lists = {number: List(page.find(f".//control[@id='{number}']"), editor.props) for number in (CHIPS, ROWS)}
        return editor

    def press(number, label):
        name, *values = editor.lists[number].press(label)
        editor.edit.COMMANDS[name](*values)

    editor.open, editor.press = opened, press
    editor.tags = lambda: editor.edit.TAGS["tags"]
    return editor


def test_two_quick_presses_add_the_two_names_that_were_pressed(sheet):
    sheet.open()
    sheet.press(CHIPS, "Action")
    assert sheet.lists[CHIPS].seen() == ["Action", "Comedy", "Drama"], "the labels are still the old ones"
    sheet.press(CHIPS, "Comedy")
    assert sheet.tags() == ["Action", "Comedy"]
    sheet.edit.tags_save()
    assert sheet.edit.EDIT["values"]["director"] == ["Action", "Comedy"]


def test_two_quick_presses_remove_the_two_names_that_were_pressed(sheet):
    sheet.open(current=SUGGESTED)
    sheet.press(ROWS, "Action")
    sheet.press(ROWS, "Comedy")
    assert sheet.tags() == ["Drama", "Horror"]


@pytest.mark.parametrize("number, current, left", [(CHIPS, [], ["Action"]), (ROWS, SUGGESTED, ["Comedy", "Drama", "Horror"])])
def test_a_second_press_on_the_same_name_changes_nothing_more(sheet, number, current, left):
    sheet.open(current=current)
    sheet.press(number, "Action")
    sheet.press(number, "Action")
    assert sheet.tags() == left
    assert sheet.done == ["SetFocus(851)"] * 2


def test_a_press_after_the_labels_were_read_again_means_the_new_ones(sheet):
    sheet.open()
    sheet.press(CHIPS, "Action")
    sheet.lists[CHIPS].read_labels()
    assert sheet.lists[CHIPS].seen() == ["Comedy", "Drama", "Horror"]
    sheet.press(CHIPS, "Comedy")
    assert sheet.tags() == ["Action", "Comedy"]


def test_a_row_that_has_no_name_yet_does_nothing(sheet):
    sheet.open(current=["Drama"])
    sheet.press(CHIPS, "Action")
    assert sheet.lists[ROWS].seen() == ["Drama", ""]
    sheet.press(ROWS, "")
    assert sheet.tags() == ["Drama", "Action"]


def test_a_chip_still_drawn_from_the_list_before_adds_nothing(sheet):
    sheet.open()
    sheet.edit.TAGS["suggestions"] = ["Kubrick"]
    sheet.edit.render_tags()
    sheet.press(CHIPS, "Action")
    assert sheet.tags() == []


def test_names_that_differ_only_in_case_are_removed_one_by_one(sheet):
    sheet.open(current=["drama", "Drama"])
    sheet.press(ROWS, "Drama")
    assert sheet.tags() == ["drama"]


@pytest.mark.parametrize("name", ODD_NAMES)
def test_every_name_can_be_added_and_removed(sheet, name):
    sheet.open(["First", name])
    sheet.press(CHIPS, name)
    assert sheet.tags() == [name]
    sheet.open(current=["First", name])
    sheet.press(ROWS, name)
    assert sheet.tags() == ["First"]


def test_two_presses_that_come_at_once_are_both_shown(sheet, monkeypatch):
    """Each call of the helper runs in a thread of its own."""
    sheet.open()
    second = sheet.lists[CHIPS].press("Comedy")
    other = threading.Thread(target=lambda: sheet.edit.COMMANDS[second[0]](*second[1:]))
    write_rows = sheet.edit.kodi.write_rows

    def interrupted(*rows):
        if not other.ident:
            other.start()
            other.join(0.3)
        write_rows(*rows)

    monkeypatch.setattr(sheet.edit.kodi, "write_rows", interrupted)
    sheet.press(CHIPS, "Action")
    other.join()
    for shown in sheet.lists.values():
        shown.read_labels()
    assert sheet.lists[ROWS].seen() == sheet.tags() == ["Action", "Comedy"]
    assert sheet.lists[CHIPS].seen() == ["Drama", "Horror"]
