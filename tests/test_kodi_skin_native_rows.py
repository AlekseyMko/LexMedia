import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from builder.template import SCALE

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(ROOT))


def test_native_settings_matches_our_own_pages(skin_built):
    window = ET.parse(skin_built / "xml" / "SettingsCategory.xml")

    def control(ident):
        return window.find(f".//control[@id='{ident}']")

    for ident in (3, 5):
        assert float(control(ident).findtext("width")) == 570 * SCALE
        assert float(control(ident).findtext("itemgap")) == 2 * SCALE

    for ident in (7, 8, 9, 10, 12, 13, 15, 20):
        row = control(ident)
        for tag, tint in (("texturefocus", "$VAR[LM_FocusFill]"), ("texturenofocus", "$VAR[LM_Profile_surface]")):
            texture = row.find(tag)
            assert texture.text == f"lexmedia/xml/st_row_{'only' if ident == 20 else 'mid'}.png", ident
            assert float(texture.attrib["border"]) == 20 * SCALE
            assert texture.attrib["colordiffuse"] == tint
        assert row.findtext("focusedcolor") == "$VAR[LM_FocusInk]"
        assert row.findtext("disabledcolor") == "$VAR[LM_Profile_textFaint]"
        if ident != 20:
            assert float(row.findtext("height")) == 56 * SCALE

    for ident, tag in ((8, "textureradioon"), (9, "textureup"), (20, "textureradioon")):
        assert control(ident).find(tag + "focus").attrib["colordiffuse"] == "$VAR[LM_FocusInk]"
        assert control(ident).find(tag + "disabled").attrib["colordiffuse"] == "$VAR[LM_Profile_textFaint]"

    for ident in (6, 20):
        row = control(ident)
        assert float(row.findtext("top")) + float(row.findtext("height")) <= 720 * SCALE


def test_the_native_categories_end_with_large_corners(skin_built):
    """Kodi copies every category from control 10; the notches round the first and the last one, Down still leads on to 20."""
    window = ET.parse(skin_built / "xml" / "SettingsCategory.xml")
    group = window.find(".//control[@id='9310']")
    assert [child.get("id") for child in group.findall("control")] == ["3", "9311"]
    assert float(group.findtext("itemgap")) == -20 * SCALE
    assert group.findtext("ondown") == "20"
    end = group.find("control[@id='9311']")
    assert end.findtext("texture") == "lexmedia/xml/st_notch_bottom.png"
    assert float(end.findtext("height")) == 20 * SCALE
    start = next(image for image in window.iter("control") if image.findtext("texture") == "lexmedia/xml/st_notch_top.png")
    assert start.findtext("top") == group.findtext("top")


def test_addon_and_dialog_settings_keep_their_dialog_rows(skin_built):
    for name in ("DialogAddonSettings", "DialogSettings"):
        window = ET.parse(skin_built / "xml" / f"{name}.xml")
        row = window.find(".//control[@id='7']")
        assert row.findtext("texturenofocus") == "lexmedia/xml/box12.png"
        assert row.find("texturenofocus").attrib["colordiffuse"] == "01000000"
        assert row.findtext("focusedcolor") == "$VAR[LM_SheetFillInk]"
