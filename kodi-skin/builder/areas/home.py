"""The shelves of the home screen."""
from lexmedia import backdrops, home_places, libraries

from ..layout import CAPTIONS, FOCUS_ROOM, MINI_HEIGHT
from .settings import ROUND, ROUND_GAP, row_arrows
from .shared import CHIP_PLACES, MUSIC_REFRESHING, Button, Chip, Head, always

SHELF_HEADER = 32
SHELF_HEADER_GAP = 6
SHELF_GAP = 12
HOME_FOOTER = 15
HOME_PLAYER_OFFSET = MINI_HEIGHT - HOME_FOOTER - FOCUS_ROOM
FONTS = {}


def shelf_height(card_height):
    return SHELF_GAP + SHELF_HEADER + SHELF_HEADER_GAP + card_height + CAPTIONS + FOCUS_ROOM


CHIP_ROW, REFRESH, MORE = 110, 116, 117
ANY_CHIP = f"!String.IsEmpty(Skin.String({CHIP_PLACES[0][1]}))"  # the places have no gaps
HEADER = "$VAR[LM_HomeHeader]"  # what of the header can take the focus
PLACES = tuple(home_places.ROW_NUMBERS)
FILES = 141
ROWS = (101, *PLACES)
PARTS = (CHIP_ROW, *ROWS, FILES)
# Kodi opens Home of a profile before the service has cleared what the helper wrote there for another one, see profile_marks.py.
OURS = "String.IsEqual(Window(home).Property(lm.profile.name),System.ProfileName)"
CONTINUE_READY = "!String.IsEmpty(Window(home).Property(lm.continue))"
ALBUMS_READY = "!String.IsEmpty(Window(home).Property(lm.albums))"
ALBUMS_LISTED = f"String.IsEqual(Window(home).Property(lm.albums.listed),1) + {OURS}"
HAS_STATIONS = "PVR.HasRadioChannels"
NEEDS = {"music": OURS, "radio": HAS_STATIONS}  # what has to hold for the row of a kind beside a library that is not hidden
SECTIONS = len(PLACES)
CHOICES = libraries.VISIBLE  # the libraries that a page of the sections can list


def row_string(row, what):
    """What the helper says of a place, see home_places.printed."""
    return home_places.string_of(f"row_{row - PLACES[0] + 1}_{what}")


def of_kind(row, *kinds):
    same = [f"String.IsEqual({row_string(row, 'kind')},{kind})" for kind in kinds]
    return same[0] if len(same) == 1 else f"[{' | '.join(same)}]"


def shows_libraries(row):
    """Whether a place has a library that is not hidden, and what that one needs."""
    return " + ".join([f"!String.IsEmpty({row_string(row, 'kind')})", *(f"[{needs} | !{of_kind(row, kind)}]" for kind, needs in NEEDS.items())])


def fills(row):
    """The row is empty, and its libraries hold titles that it has not asked Kodi for."""
    held, asked = (f"Window(home).Property(lm.{what}.{row})" for what in ("held", "asked"))
    return f"!String.IsEmpty({held}) + !String.IsEqual({asked},{held}) + !Integer.IsGreater(Container({row}).NumItems,0) + !Container({row}).IsUpdating"


def part_is_there(part):
    if part == FILES:
        return " + ".join([ALBUMS_LISTED, *(f"![ {part_is_there(row)} ]" for row in ROWS)])
    if part == 101:
        return f"{CONTINUE_READY} + {OURS}"
    if part == CHIP_ROW:
        return "true"
    return f"$EXP[lm_there_{part}]"


def place_is_there(row):
    albums = of_kind(row, "music")
    return f"{shows_libraries(row)} + [[{albums} + {ALBUMS_READY}] | [!{albums} + [Integer.IsGreater(Container({row}).NumItems,0) | Container({row}).IsUpdating]]]"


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


# As Home of a profile opens for the first time Kodi gives the focus to a row that still loads, and the row notes that. The focus waits in the header
# instead, see lm_first_focus, and what the row noted goes when it comes there, with what the profile before has left.
FIRST_WAIT = tuple(("$EXP[lm_home_first]", action)
                   for action in ("ClearProperty(lm.row,home)", "ClearProperty(lm.home.row,home)", "ClearProperty(lm.home.moved,home)", "SetProperty(lm.home.opened,1,home)"))
HEADS = {"home": Head(group=CHIP_ROW, default=0, below=f"SetFocus($VAR[LM_HomeBelow_{CHIP_ROW}])", leave="SetProperty(lm.home.way,down,home)", remember_bar=f"$EXP[lm_HomeBelow_{CHIP_ROW}_to_bar]", waits=FIRST_WAIT,
                      sets=always(*(Chip(number, "link", f"$VAR[LM_NameOf_{place}]", "noop", f"$INFO[Skin.String({place}_icon),lexmedia/icons/,.png]", f"!String.IsEmpty(Skin.String({place}))",
                                         focus=REMEMBERED, library=place) for number, place in CHIP_PLACES)),
                      buttons=(Button(REFRESH, "Refresh", "LexMedia(refresh,all)", focus=REMEMBERED, busy=f"Library.IsScanningVideo | {MUSIC_REFRESHING}"),
                               Button(MORE, "MoreVert", "SetProperty(lm.sheet,home,home)", "ActivateWindow(1142)", focus=REMEMBERED)),
                      pill_focus=REMEMBERED)}


# ((the kinds of libraries, the shape of their row, what it is given), ...). The posters of films and of shows are one row, so one can take the place of the other
# without another load of Home.
SHELVES = ((("movies", "shows"), "poster", (("shown", "$PARAM[fill]"), ("provider", "videos"), ("browse", "auto"), ("sortby", "dateadded"), ("order", "descending"), ("titles", "true"),
                                            ("call", "LexMedia(ok,$INFO[ListItem.DBTYPE],$INFO[ListItem.DBID],open,$VAR[LM_PageName])"), ("title", "$PARAM[title]"), ("path", "$PARAM[path]"), ("all", "$PARAM[all]"))),
           (("music",), "albums", (("title", "$LOCALIZE[31962]"), ("shown", ALBUMS_READY), ("before", "SetProperty(lm.from,home,home)"),
                                   ("click", "ActivateWindow(Music,$ESCINFO[ListItem.Property(path)],return)"), ("all", "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"))),
           (("radio",), "square", (("title", "$LOCALIZE[31963]"), ("provider", "pvr"), ("browse", "auto"), ("sortby", ""), ("order", ""), ("path", "pvr://channels/radio/*/"), ("before", "SetProperty(lm.from,home,home)"),
                                   ("click", "LexMedia(radio)"), ("then", "PlayMedia($ESCINFO[ListItem.FileNameAndPath])"), ("all", "ActivateWindow(RadioChannels,pvr://channels/radio/*/,return)"))))


def any_row(rows, condition):
    """Whether this holds for one of the rows; %s is its number."""
    return " | ".join(f"[{condition.replace('%s', str(row))}]" for row in rows)


UP_ARROW, DOWN_ARROW = 811, 821  # of the first section in the menu of the sections, see home_places.SECTION


def there(kind, at):
    """Whether the menu of the sections has this row."""
    return f"!String.IsEmpty(Window(home).Property(lm.{kind}.{at}.name))"


def section_arrows(at, left, top):
    return row_arrows(at, SECTIONS, left, top, home_places.SECTION + at, UP_ARROW + at, DOWN_ARROW + at, home_places.ADD, lambda row: there("sections", row), "sections_move")


# The list "Side menu" of the same sheet: its first row and the arrows of that, and the row "Look" below it. The helper writes the rows, see library_list.tell.
# The level "Look": its head, its values as (control, text, what the string of the skin says), and what the focus passes on the way back from there.
ENTRIES, ENTRY, ENTRY_UP, ENTRY_DOWN = libraries.ENTRIES, 1001, 1021, 1041
LOOK, LOOK_HEAD, LOOKS, LOOK_LEFT = ENTRY + ENTRIES, 1060, ((1061, 31947, ""), (1062, 31948, "icons"), (1063, 31969, "itself")), 1064


def entry_arrows(at, left, top):
    return row_arrows(at, ENTRIES, left, top, ENTRY + at, ENTRY_UP + at, ENTRY_DOWN + at, LOOK, lambda row: there("side", row), "menu_move")


def looks(value):
    """Whether this look of the side menu applies."""
    return f"String.IsEqual(Skin.String(menu_look),{value})" if value else " + ".join(f"!{looks(other)}" for *_, other in LOOKS if other)


NAMES = {"ENTRIES": ENTRIES, "ENTRY_ROW": ENTRY, "ENTRY_UP": ENTRY_UP, "ENTRY_DOWN": ENTRY_DOWN, "LOOK": LOOK, "LOOK_HEAD": LOOK_HEAD, "LOOKS": LOOKS, "LOOK_LEFT": LOOK_LEFT, "entry_arrows": entry_arrows, "looks": looks,
         "SECTIONS": SECTIONS, "CHOICES": CHOICES, "SECTION": home_places.SECTION, "ADD": home_places.ADD, "LIBRARY": home_places.LIBRARY, "DELETE": home_places.DELETE, "BACK": home_places.BACK, "UP_ARROW": UP_ARROW, "DOWN_ARROW": DOWN_ARROW, "there": there, "section_arrows": section_arrows,
         "ANY_LIBRARY": f"!String.IsEmpty(Skin.String(lib_1)) + [!String.IsEqual(Skin.String(lib_1),radio) | !String.IsEmpty(Skin.String(lib_2)) | {HAS_STATIONS}]", "shelf_height": shelf_height, "home_ways": home_ways, "HOME_WAYS": home_ways(), "ANY_CHIP": ANY_CHIP, "CHIP_ROW": CHIP_ROW, "REFRESH": REFRESH, "target": target, "part_is_there": part_is_there, "place_is_there": place_is_there, "PARTS": PARTS, "OURS": OURS, "CONTINUE_READY": CONTINUE_READY,
         "FILES": FILES, "BACKDROP_VERSION": backdrops.VERSION, "PLACES": PLACES, "HOME_ROWS": ROWS, "SHELVES": SHELVES, "ROW_KINDS": "-".join(f"$INFO[{row_string(row, 'kind')}]" for row in PLACES),  # as home_places.is_old reads it
         "row_string": row_string, "of_kind": of_kind, "shows_libraries": shows_libraries, "any_row": any_row, "fills": fills, "NEEDS": NEEDS,
         "HOME_ROW_GONE": " | ".join(f"[String.IsEqual(Window(home).Property(lm.home.row),{row}) + ![{part_is_there(row)}]]" for row in (*ROWS, FILES)),
         "HOME_ROWS_LEFT": " | ".join(f"[{part_is_there(row)}]" for row in ROWS),
         "HOME_FOOTER": HOME_FOOTER, "HOME_PLAYER_OFFSET": HOME_PLAYER_OFFSET}


def textures():
    return {}


def shape_textures(px):
    return {}
