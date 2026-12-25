import xml.etree.ElementTree as ET


def test_player_space_follows_audio_on_every_side_menu_page(skin_built):
    folder = skin_built / "xml"
    checked = set()
    for path in folder.glob("*.xml"):
        window = ET.parse(path).getroot()
        if window.tag != "window":
            continue
        controls = window.find("controls")
        if controls is None or not any((n.get("content") or n.text) == "LM_SideMenu" for n in controls.findall("include")):
            continue
        checked.add(path.name)
        assert window.find(".//include[@content='LM_FitAbovePlayer']") is None, path.name
    assert {"Settings.xml", "SettingsCategory.xml", "MyPVRChannels.xml", "Home.xml"} <= checked
    shared = ET.parse(folder / "Includes_LexMedia_Shared.xml")
    scroll = shared.find("include[@name='LM_PlayerScroll']/definition/animation")
    assert scroll.get("effect") == "slide"
    assert "$PARAM[when]" in scroll.get("condition")
    assert shared.find("include[@name='LM_FitAbovePlayer']") is None
    timers = ET.parse(skin_built / "xml" / "Timers.xml")
    assert any("lm.player.anchor" in (node.text or "") for node in timers.iter("onstop"))
    music = ET.parse(folder / "MyMusicNav.xml")
    assert music.find(".//control[@id='5000']/include[@content='LM_PlayerScroll']") is None
    files = ET.parse(folder / "FileManager.xml")
    for ident in (12, 13):
        count = files.find(f".//control[@id='{ident}']")
        assert count.find("visible") is None
        assert float(count.findtext("top")) < float(files.find(".//control[@id='20']/top").text)
    for name in ("Home.xml", "Settings.xml", "MyVideoNav.xml", "MyMusicNav.xml", "Custom_1140_LexMediaLibrary.xml"):
        window = ET.parse(folder / name)
        if name == "Settings.xml":
            window = ET.parse(folder / "Includes_LexMedia_Settings.xml").find("include[@name='LM_SettingsSurface']")
        if name in ("MyVideoNav.xml", "MyMusicNav.xml"):
            assert window.find(".//include[@content='LM_FilesList']") is not None
            window = shared.find("include[@name='LM_FilesList']")
        assert window.find(".//include[@content='LM_PlayerScroll']") is not None, name
