"""The levels of the settings: what stands in the left and the right column, where the remote leads, and the lists of values."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from builder.areas import settings as pages  # noqa: E402
from builder.template import SCALE
from builder.tokens import tokens
from kodi_walk import decided
from test_kodi_skin_next_episode import window

PROPERTY = "Window(home).Property(lm.settings.{})"


def surface():
    return ET.fromstring(f"<controls>{pages.surface_xml()}</controls>")


@pytest.fixture(scope="module")
def drawn():
    return surface()


def control(root, number):
    return root.find(f".//control[@id='{number}']")


def actions(node, tag):
    return [one.text for one in node.findall(tag)]


def holds(condition, values):
    """Whether a condition of Kodi is true with these properties of Home and settings of the skin."""
    def fact(one):
        if focus := re.fullmatch(r"Control(?:\.HasFocus\((\d+)\)|Group\((\d+)\)\.HasFocus)", one):
            return values.get("focus", "") in focus.groups()
        if text := re.fullmatch(r"String\.Is(?:Empty|Equal)\(((?:Skin\.String|Window\(home\)\.Property)\([\w.]+\)),?(.*)\)", one):
            return values.get(text[1], "") == text[2]
        return {"true": True, "false": False}[one]
    return decided(condition, fact)


def focused(button, values):
    """The properties after a control got the focus."""
    out = dict(values)
    for action in actions(button, "onfocus"):
        name, _, value = action[action.index("(") + 1:-1].removesuffix(",home").partition(",")
        if action.startswith(("SetProperty", "ClearProperty")):
            out[f"Window(home).Property({name})"] = value
    return out


def way(level):
    """What a key does before it leads to a level."""
    return f"SetProperty(lm.settings.way,{level},home)"


def seen(root, values):
    """{number of a list, or the text of a column without one: where its left edge is, in dp}"""
    whole = root.find("control")
    moved = sum(float(one.get("end").split(",")[0]) for one in whole.findall("animation") if holds(one.get("condition"), values))
    found = {}
    for column in whole.findall("control"):
        if holds(column.findtext("visible", "true"), values):
            place = (float(whole.findtext("left")) + moved + float(column.findtext("left", "0"))) / 1.5
            inner = column.find(".//control[@type='grouplist']")  # that of the form moves up with its ticks in a group
            text = column.find("control[@type='textbox']")
            found[int(inner.get("id")) if inner is not None else text.findtext("label") if text is not None else "sample"] = place
    return found


def on_screen(root, values):
    return {name: place for name, place in seen(root, values).items() if 0 <= place < 1280}


def test_the_left_column_has_the_focus_and_the_right_one_shows_what_belongs_to_it(drawn):
    for page in pages.tree():
        for row in pages.page_rows(page):
            values = focused(control(drawn, row["control"]), {})
            right = pages.beside(row)
            wanted = {pages.list_of(page): 88}
            if page in pages.RIGHT:  # these stay where they are, beside the list of the libraries
                wanted = {pages.list_of("manage_libraries"): 88, pages.list_of(page): 88 + 594}
            if right:
                wanted[pages.list_of(right) if right in pages.tree() else "sample" if right.startswith(("sample_", "kodi_")) else pages.text_label(pages.HELP[pages.help_name(row)])] = 88 + 594
            assert on_screen(drawn, values) == wanted, (page, row["id"])


def test_all_columns_have_the_same_width_and_begin_at_the_same_height():
    root = surface()
    lists = [node for node in root.iter("control") if node.get("type") == "grouplist" and int(node.get("id") or 0) >= 5000]
    assert len(lists) == len(pages.tree())
    assert {(float(node.findtext("top")) / SCALE, float(node.findtext("width")) / SCALE) for node in lists} == {(58, 570)}
    whole = root.find("control")
    assert {one.get("end") for one in whole.findall("animation")} == {f"{-594 * SCALE:g},0"}
    assert {one.get("time") for column in whole.findall("control") for one in column.iter("animation") if one.get("effect") == "slide"} == {"0"}  # only a name goes up for a second line, at once


def test_up_and_down_move_nothing(drawn):
    for page in pages.tree():
        places = {on_screen(drawn, focused(control(drawn, row["control"]), {}))[pages.list_of(page)] for row in pages.page_rows(page)}
        assert places == {88 + 594 if page in pages.RIGHT else 88}, page


def test_ok_and_right_go_one_level_deeper_and_left_and_back_return_to_the_row(drawn):
    for page, (level, parent, opener) in pages.tree().items():
        if page == "hub":
            continue
        rows = {str(row["control"]) for row in pages.page_rows(page)}
        for tag in ("onclick", "onright") if page not in pages.RIGHT else ():  # see test_manage_libraries
            first, *rest = [action for action in actions(control(drawn, opener), tag) if "lm.settings." not in action or ".way" in action]
            assert first == way(level)
            targets = [action[9:-1] for action in rest]
            values = any(row["shape"] == "pick" for row in pages.page_rows(page))
            assert set(targets) <= rows if values and targets else targets == [str(pages.list_of(page))], (page, tag)  # a list knows the row that had the focus last
        for number in rows:
            button = control(drawn, number)
            assert actions(button, "onleft") == actions(button, "onback") and actions(button, "onleft")[-2:] == [way(level - 1), str(opener)]
            assert not [node for node in button.findall("onback") if node.get("condition")]
        assert pages.level_of(parent) == level - 1


def test_the_pointer_moves_the_pages_only_with_a_click(drawn):
    """The pointer gives the focus to whatever it passes. Only a key or a click says before that it leads to another level."""
    row = row_of("video_playback", "match_refresh_rate")
    button, passed = control(drawn, row["control"]), {PROPERTY.format("way"): "0"}
    assert pressed(button, "onfocus", passed) == []
    assert "SetProperty(lm.settings.at,1,home)" in pressed(button, "onfocus", {PROPERTY.format("way"): "1"})
    assert "SetProperty(lm.settings.at,1,home)" in pressed(button, "onclick", passed)
    assert not [action for action in pressed(button, "onclick", {PROPERTY.format("way"): "1"}) if "lm.settings" in action]


def test_the_first_page_gets_the_focus_from_another_window_of_the_settings():
    """Kodi gives the focus back to the row that had it when the window closed, which may be on a deeper level than the one that is shown."""
    def opening(page, values):
        window = ET.fromstring(pages.page_window(page).split("?>", 1)[1])
        assert "ClearProperty(lm.settings.way,home)" in actions(window, "onunload")
        return [action for action in pressed(window, "onload", {PROPERTY.format(name): value for name, value in values.items()}) if action.startswith("SetFocus")]
    to_the_list = [f"SetFocus({pages.list_of('hub')})"]
    assert opening("hub", {"page": "1165", "reopen": "1", "way": "0"}) == opening("hub", {"page": "1165", "way": "0"}) == opening("hub", {"page": "1165", "reopen": "1"}) == to_the_list
    assert opening("hub", {}) == opening("hub", {"reopen": "1"}) == opening("hub", {"way": "1"}) == []  # there the row that had the focus last is the right one
    assert opening("manage_libraries", {"reopen": "1"}) == [f"SetFocus({pages.above('manage_libraries')})"]


def test_right_does_nothing_on_a_switch_and_on_a_value(drawn):
    for page in pages.tree():
        for row in pages.page_rows(page):
            if row["shape"] in ("switch", "pick", "key", "action"):
                assert actions(control(drawn, row["control"]), "onright") == ["noop"], row["id"]


def test_advanced_has_a_switch_for_the_entry_of_the_parent_folder(drawn):
    """In a group of its own below the pages of Kodi, in Kodi's words, and showing what Kodi has, wherever that was set."""
    rows = pages.page_rows("advanced")
    switch, = (row for row in rows if row["shape"] == "switch")
    assert switch is rows[-1] and pages.positions(rows)[-2:] == ["last", "only"] and switch["section"] != rows[-2]["section"]
    assert not {"title", "heading"} & switch.keys(), "no text of ours"
    button = control(drawn, switch["control"])
    assert (button.get("type"), button.findtext("label"), button.findtext("selected")) == ("radiobutton", "$LOCALIZE[13306]", "System.GetBool(filelists.showparentdiritems)")
    assert pressed(button, "onclick", {PROPERTY.format("way"): "1"}) == ["LexMedia(parent_items)"] and actions(button, "onright") == ["noop"]
    assert pages.kodi_window(switch) == pages.beside(switch) == ""


def test_right_opens_every_page_of_advanced_as_ok_does(drawn):
    rows = [row for row in pages.page_rows("advanced") if row["shape"] == "page"]
    assert "advanced_coreelec" in [row["id"] for row in rows]
    for row in rows:
        button = control(drawn, row["control"])
        assert pressed(button, "onright", {}) == pressed(button, "onclick", {}) != ["noop"], row["id"]
    coreelec = control(drawn, next(row["control"] for row in rows if row["id"] == "advanced_coreelec"))
    assert actions(coreelec, "onright") == ["RunAddon(service.coreelec.settings)"]


def test_a_list_of_values_opens_on_the_value_that_applies(drawn):
    spacing = next(row for row in pages.page_rows("appearance") if row["id"] == "grid_spacing")
    opener = control(drawn, spacing["control"])
    first = pages.page_rows("pick_grid_spacing")[0]["control"]
    for value, wanted in (("tight", first), ("", first + 1), ("spacious", first + 2)):
        for tag in ("onclick", "onright"):
            assert pressed(opener, tag, {"Skin.String(grid_spacing)": value}) == [way(2), f"SetFocus({wanted})"]


def test_a_value_is_set_in_place_and_only_the_one_that_applies_has_a_check(drawn):
    for page in pages.tree():
        for row in pages.page_rows(page):
            if row["shape"] == "pick":
                button = control(drawn, row["control"])
                assert button.get("type") == "radiobutton" and actions(button, "onclick")
                assert not any("Focus" in action or "ReloadSkin" in action for action in actions(button, "onclick"))
                assert button.findtext("textureradioonnofocus") == button.findtext("textureradioonfocus") == "lexmedia/icons/SetCheck.png"
                assert not button.findtext("textureradiooffnofocus") and not button.findtext("textureradioofffocus")
                assert (button.findtext("selected") == "false") == (page == "pick_custom_theme")  # a theme to start from is no value


def test_no_choice_opens_the_panel(drawn):
    rows = [row for page in pages.tree() for row in pages.page_rows(page)]
    assert not [row["id"] for row in rows for action in actions(control(drawn, row["control"]), "onclick") if "choice" in action or "choose" in action]


def test_the_rows_of_appearance():
    rows = pages.page_rows("appearance")
    names = {number: [row["title"]["de"] for row in rows if row["section"] == number] for number in range(1, 6)}
    assert names == {
        1: ["Design", "Eigene Farben", "Animationen und Effekte"],
        2: ["Anzeigen als", "Kartengröße", "Kartenabstand", "Bildmaterial für Episoden", "Episodennummern", "Spoiler verbergen", "Gesehen-Markierungen", "Vollständige Karten auf TV"],
        3: ["Beim Fortsetzen eines Titels", "Bei Auswahl einer Episode", "Startseitenreihen zusammenfassen", "Server kennzeichnen"],
        4: ["Schnelle Navigation", "Uhr", "Wetter", "Anzahl ungesehener Elemente"], 5: ["Favoriten zuerst öffnen"]}
    explained = {row["title"]["de"] for row in rows if pages.help_name(row)}
    assert explained == {"Spoiler verbergen", "Vollständige Karten auf TV", "Startseitenreihen zusammenfassen", "Server kennzeichnen", "Anzahl ungesehener Elemente", "Schnelle Navigation",
                         "Favoriten zuerst öffnen"}


def test_a_choice_that_reloads_the_skin_comes_back_to_the_same_place(drawn):
    """A reload clears the properties of Home. Until the row has the focus again, the setting of the skin says where that was."""
    assert set(pages.reloading()) == {"theme", "pick_language", "pick_view_mode", "pick_custom_theme", *(f"pick_custom_{role}" for role in pages.palette.SIX)}
    for page in pages.reloading():
        row = pages.page_rows(page)[0]
        assert pressed(control(drawn, row["control"]), "onclick", {})[0] == f"Skin.SetString(settings_page,{page})"
        after = on_screen(drawn, {"Skin.String(settings_page)": page})
        assert after == {pages.list_of(page): 88}
        values = focused(control(drawn, row["control"]), {})
        assert on_screen(drawn, values)[pages.list_of(page)] == 88


def test_numbers_do_not_repeat(drawn):
    ids = [node.get("id") for node in drawn.iter("control") if node.get("id")]
    assert len(ids) == len(set(ids))


def test_kodi_has_room_for_the_variables_of_the_settings(skin_built):
    """Kodi 21 keeps 2499 variables of all windows together, each window counts its own. Beyond that texts are empty and colours wrong."""
    beside = {name for page in ("settings", "settings_page") for name in re.findall(r"\$VAR\[(\w+)", pages.HEADS[page].name)}
    assert beside == {"LM_SettingsTitle"}, "one name for all pages"
    used = set(re.findall(r"\$VAR\[(\w+)", pages.surface_xml())) | beside
    assert len(used) < 90, (len(used), sorted(used))


def test_every_page_of_the_settings_below_the_first_has_the_arrow_back(skin_built, drawn):
    files = ["Settings.xml", *(file.name for file in (skin_built / "xml").glob("Custom_11[67]?_LexMediaSettings*.xml"))]
    assert len(files) == 8
    for file in files:
        root = window(skin_built, file)
        parents = {child: parent for parent in root.iter() for child in parent}
        arrow, = (one for one in root.iter("control") if one.get("id") == "9980")
        conditions = []
        while (arrow := parents.get(arrow)) is not None:
            conditions += [arrow.findtext("visible")] if arrow.tag == "control" and arrow.find("visible") is not None else []
        for page, (level, _, _) in pages.tree().items():
            values = focused(control(drawn, pages.page_rows(page)[0]["control"]), {})
            assert all(holds(condition, values) for condition in conditions) == (level > 0), (file, page)
        assert "9990" not in {one.text for one in root.iter() if one.get("condition") is None}, "Back needs no step of its own here"


def test_kodis_settings_make_room_for_the_player_bar(skin_built):
    window = ET.parse(skin_built / "xml/SettingsCategory.xml").getroot()

    def when(node):
        return node.findtext("include[@content='LM_PlayerScroll']/param[@name='when']")
    below = next(group for group in window.iter("control") if group.find("control[@id='20']") is not None)
    assert when(below) == "true"
    strip = below.find("control[@type='image']")
    assert float(strip.findtext("top")) == 637 * 1.5 and float(strip.findtext("top")) + float(strip.findtext("height")) == 1080
    assert "Container(3).Position" in when(control(window, 9310)) and "Container(5).Position" in when(control(window, 5))


@pytest.mark.parametrize("name", ["SettingsCategory", "DialogAddonSettings", "DialogSettings"])
def test_a_space_without_a_line_is_between_two_groups(skin_built, name):
    space = control(ET.parse(skin_built / "xml" / f"{name}.xml"), 11)
    assert float(space.findtext("height")) > 0 and not space.findtext("texture")


def test_a_custom_colour_is_set_without_a_side_sheet(monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        kept = Mock()
        monkeypatch.setattr(area_settings, "keep_custom", kept)
        monkeypatch.setattr(area_settings, "saved_six", lambda: {"background": "FF000000", "accent": "FFFFFFFF"})
        monkeypatch.setattr(area_settings, "read_kodi", lambda _: "custom")
        monkeypatch.setattr(area_settings, "mirror", Mock())
        area_settings.custom_colour("accent", "FFFF8000")
        kept.assert_called_once_with({"background": "FF000000", "accent": "FFFF8000"})
        assert {"custom_colour", "custom_code", "custom_from"} <= set(area_settings.COMMANDS)


def row_of(page, name):
    return next(row for row in pages.page_rows(page) if row["id"] == name)


def pressed(button, tag, values):
    return [node.text for node in button.findall(tag) if holds(node.get("condition", "true"), values)]


NUMBER_LISTS = {
    "play_next_countdown": ["Off", "3 s", "5 s", "10 s", "15 s", "20 s", "30 s", "Custom"], "rewind_on_resume": ["Off", "3 s", "5 s", "10 s", "Custom"],
    "display_switch_delay": ["Off", "1 s", "2 s", "3 s", "5 s", "Custom"], "auto_skip_delay": ["1 s", "3 s", "5 s", "10 s", "15 s", "20 s", "30 s", "Custom"],
    "sleep_timer_duration": ["5 min", "10 min", "15 min", "30 min", "45 min", "60 min", "90 min", "120 min", "180 min", "240 min", "Custom"],
    "seek_time_small": ["5 s", "10 s", "15 s", "20 s", "30 s", "45 s", "60 s", "Custom"], "seek_time_large": ["10 s", "15 s", "20 s", "30 s", "45 s", "60 s", "90 s", "120 s", "Custom"],
    "subtitle_font_size": ["24", "30", "36", "42", "48", "54", "60", "66", "72", "Custom"], "subtitle_position": ["Top", *(f"{at}%" for at in range(10, 100, 10)), "Bottom", "Custom"],
    "subtitle_background_opacity": ["Off", "20%", "40%", "60%", "80%", "100%", "Custom"], "subtitle_border_size": ["Off", "1", "2", "3", "4", "5"]}


def in_english(row):
    text = pages.label_of(row)
    text = re.sub(r"\$NUMBER\[(\d+)\]", r"\1", text)
    return re.sub(r"\$LOCALIZE\[(\d+)\]", lambda found: pages.strings()[int(found[1])]["en"], text)


def test_every_number_has_the_same_kind_of_list():
    assert set(NUMBER_LISTS) == {name for name, item in pages.entries().items() if item.get("kind") == "number"}
    for name, wanted in NUMBER_LISTS.items():
        assert [in_english(row) for row in pages.page_rows(f"pick_{name}")] == wanted, name


def test_every_number_that_is_allowed_has_one_row_with_the_check(drawn):
    """One that is no step has it in the last row, beside the number. Kodi's own page of settings offers jumps of 180 s and more."""
    for name in NUMBER_LISTS:
        item, rows = pages.entries()[name], pages.page_rows(f"pick_{name}")
        opener = control(drawn, pages.above(f"pick_{name}"))
        for number in [*range(item["min"], item["max"] + 1), *([180] if name.startswith("seek_") else []), *([""] if item["how"] == "skin" else [])]:
            values = {pages.number_source(item): str(number)}
            chosen = [row for row in rows if holds(row["state"], values)]
            assert len(chosen) == 1, (name, number)
            assert (chosen[0] is rows[-1] and "value" in chosen[0]) == (number != "" and number not in item["steps"]), (name, number)
            assert pressed(opener, "onclick", values)[-1] == f"SetFocus({chosen[0]['control']})"
        assert pressed(opener, "onclick", {})[-1] in {f"SetFocus({row['control']})" for row in rows}, "before the first look at Kodi's settings no value applies"
        if "Custom" in NUMBER_LISTS[name]:
            assert pressed(control(drawn, rows[-1]["control"]), "onclick", {}) == [f"LexMedia(number,{name})"]
            assert rows[-1]["value"] == f"$VAR[LMV_{name}]" and rows[-1]["value_when"] == rows[-1]["state"], "the number is there only while it applies"


def window_of(page):
    return ET.fromstring(pages.page_window(page).split("?>", 1)[1])


def test_the_pointer_over_nothing_does_not_lose_the_row():
    """Kodi gives a key without a focus to the first row of the window, and with Back it closes the window."""
    for page in pages.WINDOWS:
        window = window_of(page)
        below, group = window.find("controls")[0], window.find(f"controls/control[@id='{pages.LIST}']")
        assert below.get("id") == str(pages.CATCHER) and (float(below.findtext("width")) / SCALE, float(below.findtext("height")) / SCALE) == (1280, 720)
        for tag, target in (("onup", pages.LIST), ("ondown", pages.LIST), ("onright", pages.LIST), ("onleft", pages.WAY_UP), ("onback", pages.WAY_UP)):
            assert actions(below, tag) == [str(target)], tag  # an Action here would run while this button has the focus, and so call itself for ever
        way_up = window.find(f"controls/control[@id='{pages.WAY_UP}']")
        assert pressed(way_up, "onfocus", {PROPERTY.format("row"): "150"}) == [pages.FOLD_MENU, f"SetFocus($INFO[{PROPERTY.format('row')}])", "Action(Left)"]  # by way of the group the key would come first
        assert pressed(way_up, "onfocus", {}) == [pages.FOLD_MENU, f"SetFocus({pages.PANE})", "Action(Left)"]
        assert actions(below, "onclick") == [f"SetFocus({pages.LIST})"] and actions(below, "onfocus") == [pages.FOLD_MENU]
        default = group.find("defaultcontrol")
        assert (default.text, default.get("always")) == (str(pages.WAY_IN), "true") and group.find("control").get("id") == str(pages.WAY_IN)
        beside = " | ".join(f"Control.HasFocus({number})" for number in (pages.CATCHER, 9980, 5291, 5290, 5292))
        opened = [node.text for node in window.findall("onload") if node.get("condition") == f"{beside} | ControlGroup(9000).HasFocus"]
        top = pages.page_rows(page)[0]
        first = pages.list_of(page) if top.get("visible") else top["control"]
        assert opened == [f"SetFocus({pages.LIST if page == 'hub' else first})"], "a window that opens has a row with the focus"


def test_the_way_in_leads_to_the_row_that_had_the_focus(drawn):
    way_in = ET.fromstring(pages.way_in_xml())
    for page in pages.tree():
        for row in pages.page_rows(page):
            values = focused(control(drawn, row["control"]), {})
            assert pressed(way_in, "onfocus", values) == [pages.FOLD_MENU, f"SetFocus($INFO[{PROPERTY.format('row')}])"] and values[PROPERTY.format("row")] == str(row["control"])
    assert pressed(way_in, "onfocus", focused(control(drawn, pages.PROFILE), {})) and pressed(way_in, "onfocus", {}) == [pages.FOLD_MENU, f"SetFocus({pages.PANE})"]


def test_the_profile_is_left_the_way_the_power_menu_does_it(drawn, skin_built):
    """The login screen alone does not load the profile again that is already there: Kodi stops its services and stays on that screen. And
    System.LogOff of the window itself crashes Kodi 21.3 while a station plays."""
    menu = ET.parse(skin_built / "xml/DialogButtonMenu.xml").getroot()
    assert actions(control(drawn, pages.PROFILE), "onclick") == ["LexMedia(switch_profile)"]
    assert "NotifyAll(script.lexmedia,switch_profile)" in [node.text for node in menu.iter("onclick")]
    assert [path.name for path in (skin_built / "xml").glob("*.xml") if "System.LogOff" in path.read_text(encoding="utf-8")] == []


def test_a_row_that_the_pointer_only_passes_in_the_right_column_is_not_remembered(drawn):
    button = control(drawn, row_of("video_playback", "match_refresh_rate")["control"])
    remember = f"SetProperty(lm.settings.row,{button.get('id')},home)"
    assert remember not in pressed(button, "onfocus", {PROPERTY.format("way"): "0"})
    assert remember in pressed(button, "onfocus", {PROPERTY.format("way"): "1"}) and remember in pressed(button, "onclick", {PROPERTY.format("way"): "0"})


def test_the_side_menu_and_the_player_bar_lead_back_below_the_first_level(skin_built):
    blocked = "$EXP[lm_menu_blocked]"
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot()
    keys = includes.find("include[@name='LM_MenuBlocked']/definition")
    assert {node.get("condition") for node in keys} == {blocked}
    assert [(node.tag, node.text) for node in keys] == [("onup", str(pages.LIST)), ("ondown", str(pages.LIST)), ("onleft", str(pages.WAY_UP)), ("onback", str(pages.WAY_UP))]
    buttons = [node for node in includes.iter("control") if node.find("include[@content='LM_MenuBlocked']") is not None]
    assert {node.get("id") for node in buttons} == {"$PARAM[id]", "9010"}
    for button in buttons:
        ways = [node.get("content") or node.tag for node in button if node.tag in ("onup", "ondown", "onleft") or node.get("content") == "LM_MenuBlocked"]
        assert ways[0] == "LM_MenuBlocked", "Kodi goes to the first control that a key names"
    assert includes.findtext("expression[@name='lm_menu_open']").endswith(f"![{blocked}]")
    assert {node.findtext("param[@name='content']") for page in pages.WINDOWS for node in window_of(page).iter("include") if node.get("content") == "LM_SideMenu"} == {str(pages.LIST)}
    music = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot()
    bar = [node for node in music.iter("control") if any(one.text == "9009" for one in node.findall("onback"))]
    assert len(bar) > 5
    for button in bar:
        remembered = [node.get("condition") for node in button.findall("onfocus") if node.text == f"SetProperty(lm.before.bar,$INFO[{PROPERTY.format('row')}],home)"]
        assert remembered == [f"Control.IsVisible({pages.CATCHER})"], "the pointer comes to the bar without a word about the row"
    left = next(node for node in bar if node.get("id") == "8000").findall("onleft")
    assert [(node.text, node.get("condition")) for node in left[1:]] == [(str(pages.WAY_UP), blocked), ("9000", None)]


def test_the_texts_below_a_list_and_beside_a_value(drawn):
    boxes = [node.findtext("label") for node in drawn.iter("control") if node.get("type") == "textbox"]
    for name in (*pages.UNDER.values(), *pages.VALUE_HELP.values()):
        assert boxes.count(pages.text_label(pages.HELP[name])) == 1, name
    for page, name in pages.UNDER.items():
        inside = drawn.find(f".//control[@id='{pages.list_of(page)}']")
        assert pages.text_label(pages.HELP[name]) in [node.findtext("label") for node in inside.iter("control") if node.get("type") == "textbox"]


KODI_OFFERS = {  # {value: what Kodi's own page of settings calls it, by the number of the text or as it is}
    "audio_channel_limit": {"1": "2.0", "2": "2.1", "3": "3.0", "4": "3.1", "5": "4.0", "6": "4.1", "7": "5.0", "8": "5.1", "9": "7.0", "10": "7.1"},
    "startup_section": {"10000": 513, "10700": 19180, "10702": 19273, "10705": 19183, "10707": 19274, "10001": 0, "10002": 1, "10502": 2, "10025": 3, "10003": 7, "10004": 5,
                        "12600": 8, "10060": 1036, "10024": "$INFO[Skin.String(k_startup_section)]"},  # the last one is a window that Kodi does not offer
    "language": {**dict.fromkeys(pages.entries()["language"]["values"].values(), ""), "resource.language.fi_fi": "$INFO[System.Language]", "resource.language.sr_rs": "$INFO[System.Language]"},
    "sub_ass_override": {"0": 13106, "1": 39156, "2": 39157, "3": 39158}}


def test_a_choice_shows_what_kodi_has_and_checks_nothing_else(drawn):
    variables = {one.get("name"): one for one in ET.fromstring(f"<includes>{pages.value_variables()}</includes>")}
    choices = {name: item for name, item in pages.entries().items() if item["how"] == "kodi" and item["kind"] == "choice" and pages.shown(item)}
    assert set(choices) == set(KODI_OFFERS)
    for name, item in choices.items():
        rows, string = pages.page_rows(f"pick_{name}"), f"Skin.String(k_{name})"
        opener = control(drawn, pages.above(f"pick_{name}"))
        ours = {value: pages.text_label(pages.spoken_option(option)) for option in pages.options(item) for value in [item["values"][option["value"]]]}
        before = next(iter(ours))
        assert not set(ours) & set(item.get("labels", {})), "a name that never shows"
        for held, kodis in {"": "", **KODI_OFFERS[name]}.items():
            values = {string: pages.settingmap.to_original(item, held)}
            text = next(one.text for one in variables[f"LMV_{name}"] if holds(one.get("condition", "true"), values))
            checked = [number for number, row in enumerate(rows) if holds(row["state"], values)]
            wanted = held or before  # empty until the helper has read Kodi's settings
            assert text == ours.get(wanted, f"$LOCALIZE[{kodis}]" if isinstance(kodis, int) else kodis), (name, held)
            assert checked == [number for number, value in enumerate(ours) if value == wanted], (name, held)
            assert pressed(opener, "onclick", values)[-1] == f"SetFocus({rows[(checked or [0])[0]]['control']})", (name, held)


def test_name_and_value_of_a_choice_never_overlap():
    for page in pages.tree():
        for row in pages.page_rows(page):
            if row["shape"] == "choice" and row.get("kind") == "choice":
                name, value = pages.shares(row["id"], 454)
                for code in pages.languages.CODES:
                    words = pages.text_units(row["title"][code], 16)
                    assert all(min(words, name) + min(pages.text_units(one[code], 14), value) <= 454 for one in pages.options(row)), (row["id"], code)


# Kodi's own names for values that our lists lack, at their longest in the languages of its add-ons (branch omega of xbmc/repo-resources)
KODIS = {"startup_section": ("Radioprogrammübersicht", "Gestionnaire des fichiers", "ファイルマネージャー"), "language": ("Chinese (Traditional)", "Portuguese (Brazil)"), "audio_channel_limit": ("7.0",)}


@pytest.mark.parametrize("name", KODIS)
def test_the_names_of_kodi_fit_beside_the_name_of_the_row(drawn, name):
    rows = {row["id"]: row for page in pages.tree() for row in pages.page_rows(page) if row.get("labels") or row.get("other_label")}
    assert set(rows) == set(KODIS)
    button = control(drawn, rows[name]["control"])
    group = next(group for group in drawn.iter("control") if button in list(group))
    value = next(one for one in group if one.findtext("label") == f"$VAR[LMV_{name}]")
    start, width = (float(button.findtext(tag)) for tag in ("textoffsetx", "textwidth"))
    left, room = (float(value.findtext(tag)) for tag in ("left", "width"))
    assert pages.text_room(KODIS[name], 14) * SCALE <= room
    assert start + width <= left, "the name of the row ends where the value begins, however long that is"
    if name != "audio_channel_limit":  # its longest name and its longest value are both in Bulgarian and share what is there
        assert pages.text_room([rows[name]["title"]], 16) * SCALE <= width


def test_all_keys_are_reset_in_the_last_row(drawn):
    row = pages.page_rows("keyboard_shortcuts")[-1]
    assert row["title"]["de"] == "Alle zurücksetzen" and pressed(control(drawn, row["control"]), "onclick", {}) == ["LexMedia(keys_reset)"]


@pytest.fixture
def helper(monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        for name in ("mirror", "write_kodi"):
            monkeypatch.setattr(area_settings, name, Mock())
        monkeypatch.setattr(area_settings.library_list, "tell_skin", Mock())
        monkeypatch.setattr(area_settings, "xbmc", Mock())
        yield area_settings


@pytest.mark.parametrize(("command", "given", "wanted"), [
    ("library_shown", ["movies"], {"hidden": ["movies"]}), ("library_shown", ["radio"], {"hidden": []}), ("in_menu", ["6"], {"no_menu": ["libraries"]}), ("in_menu", ["0"], {"no_menu": ["favourites"]}), ("menu_move", ["4", "-1"], {"order": "1324"}), ("menu_move", ["1", "-1"], {}),
    ("out_of_menu", ["live_tv"], {"no_menu": ["libraries", "live_tv", "favourites"]}), ("library_move", ["0", "1"], {"order": "3142"}), ("library_move", ["3", "-1"], {"order": "1324"}), ("library_move", ["0", "-1"], {})])
def test_the_switches_and_arrows_of_the_libraries_change_the_list(helper, monkeypatch, command, given, wanted):
    """The values come as texts. Twice out of the menu is out of the menu."""
    from lexmedia import libraries
    held = [libraries.from_settings("", {"hide_radio"} if given == ["radio"] else ())]
    monkeypatch.setattr(helper.library_list, "change", lambda how, *more, **named: held.append(how(*more, state=held[-1], **named)))
    for _ in range(2 if command == "out_of_menu" else 1):
        helper.COMMANDS[command](*given)
    digits, _ = libraries.to_settings(held[-1])
    seen = {**held[-1], "order": digits}
    assert seen == {**held[0], "order": "1342", **wanted}


def test_a_typed_code_sets_a_colour_of_the_subtitles(helper, monkeypatch):
    applied = Mock()
    monkeypatch.setattr(helper, "apply", applied)
    monkeypatch.setattr(helper, "typed_colour", lambda title, shown: "FF12AB34")
    monkeypatch.setattr(helper, "current_original", lambda _: "FFFFFFFF")
    helper.colour_code("subtitle_text_color")
    helper.colour_code("subtitle_font_size")
    assert [call.args[1] for call in applied.call_args_list] == ["FF12AB34"]


@pytest.mark.parametrize("theme", tokens()["themes"]["palettes"])
def test_a_colour_whose_code_is_left_as_it_was_stays_the_same(helper, monkeypatch, theme):
    """Nothing is saved, and the theme that is in use stays."""
    six = {role: tokens()["themes"]["palettes"][theme][role] for role in helper.palette.SIX}
    answers = typing(helper, monkeypatch, six)
    for role, value in six.items():
        monkeypatch.setattr(helper, "skin_string", lambda _, held=value: held)
        for typed in ([None], [value], [f"#{value.lower()}"], ["no colour", value], *([[value[2:].lower()]] if value.startswith("FF") else [])):
            for command, name in ((helper.custom_code, role), (helper.colour_code, "subtitle_text_color")):
                answers.offered, answers.typed = [], list(typed)
                command(name)
                assert answers.offered[0] == "#" + (value[2:] if value.startswith("FF") else value) and not answers.typed
                assert [act for act in ("replace_contents", "write_kodi", "mirror", "apply") if getattr(helper, act).called] == [], (role, typed)
                helper.xbmc.executebuiltin.assert_not_called()
                helper.library_list.tell_skin.assert_not_called()


@pytest.mark.parametrize("typed, wanted", [("#FFFFFF", "FFFFFFFF"), ("20ffffff", "20FFFFFF"), ("#1FFF8000", "1FFF8000")])
def test_a_colour_whose_code_is_changed_is_set(helper, monkeypatch, typed, wanted):
    six = {role: tokens()["themes"]["palettes"]["oled"][role] for role in helper.palette.SIX}
    answers = typing(helper, monkeypatch, six)
    monkeypatch.setattr(helper, "skin_string", lambda _: six["outline"])
    answers.typed = [typed, typed]
    helper.custom_code("outline")
    assert json.loads(helper.replace_contents.call_args.args[1]) == {**six, "outline": wanted}
    helper.write_kodi.assert_called_once_with(helper.COLOURS, "custom")
    helper.colour_code("subtitle_text_color")
    assert helper.apply.call_args.args[1] == wanted


def typing(helper, monkeypatch, six):
    """These six as the own colours while another theme is in use. typed: the answers of the keyboard, None for OK on what it offers; offered: what it did."""
    answers = Mock(offered=[], typed=[])

    def keyboard(title, shown):
        answers.offered.append(shown)
        typed = answers.typed.pop(0)
        return shown if typed is None else typed

    monkeypatch.setattr(helper, "xbmcgui", Mock(Dialog=lambda: Mock(input=keyboard)))
    monkeypatch.setattr(helper, "saved_six", lambda: six)
    monkeypatch.setattr(helper, "read_kodi", lambda _: "SKINDEFAULT")
    for name in ("replace_contents", "saved_path", "apply"):
        monkeypatch.setattr(helper, name, Mock())
    return answers


def test_the_contrast_is_written_as_the_language_does():
    from lexmedia import palette
    assert palette.ratio("FFFFFFFF", "FF000000") == palette.ratio("FFFFFFFF", "FF000000", "ja") == "21.0:1"
    assert palette.ratio("FFFFFFFF", "FF000000", "de") == "21,0:1"


def test_a_value_with_a_comma_reaches_the_skin_whole(monkeypatch):
    """Kodi separates the values of a builtin at every comma outside of quotes."""
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        monkeypatch.setattr(area_settings, "xbmc", Mock())
        monkeypatch.setattr(area_settings, "skin_string", lambda name: "")
        area_settings.mirror("custom_contrast", "17,9:1")
        assert [call.args[0] for call in area_settings.xbmc.executebuiltin.call_args_list] == ['Skin.SetString(custom_contrast,"17,9:1")']


def test_kodis_settings_stand_where_our_own_pages_do(skin_built):
    window = ET.parse(skin_built / "xml" / "SettingsCategory.xml").getroot()
    top = lambda number: float(control(window, number).findtext("top")) / SCALE
    title, gap = float(control(window, 14).findtext("height")) / SCALE, float(control(window, 5).findtext("itemgap")) / SCALE
    assert top(9310) == top(5) + title + gap == pages.TOP
    assert top(20) == 645 and float(control(window, 20).findtext("height")) == 48 * SCALE  # level with the power button
    surface = next(group for group in window.iter("control") if any(one.get("effect") == "slide" for one in group.findall("animation")))
    assert float(surface.findtext("left")) == pages.LEFT * SCALE
    lefts = [float(group.findtext("left", "0")) / SCALE for group in surface.findall("control[@type='group']")]
    assert lefts[:3] == [-pages.STEP, 0, pages.STEP] and float(control(window, 6).findtext("left")) == (2 * pages.STEP + 16) * SCALE


def test_the_copy_of_advanced_has_the_rows_of_the_page(skin_built):
    window = ET.parse(skin_built / "xml/SettingsCategory.xml").getroot()
    copy = next(group for group in window.iter("control") if group.findtext("left") == f"{-pages.STEP * 1.5:g}")
    drawn_rows = copy.find("control[@type='grouplist']").findall("control")
    labels = [row.findtext("control[@type='label']/label") for row in drawn_rows]
    rows = pages.page_rows("advanced")
    assert [label for label in labels if label] == [pages.label_of(row) for row in rows]
    height = lambda row: float(row.findtext("height")) / SCALE
    tops = [sum(map(height, drawn_rows[:number])) for number, label in enumerate(labels) if label]
    page = control(surface(), pages.list_of("advanced")).findall("control")
    wanted = [sum(map(height, page[:number])) for number, one in enumerate(page) if one.find("control/label") is not None]
    assert tops == pytest.approx(wanted), "each stands where it stands on the page"


def test_the_switch_in_the_copy_of_advanced_shows_what_kodi_has(skin_built):
    window = ET.parse(skin_built / "xml/SettingsCategory.xml").getroot()
    copy = next(group for group in window.iter("control") if group.findtext("left") == f"{-pages.STEP * 1.5:g}")
    switch = copy.find("control[@type='grouplist']").findall("control")[-1]
    state = "System.GetBool(filelists.showparentdiritems)"
    pictures = {one.findtext("texture"): one.findtext("visible") for one in switch.findall("control[@type='image']")}
    assert {name: when for name, when in pictures.items() if "switch_" in name} == {"lexmedia/xml/dialogs/switch_on.png": state, "lexmedia/xml/dialogs/switch_off.png": f"![{state}]"}
    assert "lexmedia/icons/SetChevronRight.png" not in pictures


def test_left_and_back_let_a_page_of_kodi_glide_away_before_it_closes(skin_out):
    window = ET.parse(skin_out / "skin.lexmedia/xml/SettingsCategory.xml").getroot()
    assert actions(control(window, 5), "onleft") == actions(control(window, 5), "onback") == ["9601"]
    for number in (10, 20):
        for tag in ("onleft", "onback"):
            assert "NotifyAll(script.lexmedia,leave_kodi)" in actions(control(window, number), tag) and actions(control(window, number), tag)[-1] == str(pages.LEAVE)
    assert not [one for one in window.iter("animation") if "WindowClose" in (one.text, one.get("type"))]  # Kodi takes no keys while a window closes
    keys = ET.parse(skin_out / "lexmedia.xml").find("PVRSettings/keyboard")
    assert {node.text for node in keys if not node.get("mod")} == {"Back"}  # PreviousMenu would leave the window at once


@pytest.mark.parametrize("held,key,wanted", [("1", "", ["Action(PreviousMenu)"]), ("1", "Down", ["Action(PreviousMenu)", "Action(Down)"]), ("", "", [])])
def test_a_page_of_kodi_closes_unless_the_way_was_turned_round(helper, monkeypatch, held, key, wanted):
    monkeypatch.setattr(helper.kodi, "home", lambda: Mock(getProperty=lambda _: held))
    helper.leave_kodi(key)
    assert [call.args[0] for call in helper.xbmc.executebuiltin.call_args_list] == wanted


def test_every_movement_is_the_same_in_both_directions(drawn):
    moves = [one for one in drawn.find("control").findall("animation") if one.get("time") != "0"]
    assert moves and {(one.get("time"), one.get("tween"), one.get("easing"), one.get("reversible")) for one in moves} == {("200", "sine", "inout", None)}


def test_the_categories_of_kodi_are_those_of_the_level_that_is_chosen(helper, monkeypatch, tmp_path):
    (tmp_path / "guisettings.xml").write_text("<settings><general><settinglevel>2</settinglevel></general></settings>")
    seen, asked = {}, []
    monkeypatch.setattr(helper, "xbmcvfs", Mock(translatePath=lambda _: str(tmp_path / "guisettings.xml")))
    monkeypatch.setattr(helper.kodi, "home", lambda: Mock(setProperty=seen.__setitem__))
    monkeypatch.setattr(helper.kodi, "call", lambda method, params: asked.append((method, params)) or ({"categories": [{"label": "One"}, {"label": "Two"}]} if params["section"] == "player" else {}))
    helper.kodi_pages()
    sections = ("player", "media", "pvr", "services", "interface", "system", "games")
    assert asked == [("Settings.GetCategories", {"section": section, "level": "advanced"}) for section in sections], "with their settings Kodi could write some of them"
    assert [seen[f"lm.kodi.playersettings.{row}"] for row in (1, 2, 3)] == ["One", "Two", ""] and seen["lm.kodi.gamesettings.1"] == ""


def test_a_string_of_the_skin_is_written_only_when_it_changes(monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        monkeypatch.setattr(area_settings, "xbmc", Mock())
        monkeypatch.setattr(area_settings, "skin_string", lambda name: "5")
        area_settings.mirror("k_one", "5")
        area_settings.mirror("k_two", "6")
        assert [call.args[0] for call in area_settings.xbmc.executebuiltin.call_args_list] == ["Skin.SetString(k_two,6)"]


def test_every_help_text_has_its_own_words_in_every_language():
    for name, words in pages.HELP.items():
        assert set(words) == set(pages.languages.CODES) and all(words.values()), name
        assert name in ("language_short",) or words["de"] != words["en"], name
