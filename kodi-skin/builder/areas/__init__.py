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


def canvas_textures(scale, px):
    """White shapes as alpha arrays, drawn for one canvas: {name: alpha}."""
    return merged("texture", ((area, module(area).canvas_textures(scale, px)) for area in AREAS))


def textures():
    """Pictures that serve both canvases: {name: RGBA}."""
    return merged("texture", ((area, module(area).textures()) for area in AREAS))
