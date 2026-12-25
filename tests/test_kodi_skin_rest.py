"""At rest Kodi draws nothing anew. An endless animation keeps it drawing."""
import xml.etree.ElementTree as ET


def endless(control):
    return any((one.get("loop") == "true" or one.get("pulse") == "true") and one.get("condition") == "true" for one in control.findall("animation"))


def test_an_endless_animation_stands_in_a_group_that_is_hidden_with_it(skin_built):
    """Kodi 21.3 goes on with the animation of a hidden control and draws its place anew with every frame (CGUIControl::DoProcess, Animate). It does
    not look at what stands in a hidden group."""
    wrong = [f"{path.name}: {control.findtext('texture')} {control.findtext('visible')}" for path in sorted((skin_built / "xml").glob("*.xml"))
             for control in ET.parse(path).iter("control") if endless(control) and control.find("visible") is not None]
    assert wrong == []


def test_the_skin_has_endless_animations_to_look_at(skin_built):
    assert any(endless(control) for path in (skin_built / "xml").glob("*.xml") for control in ET.parse(path).iter("control"))
