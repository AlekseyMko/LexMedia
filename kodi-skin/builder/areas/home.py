"""The shelves of the home screen."""
from lexmedia import backdrops

from ..layout import CAPTIONS, FOCUS_ROOM, MINI_HEIGHT
from .shared import MENU_LIBRARIES, Button, Chip, Head, menu_libraries, order_when, orders

SHELF_HEADER = 32
SHELF_HEADER_GAP = 6
SHELF_GAP = 12
HOME_FOOTER = 15
HOME_PLAYER_OFFSET = MINI_HEIGHT - HOME_FOOTER - FOCUS_ROOM
FONTS = {}


def shelf_height(card_height):
    return SHELF_GAP + SHELF_HEADER + SHELF_HEADER_GAP + card_height + CAPTIONS + FOCUS_ROOM


CHIPS = {name: 111 + place for place, name in enumerate(MENU_LIBRARIES)}
CHIP_ROW, REFRESH, MORE = 110, 116, 117
ANY_CHIP = " | ".join(f"!Skin.HasSetting(hide_{name})" for name in CHIPS)
HEADER = "$VAR[LM_HomeHeader]"  # what of the header can take the focus
ROW_FLAGS = {102: "hide_cartoons", 103: "hide_movies", 104: "hide_music", 105: "hide_radio", 106: "hide_series"}
FILES = 141
ROWS = (101, 102, 103, 104, 105, 106)
PARTS = (CHIP_ROW, *ROWS, FILES)
# Kodi opens Home of a profile before the service has cleared what the helper wrote there for another one, see profile_marks.py.
OURS = "String.IsEqual(Window(home).Property(lm.profile.name),System.ProfileName)"
CONTINUE_READY = "!String.IsEmpty(Window(home).Property(lm.continue))"
ALBUMS_READY = "!String.IsEmpty(Window(home).Property(lm.albums))"
ALBUMS_LISTED = f"String.IsEqual(Window(home).Property(lm.albums.listed),1) + {OURS}"


def part_is_there(part):
    if part == FILES:
        return " + ".join([ALBUMS_LISTED, *(f"![ {part_is_there(row)} ]" for row in ROWS)])
    if part == 101:
        return f"{CONTINUE_READY} + {row_shown(part)}"
    if part == CHIP_ROW:
        return "true"
    if part == 104:
        return f"{ALBUMS_READY} + {row_shown(part)}"
    return f"[Integer.IsGreater(Container({part}).NumItems,0) | Container({part}).IsUpdating] + {row_shown(part)}"


def target(part):
    """What takes the focus when it goes to this part."""
    return HEADER if part == CHIP_ROW else part


def home_ways():
    """Where Up and Down lead between the parts of home. A part may be missing, and Kodi does not pass over a hidden control, so each way names the
    first part that is there. ((name of the variable, the part itself, ((control, when it is there), ...)), ...)"""
    ways = []
    for at, part in enumerate(PARTS):
        if part != FILES:
            below = tuple((other, part_is_there(other)) for other in PARTS[at + 1:]) + ((8000, "Player.HasAudio"),)
            ways.append((f"HomeBelow_{part}", target(part), below))
        if part != CHIP_ROW:
            ways.append((f"HomeAbove_{part}", HEADER, tuple((other, part_is_there(other)) for other in reversed(PARTS[1:at]))))
    return tuple(ways)


REMEMBERED = f"SetProperty(lm.home.row,{CHIP_ROW},home)"


def home_chip(name):
    """A chip of the header of Home. Music and Radio are told that they were opened from here, a video library is shown in its window."""
    _, icon, string, click, video = MENU_LIBRARIES[name]
    first, then = (click, "ActivateWindow(1140)") if video else ("ClearProperty(lm.from,home)", click)
    return Chip(CHIPS[name], "link", f"$LOCALIZE[{string}]", first, f"lexmedia/icons/{icon}.png", f"!Skin.HasSetting(hide_{name})",
                then=then, focus=REMEMBERED)


# As Home of a profile opens for the first time Kodi gives the focus to a row that still loads, and the row notes that. The focus waits in the header
# instead, see lm_first_focus, and what the row noted goes when it comes there, with what the profile before has left.
FIRST_WAIT = tuple(("$EXP[lm_home_first]", action)
                   for action in ("ClearProperty(lm.row,home)", "ClearProperty(lm.home.row,home)", "ClearProperty(lm.home.moved,home)", "SetProperty(lm.home.opened,1,home)"))
HEADS = {"home": Head(group=CHIP_ROW, default=0, below=f"SetFocus($VAR[LM_HomeBelow_{CHIP_ROW}])", leave="SetProperty(lm.home.way,down,home)", remember_bar=f"$EXP[lm_HomeBelow_{CHIP_ROW}_to_bar]", waits=FIRST_WAIT,
                      sets=tuple((order_when(digits), tuple(home_chip(name) for name, *_ in menu_libraries(digits))) for digits in orders()),
                      buttons=(Button(REFRESH, "Refresh", "LexMedia(refresh,all)", focus=REMEMBERED, busy="Library.IsScanningVideo"),
                               Button(MORE, "MoreVert", "SetProperty(lm.sheet,home,home)", "ActivateWindow(1142)", focus=REMEMBERED)),
                      pill_focus=REMEMBERED)}


def row_shown(part):
    if part == 101:
        return OURS
    if part == 104:
        return f"!Skin.HasSetting({ROW_FLAGS[part]}) + {OURS}"
    flag = ROW_FLAGS.get(part)
    enabled = f"!Skin.HasSetting({flag})" if flag else "true"
    return f"{enabled} + PVR.HasRadioChannels" if part == 105 else enabled


NAMES = {"shelf_height": shelf_height, "home_ways": home_ways, "HOME_WAYS": home_ways(), "ANY_CHIP": ANY_CHIP, "CHIP_ROW": CHIP_ROW, "REFRESH": REFRESH, "target": target, "row_shown": row_shown, "part_is_there": part_is_there, "PARTS": PARTS, "OURS": OURS, "CONTINUE_READY": CONTINUE_READY, "ALBUMS_READY": ALBUMS_READY,
         "FILES": FILES, "BACKDROP_VERSION": backdrops.VERSION,
         "HOME_ROW_GONE": " | ".join(f"[String.IsEqual(Window(home).Property(lm.home.row),{row}) + ![{part_is_there(row)}]]" for row in (*ROW_FLAGS, FILES)),
         "HOME_ROW_LOST": " | ".join(f"[String.IsEqual(Window(home).Property(lm.row),{row}) + ![{part_is_there(row)}]]" for row in ROWS),
         "HOME_ROWS_FILLED": " | ".join(f"[Integer.IsGreater(Container({row}).NumItems,0) + {row_shown(row)}]" for row in ROW_FLAGS),
         "HOME_ROWS_LEFT": " | ".join(f"[{part_is_there(row)}]" for row in ROWS),
         "HOME_FOOTER": HOME_FOOTER, "HOME_PLAYER_OFFSET": HOME_PLAYER_OFFSET}


def textures():
    return {}


def shape_textures(px):
    return {}
