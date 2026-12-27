"""The stars of the rating take a tap, and no variable of the skin has two meanings."""
import xml.etree.ElementTree as ET

from builder.check import faults


def test_no_variable_has_two_meanings(skin_built):
    assert not [fault for fault in faults(skin_built) if "twice" in fault]


def test_the_stars_take_a_tap_without_a_pointer(skin_built):
    sheet = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml").getroot()
    stars = [node for node in sheet.iter("control") if node.get("id") in {str(number) for number in range(7720, 7731)}]
    assert len(stars) == 11
    assert not [node.get("id") for node in stars if node.find("visible") is not None]
