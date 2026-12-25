"""The shelves of the home screen."""
from lexmedia import backdrops

from ..layout import CAPTIONS, FOCUS_ROOM, MINI_HEIGHT
from .shared import LIBRARY_ICONS, order_of

SHELF_HEADER = 32
SHELF_HEADER_GAP = 6
SHELF_GAP = 12
HOME_FOOTER = 15
HOME_PLAYER_OFFSET = MINI_HEIGHT - HOME_FOOTER - FOCUS_ROOM
FONTS = {}
HEADS = {}


def shelf_height(card_height):
    return SHELF_GAP + SHELF_HEADER + SHELF_HEADER_GAP + card_height + CAPTIONS + FOCUS_ROOM


CHIPS = {111: (31951, LIBRARY_ICONS["cartoons"], "Skin.SetString(library,cartoons)", 0), 112: (31956, LIBRARY_ICONS["movies"], "Skin.SetString(library,movies)", 0),
         113: (31957, LIBRARY_ICONS["music"], "ActivateWindow(Music,plugin://script.lexmedia/albums,return)", 0),
         114: (31958, LIBRARY_ICONS["radio"], "LexMedia(radio)", 0),
         115: (31959, LIBRARY_ICONS["series"], "Skin.SetString(library,shows)", 0), 116: (31952, "Refresh", "LexMedia(refresh,all)", 8),
         117: (31280, "Edit", "LexMedia(manage_libraries)", 0)}
CHIP_IDS = {"movies": (111, 112), "music": (113,), "radio": (114,), "series": (115,)}


def chip_ids(digits):
    return [chip for name in order_of(digits) for chip in CHIP_IDS[name]] + [116, 117]


def chip_chain(digits):
    """(id, string, icon, click, gap, left, right) of every chip of the home row in the order of the libraries; cartoons stand before movies."""
    ids = chip_ids(digits)
    return [(chip, *CHIPS[chip], ids[at - 1] if at else 9000, ids[at + 1] if at + 1 < len(ids) else "noop") for at, chip in enumerate(ids)]


CHIP_FLAGS = {111: "hide_cartoons", 112: "hide_movies", 113: "hide_music", 114: "hide_radio", 115: "hide_series"}
ROW_FLAGS = {102: "hide_cartoons", 103: "hide_movies", 104: "hide_music", 105: "hide_radio", 106: "hide_series"}
CHIP_ROW, FILES = 110, 141
ROWS = (101, 102, 103, 104, 105, 106)
PARTS = (101, CHIP_ROW, *ROWS[1:], FILES)
ALBUMS_READY = "!String.IsEmpty(Window(home).Property(lm.albums))"
ALBUMS_LISTED = "String.IsEqual(Window(home).Property(lm.albums.listed),1)"


def part_is_there(part):
    if part == FILES:
        return " + ".join([ALBUMS_LISTED, *(f"![ {part_is_there(row)} ]" for row in ROWS)])
    if part == 101:
        return "!String.IsEmpty(Window(home).Property(lm.continue))"
    if part == CHIP_ROW:
        return "true"
    if part == 104:
        return f"{ALBUMS_READY} + {row_shown(part)}"
    return f"[Integer.IsGreater(Container({part}).NumItems,0) | Container({part}).IsUpdating] + {row_shown(part)}"


def home_ways():
    """Where Up and Down lead between the parts of home. A part may be missing, and Kodi does not pass over a hidden control, so each way names the
    first part that is there. ((name of the variable, the part itself, ((control, when it is there), ...)), ...)"""
    ways = []
    for at, part in enumerate(PARTS):
        below = tuple((other, part_is_there(other)) for other in PARTS[at + 1:]) + ((8000, "Player.HasAudio"),)
        ways.append((f"HomeBelow_{part}", part, below))
        ways.append((f"HomeAbove_{part}", part, tuple((other, part_is_there(other)) for other in reversed(PARTS[:at]))))
    return tuple(ways)


def chip_ways(digits):
    """(id, variable for Left, steps for Left, variable for Right, steps for Right) of every chip: the nearest chip that is not hidden, the menu past the first."""
    ids = chip_ids(digits)

    def there(chip):
        return f"!Skin.HasSetting({CHIP_FLAGS[chip]})" if chip in CHIP_FLAGS else "true"
    return [(chip, tuple((other, there(other)) for other in reversed(ids[:at])), tuple((other, there(other)) for other in ids[at + 1:]))
            for at, chip in enumerate(ids)]


def row_shown(part):
    flag = ROW_FLAGS.get(part)
    enabled = f"!Skin.HasSetting({flag})" if flag else "true"
    return f"{enabled} + PVR.HasRadioChannels" if part == 105 else enabled


NAMES = {"shelf_height": shelf_height, "chip_chain": chip_chain, "home_ways": home_ways, "chip_ways": chip_ways, "HOME_WAYS": home_ways(), "CHIP_FLAGS": CHIP_FLAGS, "row_shown": row_shown, "part_is_there": part_is_there, "PARTS": PARTS, "ALBUMS_READY": ALBUMS_READY,
         "FILES": FILES, "BACKDROP_VERSION": backdrops.VERSION,
         "HOME_ROW_GONE": " | ".join(f"[String.IsEqual(Window(home).Property(lm.home.row),{row}) + ![{part_is_there(row)}]]" for row in (*ROW_FLAGS, FILES)),
         "HOME_ROW_LOST": " | ".join(f"[String.IsEqual(Window(home).Property(lm.row),{row}) + ![{part_is_there(row)}]]" for row in ROWS),
         "HOME_ROWS_LEFT": " | ".join(f"[{part_is_there(row)}]" for row in ROWS),
         "HOME_FOOTER": HOME_FOOTER, "HOME_PLAYER_OFFSET": HOME_PLAYER_OFFSET}


def textures():
    return {}


def shape_textures(px):
    return {}
