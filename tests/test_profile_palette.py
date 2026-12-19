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
        profile = tmp_path / "first"
        monkeypatch.setattr(area_settings, "saved_path", lambda: profile / "custom_theme.json")
        monkeypatch.setattr(area_settings, "read_kodi", lambda _: "custom")
        monkeypatch.setattr(area_settings, "skin_string", lambda _: "custom")
        monkeypatch.setattr(area_settings, "mirror", Mock())
        monkeypatch.setattr(area_settings, "colour_data", lambda: {"stock": {}, "roles": {}})
        monkeypatch.setattr(area_settings, "xbmcvfs", Mock(translatePath=Mock(side_effect=AssertionError)))
        yield area_settings


def test_custom_palette_is_profile_local(settings, tmp_path, monkeypatch):
    six = dict.fromkeys(settings.palette.SIX, "FF101010") | {"text": "FFABCDEF"}
    settings.keep_custom(six)
    assert settings.saved_six() == six
    settings.mirror.reset_mock()
    settings.theme_at_start()
    settings.mirror.assert_any_call("custom_focusFill", six["text"])
    monkeypatch.setattr(settings, "saved_path", lambda: tmp_path / "second.json")
    settings.saved_path().write_text("null")
    assert settings.saved_six() == {}
    settings.keep_custom(six | {"text": "FF202020"})
    settings.mirror.reset_mock()
    settings.theme_at_start()
    settings.mirror.assert_any_call("custom_focusFill", "FF202020")


def test_profile_colours_cover_native_rows_and_lexmedia(skin_built):
    assert (skin_built / "colors/custom.xml").is_file()
    for canvas in ("xml", "uhd"):
        page = ET.parse(skin_built / canvas / "SettingsCategory.xml")
        assert page.findtext(".//control[@id='7']/disabledcolor") == "$VAR[LM_Profile_textFaint]"
        includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Shared.xml")
        role = includes.find("variable[@name='LM_Profile_textFaint']")
        assert role.find("value[@condition]").text == "$INFO[Skin.String(custom_textFaint)]"
        assert role.findall("value")[-1].text == "lm_textFaint"
        assert all(node.text != "lm_text" for node in includes.iter("textcolor"))
