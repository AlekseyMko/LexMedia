import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin"))


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_radio_offers_grid_and_station_details(skin_built, canvas):
    folder = skin_built / canvas
    window = ET.parse(folder / "MyPVRChannels.xml").getroot()
    assert window.findtext("views") == "50,51,56"
    assert not any("Control.HasFocus(520)" in text for text in window.itertext())
    music = ET.parse(folder / "Includes_LexMedia_Music.xml").getroot()
    includes = {node.text for node in window.iter("include")}
    for density in range(1, 6):
        name = f"LM_StationsView_{density}"
        assert name in includes
        assert music.find(f"include[@name='{name}']/control[@type='panel'][@id='50']") is not None
    assert "LM_StationsList" in includes
    rows = music.find("include[@name='LM_StationsList']/control[@type='list'][@id='51']")
    assert rows.findtext("onup") == "520"
    assert "music_about" in rows.findtext("onright")
    markup = "".join(music.itertext())
    assert "Container(51).ListItem.ChannelName" in markup
    assert "Container(51).ListItem.Plot" in markup
    head = ET.parse(folder / "Includes_LexMedia_Library.xml").find("include[@name='LM_LibraryHead_radio']")
    actions = [node.text for node in head.iter("param") if node.get("name") == "click"]
    for view in (50, 51):
        assert f"NotifyAll(script.lexmedia,radio_view|{view})" in actions
    glow = window.find(".//texture[@diffuse='lexmedia/station_glow.png']")
    assert glow is not None and "lm.radio.blur" in glow.text
    assert (skin_built / "media/lexmedia/station_glow.png").exists()
    keys = ET.parse(skin_built.parent / "lexmedia.xml").find("RadioChannels/keyboard")
    for key in ("escape", "browser_back"):
        assert "radio_back" in keys.findtext(key)
