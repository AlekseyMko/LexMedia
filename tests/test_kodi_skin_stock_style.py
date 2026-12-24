import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder import assemble, stock


@pytest.fixture(scope="module")
def stock_xml(tmp_path_factory):
    target = tmp_path_factory.mktemp("stock")
    shutil.copytree(SKIN / "src/estuary/xml", target / "xml")
    assemble.patch(target)
    baseline = {file.name: file.read_text() for file in (target / "xml").glob("*.xml")}
    stock.style(target / "xml")
    return baseline, target / "xml"


def read(stock_xml, name):
    return ET.parse(stock_xml[1] / name).getroot()


def test_native_chrome_and_dialogs_use_theme_geometry(stock_xml):
    tree = read(stock_xml, "Includes.xml")
    for name in ("TopBar", "BottomBar"):
        include = tree.find(f"include[@name='{name}']")
        assert any(node.text == "lexmedia/stock/chrome.png" and node.get("colordiffuse") == "lm_background"
                   for node in include.iter("texture"))
    assert tree.find("include[@name='BreadcrumbsLabel']/font").text == "lm_header"
    dialog = tree.find("include[@name='DialogBackgroundCommons']")
    assert dialog.find(".//control[@id='$PARAM[header_id]']/font").text == "lm_header"
    assert all(node.text == "lexmedia/icons/Close.png" for tag in ("textureradiooffnofocus", "textureradioonnofocus")
               for node in dialog.iter(tag))


def test_side_menu_has_theme_surface_and_rounded_focus(stock_xml):
    tree = read(stock_xml, "Includes_MediaMenu.xml")
    assert tree.find("include[@name='MediaMenuItemsCommon']/texturefocus").text == "lexmedia/xml/pill40.png"
    panel = tree.find("include[@name='MediaMenuCommon']")
    assert any(node.text == "lexmedia/xml/box12.png" and node.get("colordiffuse") == "lm_surface"
               for node in panel.iter("texture"))
    assert tree.find("include[@name='MediaMenuLabelCommon']/textcolor").text == "lm_textMuted"


def test_game_pvr_and_weather_fallbacks_have_new_visuals(stock_xml):
    for name in ("GameOSD.xml", "Includes_Games.xml", "Includes_PVR.xml", "View_50_List.xml"):
        tree = read(stock_xml, name)
        assert any(node.text == "lexmedia/xml/ring12.png" and node.get("colordiffuse") == "lm_focusFill"
                   for node in tree.iter() if node.tag in ("texture", "texturefocus"))
    weather = read(stock_xml, "MyWeather.xml")
    assert any(node.text == "lexmedia/xml/box12.png" and node.get("colordiffuse") == "lm_surface"
               for node in weather.iter("texture"))
    defaults = read(stock_xml, "Defaults.xml")
    assert defaults.find("default[@type='button']/texturefocus").text == "lexmedia/stock/action_focus.png"
    assert defaults.find("default[@type='button']/texturenofocus").text == "lexmedia/stock/action_rest.png"


def test_stock_control_ids_actions_conditions_and_special_masks_are_preserved(stock_xml):
    baseline, xml = stock_xml
    behaviour = {"include", "defaultcontrol", "menucontrol", "control", "content", "views", "visible", "enable", "param"}
    for name, old_text in baseline.items():
        old, new = ET.fromstring(old_text), read(stock_xml, name)
        def mechanics(tree):
            return [(node.tag, node.attrib, (node.text or "").strip()) for node in tree.iter()
                    if node.tag in behaviour or node.tag.startswith("on")]
        assert mechanics(old) == mechanics(new), name
        def special_textures(tree):
            return [(node.tag, node.attrib, node.text) for node in tree.iter()
                    if node.tag in ("diffuse", "bordertexture", "progresstexture", "texturecolormask", "texturecolordisabledmask")
                    or (node.text or "").startswith(("calibrate/", "windows/pvr/epg-genres/"))]
        assert special_textures(old) == special_textures(new), name
    for name in ("SettingsScreenCalibration.xml", "Pointer.xml", "SlideShow.xml", "Custom_1104_Fanart.xml"):
        assert (xml / name).read_text() == baseline[name]


def test_stock_chrome_and_action_masks_are_part_of_the_build(monkeypatch):
    monkeypatch.setattr(assemble.areas, "textures", lambda: {})
    monkeypatch.setattr(assemble.areas, "shape_textures", lambda *_: {})
    monkeypatch.setattr(assemble.areas.module("library"), "fine_textures", lambda *_: {})
    monkeypatch.setattr(assemble, "icons", lambda: {})
    pictures = assemble.textures()
    chrome = pictures["stock/chrome"][:, :, 3]
    assert chrome[0, 0] == 255 and chrome[-1, 0] < 5
    rest = pictures["stock/action_rest"][:, :, 3]
    focus = pictures["stock/action_focus"][:, :, 3]
    assert rest[0, 40] == focus[0, 40] == 0
    assert rest[40, 40] == focus[11, 40] == 255
    assert 0 < focus[40, 40] < 30
