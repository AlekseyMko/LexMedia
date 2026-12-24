"""What each area of the skin adds to the build. An area owns `src/areas/<name>/` and the module of the same name here."""
from importlib import import_module

AREAS = ("shared", "home", "player", "library", "music", "livetv", "settings", "dialogs")


class ClashError(ValueError):
    pass


def merged(kind, parts):
    """One dictionary from those of the areas; the same name in two of them is a fault, not an override."""
    out, owner = {}, {}
    for area, part in parts:
        for name, value in part.items():
            if name in out:
                raise ClashError(f"{kind} {name} is in {owner[name]} and in {area}")
            out[name], owner[name] = value, area
    return out


def module(area):
    return import_module(f"{__name__}.{area}")


def collected(attribute):
    return merged(attribute.lower(), ((area, getattr(module(area), attribute)) for area in AREAS))


def shape_textures(px):
    """White shapes as alpha arrays, drawn at the size they are shown: {name: alpha}."""
    return merged("texture", ((area, module(area).shape_textures(px)) for area in AREAS))


def fine_textures(px):
    """Those of the pictures that are drawn finer than they are shown, from the areas that have some."""
    return merged("texture", ((area, getattr(module(area), "fine_textures", lambda _: {})(px)) for area in AREAS))


def textures():
    """Pictures that Kodi scales: {name: RGBA}."""
    return merged("texture", ((area, module(area).textures()) for area in AREAS))
