import importlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder.areas import livetv, settings  # noqa: E402


def startup():
    return importlib.import_module("lexmedia.startup")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_tv_channels_share_the_radio_window_and_show_only_while_tv_is_open(skin_built, canvas):
    window = ET.parse(skin_built / canvas / "MyPVRChannels.xml").getroot()
    loads = {node.text: node.get("condition") for node in window.findall("onload")}
    assert loads == {"NotifyAll(script.lexmedia,radio_sort_apply)": "!$EXP[lm_tv]"}
    timers = (skin_built / "xml/Timers.xml").read_text()
    view = timers.split("<name>lm_tv_view</name>")[1].split("</timer>")[0]
    assert f"Container.SetViewMode({livetv.LIST})" in view and "Integer.IsGreater(Container.NumItems,0)" in view
    assert "Control.IsVisible" not in view and "String.IsEqual(Container.Viewmode,$LOCALIZE[19019])" in view
    radio = window.find("controls/control[@id='5000']/control[@type='group']")
    assert radio.findtext("visible") == "!$EXP[lm_tv]"
    assert "LM_StationsList" in {node.text for node in radio.iter("include")}
    includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Livetv.xml").getroot()
    channels = includes.find("include[@name='LM_TvChannels']/control")
    assert channels.findtext("visible") == "$EXP[lm_tv]"
    listing = channels.find(f"control[@type='list'][@id='{livetv.LIST}']")
    assert listing.findtext("onup") == "549"
    assert "ListItem.Progress" in "".join(listing.itertext())


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_guide_is_a_grid_of_the_skin_with_the_head_of_live_tv(skin_built, canvas):
    window = ET.parse(skin_built / canvas / "MyPVRGuide.xml").getroot()
    assert window.findtext("views") == str(livetv.GRID)
    includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Livetv.xml").getroot()
    grid = includes.find(f"include[@name='LM_TvGuide']/control[@type='epggrid'][@id='{livetv.GRID}']")
    assert grid.findtext("orientation") == "vertical" and grid.findtext("onup") == "549"
    for layout in ("rulerlayout", "channellayout", "focusedchannellayout", "itemlayout", "focusedlayout"):
        assert grid.find(layout) is not None, layout
    assert {node.get("id") for node in grid.find("itemlayout")} == {"1", "2"}
    head = includes.find("include[@name='LM_TvHead_guide']")
    clicks = [node.text for node in head.iter("param") if node.get("name") == "click"]
    assert "NotifyAll(script.lexmedia,live_tv_sheet)" in clicks and "SendClick(28)" in clicks
    assert "ActivateWindow(PVRGuideControls)" in clicks
    assert (skin_built / f"media/lexmedia/{canvas}/now_line.png").exists()


def test_without_tv_channels_live_tv_explains_and_leads_to_the_pvr_add_ons(skin_built):
    window = ET.parse(skin_built / "xml" / f"Custom_{livetv.HINT}_LexMediaLiveTv.xml").getroot()
    assert window.get("id") == str(livetv.HINT)
    text = "".join(window.itertext())
    assert "NotifyAll(script.lexmedia,live_tv_addons)" in text
    assert "$LOCALIZE[31181]" in text
    timers = (skin_built / "xml/Timers.xml").read_text()
    assert "lm_tv_arrived" in timers and "NotifyAll(script.lexmedia,live_tv|replace)" in timers
    assert f"Window.IsActive({livetv.HINT}) + PVR.HasTVChannels" in timers
    assert livetv.HINT not in settings.WINDOWS.values()


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_empty_tv_actions_share_the_page_center_and_hide_the_menu_entry(skin_built, canvas):
    folder = skin_built / canvas
    window = ET.parse(folder / f"Custom_{livetv.HINT}_LexMediaLiveTv.xml")
    page = window.find("controls/control[@id='5000']")
    pill = ET.parse(folder / "Includes_LexMedia_Library.xml").find("include[@name='LM_StatePill']")
    group = pill.find("definition/control")
    button = group.find("control[@type='button']")
    defaults = {p.get("name"): p.text for p in pill.findall("param")}
    addons, hide = [defaults | {p.get("name"): p.text for p in item.findall("param")}
                    for item in page.findall("include[@content='LM_StatePill']")]
    assert group.findtext("left") == "$PARAM[left]" and group.findtext("top") == "$PARAM[top]"
    centers = {float(c.findtext("left")) + float(c.findtext("width")) / 2 for c in page.findall("control")}
    for item in (addons, hide):
        assert centers == {float(item["left"]) + float(group.findtext("width")) / 2}
    assert float(addons["top"]) + float(group.findtext("height")) < float(hide["top"])
    note = page.findall("control[@type='label']")[-1]
    assert note.findtext("label") == "$LOCALIZE[31185]"
    assert float(hide["top"]) + float(group.findtext("height")) < float(note.findtext("top"))
    assert window.findtext("defaultcontrol") == page.findtext("defaultcontrol") == addons["id"]
    assert button.findtext("onup") == "$PARAM[up]" and button.findtext("ondown") == "$PARAM[down]"
    assert button.findtext("include[@content='LM_DownToMiniPlayer']/param[@name='when']") == "$PARAM[last]"
    assert (addons["down"], hide["up"]) == (hide["id"], addons["id"])
    assert (addons["last"], hide["last"]) == ("false", "true")
    assert [action.text for action in button.findall("onleft")][-1] == "9000"
    assert [action.text for action in button.findall("onclick")] == ["$PARAM[click]", "$PARAM[then]"]
    assert (addons["label"], addons["click"]) == ("$LOCALIZE[31182]", "NotifyAll(script.lexmedia,live_tv_addons)")
    assert (hide["label"], hide["click"], hide["then"]) == ("$LOCALIZE[31184]", "Skin.SetBool(no_menu_live_tv)", "ReplaceWindow(Home)")
    assert ET.parse(folder / "Includes_LexMedia_Livetv.xml").findtext("expression[@name='lm_menu_live_tv']") == "!Skin.HasSetting(no_menu_live_tv)"


def test_without_any_pvr_add_on_the_start_on_live_tv_opens_home_at_once(skin_built):
    loads = {node.get("condition"): node.text for node in ET.parse(skin_built / "xml/Startup.xml").getroot().findall("onload")}
    assert loads["String.IsEqual(System.StartupWindow,10700) + !System.HasPVRAddon"] == "ReplaceWindow(Home)"
    assert loads["!String.IsEqual(System.StartupWindow,10700) | System.HasPVRAddon"] == "ReplaceWindow($INFO[System.StartupWindow])"


def test_the_side_menu_entry_opens_live_tv_and_can_be_hidden():
    text = (ROOT / "src/areas/shared/includes.xml").read_text()
    block = text.split('<param name="id">9004</param>')[1].split("</include>")[0]
    assert "<param name=\"visible\">$EXP[lm_menu_live_tv]</param>" in block
    assert "<param name=\"click\">LexMedia(live_tv)</param>" in block and ">LiveTv<" in block
    assert "radio" not in block.lower()
    section = text.split('<expression name="lm_section_9004">')[1].split("</expression>")[0]
    assert "tvchannels" in section and "tvguide" in section and "radiochannels" not in section
    search = text.split('<param name="id">9005</param>')[1].split("</include>")[0]
    assert '<param name="u1if">$EXP[lm_menu_live_tv]</param>' in search and '<param name="up">9003</param>' in search
    libraries = text.split('<param name="id">9003</param>')[1].split("</include>")[0]
    assert '<param name="downif">$EXP[lm_menu_live_tv]</param>' in libraries and '<param name="down">9005</param>' in libraries


def test_live_tv_is_on_by_default_and_can_be_hidden_with_the_other_side_menu_settings():
    rows = {row["id"]: row for row in settings.page_rows("appearance")}
    row = rows["menu_live_tv"]
    assert row["section"] == rows["menu_libraries"]["section"]
    assert row["section"] != rows["live_tv_default_favorites"]["section"]
    assert row["state"] == "!Skin.HasSetting(no_menu_live_tv)"
    assert row["click"] == "Skin.ToggleSetting(no_menu_live_tv)"
    assert row["title"]["en"] == "Live TV (beta)" and row["title"]["de"] == "Live-TV (Beta)"
    assert row["description"]["en"] == "Show Live TV in the side menu."
    assert row["description"]["de"] == "Live-TV im Seitenmenü anzeigen."
    assert row["control"] > max(other["control"] for other in rows.values() if not other.get("late"))


def test_the_start_on_live_tv_falls_back_to_home_without_tv_channels():
    leave = startup().leave_empty_start
    assert startup().TV_CHANNELS == 10700
    assert leave(10700, has_tv=False, on_tv=True)
    assert not leave(10700, has_tv=True, on_tv=True)
    assert not leave(10700, has_tv=False, on_tv=False)
    assert not leave(10000, has_tv=False, on_tv=True)


def test_the_placeholder_shows_only_for_a_channel_without_a_logo(skin_built):
    """Kodi 21 wraps every channel icon in image://pvrchannel_tv@<path>/, so the placeholder asks for the encoded slash of a logo's path."""
    includes = ET.parse(skin_built / "xml" / "Includes_LexMedia_Livetv.xml").getroot()
    expressions = {node.get("name"): node.text for node in includes.findall("expression")}
    for name, icon in (("lm_tv_no_logo", "ListItem.Icon"), ("lm_tv_selected_no_logo", f"Container({livetv.LIST}).ListItem.Icon")):
        assert expressions[name] == f"String.IsEmpty({icon}) | [!String.Contains({icon},%2f) + !String.Contains({icon},%252f)]"
        assert "pvrchannel" not in expressions[name]
    channels = includes.find("include[@name='LM_TvChannels']")
    placeholders = [node for node in channels.iter("control") if node.findtext("texture") == "lexmedia/icons/LiveTv.png" and node.findtext("visible")]
    assert {node.findtext("visible") for node in placeholders} >= {"$EXP[lm_tv_no_logo]", "$EXP[lm_tv_selected_no_logo]"}


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_seek_bar_shows_the_channel_chosen_with_up_and_down(skin_built, canvas):
    """Kodi marks a channel with Up and Down in live TV (Player.ShowInfo, Player.ChannelPreviewActive) and switches to it with OK."""
    window = ET.parse(skin_built / canvas / "DialogSeekBar.xml").getroot()
    assert window.findtext("visible").endswith(" | $EXP[lm_tv_banner]")
    assert "LM_TvBanner" in {node.text for node in window.iter("include")}
    includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Livetv.xml").getroot()
    expression = includes.find("expression[@name='lm_tv_banner']").text
    assert "VideoPlayer.Content(LiveTV) + Player.ShowInfo" in expression
    for covered in ("videoosd", "pvrosdchannels", "pvrchannelguide"):
        assert f"Window.IsActive({covered})" in expression
    banner = includes.find("include[@name='LM_TvBanner']/control")
    text = "".join(banner.itertext())
    assert "VideoPlayer.ChannelNumberLabel" in text and "VideoPlayer.ChannelName" in text and "Player.Icon" in text
    assert any(node.findtext("visible") == "Player.ChannelPreviewActive" for node in banner.iter("control"))
