"""Edit details asks before it drops what was changed and not saved."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from test_helper_python_3_8 import Properties

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
FILM = {"title": "Film", "genre": ["Drama"], "studio": ["One", "Two"], "premiered": "2001-02-03", "art": {}}
NOT_SAVED = 726


@pytest.fixture
def editor(monkeypatch):
    """The editor with a film. `answer` is what the viewer says to the question."""
    monkeypatch.syspath_prepend(str(LIB))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_edit as edit

        props, state = Properties(), SimpleNamespace(answer=False, asked=[], done=[], typed="", focus="8007", meanwhile=lambda: None,
                                                    gone=set())

        def yesno(*said, **more):
            state.asked.append(said)
            state.meanwhile()
            return state.answer

        def sees(condition):
            return not state.gone & set(condition.split(" + "))

        monkeypatch.setattr(edit, "xbmc", Mock(executebuiltin=state.done.append, getLocalizedString=lambda number: number, getCondVisibility=sees,
                                               getInfoLabel=lambda name: {"System.CurrentControlID": state.focus}[name],
                                               Keyboard=lambda *_: SimpleNamespace(doModal=lambda: None, isConfirmed=lambda: True, getText=lambda: state.typed)))
        monkeypatch.setattr(edit, "xbmcgui", Mock(Dialog=lambda: SimpleNamespace(yesno=yesno)))
        monkeypatch.setattr(edit.kodi, "home", lambda: props)
        monkeypatch.setattr(edit.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(edit.kodi, "call", lambda *_: {"moviedetails": FILM})
        monkeypatch.setattr(edit.kodi, "ask", lambda *_: ("OK", ""))
        for name in ("load_recent", "record_recent"):
            monkeypatch.setattr(edit, name, lambda *_: {})
        for name in ("playlist_notice", "put"):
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

    page = window(skin_built, "Custom_1144_LexMediaEdit.xml")
    found = [(one.get("id"), [(way.get("condition"), way.text) for way in one.findall("onback")]) for one in page.iter("control")
             if one.get("type") in FOCUSABLE and one.get("id") not in ("9990", "9991", "8160")]
    assert {"1401", "1420", "1427", "1430", "1442", "9980", "9001", "9009"} <= {number for number, _ in found}
    assert not {number for number, ways in found if not any(way == "9990" and condition in (None, "", "Window.IsActive(1144)") for condition, way in ways)}
    out = page.find(".//control[@id='9990']").findall("onback")
    assert [(way.get("condition"), way.text) for way in out] == [(f"!String.IsEmpty({DIRTY})", "9991")], "nothing keeps it in once the changes are gone"


EDITOR, CLEAN = "Window.IsActive(1144)", "String.IsEmpty(Window(home).Property(lm.ed.dirty))"
KEPT_PAGE, NO_KEPT_PAGE = (), tuple(f"String.IsEmpty(Window(home).Property(lm.{name}))" for name in ("pages.home", "pages.movies", "pages.search", "left.music", "left.radio"))


def menu_clicks(includes):
    """{number of an entry of the side menu: what OK does there under these conditions}"""
    from test_listening_bar_skin import holds

    item = includes["LM_MenuItem"]
    usual = {node.get("name"): node.text for node in item.findall("param")}
    ways = [(way.get("condition") or "true", way.text) for button in item.iter("control") if button.get("id") == "$PARAM[id]" for way in button.findall("onclick")]
    entries = {}
    for one in includes["LM_MenuLibs_1234"].iter("include"):
        if one.get("content") == "LM_MenuItem":
            entries[one.findtext("param[@name='id']")] = usual | {node.get("name"): node.text for node in one.findall("param")}

    def filled(text, given):
        return re.sub(r"\$PARAM\[(\w+)\]", lambda name: given.get(name[1], name[0]), text)

    return {number: lambda *true, given=given: [filled(text, given) for condition, text in ways if holds(filled(condition, given), "true", *true)] for number, given in entries.items()}


@pytest.mark.parametrize("left", [KEPT_PAGE, NO_KEPT_PAGE], ids=["a page is kept", "no page is kept"])
def test_every_entry_of_the_side_menu_asks_before_it_does_anything(window, left):
    entries = menu_clicks(window[1])
    assert set(entries) == {"9001", "9002", "9003", "9004", "9005", "9006", "9007", "9008", "9021", "9022", "9023", "9024", "9025"}
    question = ["NotifyAll(script.lexmedia,edit_leave|select)"]
    for number, does in entries.items():
        assert does(EDITOR, *left) == question, number
        without_a_change = does(EDITOR, CLEAN, *left)
        assert question[0] not in without_a_change and len(without_a_change) > 3 and without_a_change == [way for way in does(*left) if way != question[0]], number


SONG = ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Playlist.Length(music),0)")
NO_LYRICS = "String.IsEmpty(MusicPlayer.Lyrics)"


@pytest.mark.parametrize("plays, leaving", [
    pytest.param(SONG, {"8000", "8007", "8008"}, id="song with lyrics"), pytest.param((*SONG, NO_LYRICS), {"8000", "8008"}, id="song without lyrics"),
    pytest.param((*SONG, NO_LYRICS, "PVR.IsPlayingRadio"), {"8000", "8008"}, id="station")])
def test_the_buttons_of_the_bar_that_lead_out_ask_before_they_do_anything(skin_built, plays, leaving):
    from test_kodi_skin_next_episode import window
    from test_listening_bar_skin import clicks

    bar = window(skin_built, "Custom_1144_LexMediaEdit.xml").find(".//control[@id='8100']")
    buttons = {one.get("id"): one for one in bar.iter("control") if one.get("type") == "button"}
    assert set(buttons) == {str(number) for number in range(8000, 8009)}
    usual = {number: clicks(button, EDITOR, CLEAN, *plays) for number, button in buttons.items()}
    assert {number for number, does in usual.items() if any(way.startswith("ActivateWindow") for way in does)} == leaving
    for number, button in buttons.items():
        assert clicks(button, *plays) == usual[number], "in other windows nothing is asked"
        assert clicks(button, EDITOR, *plays) == (["NotifyAll(script.lexmedia,edit_leave|select)"] if number in leaving else usual[number]), number


def test_after_a_yes_the_entry_does_what_it_was_chosen_for(editor):
    editor.type("title", "Other")
    editor.edit.COMMANDS["edit_leave"]("select")
    assert editor.done == ["SetFocus(1400)"] and editor.props["lm.ed.dirty"] == "1"
    editor.answer = True
    editor.edit.COMMANDS["edit_leave"]("select")
    assert editor.done[-1] == "Action(Select)" and not editor.props.get("lm.ed.dirty")


@pytest.mark.parametrize("where", ["", "home", "select"])
def test_after_a_yes_the_rows_show_what_the_editor_holds(editor, where):
    """What the button opens may lead back into the editor, which does not read the title again."""
    editor.type("title", "Other")
    editor.edit.edit_leave(where)
    assert editor.props["lm.ed.1420.value"] == "Other"
    editor.answer = True
    editor.edit.edit_leave(where)
    assert editor.props["lm.ed.1420.value"] == editor.edit.EDIT["values"]["title"] == "Film"


def test_a_row_of_the_side_sheet_does_what_it_was_chosen_for(editor):
    """The sheet stays under the question and has none of the rows of the editor. The pointer that said yes may stand over another row of it."""
    editor.type("title", "Other")
    editor.focus = "873"
    editor.edit.COMMANDS["edit_leave"]("sheet")
    assert editor.done == ["SetFocus(873)"] and editor.props["lm.ed.dirty"] == "1"
    editor.done.clear()
    editor.answer, editor.meanwhile = True, lambda: vars(editor).update(focus="871")
    editor.edit.COMMANDS["edit_leave"]("sheet")
    assert editor.done == ["SetFocus(873)", "Action(Select)"] and not editor.props.get("lm.ed.dirty")


def answer_yes(editor, pressed, **meanwhile):
    editor.type("title", "Other")
    editor.focus, editor.answer = pressed, True
    editor.meanwhile = lambda: vars(editor).update(meanwhile)
    editor.edit.edit_leave("select")
    assert not editor.props.get("lm.ed.dirty")
    return editor.done


@pytest.mark.parametrize("pressed", ["8000", "8007", "8008", "9002"])
def test_what_was_pressed_is_not_pressed_on_a_row_that_got_the_focus(editor, pressed):
    """The last song ends while the question is open: the bar goes, and OK would open the keyboard of the row."""
    assert answer_yes(editor, pressed, focus="1420") == ["Action(Back)"]


@pytest.mark.parametrize("pressed, group", [("8000", "8100"), ("8007", "8100"), ("8008", "8100"), ("9002", "9102")])
def test_what_has_gone_with_the_music_is_not_pressed_though_it_still_has_the_focus(editor, skin_built, pressed, group):
    from test_kodi_skin_next_episode import window

    holder = window(skin_built, "Custom_1144_LexMediaEdit.xml").find(f".//control[@id='{group}']")
    assert holder.findtext("visible") == "$EXP[lm_bar]" and holder.find(f".//control[@id='{pressed}']") is not None
    assert answer_yes(editor, pressed, gone={f"Control.IsVisible({group})"}) == ["Action(Back)"]


@pytest.mark.parametrize("pressed, done", [("8007", "Action(Back)"), ("8000", "Action(Select)"), ("8008", "Action(Select)")])
def test_lyrics_are_not_pressed_when_the_next_song_has_none(editor, pressed, done):
    assert answer_yes(editor, pressed, gone={"!String.IsEmpty(MusicPlayer.Lyrics)"}) == [done]


def test_a_long_back_asks_too():
    keys =ET.parse(LIB.parents[2] / "src/areas/library/keymap.xml").find("window1144/keyboard")
    assert {key.text for key in keys if key.get("mod") == "longpress" and key.tag in ("browser_back", "escape")} == {"LexMedia(edit_leave,home)"}


@pytest.mark.parametrize("key", ["browser_home", "homepage"])
def test_the_home_key_asks_too(key):
    keys = ET.parse(LIB.parents[2] / "src/areas/library/keymap.xml").find("window1144/keyboard")
    assert keys.findtext(key) == "LexMedia(edit_leave,home)"


def test_every_picture_of_the_editor_is_drawn_in_the_shape_the_helper_gives_it(skin_built):
    from lexmedia import artwork, edit

    window = ET.parse(skin_built / "xml/Custom_1144_LexMediaEdit.xml")
    shown = {node.text for node in window.iter("visible")}
    asked = {(1440 + number, artwork.shape(field, kind)) for kind in ("movie", "tvshow", "season", "episode")
             for number, field in enumerate(field for _, fields in edit.sections(kind) for field in fields if field in artwork.NAMES)}
    assert (1440, "poster") in asked and (1440, "wide") in asked
    assert [one for one in sorted(asked) if f"String.IsEqual(Window(home).Property(lm.ed.{one[0]}.shape),{one[1]})" not in shown] == []
