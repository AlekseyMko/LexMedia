"""Kodi takes four names of a static item for its own: such a property is read when the window is made and never again (GUIStaticItem.cpp)."""
import xml.etree.ElementTree as ET

KODIS_OWN = {"label", "label2", "thumb", "icon"}


def test_no_property_of_a_static_item_has_a_name_that_kodi_keeps_for_itself(skin_built):
    stale = {(file.name, one.get("name")) for file in (skin_built / "xml").glob("*.xml") for item in ET.parse(file).getroot().iter("item")
             for one in item.findall("property") if (one.get("name") or "").lower() in KODIS_OWN and "$" in (one.text or "")}
    assert not stale


def test_no_property_of_a_static_item_is_a_bare_number(skin_built):
    """Kodi takes it for the number of a text, with spaces around it too, and puts that text there (CGUIControlFactory::GetInfoLabelFromElement)."""
    translated = {(file.name, one.get("name"), one.text) for file in (skin_built / "xml").glob("*.xml") for item in ET.parse(file).getroot().iter("item")
                  for one in item.findall("property") if (one.text or "").strip().isdigit()}
    assert not translated
