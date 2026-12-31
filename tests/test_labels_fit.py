"""Labels have the room they need in each of our languages: Kodi cuts the end of a longer one."""
import re
import xml.etree.ElementTree as ET

import pytest
from builder.areas import collected
from builder.assemble import all_strings, text_width
from builder.template import SCALE
from builder.tokens import tokens
from lexmedia import languages

ROLES = {role[0]: role for role in tokens()["type"]["roles"]}


def width(number, code, font):
    """How wide Kodi draws a text of ours, in dp."""
    role, stretch, *special = collected("FONTS")[font]
    _, (size, *_), _, _, drawn, *_ = ROLES[role]
    drawn = special[0].get("drawn", drawn) if special else drawn
    return text_width(all_strings()[number][code], size, bold=drawn == "Bold") * stretch


def dp(control, name):
    return float(control.findtext(name)) / SCALE


@pytest.mark.parametrize("code", languages.CODES)
def test_the_entries_of_the_side_menu_are_not_cut(skin_built, code):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot()
    names = [one.text for variable in includes.findall("variable") if variable.get("name").startswith("LM_NameOf_entry_") for one in variable.findall("value")]
    entries = {number for text in [*names, *(item.findtext("param[@name='label']") for item in includes.iter("include") if item.get("content") == "LM_MenuItem")]
               for number in re.findall(r"\$LOCALIZE\[(31\d+)\]", text)}
    assert {"31940", "31941", "31942", "31944", "31956"} <= entries
    labels = [label for label in includes.find("include[@name='LM_MenuItem']").iter("control") if label.findtext("label") == "$PARAM[label]"]
    assert len(labels) == 4  # beside the bars and alone, each with the ink of the lit entry and of the others
    for label in labels:
        assert {number: wide for number in sorted(entries) if (wide := round(width(number, code, label.findtext("font")))) > dp(label, "width")} == {}
    name = includes.find("include[@name='LM_MenuName']").find(".//control")
    room = float(name.find("width").get("max")) / SCALE - 2 * dp(name, "textoffsetx")
    assert {number: wide for number in sorted({*entries, "31943"}) if (wide := round(width(number, code, name.findtext("font")))) > room} == {}


def art_button(skin_built, ident):
    sheet = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml").getroot()
    button = sheet.find(f".//control[@id='{ident}']")
    return button, button.find("width"), float(button.findtext("textoffsetx") or 0) / SCALE


@pytest.mark.parametrize("code", languages.CODES)
def test_the_buttons_under_the_pictures_are_not_cut(skin_built, code):
    for ident in (904, 905):
        button, box, inset = art_button(skin_built, ident)
        text = width(button.findtext("label")[10:-1], code, button.findtext("font"))
        assert round(text + 2 * inset) <= float(box.get("max") or box.text) / SCALE


@pytest.mark.parametrize("code", languages.CODES)
def test_the_buttons_under_the_pictures_and_their_spinner_fit_in_the_sheet(skin_built, code):
    sheet = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml").getroot()
    row = next(group for group in sheet.iter("control") if group.get("type") == "grouplist" and group.find("control[@id='904']") is not None)
    spinner, *buttons = row.findall("control")
    taken = dp(spinner, "width")
    for ident in (904, 905):
        button, box, inset = art_button(skin_built, ident)
        text = width(button.findtext("label")[10:-1], code, button.findtext("font"))
        taken += dp(row, "itemgap") + max(float(box.get("min")) / SCALE, text + 2 * inset)
    assert [button.get("id") for button in buttons] == ["904", "905"] and taken <= dp(row, "width")
