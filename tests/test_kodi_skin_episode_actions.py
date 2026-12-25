import sys
from pathlib import Path
import xml.etree.ElementTree as ET
from unittest.mock import Mock, patch

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder.assemble import names
from builder.template import fill


def test_each_visible_episode_has_a_separate_menu_hit_target():
    root = ET.fromstring(fill((SKIN / "src/areas/library/includes.xml").read_text(), names()))
    for density in range(1, 6):
        row = root.find(f"include[@name='LM_Episodes_{density}']/control")
        list_control = row.find("control[@id='860']")
        card = list_control.find("itemlayout")
        step = float(card.get("width"))
        dots = [button for button in row.findall("include[@content='LM_RoundButton']")
                if button.findtext("param[@name='click']").startswith("LexMedia(episode_menu,")]
        assert dots
        first_left = float(dots[0].findtext("param[@name='left']"))
        dot_size = float(dots[0].findtext("param[@name='size']"))
        assert len(dots) == int((float(row.findtext("width")) - first_left - dot_size) / step) + 1
        for slot, dot in enumerate(dots):
            assert dot.findtext("param[@name='click']") == f"LexMedia(episode_menu,{slot},$INFO[Container(860).ListItemPosition({slot}).DBID])"
            assert f"Container(860).ListItemPosition({slot}).DBID" in dot.findtext("param[@name='visible']")
            assert "!Container(860).Scrolling" in dot.findtext("param[@name='visible']")
            assert dot.findtext("param[@name='down']") == f"SetFocus(860,{slot})"
        assert list_control.findtext("onclick") == "LexMedia(episode_ok,$INFO[Container(860).ListItem.DBID])"


def test_native_long_select_is_routed_to_episode_hold_and_dialog_guard():
    root = ET.parse(SKIN / "src/areas/library/keymap.xml").getroot()
    for key in ("return", "enter"):
        assert root.findtext(f"window1141/keyboard/{key}") == "Select"
        assert root.findtext(f"window1141/keyboard/{key}[@mod='longpress']") == "LexMedia(episode_hold)"
        assert root.findtext(f"contextmenu/keyboard/{key}") == "LexMedia(context_ok)"
        assert root.findtext(f"contextmenu/keyboard/{key}[@mod='longpress']") == "LexMedia(context_ok,hold)"


def test_episode_dots_travel_inside_both_thumbnail_layouts():
    root = ET.fromstring(fill((SKIN / "src/areas/library/includes.xml").read_text(), names()))
    shared = ET.fromstring(fill((SKIN / "src/areas/shared/includes.xml").read_text(), names()))
    round_button = shared.find("include[@name='LM_RoundButton']/definition")
    assert round_button.find(".//texturenofocus").get("colordiffuse") == "$PARAM[rest]"
    assert round_button.find(".//control[@type='image']/texture").get("colordiffuse") == "$PARAM[rest_ink]"
    for density in range(1, 6):
        row = root.find(f"include[@name='LM_Episodes_{density}']/control")
        list_control = row.find("control[@id='860']")
        dot = next(button for button in row.findall("include[@content='LM_RoundButton']")
                   if button.findtext("param[@name='id']") == "8660")
        assert dot.findtext("param[@name='rest']") == "00FFFFFF"
        assert dot.findtext("param[@name='rest_ink']") == "00FFFFFF"
        for layout in ("itemlayout", "focusedlayout"):
            thumbnail = list_control.find(f"{layout}/control/control")
            images = {image.findtext("texture"): image for image in thumbnail.findall("control[@type='image']")}
            circle = images["lexmedia/circle.png"]
            icon = images["lexmedia/icons/MoreVert.png"]
            for axis in ("left", "top"):
                origin = float(list_control.findtext(axis)) + float(thumbnail.findtext(axis))
                assert origin + float(circle.findtext(axis)) == float(dot.findtext(f"param[@name='{axis}']"))
                assert float(icon.findtext(axis)) - float(circle.findtext(axis)) == float(dot.findtext("param[@name='inset']"))
            assert circle.findtext("width") == dot.findtext("param[@name='size']")
            assert circle.findtext("height") == dot.findtext("param[@name='size']")
            assert icon.findtext("width") == dot.findtext("param[@name='icon_size']")
            assert icon.findtext("height") == dot.findtext("param[@name='icon_size']")
            assert circle.find("visible") is None and icon.find("visible") is None


@pytest.mark.parametrize("clicked,settled,opened", [("349", True, True), ("338", True, False), ("349", False, False)])
def test_episode_dot_resolves_clicked_visible_item_before_menu(monkeypatch, clicked, settled, opened):
    monkeypatch.syspath_prepend(str(SKIN / "script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_library as area

        labels = {"Container(860).ListItemPosition(2).DBID": "349"}
        kodi = Mock(getInfoLabel=labels.get)
        dialog = Mock()
        monkeypatch.setattr(area, "xbmc", kodi)
        monkeypatch.setattr(area, "page_is_open", lambda: True)
        monkeypatch.setattr(area, "wait_for", lambda condition: settled)
        monkeypatch.setattr(area, "menu_command", dialog)
        area.episode_menu("2", clicked)
        if clicked == "349":
            kodi.executebuiltin.assert_called_once_with("SetFocus(860,2)", True)
        else:
            kodi.executebuiltin.assert_not_called()
        if opened:
            dialog.assert_called_once_with("", "episode", "349")
        else:
            dialog.assert_not_called()
