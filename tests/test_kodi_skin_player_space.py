import xml.etree.ElementTree as ET

import pytest


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_player_space_follows_audio_on_every_side_menu_page(skin_built, canvas):
    folder = skin_built / canvas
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
        if name in ("MyVideoNav.xml", "MyMusicNav.xml"):
            assert window.find(".//include[@content='LM_FilesList']") is not None
            window = shared.find("include[@name='LM_FilesList']")
        assert window.find(".//include[@content='LM_PlayerScroll']") is not None, name


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_root_tracks_toolbar_stays_above_the_scrolling_list(skin_built, canvas):
    folder = skin_built / canvas
    music = ET.parse(folder / "MyMusicNav.xml")
    includes = ET.parse(folder / "Includes_LexMedia_Music.xml")
    chips = next(group for group in music.iter("control") if any(node.text == "LM_LibraryHead_music" for node in group.findall("include")))
    list_group = next(group for group in music.iter("control") if group.find("control[@id='51']") is not None)
    collapse = includes.find("include[@name='LM_MusicPageSlide']/definition/animation")
    assert collapse.get("condition") == "$EXP[lm_page_down] + [$PARAM[when]]"
    assert chips.find("include[@content='LM_MusicPageSlide']") is None
    content = music.find(".//control[@id='5000']")
    assert list(content).index(chips) > list(content).index(list_group)
    strip = chips.find("control[@type='button'][@id='5199']")
    assert strip.findtext("visible") == "$EXP[lm_tracks_root]"
    assert strip.findtext("onclick") == "noop"
    assert strip.findtext("ondown") == "51"
    for texture in ("texturefocus", "texturenofocus"):
        assert strip.find(texture).get("colordiffuse") == "$VAR[LM_Profile_background]"
    assert list_group.find("include[@content='LM_MusicPageSlide']") is not None
    assert includes.findtext("expression[@name='lm_tracks_root']") == ("[String.IsEqual(Container.FolderPath,plugin://script.lexmedia/tagtracks?group=tracks) | "
                                                                       "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/tagtracks?group=tracks&page=)]")
    assert "$EXP[lm_tracks_root]" in includes.findtext("expression[@name='lm_tag_root']")
    down = includes.findtext("expression[@name='lm_page_down']")
    assert "$EXP[lm_tracks_root] + Integer.IsEqual(Container(51).CurrentItem,6)" in down
    assert "lm_player_space" not in down
    assert "ControlGroup(519).HasFocus" in down
    scroll = list_group.findall("include[@content='LM_PlayerScroll']")
    assert "!$EXP[lm_tracks_root]" in scroll[0].findtext("param[@name='when']")
    assert scroll[1].findtext("param[@name='when']") == "Container(51).Position(9) + $EXP[lm_page_down] + !$EXP[lm_tracks_root]"
    rows = list_group.find("control[@id='51']")
    row_height = float(rows.find("itemlayout").get("height"))
    assert float(rows.findtext("height")) == 10 * row_height
    root_slide, last_row_slide, detail_slide = list_group.findall("include[@content='LM_MusicPageSlide']")
    toolbar_height = float(strip.findtext("height"))
    assert float(root_slide.findtext("param[@name='offset']")) == toolbar_height - float(rows.findtext("top"))
    assert root_slide.findtext("param[@name='when']") == "$EXP[lm_tracks_root]"
    assert float(last_row_slide.findtext("param[@name='offset']")) == -row_height
    assert last_row_slide.findtext("param[@name='when']") == "$EXP[lm_tracks_root] + Container(51).Position(9)"
    assert detail_slide.findtext("param[@name='when']") == "!$EXP[lm_tracks_root]"
    assert float(scroll[2].findtext("param[@name='offset']")) == -row_height
    assert scroll[2].findtext("param[@name='when']") == "[Container(51).Position(8) | Container(51).Position(9)] + $EXP[lm_page_down] + $EXP[lm_tracks_root]"
