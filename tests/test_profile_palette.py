import sys
from pathlib import Path
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

import pytest


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        monkeypatch.setattr(area_settings, "xbmc", sys.modules["xbmc"])
        profile = tmp_path / "first"
        monkeypatch.setattr(area_settings, "saved_path", lambda: profile / "custom_theme.json")
        monkeypatch.setattr(area_settings, "read_kodi", lambda _: "custom")
        monkeypatch.setattr(area_settings, "skin_string", lambda _: "custom")
        monkeypatch.setattr(area_settings.library_list, "tell_skin", Mock())
        monkeypatch.setattr(area_settings, "put_string", Mock())
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_settings, "colour_data", lambda: {"stock": {}, "roles": {}})
        monkeypatch.setattr(area_settings, "xbmcvfs", Mock(translatePath=Mock(side_effect=AssertionError)))
        yield area_settings


@pytest.mark.parametrize("chosen,current,wanted", [
    ("forest", "SKINDEFAULT", "forest"), ("forest", "forest", None),
    ("system", "SKINDEFAULT", "light"), ("oled", "SKINDEFAULT", None),
    ("custom", "SKINDEFAULT", None), ("", "SKINDEFAULT", None),
    ("stale", "SKINDEFAULT", None), ("forest", "paper", None),
])
def test_skin_return_recovers_only_a_reset_palette(settings, monkeypatch, chosen, current, wanted):
    monkeypatch.setattr(settings, "skin_string", lambda _: chosen)
    monkeypatch.setattr(settings, "read_kodi", lambda _: current)
    monkeypatch.setattr(settings, "desktop_theme", lambda: "light")
    monkeypatch.setattr(settings.xbmc, "getSkinDir", lambda: "skin.lexmedia")
    write = Mock()
    monkeypatch.setattr(settings, "write_kodi", write)
    settings.restore_theme()
    if wanted:
        write.assert_called_once_with(settings.COLOURS, wanted)
    else:
        write.assert_not_called()


def test_return_does_not_change_other_skin_or_lose_custom_colours(settings, monkeypatch):
    settings.keep_custom(dict.fromkeys(settings.palette.SIX, "FF101010"))
    monkeypatch.setattr(settings, "replace_contents", Mock(side_effect=AssertionError))
    monkeypatch.setattr(settings, "read_kodi", lambda _: "SKINDEFAULT")
    write = Mock()
    monkeypatch.setattr(settings, "write_kodi", write)
    monkeypatch.setattr(settings.xbmc, "getSkinDir", lambda: "skin.estuary")
    settings.restore_theme()
    write.assert_not_called()
    monkeypatch.setattr(settings.xbmc, "getSkinDir", lambda: "skin.lexmedia")
    settings.restore_theme()
    write.assert_called_once_with(settings.COLOURS, "custom")


def test_settings_sync_imports_native_colours_only_after_a_pending_return(settings, monkeypatch):
    monkeypatch.setattr(settings, "skin_string", lambda _: "forest")
    monkeypatch.setattr(settings.xbmc, "getSkinDir", lambda: "skin.lexmedia")
    colours = {settings.COLOURS: "SKINDEFAULT"}
    monkeypatch.setattr(settings, "read_kodi", colours.get)
    monkeypatch.setattr(settings, "write_kodi", colours.__setitem__)
    monkeypatch.setattr(settings.xbmc, "getCondVisibility", lambda _: False)
    settings.expect_theme_reset()
    settings.sync_theme()
    settings.put_string.assert_not_called()
    settings.COMMANDS["restore_theme"]()
    assert colours[settings.COLOURS] == "forest"
    settings.put_string.assert_called_once_with("k_theme", "forest")  # written although nothing changed: Kodi saves its settings with it
    settings.COMMANDS["theme_saved"]()
    colours[settings.COLOURS] = "SKINDEFAULT"
    settings.sync_theme()
    settings.put_string.assert_called_with("k_theme", "oled")


def test_only_confirmed_skin_return_restores_once(settings, monkeypatch):
    with patch.dict(sys.modules, {"xbmcplugin": Mock()}):
        monkeypatch.setattr(settings.xbmc, "Monitor", object)
        from lexmedia import listener, next_episode, parent_items
        monkeypatch.setattr(next_episode, "forget", Mock())
        monkeypatch.setattr(parent_items, "Keeper", Mock())
        observer = Mock()
        observer.art.due = None
        observer.worker = None
        observer.running = []
        observer.waitForAbort.side_effect = [False] * 5 + [True]
        monkeypatch.setattr(listener, "Listener", lambda: observer)
        monkeypatch.setattr(listener, "kodi", Mock())
        monkeypatch.setattr(listener, "library_folders", Mock())
        monkeypatch.setattr(listener, "profile_marks", Mock())
        monkeypatch.setattr(listener, "video_sleep", Mock())
        monkeypatch.setattr(listener.area_music, "scan_of_before", Mock())
        monkeypatch.setattr(listener, "time", Mock(monotonic=Mock(side_effect=range(5))))
        monkeypatch.setattr(listener.xbmc, "getSkinDir", Mock(side_effect=[
            "skin.estuary", "skin.estuary", "skin.lexmedia", "skin.estuary", "skin.lexmedia", "skin.lexmedia", "skin.lexmedia"]))
        monkeypatch.setattr(settings, "skin_in_question", Mock(side_effect=[True, True, False, False]))
        asked = []
        monkeypatch.setattr(settings, "ask_after_queue", lambda command: asked.append(command) or (command == "restore_theme" and settings.theme_pending().unlink()))
        monkeypatch.setattr(listener, "guarded", Mock())
        monkeypatch.setattr(listener.own_keys, "Keys", Mock())
        listener.serve()
        assert [command for command in asked if command != "libraries"] == ["restore_theme"]


def test_custom_palette_is_profile_local(settings, tmp_path, monkeypatch):
    six = {**dict.fromkeys(settings.palette.SIX, "FF101010"), "text": "FFABCDEF"}
    settings.keep_custom(six)
    assert settings.saved_six() == six
    settings.library_list.tell_skin.reset_mock()
    settings.theme_at_start()
    assert settings.library_list.tell_skin.call_args.args[0]["custom_focusFill"] == six["text"]
    monkeypatch.setattr(settings, "saved_path", lambda: tmp_path / "second.json")
    settings.saved_path().write_text("null")
    assert settings.saved_six() == {}
    settings.keep_custom({**six, "text": "FF202020"})
    settings.library_list.tell_skin.reset_mock()
    settings.theme_at_start()
    assert settings.library_list.tell_skin.call_args.args[0]["custom_focusFill"] == "FF202020"


def test_profile_colours_cover_native_rows_and_lexmedia(skin_built):
    assert (skin_built / "colors/custom.xml").is_file()
    page = ET.parse(skin_built / "xml" / "SettingsCategory.xml")
    assert page.findtext(".//control[@id='7']/disabledcolor") == "$VAR[LM_Profile_textFaint]"
    includes = ET.parse(skin_built / "xml" / "Includes_LexMedia_Shared.xml")
    role = includes.find("variable[@name='LM_Profile_textFaint']")
    assert role.find("value[@condition]").text == "$INFO[Skin.String(custom_textFaint)]"
    assert role.findall("value")[-1].text == "lm_textFaint"
    assert all(node.text != "lm_text" for node in includes.iter("textcolor"))
