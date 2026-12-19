import json
from pathlib import Path

import pytest

from lexmedia import languages, translations


def test_packaged_resource_license_boundary(skin_built):
    helper = skin_built.parent / "script.lexmedia"
    for addon in (skin_built, helper):
        notice = (addon / "licenses/lexmedia-notice.txt").read_text()
        assert "GPL-2.0-only" in notice and "GPL-3.0-only" not in notice
        metadata = (addon / "addon.xml").read_text()
        assert "GPL-2.0-only" in metadata and "GPL-3.0-only" not in metadata
        assert (addon / "licenses/GPL-2.0.txt").stat().st_size > 15000
        assert not (addon / "licenses/GPL-3.0.txt").exists()
    for folder in languages.FOLDERS.values():
        po = (skin_built / "language" / f"resource.language.{folder}" / "strings.po").read_text()
        assert po.index("# LexMedia translations (GPL-2.0-only)") < po.index('msgctxt "#31950"')
    for name in ("helper", "choices", "overrides"):
        assert (helper / f"resources/i18n/{name}.json").is_file()


def test_overrides_preserve_base_and_other_locales(tmp_path):
    catalog = tmp_path / "helper.json"
    original = {"panel": {"TEXT": {"ru": {"pause_in": "Через {}"}, "en": {"pause_in": "In {}"}}}}
    catalog.write_text(json.dumps(original))
    override = tmp_path / "overrides.json"
    override.write_text(json.dumps({"panel": {"TEXT": {"ru": {"pause_in": "Пауза через {}"}}}}))
    resolved = translations.read(catalog, override)
    assert resolved["panel"]["TEXT"] == {"ru": {"pause_in": "Пауза через {}"}, "en": {"pause_in": "In {}"}}
    assert json.loads(catalog.read_text()) == original
    override.write_text("{}")
    assert translations.read(catalog, override) == original


@pytest.mark.parametrize("change", [{"xx": "X"}, {"en": ""}, {"en": "  "}, {"en": "Hello"},
                                    {"en": "{other}"}, {"en": ["{name}"]}, {"en": "{name"}])
def test_bad_override_is_rejected(change):
    with pytest.raises(ValueError):
        translations.merge({"en": "Hi {name}"}, change)


def test_overrides_preserve_plural_forms():
    base = {"en": ["{} song", "{} songs"]}
    translations.merge(base, {"en": ["{} track", "{} tracks"]})
    assert base["en"] == ["{} track", "{} tracks"]
    with pytest.raises(ValueError):
        translations.merge(base, {"en": ["{} track"]})


def test_no_localization_tables_in_executable_modules():
    import ast

    root = Path(__file__).resolve().parents[1] / "kodi-skin"
    for folder in (root / "builder", root / "script"):
        for path in folder.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Dict):
                    assert not {"en", "ru", "de"} <= {getattr(key, "value", None) for key in node.keys}, path
