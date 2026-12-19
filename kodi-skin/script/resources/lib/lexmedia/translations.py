"""Read the interface catalogs and apply sparse corrections."""
import json
from pathlib import Path
from string import Formatter

ROOT = Path(__file__).resolve().parents[2] / "i18n"


def fields(text):
    return sorted((name, spec, conversion or "") for _, name, spec, conversion in Formatter().parse(text)
                  if name is not None)


def merge(base, changes, path=()):
    if not isinstance(changes, dict):
        raise ValueError("Expected translation keys", path)
    for key, value in changes.items():
        location = path + (key,)
        if key not in base:
            raise ValueError("Unknown translation", location)
        old = base[key]
        if isinstance(old, dict):
            merge(old, value, location)
            continue
        if isinstance(old, list):
            if not isinstance(value, list) or len(value) != len(old):
                raise ValueError("Wrong number of translations", location)
            pairs = zip(old, value)
        else:
            pairs = [(old, value)]
        for source, replacement in pairs:
            if not isinstance(replacement, str) or not replacement.strip() or fields(source) != fields(replacement):
                raise ValueError("Invalid translation or placeholders", location)
        base[key] = value
    return base


def read(catalog, overrides):
    return merge(json.loads(catalog.read_text(encoding="utf-8")), json.loads(overrides.read_text(encoding="utf-8")))


HELPER = read(ROOT / "helper.json", ROOT / "overrides.json")
