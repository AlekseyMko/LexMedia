"""Edit details asks before it drops what was changed and not saved."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
FILM = {"title": "Film", "genre": ["Drama"], "studio": ["One", "Two"], "premiered": "2001-02-03", "art": {}}
NOT_SAVED = 726


@pytest.fixture
def editor(monkeypatch):
    """The editor with a film. `answer` is what the viewer says to the question."""
    monkeypatch.syspath_prepend(str(LIB))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_edit as edit

        props, state = {}, SimpleNamespace(answer=False, asked=[], done=[], typed="")
        home = SimpleNamespace(getProperty=lambda name: props.get(name, ""), setProperty=props.__setitem__, clearProperty=lambda name: props.pop(name, None))

        def yesno(*said, **more):
            state.asked.append(said)
            return state.answer

        monkeypatch.setattr(edit, "xbmc", Mock(executebuiltin=state.done.append, getLocalizedString=lambda number: number,
                                               Keyboard=lambda *_: SimpleNamespace(doModal=lambda: None, isConfirmed=lambda: True, getText=lambda: state.typed)))
        monkeypatch.setattr(edit, "xbmcgui", Mock(Dialog=lambda: SimpleNamespace(yesno=yesno)))
        monkeypatch.setattr(edit.kodi, "home", lambda: home)
        monkeypatch.setattr(edit.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(edit.kodi, "call", lambda *_: {"moviedetails": FILM})
        monkeypatch.setattr(edit.kodi, "ask", lambda *_: ("OK", ""))
        for name in ("load_recent", "record_recent"):
            monkeypatch.setattr(edit, name, lambda *_: {})
        for name in ("playlist_notice", "put", "put_rows"):
            monkeypatch.setattr(edit.area_library, name, Mock())
        edit.open_editor("movie", 7)
        state.done.clear()

        def type_in(field, value):
            state.typed = value
            edit.edit_field(next(button for button, name in edit.EDIT["buttons"].items() if name == field))

        state.edit, state.props, state.type = edit, props, type_in
        yield state


@pytest.mark.parametrize("where, way", [("", "Action(Back)"), ("home", "ActivateWindow(Home)")])
def test_changes_are_dropped_only_after_a_yes(editor, where, way):
    editor.type("title", "Other")
    editor.edit.COMMANDS["edit_leave"](where)
    assert editor.asked == [("Edit details", NOT_SAVED)]
    assert way not in editor.done and editor.edit.EDIT["values"]["title"] == "Other" and editor.props["lm.ed.dirty"] == "1"
    editor.answer = True
    editor.edit.COMMANDS["edit_leave"](where)
    assert len(editor.asked) == 2 and editor.done[-1] == way
    assert not editor.props.get("lm.ed.dirty") and not editor.edit.dirty()


def test_after_a_no_the_focus_is_in_the_editor_again(editor):
    editor.type("title", "Other")
    editor.edit.COMMANDS["edit_leave"]()
    assert editor.done == ["SetFocus(1400)"]


def test_changed_tags_are_asked_about_too(editor):
    editor.edit.open_tags("editor", "movie", 7, "genre", ["Drama"], 1430)
    editor.edit.TAGS["tags"] = ["Drama", "Comedy"]
    editor.edit.tags_save()
    editor.edit.COMMANDS["edit_leave"]()
    assert len(editor.asked) == 1


@pytest.mark.parametrize("changes", [[], [("title", "Other"), ("title", "Film")], ["save"]])
def test_nothing_is_asked_without_a_change(editor, changes):
    for change in changes:
        if change == "save":
            editor.type("title", "Other")
            editor.edit.edit_save()
        else:
            editor.type(*change)
    editor.done.clear()
    editor.edit.COMMANDS["edit_leave"]()
    assert not editor.asked and editor.done == ["Action(Back)"]


def test_nothing_happens_while_a_save_runs(editor):
    editor.type("title", "Other")
    editor.props["lm.ed.saving"] = "1"
    editor.edit.COMMANDS["edit_leave"]()
    assert not editor.asked and not editor.done


def test_a_second_press_does_not_ask_again(editor):
    editor.type("title", "Other")
    with editor.edit.LOCK:
        editor.edit.COMMANDS["edit_leave"]()
    assert not editor.asked and not editor.done


@pytest.fixture(scope="module")
def window(skin_built):
    includes = {}
    for file in (skin_built / "xml").glob("Includes*.xml"):
        includes.update({node.get("name"): node for node in ET.parse(file).iter("include") if node.get("name")})
    return ET.parse(skin_built / "xml/Custom_1144_LexMediaEdit.xml").getroot(), includes


DIRTY, MENU, SAVING = (f"Window(home).Property(lm.{name})" for name in ("ed.dirty", "menu", "ed.saving"))


@pytest.mark.parametrize("values, wanted", [
    ({}, "Action(Back)"), ({MENU: "open"}, "ActivateWindow(Home)"),
    ({DIRTY: "1"}, "NotifyAll(script.lexmedia,edit_leave)"), ({DIRTY: "1", MENU: "open"}, "NotifyAll(script.lexmedia,edit_leave|home)"),
    ({DIRTY: "1", SAVING: "1"}, "SetFocus(1420)"), ({DIRTY: "1", MENU: "open", SAVING: "1"}, "SetFocus(1420)")])
def test_back_asks_the_helper_when_something_was_changed(window, values, wanted):
    from test_kodi_skin_settings_levels import holds

    step = window[0].find(".//control[@id='9990']")
    assert [way.text for way in step.findall("onfocus") if holds(way.get("condition"), values)] == [wanted]


def test_back_that_comes_as_an_action_goes_the_same_way(skin_built):
    """Kodi's own keys, a gamepad and a phone. The step itself has to let Back out of the window."""
    from test_kodi_skin_next_episode import window

    from builder.check import FOCUSABLE

    page = window(skin_built, "xml", "Custom_1144_LexMediaEdit.xml")
    found = [(one.get("id"), [(way.get("condition"), way.text) for way in one.findall("onback")]) for one in page.iter("control")
             if one.get("type") in FOCUSABLE and one.get("id") not in ("9990", "8160")]
    assert {"1401", "1420", "1427", "1430", "1442", "9980", "9001", "9009"} <= {number for number, _ in found}
    assert not {number for number, ways in found if not any(way == "9990" and condition in (None, "", "Window.IsActive(1144)") for condition, way in ways)}
    assert page.find(".//control[@id='9990']").find("onback") is None


def test_home_in_the_side_menu_and_a_long_back_ask_too(window, skin_built):
    """Home in the menu may lead to the page that was left there, but not past the question."""
    page, includes = window
    menu = next(node for node in page.iter("include") if node.get("content") == "LM_SideMenu")
    assert {node.get("name"): node.text for node in menu.findall("param")}["home"] == "NotifyAll(script.lexmedia,edit_leave|home)"
    entries = [{node.get("name"): node.text for node in item.findall("param")} for name, include in includes.items() if name.startswith("LM_MenuLibs_")
               for item in include.iter("include") if item.get("content") == "LM_MenuItem"]
    ways = [entry["leftif"] for entry in entries if entry["id"] == "9001"]
    assert ways and all("![Window.IsActive(1144) + !String.IsEmpty(Window(home).Property(lm.ed.dirty))]" in way for way in ways)
    keys = ET.parse(LIB.parents[2] / "src/areas/library/keymap.xml").find("window1144/keyboard")
    assert {key.text for key in keys if key.get("mod") == "longpress" and key.tag in ("browser_back", "escape")} == {"LexMedia(edit_leave,home)"}


@pytest.mark.parametrize("key", ["browser_home", "homepage"])
def test_the_home_key_asks_too(key):
    keys = ET.parse(LIB.parents[2] / "src/areas/library/keymap.xml").find("window1144/keyboard")
    assert keys.findtext(key) == "LexMedia(edit_leave,home)"
