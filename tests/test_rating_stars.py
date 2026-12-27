"""The stars of the rating take a tap."""
import xml.etree.ElementTree as ET


def test_the_stars_take_a_tap_without_a_pointer(skin_built):
    sheet = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml").getroot()
    stars = [node for node in sheet.iter("control") if node.get("id") in {str(number) for number in range(7720, 7731)}]
    assert len(stars) == 11
    assert not [node.get("id") for node in stars if node.find("visible") is not None]
