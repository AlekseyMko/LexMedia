from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest

AREAS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas"
sys.path.insert(0, str(AREAS.parent.parent))

from builder.assemble import names
from builder.areas.library import page_ways
from builder.areas.settings import ways
from builder.template import fill


@pytest.mark.parametrize("file,control", [
    ("library/windows/Custom_1140_LexMediaLibrary.xml", "50"),
    ("library/windows/Custom_1140_LexMediaLibrary.xml", "55"),
    ("library/windows/Custom_1140_LexMediaLibrary.xml", "70"),
    ("library/windows/Custom_1140_LexMediaLibrary.xml", "75"),
    ("library/windows/Custom_1140_LexMediaLibrary.xml", "60"),
    ("library/windows/Custom_1143_LexMediaPlaylist.xml", "1350"),
    ("library/windows/MyVideoNav.xml", "50"),
    ("music/windows/MyMusicNav.xml", "52"),
    ("dialogs/windows/AddonBrowser.xml", "50"),
    ("dialogs/windows/EventLog.xml", "50"),
])
def test_bottom_container_has_audio_only_bar_route(file, control):
    window = ET.fromstring(fill((AREAS / file).read_text(), names("xml"), "xml"))
    body = window.find(f".//control[@id='{control}']")
    if file in ("library/windows/MyVideoNav.xml", "music/windows/MyMusicNav.xml"):
        assert window.find(".//include[@content='LM_FilesList']/param[@name='id']").text == control
        shared = ET.fromstring(fill((AREAS / "shared/includes.xml").read_text(), names("xml"), "xml"))
        body = shared.find("include[@name='LM_FilesList']/definition/control[@type='list']")
    assert body.find("include[@content='LM_DownToMiniPlayer']") is not None
    assert body.find("ondown").get("condition") is None


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_native_detail_return_only_restores_its_own_destination(canvas):
    source = (AREAS / "library/windows/Custom_1141_LexMediaPage.xml").read_text()
    page = ET.fromstring(fill(source, names(canvas), canvas))
    actions = [node for node in page.findall("onunload") if node.text in {
        "SetProperty(lm.return,1,home)", "LexMedia(page_done)"}]
    assert [node.text for node in actions] == ["LexMedia(page_done)", "SetProperty(lm.return,1,home)"]
    assert all(node.get("condition") == "$EXP[lm_native_detail_return]" for node in actions)
    includes = ET.fromstring(fill((AREAS / "library/includes.xml").read_text(), names(canvas), canvas))
    condition = includes.findtext("expression[@name='lm_native_detail_return']")
    assert "String.IsEmpty(Window(home).Property(lm.return))" in condition
    for window, origin in (("1140", "library"), ("1107", "search"), ("home", "home")):
        assert f"[Window.Next({window}) + String.IsEqual(Window(home).Property(lm.from),{origin})]" in condition


def test_page_shelf_and_mini_player_have_distinct_ids():
    source = (AREAS / "library/windows/Custom_1141_LexMediaPage.xml").read_text()
    assert 'id="8000"' not in source


def test_show_has_separate_episode_and_season_menus_without_a_vertical_stop():
    root = ET.fromstring(fill((AREAS / "library/includes.xml").read_text(), names("xml"), "xml"))
    rows = [node for node in root.findall("include") if node.get("name", "").startswith("LM_Episodes_")]
    assert rows
    for row in rows:
        buttons = {node.findtext("param[@name='id']"): node for node in row.findall(".//include[@content='LM_RoundButton']")}
        assert buttons["859"].findtext("param[@name='click']") == "LexMedia(menu,selection,season)"
        assert buttons["861"].findtext("param[@name='click']") == "LexMedia(menu,selection,episode)"
        assert row.find(".//control[@id='820']/ondown").text == "860"
        seasons = row.find(".//control[@id='820']")
        assert seasons[-1] is buttons["859"]
        assert seasons.find("control[@id='821']/onright") is None
        assert row.find(".//control[@id='860']/onright").text == "861"
    page = ET.fromstring(fill((AREAS / "library/windows/Custom_1141_LexMediaPage.xml").read_text(), names("xml"), "xml"))
    header = next(node for node in page.findall(".//include[@content='LM_RoundButton']") if node.findtext("param[@name='id']") == "806")
    assert header.findtext("param[@name='click']") == "LexMedia(menu,page)"
    assert header.findtext("param[@name='next']") == "SetFocus($VAR[LM_HeaderMenuNext])"


def test_conditional_down_records_the_source_before_the_bar():
    root = ET.fromstring(fill((AREAS / "shared/includes.xml").read_text(), names("xml"), "xml"))
    actions = root.findall("include[@name='LM_DownToMiniPlayer']/definition/ondown")
    assert [action.text for action in actions] == [
        "SetProperty(lm.before.bar,$INFO[System.CurrentControlID],home)", "8000"
    ]
    assert all(action.get("condition") == "Player.HasAudio + [$PARAM[when]]" for action in actions)


def test_page_row_routes_to_bar_only_after_all_lower_rows():
    for way, source, chain in page_ways():
        if way.startswith("Below_"):
            assert chain[-1] == (8000, "Player.HasAudio")
            assert source != 8000
        else:
            assert all(target != 8000 for target, _ in chain)


def test_settings_bottom_routes_skip_hidden_rows_and_keep_no_audio_fallback():
    rows = [{"control": 100}, {"control": 101, "visible": "Skin.HasSetting(test_visible)"}]
    root = ET.fromstring("<control>" + ways("ondown", rows, 0, 1, "noop") + "</control>")
    assert root[0].text == "101"
    assert root[0].get("condition") == "Skin.HasSetting(test_visible)"
    assert root[1].get("content") == "LM_DownToMiniPlayer"
    assert root[1].findtext("param[@name='when']") == "![Skin.HasSetting(test_visible)]"
    assert root[2].text == "noop"


def test_mini_player_up_uses_only_the_saved_origin_when_present():
    root = ET.fromstring(fill((AREAS / "music/includes.xml").read_text(), names("xml"), "xml"))
    player = root.find("include[@name='LM_MiniPlayer']")
    for control_id in range(8000, 8009):
        control = player.find(f".//control[@id='{control_id}']")
        blocked, origin, fallback = control.findall("onup")
        assert (blocked.text, blocked.get("condition")) == ("5000", "$EXP[lm_menu_blocked]")
        assert origin.text == "SetFocus($INFO[Window(home).Property(lm.before.bar)])"
        assert origin.get("condition") == "![$EXP[lm_menu_blocked]] + !String.IsEmpty(Window(home).Property(lm.before.bar))"
        assert fallback.text == "$PARAM[above]"
        assert fallback.get("condition") == "![$EXP[lm_menu_blocked]] + String.IsEmpty(Window(home).Property(lm.before.bar))"


def test_leaving_bar_for_a_menu_destination_discards_the_old_origin():
    root = ET.fromstring(fill((AREAS / "shared/includes.xml").read_text(), names("xml"), "xml"))
    item = root.find("include[@name='LM_MenuItem']")
    control = item.find(".//control[@type='button']")
    actions = [action.text for action in control.findall("onclick")]
    assert actions.index("ClearProperty(lm.before.bar,home)") < actions.index("$PARAM[click]")
