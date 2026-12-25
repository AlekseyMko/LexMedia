"""The shelves of the home screen."""
from lexmedia import backdrops

from ..layout import CAPTIONS, FOCUS_ROOM, MINI_HEIGHT
from .shared import LIBRARY_ICONS, Button, Chip, Head, order_of, order_when, orders

SHELF_HEADER = 32
SHELF_HEADER_GAP = 6
SHELF_GAP = 12
HOME_FOOTER = 15
HOME_PLAYER_OFFSET = MINI_HEIGHT - HOME_FOOTER - FOCUS_ROOM
FONTS = {}


def shelf_height(card_height):
    return SHELF_GAP + SHELF_HEADER + SHELF_HEADER_GAP + card_height + CAPTIONS + FOCUS_ROOM


CHIPS = {111: (31951, LIBRARY_ICONS["cartoons"], "Skin.SetString(library,cartoons)"), 112: (31956, LIBRARY_ICONS["movies"], "Skin.SetString(library,movies)"),
         113: (31957, LIBRARY_ICONS["music"], "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"),
         114: (31958, LIBRARY_ICONS["radio"], "LexMedia(radio)"),
         115: (31959, LIBRARY_ICONS["series"], "Skin.SetString(library,shows)")}
CHIP_IDS = {"movies": (111, 112), "music": (113,), "radio": (114,), "series": (115,)}
REFRESH, MORE = 116, 117


def chip_ids(digits):
    return [chip for name in order_of(digits) for chip in CHIP_IDS[name]]


CHIP_FLAGS = {111: "hide_cartoons", 112: "hide_movies", 113: "hide_music", 114: "hide_radio", 115: "hide_series"}
ROW_FLAGS = {102: "hide_cartoons", 103: "hide_movies", 104: "hide_music", 105: "hide_radio", 106: "hide_series"}
CHIP_ROW, FILES = 110, 141
ANY_CHIP = "[" + " | ".join(f"!Skin.HasSetting({flag})" for flag in CHIP_FLAGS.values()) + "]"
ROWS = (101, 102, 103, 104, 105, 106)
PARTS = (CHIP_ROW, *ROWS, FILES)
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
        above = []
        for other in reversed(PARTS[:at]):
            # with every library hidden the row of chips has nothing to take the focus, and only the round buttons are left
            above += [(CHIP_ROW, ANY_CHIP), (REFRESH, "true")] if other == CHIP_ROW else [(other, part_is_there(other))]
        ways.append((f"HomeAbove_{part}", part, tuple(above)))
    return tuple(ways)


REMEMBERED = f"SetProperty(lm.home.row,{CHIP_ROW},home)"


def home_chip(ident):
    """A chip of the header of Home. Music and Radio are told that they were opened from here, a video library is shown in its window."""
    string, icon, click = CHIPS[ident]
    first, then = (click, "ActivateWindow(1140)") if click.startswith("Skin") else ("ClearProperty(lm.from,home)", click)
    return Chip(ident, "link", f"$LOCALIZE[{string}]", first, f"lexmedia/icons/{icon}.png", f"!Skin.HasSetting({CHIP_FLAGS[ident]})",
                then=then, focus=REMEMBERED)


HEADS = {"home": Head(group=CHIP_ROW, default=0, below=f"SetFocus($VAR[LM_HomeBelow_{CHIP_ROW}])", remember_bar="true", chips=(),
                      sets=tuple((order_when(digits), tuple(home_chip(chip) for chip in chip_ids(digits))) for digits in orders()),
                      buttons=(Button(REFRESH, "Refresh", "LexMedia(refresh,all)", focus=REMEMBERED, busy="Library.IsScanningVideo"),
                               Button(MORE, "MoreVert", "SetProperty(lm.sheet,home,home)", "ActivateWindow(1142)", focus=REMEMBERED)))}


def row_shown(part):
    flag = ROW_FLAGS.get(part)
    enabled = f"!Skin.HasSetting({flag})" if flag else "true"
    return f"{enabled} + PVR.HasRadioChannels" if part == 105 else enabled


NAMES = {"shelf_height": shelf_height, "home_ways": home_ways, "HOME_WAYS": home_ways(), "CHIP_FLAGS": CHIP_FLAGS, "row_shown": row_shown, "part_is_there": part_is_there, "PARTS": PARTS, "ALBUMS_READY": ALBUMS_READY,
         "FILES": FILES, "BACKDROP_VERSION": backdrops.VERSION,
         "HOME_ROW_GONE": " | ".join(f"[String.IsEqual(Window(home).Property(lm.home.row),{row}) + ![{part_is_there(row)}]]" for row in (*ROW_FLAGS, FILES)),
         "HOME_ROW_LOST": " | ".join(f"[String.IsEqual(Window(home).Property(lm.row),{row}) + ![{part_is_there(row)}]]" for row in ROWS),
         "HOME_ROWS_LEFT": " | ".join(f"[{part_is_there(row)}]" for row in ROWS),
         "HOME_FOOTER": HOME_FOOTER, "HOME_PLAYER_OFFSET": HOME_PLAYER_OFFSET}


def textures():
    return {}


def shape_textures(px):
    return {}
