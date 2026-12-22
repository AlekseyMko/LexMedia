import sys
from pathlib import Path
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
AREAS = SKIN / "src/areas"


def generated(path, canvas):
    from builder.assemble import names
    from builder.template import fill
    return ET.fromstring(fill((AREAS / path).read_text(), names(canvas), canvas))


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_native_files_playing_labels_keep_their_normal_and_focused_ink(canvas):
    shared = generated("shared/includes.xml", canvas)
    listing = shared.find("include[@name='LM_FilesList']/definition/control[@type='list']")
    for layout in ("itemlayout", "focusedlayout"):
        labels = listing.findall(f"{layout}/control[@type='label']")
        assert [node.findtext("label") for node in labels] == ["$INFO[ListItem.Label]", "$INFO[ListItem.Label2]"]
        for node in labels:
            assert node.findtext("selectedcolor") == node.findtext("textcolor")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_files_is_in_every_rail_order_even_with_an_empty_library(canvas):
    shared = generated("shared/includes.xml", canvas)
    orders = [node for node in shared.findall("include") if node.get("name", "").startswith("LM_MenuLibs_")]
    assert orders
    for order in orders:
        entries = order.findall(".//include[@content='LM_MenuItem']")
        files = [entry for entry in entries if entry.findtext("param[@name='label']") == "$LOCALIZE[744]"]
        assert len(files) == 1, order.get("name")
        entry = files[0]
        assert entry.findtext("param[@name='id']") == "9008"
        assert entry.findtext("param[@name='visible']", "true") == "true"
        assert entry.findtext("param[@name='click']") == "LexMedia(files)"
        by_id = {node.findtext("param[@name='id']"): node for node in entries}
        above = by_id[entry.findtext("param[@name='up']")]
        below = by_id[entry.findtext("param[@name='down']")]
        assert above.findtext("param[@name='down']") == "9008"
        assert below.findtext("param[@name='up']") == "9008"


@pytest.mark.parametrize("choice,active,expected", [
    (0, "", ["ActivateWindow(Videos,sources://video/,return)"]),
    (1, "", ["SetProperty(lm.music.files,1,home)", "ActivateWindow(Music,sources://music/,return)"]),
    (0, "Videos", ["Container.Update(sources://video/,replace)", "SetFocus(50)"]),
    (1, "Music", ["SetProperty(lm.music.files,1,home)", "Container.Update(sources://music/,replace)", "SetFocus(52)"]),
    (-1, "", []),
])
def test_files_chooser_opens_kodi_source_roots(monkeypatch, choice, active, expected):
    monkeypatch.syspath_prepend(str(SKIN / "script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_shared

        engine = Mock()
        engine.getCondVisibility.side_effect = lambda name: name.lower() == f"window.isactive({active})".lower()
        gui = Mock()
        gui.Dialog.return_value.select.return_value = choice
        monkeypatch.setattr(area_shared, "xbmc", engine)
        monkeypatch.setattr(area_shared, "xbmcgui", gui, raising=False)
        area_shared.COMMANDS["files"]()
        gui.Dialog.return_value.select.assert_called_once()
        assert [call.args for call in engine.executebuiltin.call_args_list] == [
            (action, True) if action.startswith("Container.Update(") else (action,) for action in expected
        ]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
@pytest.mark.parametrize("path,ident", [("library/windows/MyVideoNav.xml", "50"),
                                        ("music/windows/MyMusicNav.xml", "52")])
def test_files_are_kodis_own_list_and_remain_reachable_above_audio(canvas, path, ident):
    window = generated(path, canvas)
    assert ident in window.findtext("views").split(",")
    include = window.find(".//include[@content='LM_FilesList']")
    assert include is not None
    assert include.findtext("param[@name='id']") == ident
    shared = generated("shared/includes.xml", canvas)
    rows = shared.find(".//include[@name='LM_FilesList']//control[@type='list']")
    assert rows is not None
    assert rows.get("id") == "$PARAM[id]"
    for tag in ("content", "onclick", "oncontextmenu"):
        assert rows.find(tag) is None
    for layout in ("itemlayout", "focusedlayout"):
        layout_node = rows.find(layout)
        assert layout_node is not None
        assert any("ListItem.Label" in (label.text or "") for label in layout_node.iter("label"))
    heading = shared.find("variable[@name='LM_FilesHeading']")
    assert heading is not None
    for kind, label in (("video", 3), ("music", 2)):
        assert any(f"sources://{kind}/" in value.get("condition", "") and f"$LOCALIZE[{label}]" in value.text
                   for value in heading.findall("value"))
    assert any(label.text == "$VAR[LM_FilesHeading]" for label in shared.find("include[@name='LM_FilesList']").iter("label"))
    assert any(node.text == "9000" for node in rows.findall("onleft"))


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_native_music_files_are_distinguished_from_custom_music_pages(canvas):
    music = generated("music/windows/MyMusicNav.xml", canvas)
    include = music.find(".//include[@content='LM_FilesList']")
    assert include is not None
    assert include.findtext("param[@name='visible']") == "$EXP[lm_music_files]"
    assert any(node.text == "SetFocus(52)" and "lm.music.files" in node.get("condition", "")
               for node in music.findall("onload"))
    for action in music.findall("onunload"):
        if action.text == "ClearProperty(lm.music.files,home)":
            for destination in ("musicplaylist", "visualisation", "videos"):
                assert f"!Window.Next({destination})" in action.get("condition", "")
    timers = ET.parse(AREAS / "music/timers.xml")
    timer = next(node for node in timers.findall("timer") if node.findtext("name") == "lm_page")
    assert "!String.IsEqual(Window(home).Property(lm.music.files),1)" in timer.findtext("start")


def test_native_music_file_context_menu_is_passed_to_kodi(monkeypatch):
    monkeypatch.syspath_prepend(str(SKIN / "script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_music

        engine = Mock()
        engine.getCondVisibility.return_value = True
        monkeypatch.setattr(area_music, "xbmc", engine)
        monkeypatch.setattr(area_music, "label", lambda name: "52" if name == "System.CurrentControlID" else "sources://music/")
        area_music.open_menu("row")
        assert any(call.args[0] == "Action(ContextMenu)" for call in engine.executebuiltin.call_args_list)


@pytest.mark.parametrize("owner", ["music", "radio"])
def test_restoring_a_music_page_exits_files_mode(monkeypatch, owner):
    monkeypatch.syspath_prepend(str(SKIN / "script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_music

        home = Mock()
        home.getProperty.return_value = "/demo/album/"
        monkeypatch.setattr(area_music.kodi, "home", lambda: home)
        monkeypatch.setattr(area_music, "xbmc", Mock())
        monkeypatch.setattr(area_music, "music_roots", lambda: [])
        area_music.restore(owner)
        home.setProperty.assert_any_call("lm.music.files", "")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_set_content_labels_stop_before_the_switch(skin_built, canvas):
    row = ET.parse(skin_built / canvas / "DialogSettings.xml").find(".//control[@type='radiobutton'][@id='8']")
    inset = float(row.findtext("textoffsetx"))
    assert 0 < float(row.findtext("textwidth", "0")) <= float(row.findtext("radioposx")) - 2 * inset
