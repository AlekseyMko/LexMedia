import json
import sys
from unittest.mock import Mock, patch

from builder.areas import settings as pages
from lexmedia import languages


def test_same_english_and_russian_label_can_have_its_own_german_translation(monkeypatch):
    title = pages.own("advanced")
    try:
        monkeypatch.setitem(title, "de", "Weitere Einstellungen")
        pages.texts.cache_clear()
        number = int(pages.text_variable(title).removeprefix("LMT_"))
        assert pages.strings()[pages.string_number(number)]["de"] == "Weitere Einstellungen"
    finally:
        pages.texts.cache_clear()


def test_settings_map_omits_translated_presentation():
    entries = json.loads(pages.script_map())["entries"]
    for entry in entries.values():
        assert "title" not in entry
        assert "options" not in entry


def test_settings_resources_restore_all_runtime_titles_and_choices(tmp_path, monkeypatch):
    metadata = tmp_path / "settings_map.json"
    metadata.write_text(pages.script_map())
    resource = tmp_path / "choices.json"
    resource.write_text(pages.script_choices())

    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        monkeypatch.setattr(area_settings, "MAP", metadata)
        monkeypatch.setattr(area_settings, "CHOICES", resource)
        entries = area_settings.entries()

    for name, entry in entries.items():
        source = pages.entries()[name]
        assert entry["title"] == {code: source["title"][code] for code in languages.CODES}
        if source["kind"] in ("choice", "colour"):
            assert entry["options"] == pages.options(source)
