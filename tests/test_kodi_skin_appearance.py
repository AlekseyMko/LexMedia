import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(ROOT))

from builder.areas import settings  # noqa: E402
from builder.assemble import palette, text_width  # noqa: E402

CANVASES = [("xml", 1.5), ("uhd", 3)]
TITLE, BODY = (14, 1.015), (16, 1.045)  # size in dp and stretch of lm_title and lm_body


def width(text, font):
    size, stretch = font
    return text_width(text, size) * stretch


def shape(button):
    return re.search(r"st_row_(\w+)\.png", button.findtext("texturenofocus"))[1]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_a_choice_is_dark_only_while_its_list_has_the_focus(skin_built, canvas):
    includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Dialogs.xml")
    used = set()
    for file in (skin_built / canvas).glob("*.xml"):
        for rows in ET.parse(file).iter("include"):
            if rows.get("content") in ("LM_ChoiceRows", "LM_DetailRows"):
                used.add(rows.findtext("param[@name='list']"))
    assert {"3", "6"} <= used
    for ident in used:
        for name in ("Ink", "Muted"):
            first = includes.find(f"variable[@name='LM_Choice{name}_{ident}']/value")
            assert (first.get("condition"), first.text) == (f"!Control.HasFocus({ident})", f"$VAR[LM_Sheet{name}]")
    for rows in ("LM_ChoiceRows", "LM_DetailRows"):
        layout = includes.find(f"include[@name='{rows}']/definition/focusedlayout")
        colours = {node.text for node in layout.iter("textcolor")}
        assert colours == {"$VAR[LM_ChoiceInk_$PARAM[list]]", "$VAR[LM_ChoiceMuted_$PARAM[list]]"}


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_the_buttons_of_the_addon_settings_fit_in_dutch(skin_built, canvas, scale):
    row = ET.parse(skin_built / canvas / "DialogAddonSettings.xml").find(".//control[@id='9000']")
    labels = ("Standaardinstellingen", "Annuleren", "OK")
    assert sum(max(64, width(label, TITLE) + 40) for label in labels) + 2 * 8 <= float(row.findtext("width")) / scale


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_the_buttons_of_the_addon_information_fit_in_german(skin_built, canvas, scale):
    row = ET.parse(skin_built / canvas / "DialogAddonInfo.xml").find(".//control[@id='9000']")
    updates = row.find("control[@id='13']")
    assert updates.get("type") == "togglebutton"  # a radiobutton is always as wide as its maximum
    assert updates.find("width").text == "auto"
    most = float(row.find("include/param[@name='id'][.='12']/../param[@name='wmax']").text) / scale
    pills = ("Konfigurieren", "Abhängigkeiten", "Aktualisieren", "Deaktivieren", "Deinstallieren")
    taken = (min(most, width("Unterstützte Typen anzeigen", TITLE) + 40) + sum(width(label, TITLE) + 40 for label in pills)
             + width("Automatische Aktualisierung", TITLE) + (2 * float(updates.findtext("textoffsetx")) + float(updates.findtext("left"))) / scale + 6 * 8)
    assert taken <= float(row.findtext("width")) / scale


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_automatic_updates_have_the_switch_of_the_settings(skin_built, canvas, scale):
    row = ET.parse(skin_built / canvas / "DialogAddonInfo.xml").find(".//control[@id='9000']")
    updates, switch = row.find("control[@id='13']"), row.find("control[@id='5013']")
    room, inset = float(updates.findtext("textoffsetx")) / scale, -float(updates.findtext("left")) / scale
    assert row.findtext("usecontrolcoords") == "true"
    assert room - inset == 20  # the space before the text of every other button
    assert room == 12 + 52 + 12  # between text and switch, the switch, after it
    assert updates.find("texturenofocus").get("border").split(",")[0] == f"{(inset + 24) * scale:g}"
    assert updates.findtext("selected") == "Control.HasFocus(13) + ListItem.IsAutoUpdateable"
    assert float(switch.findtext("left")) + float(switch.findtext("width")) == -float(row.findtext("itemgap"))
    assert switches(switch, canvas) == {
        "[ListItem.IsAutoUpdateable] + !Control.HasFocus(13)": ("on", "$VAR[LM_SheetInk]"),
        "[ListItem.IsAutoUpdateable] + Control.HasFocus(13)": ("on", "$VAR[LM_SheetFillInk]"),
        "![ListItem.IsAutoUpdateable] + !Control.HasFocus(13)": ("off", "$VAR[LM_SheetInk]"),
        "![ListItem.IsAutoUpdateable] + Control.HasFocus(13)": ("off", "$VAR[LM_SheetFillInk]")}


def switches(parent, canvas):
    """{when it shows: (state, colour)} of the switch pictures in a control."""
    found = {}
    for image in parent.iter("control"):
        state = re.fullmatch(rf"lexmedia/{canvas}/dialogs/switch_(on|off)\.png", image.findtext("texture") or "")
        if state:
            found[image.findtext("visible")] = (state[1], image.find("texture").get("colordiffuse"))
    return found


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_the_addon_filters_are_switches_that_fit_in_french(skin_built, canvas, scale):
    row = ET.parse(skin_built / canvas / "AddonBrowser.xml").find(".//control[@id='9500']")
    labels = {"7": "Masquer les langues étrangères", "8": "Masquer les éléments incompatibles"}
    taken = sum(width(label, TITLE) + 40 for label in ("Rechercher les mises à jour", "Paramètres")) + 3 * 8
    for ident, setting in (("7", "general.addonforeignfilter"), ("8", "general.addonbrokenfilter")):
        button = row.find(f"control[@id='{ident}']")
        assert button.get("type") == "button"  # its clickable area always is as wide as the button
        blank = button.findtext("label").partition("]")[2]
        assert blank.strip("\N{NO-BREAK SPACE}") == ""
        room = width(blank, TITLE) + float(button.findtext("textoffsetx")) / scale
        assert room == pytest.approx(12 + 52 + 12, abs=1)
        taken += 20 + width(labels[ident], TITLE) + room
        states = switches(row.find(f"control[@id='{5000 + int(ident)}']"), canvas)
        assert {(condition.startswith("!"), state) for condition, (state, _) in states.items()} == {(False, "on"), (True, "off")}
        assert all(f"[System.GetBool({setting})]" in condition for condition in states)
    assert taken <= float(row.findtext("width")) / scale


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_rows_that_switch_something_have_a_switch_and_choices_a_check(skin_built, canvas):
    skin = ET.parse(skin_built / canvas / "SkinSettings.xml")
    assert skin.findtext(".//control[@id='20']/textureradioonfocus") == f"lexmedia/{canvas}/dialogs/switch_on.png"
    assert skin.findtext(".//control[@id='10']/textureradioonfocus") == "lexmedia/icons/Check.png"
    for name, switched in (("Custom_1131_LexMediaPanel.xml", "String.StartsWith(ListItem.Property(choice),toggle:)"),
                           ("script-lexmedia-filters.xml", "String.IsEqual(ListItem.Property(kind),exclude)")):
        rows = ET.parse(skin_built / canvas / name).find(".//control[@id='50']")
        for look in ("itemlayout", "focusedlayout"):
            layout = rows.find(look)
            states = switches(layout, canvas)
            assert len(states) == 2 and all(condition.endswith(f" + {switched}") for condition in states), name
            check = next(image for image in layout.iter("control") if (image.findtext("texture") or "").endswith("Check.png"))
            assert check.findtext("visible").endswith(f" + !{switched}"), name


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_show_higher_levels_ends_before_its_switch_in_hungarian(skin_built, canvas, scale):
    row = ET.parse(skin_built / canvas / "EventLog.xml").find(".//control[@id='22']")
    offset, limit = float(row.findtext("textoffsetx")) / scale, float(row.findtext("textwidth")) / scale
    assert limit - offset < float(row.findtext("radioposx")) / scale
    assert width("Magasabb szintek megjelenítése", BODY) <= limit - 2 * offset


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_an_addon_category_is_centred_and_its_icon_follows_the_text(skin_built, canvas, scale):
    browser = ET.parse(skin_built / canvas / "AddonBrowser.xml").find(".//control[@id='50']")
    for look, ink in (("itemlayout", "$VAR[LM_Profile_text]"), ("focusedlayout", "$VAR[LM_RowInk_50]")):
        layout = browser.find(look)
        icons = {icon.findtext("visible"): icon.find("texture").get("colordiffuse") for icon in layout if icon.find("texture[@fallback]") is not None}
        assert icons == {"$EXP[lm_addon_stock_icon]": ink, "!$EXP[lm_addon_stock_icon]": "FFFFFFFF"}
        name = next(label for label in layout if label.findtext("visible") == "String.IsEmpty(ListItem.AddonSummary)")
        assert (float(name.findtext("top")), float(name.findtext("height"))) == (0, 56 * scale)


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_an_event_is_readable_with_and_without_the_focus(skin_built, canvas):
    window = ET.parse(skin_built / canvas / "EventLog.xml")
    row = window.find(".//control[@id='50']/focusedlayout")
    assert {node.text for node in row.iter("textcolor")} == {"$VAR[LM_RowInk_50]", "$VAR[LM_RowMuted_50]"}
    order = window.find(".//control[@id='4']")
    for tag in ("texturefocus", "texturenofocus"):
        plain, selected = order.find(tag), order.find("alt" + tag)
        assert (plain.text, plain.attrib) == (selected.text, selected.attrib)  # otherwise Kodi takes those of the stock skin


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_fill_of_a_focused_row_keeps_up_with_its_text(skin_built, canvas):
    """Text follows the mouse pointer at once, a picture in a list only with infoupdate: without it a row is white on white."""
    parts = {part.get("name"): part for file in (skin_built / canvas).glob("Includes_LexMedia_*.xml") for part in ET.parse(file).iter("include") if part.get("name")}

    def follows_the_pointer(node):
        if any(re.fullmatch(r"\$VAR\[LM_(?!Profile_)\w*Fill\]", texture.get("colordiffuse", "")) for texture in node.iter("texture")):
            return True
        used = {part.get("content") or part.text for part in node.iter("include") if part is not node}
        return any(follows_the_pointer(parts[name]) for name in used if name in parts)

    checked = set()
    for file in (skin_built / canvas).glob("*.xml"):
        for row in ET.parse(file).iter("focusedlayout"):
            if follows_the_pointer(row):
                assert row.get("infoupdate") == "50", file.name
                checked.add(file.name)
    assert {"EventLog.xml", "AddonBrowser.xml", "Includes_LexMedia_Dialogs.xml", "Includes_LexMedia_Library.xml", "MyPlaylist.xml", "MyMusicNav.xml"} <= checked


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_a_row_under_the_pointer_is_white_only_over_a_video(skin_built, canvas):
    fill = ET.parse(skin_built / canvas / "Includes_LexMedia_Settings.xml").find("variable[@name='LM_SheetFill']")
    values = [(value.get("condition"), value.text) for value in fill.findall("value")]
    assert values[:2] == [("$EXP[lm_pointer] + $EXP[lm_video]", "1FFFFFFF"), ("$EXP[lm_pointer]", "$VAR[LM_Profile_surfaceHighest]")]


def test_icons_and_second_lines_of_a_focused_row_are_readable_in_every_theme(skin_built):
    """The fill of a focused row is the text colour of the theme: a fixed black on it is lost in a light one."""
    themes = sorted((skin_built / "colors").glob("*.xml"))
    assert {"defaults.xml", "light.xml", "paper.xml", "custom.xml"} <= {file.name for file in themes}
    for file in themes:
        colours = {node.get("name"): node.text for node in ET.parse(file).iter("color")}
        fill = colours["lm_focusFill"]
        for role in ("lm_onFocusMuted", "lm_onFocusSoft"):
            seen = palette.pack(255, palette.mixed(colours[role], fill, palette.alpha(colours[role]) / 255))
            assert palette.contrast(seen, fill) >= palette.LOW_CONTRAST, (file.name, role)


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_second_colours_on_the_focus_fill_come_from_the_theme(skin_built, canvas):
    variables = {node.get("name"): [value.text for value in node.findall("value")]
                 for file in (skin_built / canvas).glob("Includes_LexMedia_*.xml") for node in ET.parse(file).iter("variable")}
    muted = [name for name in variables if re.fullmatch(r"LM_(SetMuted|EdValue)_\d+", name)]
    assert {"LM_SetMuted_100", f"LM_SetMuted_{settings.pane_control(0)}", "LM_EdValue_1420"} <= set(muted)
    for name in muted:
        assert "$VAR[LM_Profile_onFocusMuted]" in variables[name], name
    for name in ("LM_FilterMuted", "LM_ListMuted", "LM_TreeMuted", "LM_RowSoft_50", "LM_RowSoft_51"):
        assert variables[name] == ["$VAR[LM_Profile_onFocusSoft]", "$VAR[LM_Profile_textMuted]"], name


@pytest.mark.parametrize("canvas,scale", CANVASES)
def test_the_search_text_starts_where_the_placeholder_does(skin_built, canvas, scale):
    window = ET.parse(skin_built / canvas / "Custom_1107_SearchDialog.xml")
    field = window.find(".//control[@id='2']")
    placeholder = next(label for label in window.iter("control") if label.findtext("label") == "$LOCALIZE[31250]")
    cursor = (float(field.findtext("left")) + float(field.findtext("textoffsetx"))) / scale
    slide = field.find("animation")
    assert slide.get("condition") == "!String.IsEmpty(Control.GetLabel(2).index(1))"
    moved = float(slide.get("end").split(",")[0]) / scale
    start = float(placeholder.findtext("left")) / scale
    assert start == pytest.approx(cursor + moved, abs=0.4)
    assert moved == pytest.approx(width("|", BODY), abs=0.5)
    assert (cursor + moved + float(field.findtext("width")) / scale - 2 * float(field.findtext("textoffsetx")) / scale) <= 1136 + 0.5  # the clear button


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_groups_of_the_main_settings_page_have_large_outer_corners(skin_built, canvas):
    window = ET.parse(skin_built / canvas / "Settings.xml")
    rows = settings.pane_rows()
    found = [shape(window.find(f".//control[@id='{settings.pane_control(number)}']")) for number in range(len(rows))]
    assert found == settings.positions(rows)
    assert found[0] == "first"
    assert any(image.findtext("texture") == f"lexmedia/{canvas}/st_notch_top.png" for image in window.iter("control"))


def test_a_group_ends_with_large_corners_when_its_last_row_hides():
    for page in settings.PAGES:
        rows = settings.page_rows(page)
        for number, position in enumerate(settings.positions(rows)):
            if position == "first":
                assert not rows[number].get("visible"), rows[number]["id"]  # the row after it would need a notch at the top
            hidden_end = settings.last_when(rows, number)
            drawn = settings.row_xml(settings.Canvas("xml"), rows[number] | {"enter": "", "leave": ""}, number, rows, position)
            assert ("st_notch_bottom" in drawn) == bool(hidden_end), rows[number]["id"]
    ends = {row["id"]: settings.last_when(rows, number) for rows in [settings.page_rows("video_playback")] for number, row in enumerate(rows)}
    assert "k_match_refresh_rate" in ends["match_content_resolution"]
    assert "k_audio_channel_limit" in ends["audio_channel_limit"]
    assert not ends["match_refresh_rate"] and not ends["display_switch_delay"]
