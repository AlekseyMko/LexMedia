import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
PLEZY_LANGUAGES = {"az", "bg", "cs", "da", "de", "en", "es", "fr", "hu", "it", "ja", "kk", "ko", "nb", "nl", "pl", "pt", "pt-PT", "ru", "sv", "tr", "uz", "zh", "zh-Hant"}


def test_all_reference_languages_have_skin_strings():
    for path in (SKIN / "src/areas").glob("*/strings.json"):
        for string_id, translations in json.loads(path.read_text()).items():
            assert isinstance(translations, dict), (path, string_id)
            assert set(translations) == PLEZY_LANGUAGES, (path, string_id)


def test_reinstallation_guidance_names_estuary_and_lexmedia_in_every_language():
    translations = json.loads((SKIN / "src/areas/dialogs/strings.json").read_text())["31791"]
    assert translations["en"] == "Switch to Estuary before reinstalling LexMedia."
    for language, text in translations.items():
        assert "Estuary" in text and "LexMedia" in text, language
        if language != "en":
            assert text != translations["en"], language


@pytest.mark.parametrize("installed", [True, False])
def test_language_setting_routes_uninstalled_pack_to_native_settings(monkeypatch, installed):
    monkeypatch.syspath_prepend(str(SKIN / "script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        calls = Mock()
        calls.getCondVisibility.return_value = installed
        calls.getLocalizedString.return_value = "Regional"
        monkeypatch.setattr(area_settings, "xbmc", calls)
        held = {"locale.language": "resource.language.en_gb"}
        monkeypatch.setattr(area_settings, "read_kodi", lambda setting, hidden="": held.get(setting, hidden))
        monkeypatch.setattr(area_settings, "write_kodi", Mock(side_effect=held.__setitem__))
        monkeypatch.setattr(area_settings.library_list, "tell_skin", Mock())
        monkeypatch.setattr(area_settings.kodi, "skin_strings", lambda names: {})

        entry = area_settings.entries()["language"]
        area_settings.apply(entry, "fr")

        if installed:
            calls.executebuiltin.assert_not_called()
            area_settings.write_kodi.assert_called_once_with("locale.language", "resource.language.fr_fr")
            area_settings.library_list.tell_skin.assert_called_once_with({"k_language": "fr"}, {})
        else:
            assert [call.args[0] for call in calls.executebuiltin.call_args_list] == [
                "ClearProperty(lm.settings.through,home)", 'SetProperty(lm.settings.category,"Regional",home)', "SetProperty(lm.settings.inside,1,home)",
                "ActivateWindow(InterfaceSettings,locale.language)"]
            calls.getLocalizedString.assert_called_once_with(14222)
            area_settings.write_kodi.assert_not_called()
            area_settings.library_list.tell_skin.assert_not_called()
