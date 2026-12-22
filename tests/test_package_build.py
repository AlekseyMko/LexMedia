import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import package  # noqa: E402


def test_build_number_marks_both_addons_and_keeps_the_requirement(tmp_path):
    for name, version in (("skin.lexmedia", "0.1.1"), ("script.lexmedia", "0.2.1")):
        (tmp_path / name).mkdir()
        root = ET.Element("addon", id=name, version=version)
        if name == "skin.lexmedia":
            ET.SubElement(ET.SubElement(root, "requires"), "import", addon="script.lexmedia", version="0.2.1")
        ET.ElementTree(root).write(tmp_path / name / "addon.xml")
    package.stamp(tmp_path, 42)
    skin = ET.parse(tmp_path / "skin.lexmedia/addon.xml").getroot()
    helper = ET.parse(tmp_path / "script.lexmedia/addon.xml").getroot()
    assert (skin.get("version"), helper.get("version")) == ("0.1.1+42", "0.2.1+42")
    assert skin.find("requires/import").get("version") == "0.2.1"
