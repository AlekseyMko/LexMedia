import sys
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(ROOT))


@pytest.mark.parametrize("canvas,scale", [("xml", 1.5), ("uhd", 3)])
def test_native_settings_matches_the_settings_pane(skin_built, canvas, scale):
    window = ET.parse(skin_built / canvas / "SettingsCategory.xml")

    def control(ident):
        return window.find(f".//control[@id='{ident}']")

    group = control(9310)
    assert float(group.findtext("left")) == 88 * scale
    for ident, left, width in ((3, 0, 380), (5, 492, 760)):
        pane = control(ident)
        assert float(pane.findtext("left")) == left * scale
        assert float(pane.findtext("width")) == width * scale
        assert float(pane.findtext("itemgap")) == 2 * scale

    for ident in (7, 8, 9, 10, 12, 13, 15, 20):
        row = control(ident)
        for tag, tint in (("texturefocus", "$VAR[LM_FocusFill]"), ("texturenofocus", "$VAR[LM_Profile_surface]")):
            texture = row.find(tag)
            assert texture.text == f"lexmedia/{canvas}/st_row_{'mid' if ident == 10 else 'only'}.png", ident
            assert float(texture.attrib["border"]) == 20 * scale
            assert texture.attrib["colordiffuse"] == tint
        assert row.findtext("focusedcolor") == "$VAR[LM_FocusInk]"
        assert row.findtext("disabledcolor") == "$VAR[LM_Profile_textFaint]"
        if ident != 20:
            assert float(row.findtext("height")) == 56 * scale

    for ident, tag in ((8, "textureradioon"), (9, "textureup"), (20, "textureradioon")):
        assert control(ident).find(tag + "focus").attrib["colordiffuse"] == "$VAR[LM_FocusInk]"
        assert control(ident).find(tag + "disabled").attrib["colordiffuse"] == "$VAR[LM_Profile_textFaint]"

    for ident in (6, 20):
        row = control(ident)
        assert float(row.findtext("top")) + float(row.findtext("height")) <= 720 * scale


@pytest.mark.parametrize("canvas,scale", [("xml", 1.5), ("uhd", 3)])
def test_the_native_categories_end_with_large_corners(skin_built, canvas, scale):
    """Kodi copies every category from control 10; the notches round the first and the last one, Down still leads on to 20."""
    window = ET.parse(skin_built / canvas / "SettingsCategory.xml")
    group = window.find(".//control[@id='9310']")
    assert [child.get("id") for child in group.findall("control")] == ["3", "9311"]
    assert float(group.findtext("itemgap")) == -20 * scale
    assert group.findtext("ondown") == "20"
    end = group.find("control[@id='9311']")
    assert end.findtext("texture") == f"lexmedia/{canvas}/st_notch_bottom.png"
    assert float(end.findtext("height")) == 20 * scale
    start = next(image for image in window.iter("control") if image.findtext("texture") == f"lexmedia/{canvas}/st_notch_top.png")
    assert start.findtext("top") == group.findtext("top")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_addon_and_dialog_settings_keep_their_dialog_rows(skin_built, canvas):
    for name in ("DialogAddonSettings", "DialogSettings"):
        window = ET.parse(skin_built / canvas / f"{name}.xml")
        row = window.find(".//control[@id='7']")
        assert row.findtext("texturenofocus") == f"lexmedia/{canvas}/box12.png"
        assert row.find("texturenofocus").attrib["colordiffuse"] == "01000000"
        assert row.findtext("focusedcolor") == "$VAR[LM_SheetFillInk]"
