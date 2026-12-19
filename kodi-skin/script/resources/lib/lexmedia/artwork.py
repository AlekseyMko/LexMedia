"""The artwork of an item: which pictures a kind has, how the picker lays them out, and the call that applies one."""
from urllib.parse import unquote

from . import menu
from .translations import HELPER

FIELDS = {"movie": ["poster", "background", "logo"], "tvshow": ["poster", "background", "logo"], "episode": ["poster", "background"],
          "season": ["poster"]}
NAMES = ("poster", "background", "logo")
TILES = 40
TEXT = HELPER["artwork"]["TEXT"]


def art_type(field, kind):
    if field == "poster":
        return "thumb" if kind == "episode" else "poster"
    return {"background": "fanart", "logo": "clearlogo"}[field]


def grid(field, kind):
    if field == "poster":
        return (2, 16 / 9) if kind == "episode" else (3, 2 / 3)
    return (2, 2.5) if field == "logo" else (2, 16 / 9)


def shape(field, kind):
    if field == "logo":
        return "logo"
    return "poster" if grid(field, kind)[0] == 3 else "wide"


def preview(field, kind):
    if field == "logo":
        return (80, 32, True)
    return (80, 45, False) if shape(field, kind) == "wide" else (40, 60, False)


def unwrapped(address):
    if address.startswith("image://") and address.endswith("/"):
        return unquote(address[len("image://"):-1])
    return address


def tiles(found, current):
    now = unwrapped(current)
    return [{"thumb": one.get("previewurl") or one["url"], "url": one["url"], "selected": "1" if unwrapped(one["url"]) == now else ""}
            for one in found[:TILES]]


def set_call(kind, ident, kind_of_art, url):
    address = (url or "").strip()
    if not address:
        return None
    method, key = menu.SETTERS[kind]
    return method, {key: ident, "art": {kind_of_art: address}}
