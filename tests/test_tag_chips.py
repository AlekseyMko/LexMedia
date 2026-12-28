"""A press on a chip of a tag list means the name that is drawn on it. Kodi hides and shows the items of such a list at once but reads their labels anew only
about once a second (StaticProvider.cpp), and Container(n).ListItem.Label gives the label that is drawn, not the property it comes from."""
import re
import threading

import pytest
from test_cut_rows import rows_of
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


def test_the_window_alone_gives_the_focus_to_add(sheet):
    """The helper comes later, when the viewer may have gone on."""
    sheet.open(current=["Drama"])
    for number, name in ((CHIPS, "Action"), (ROWS, "Drama")):
        assert {ways[-1] for _, ways in sheet.lists[number].items} == {"SetFocus(851)"}
        sheet.press(number, name)
    assert sheet.done == []


@pytest.fixture
def while_drawn(sheet, monkeypatch):
    """Does the first and, while the helper draws the change, the others. Each call of the helper runs in a thread of its own."""
    def act(first, *others):
        threads, write_rows = [threading.Thread(target=other) for other in others], sheet.edit.kodi.write_rows

        def slow(name, *rows):
            if name == "tagrow" and not threads[0].ident:
                for thread in threads:
                    thread.start()
                    thread.join(0.3)
            write_rows(name, *rows)

        monkeypatch.setattr(sheet.edit.kodi, "write_rows", slow)
        first()
        for thread in threads:
            thread.join()
    return act


@pytest.mark.parametrize("number, current, chips, rows", [(CHIPS, [], ["Drama", "Horror"], ["Action", "Comedy"]), (ROWS, SUGGESTED, [], ["Drama", "Horror"])])
def test_two_presses_that_come_at_once_are_both_shown(sheet, while_drawn, number, current, chips, rows):
    sheet.open([] if current else SUGGESTED, current)
    while_drawn(lambda: sheet.press(number, "Action"), lambda: sheet.press(number, "Comedy"))
    for shown in sheet.lists.values():
        shown.read_labels()
    assert sheet.lists[ROWS].seen() == sheet.tags() == rows
    assert sheet.lists[CHIPS].seen() == chips


def test_a_press_while_the_list_changes_is_not_lost(sheet, monkeypatch):
    sheet.open()
    second, added = threading.Thread(target=lambda: sheet.press(CHIPS, "Comedy")), sheet.edit.tags.added

    def slow(now, name):
        if not second.ident:
            second.start()
            second.join(0.3)
        return added(now, name)

    monkeypatch.setattr(sheet.edit.tags, "added", slow)
    sheet.press(CHIPS, "Action")
    second.join()
    assert sheet.tags() == ["Action", "Comedy"]


@pytest.mark.parametrize("number, current, kept", [(CHIPS, [], ["Action", "Comedy"]), (ROWS, SUGGESTED, ["Drama", "Horror"])])
def test_save_right_after_two_presses_keeps_both(sheet, while_drawn, number, current, kept):
    sheet.open(current=current)
    while_drawn(lambda: sheet.press(number, "Action"), lambda: sheet.press(number, "Comedy"), sheet.edit.tags_save)
    assert sheet.edit.EDIT["values"]["director"] == kept


@pytest.mark.parametrize("number, current, kept", [(CHIPS, [], ["Action", "Western"]), (ROWS, ["Action"], ["Western"])])
def test_add_right_after_a_press_opens_the_keyboard(sheet, while_drawn, number, current, kept):
    sheet.open(current=current)
    sheet.typed = "Western"
    while_drawn(lambda: sheet.press(number, "Action"), sheet.edit.tag_add)
    assert sheet.tags() == kept


@pytest.mark.parametrize("change", [lambda sheet: sheet.press(CHIPS, "Action"), lambda sheet: sheet.press(ROWS, "Drama"), lambda sheet: sheet.edit.tag_add()],
                         ids=["chip", "row", "typed"])
def test_what_is_pressed_in_the_editor_right_after_save_is_done(sheet, while_drawn, change):
    sheet.open(current=["Drama", "Kubrick"])
    sheet.typed = "Western"
    sheet.edit.EDIT["values"]["director"] = ["Kubrick"]
    genre = next(button for button, field in sheet.edit.EDIT["buttons"].items() if field == "genre")
    while_drawn(lambda: change(sheet), sheet.edit.tags_save, sheet.edit.edit_leave, lambda: sheet.edit.edit_field(genre))
    assert len(sheet.asked) == 1 and (sheet.edit.TAGS["mode"], sheet.edit.TAGS["field"]) == ("editor", "genre")


@pytest.fixture
def quick(sheet, monkeypatch):
    """Edit tags, whose Save writes to the library. `meanwhile` happens during the write, `answer` is what Kodi says to it."""
    edit = sheet.edit
    sheet.open()
    monkeypatch.setattr(edit, "load_recent", lambda: {"label": SUGGESTED})
    monkeypatch.setattr(edit.area_library, "changed", lambda **_: None)
    sheet.written, sheet.recent, sheet.meanwhile, sheet.answer = [], [], lambda: None, ("OK", "")

    def ask(method, given):
        sheet.written.append(given["tag"])
        sheet.meanwhile()
        return sheet.answer

    monkeypatch.setattr(edit.kodi, "ask", ask)
    monkeypatch.setattr(edit, "record_recent", lambda field, added: sheet.recent.append(added))
    edit.open_tags("quick", "movie", 7, "label", ["Drama"])
    for shown in sheet.lists.values():
        shown.read_labels()
    sheet.press(CHIPS, "Action")
    return sheet


@pytest.mark.parametrize("change", [lambda sheet: sheet.press(CHIPS, "Comedy"), lambda sheet: sheet.press(ROWS, "Drama"), lambda sheet: sheet.edit.tag_add()],
                         ids=["chip", "row", "typed"])
@pytest.mark.parametrize("answer", [("OK", ""), ({}, "locked")], ids=["saved", "failed"])
def test_nothing_changes_while_save_writes(quick, change, answer):
    quick.typed, quick.answer, quick.meanwhile = "Western", answer, lambda: change(quick)
    quick.edit.tags_save()
    assert quick.written == [["Drama", "Action"]] and quick.tags() == ["Drama", "Action"]
    assert "SetFocus(851)" not in quick.done, "no keyboard was opened"
    assert quick.recent == ([["Action"]] if answer[0] == "OK" else [])


def test_after_a_save_that_failed_the_sheet_goes_on(quick):
    quick.answer = {}, "locked"
    quick.edit.tags_save()
    quick.press(CHIPS, "Comedy")
    quick.answer = "OK", ""
    quick.edit.tags_save()
    assert quick.written[-1] == ["Drama", "Action", "Comedy"] and quick.recent == [["Action", "Comedy"]]


def test_after_a_save_the_next_sheet_takes_changes(quick):
    quick.edit.tags_save()
    quick.edit.open_tags("quick", "movie", 8, "label", [])
    quick.press(CHIPS, "Comedy")
    assert quick.tags() == ["Comedy"]


def test_a_press_from_the_sheet_before_does_not_change_the_next_one(sheet, monkeypatch):
    sheet.open()
    following, added = threading.Thread(target=lambda: sheet.edit.open_tags("editor", "movie", 7, "genre", ["Drama"], 1430)), sheet.edit.tags.added

    def slow(now, name):
        following.start()
        following.join(0.3)
        return added(now, name)

    monkeypatch.setattr(sheet.edit.tags, "added", slow)
    sheet.press(CHIPS, "Action")
    following.join()
    assert (sheet.edit.TAGS["field"], sheet.tags()) == ("genre", ["Drama"])


def test_the_last_row_that_is_seen_is_the_one_a_press_takes(skin_built, scale):
    page = window(skin_built, "Custom_1142_LexMediaSheet.xml")
    rows, buttons = page.find(f".//control[@id='{ROWS}']"), page.find(".//control[@id='8540']")
    around = page.find(".//control[@id='8530']")
    assert rows_of(rows) == 7 and float(rows.findtext("height")) >= 7 * float(rows.find("focusedlayout").get("height"))
    assert float(around.findtext("top")) + float(rows.findtext("height")) <= float(buttons.findtext("top")) == 656 * scale
