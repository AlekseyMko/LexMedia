"""The shelves of the home screen."""
from lexmedia import backdrops, home_places
from lexmedia.library import LIBRARIES as VIDEOS

from ..layout import CAPTIONS, FOCUS_ROOM, MINI_HEIGHT
from .settings import ROUND, ROUND_GAP, actions_xml, round_arrow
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
PLACES = {102 + at: usual for at, usual in enumerate(home_places.USUAL)}
FILES = 141
ROWS = (101, *PLACES)
PARTS = (CHIP_ROW, *ROWS, FILES)
# Kodi opens Home of a profile before the service has cleared what the helper wrote there for another one, see profile_marks.py.
OURS = "String.IsEqual(Window(home).Property(lm.profile.name),System.ProfileName)"
CONTINUE_READY = "!String.IsEmpty(Window(home).Property(lm.continue))"
ALBUMS_READY = "!String.IsEmpty(Window(home).Property(lm.albums))"
ALBUMS_LISTED = f"String.IsEqual(Window(home).Property(lm.albums.listed),1) + {OURS}"
SHOWN = {**home_places.SHOWN, "music": f"{home_places.SHOWN['music']} + {OURS}"}
SECTIONS = len(home_places.USUAL)  # each has a library, and a library stands in one of them


def says(row, word):
    """Whether the string of a place says this, or nothing while this is usual there."""
    string = home_places.string_of(row - 101)
    same = f"String.IsEqual({string},{word})"
    return f"[String.IsEmpty({string}) | {same}]" if PLACES[row] == word else same


def stands(row, *libraries):
    """Whether one of these libraries stands in a place, hidden or not."""
    return f"[{' | '.join(says(row, word) for word, inside in home_places.ROWS.items() if {*libraries} & {*inside})}]"


def any_shown(row, libraries, more=""):
    """Whether one of these libraries stands in a place and is not hidden. more: what has to hold beside that; %s is the name of the library."""
    return " | ".join(f"[{stands(row, library)} + {SHOWN[library]}{more.replace('%s', library)}]" for library in libraries)


def fills(row):
    """The row is empty, and a library in it holds titles that it has not asked Kodi for."""
    held = "Window(home).Property(lm.held.%s)"
    untold = any_shown(row, VIDEOS, f" + !String.IsEmpty({held}) + !String.Contains(Window(home).Property(lm.asked.{row}),{held})")
    return f"[{untold}] + !Integer.IsGreater(Container({row}).NumItems,0) + !Container({row}).IsUpdating"


def part_is_there(part):
    if part == FILES:
        return " + ".join([ALBUMS_LISTED, *(f"![ {part_is_there(row)} ]" for row in ROWS)])
    if part == 101:
        return f"{CONTINUE_READY} + {OURS}"
    if part == CHIP_ROW:
        return "true"
    return f"$EXP[lm_there_{part}]"


def place_is_there(row):
    counted = any_shown(row, [library for library in home_places.USUAL if library != "music"])
    return f"[{any_shown(row, ['music'])} + {ALBUMS_READY}] | [[{counted}] + [Integer.IsGreater(Container({row}).NumItems,0) | Container({row}).IsUpdating]]"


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


def videos(title, path, library):
    """A row of posters, the newest first."""
    return "poster", {"title": title, "shown": "$PARAM[fill]", "provider": "videos", "browse": "auto", "sortby": "dateadded", "order": "descending", "path": path, "titles": "true",
                      "call": "LexMedia(ok,$INFO[ListItem.DBTYPE],$INFO[ListItem.DBID],open,$VAR[LM_PageName])", "all": f"LexMedia(library,{library})"}


# {what a place can say: (the kind of its row, what it is given)}
SHELVES = {"cartoons": videos("$LOCALIZE[31953]", "$VAR[LM_MoviePath_cartoons]", "cartoons"), "movies": videos("$LOCALIZE[31954]", "$VAR[LM_MoviePath_movies]", "movies"),
           home_places.JOINED: videos("$VAR[LM_JoinedTitle]", "$VAR[LM_JoinedPath]", "$VAR[LM_JoinedLibrary]"), "shows": videos("$LOCALIZE[31955]", "$VAR[LM_MoviePath_shows]", "shows"),
           "music": ("albums", {"title": "$LOCALIZE[31962]", "shown": ALBUMS_READY, "before": "SetProperty(lm.from,home,home)",
                                "click": "ActivateWindow(Music,$ESCINFO[ListItem.Property(path)],return)", "all": "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"}),
           "radio": ("square", {"title": "$LOCALIZE[31963]", "provider": "pvr", "browse": "auto", "sortby": "", "order": "", "path": "pvr://channels/radio/*/", "before": "SetProperty(lm.from,home,home)",
                                "click": "LexMedia(radio)", "then": "PlayMedia($ESCINFO[ListItem.FileNameAndPath])", "all": "ActivateWindow(RadioChannels,pvr://channels/radio/*/,return)"})}


def one_shown(word):
    """Whether a library of a row is not hidden."""
    return " | ".join(f"[{SHOWN[library]}]" for library in home_places.ROWS[word])


def any_row(rows, condition):
    """Whether this holds for one of the rows; %s is its number."""
    return " | ".join(f"[{condition.replace('%s', str(row))}]" for row in rows)


UP_ARROW, DOWN_ARROW = 811, 821  # of the first section in the menu of the sections, see home_places.SECTION


def there(kind, at):
    """Whether the menu of the sections has this row."""
    return f"!String.IsEmpty(Window(home).Property(lm.{kind}.{at}.name))"


def section_arrows(at, left, top):
    """The two arrows of a section. In the first and the last row one of them is dimmed, and what would lead to that one leads to the other. The focus goes along with
    the section that moves."""
    name, up, down, first, last = home_places.SECTION + at, UP_ARROW + at, DOWN_ARROW + at, at == 0, at == SECTIONS - 1
    two_below = there("sections", at + 2) if at + 2 < SECTIONS else ""
    before = [("", up - 1 if at > 1 else DOWN_ARROW)]
    after = [(two_below, down + 1), (f"!{two_below}", up + 1)] if two_below else [("", up + 1)]

    def arrow(control, step, to, when="", **ways):
        moves = actions_xml("onclick", [f"LexMedia(sections_move,{at},{step})", *((asks, f"SetFocus({number})") for asks, number in to)])
        return round_arrow(left if step < 0 else left + ROUND + ROUND_GAP, top, step, control, moves + "".join(actions_xml(f"on{way}", leads) for way, leads in ways.items()), when)

    return ((round_arrow(left, top, -1) if first else arrow(up, -1, before, up=before, down=[home_places.ADD if last else up + 1], left=[name], right=["noop" if last else down]))
            + (round_arrow(left + ROUND + ROUND_GAP, top, 1) if last
               else arrow(down, 1, after, there("sections", at + 1), up=["noop" if first else down - 1], down=after, left=[name if first else up], right=["noop"])))


NAMES = {"SECTIONS": SECTIONS, "SECTION": home_places.SECTION, "ADD": home_places.ADD, "LIBRARY": home_places.LIBRARY, "UP_ARROW": UP_ARROW, "DOWN_ARROW": DOWN_ARROW, "there": there, "section_arrows": section_arrows,
         "ANY_LIBRARY": " | ".join(f"[{shown}]" for shown in home_places.SHOWN.values()), "shelf_height": shelf_height, "home_ways": home_ways, "HOME_WAYS": home_ways(), "ANY_CHIP": ANY_CHIP, "CHIP_ROW": CHIP_ROW, "REFRESH": REFRESH, "target": target, "part_is_there": part_is_there, "place_is_there": place_is_there, "PARTS": PARTS, "OURS": OURS, "CONTINUE_READY": CONTINUE_READY,
         "FILES": FILES, "BACKDROP_VERSION": backdrops.VERSION, "PLACES": tuple(PLACES), "USUAL": home_places.USUAL, "HOME_ROWS": ROWS, "SHELVES": tuple((word, kind, tuple(given.items())) for word, (kind, given) in SHELVES.items()), "VIDEOS": tuple(VIDEOS),
         "says": says, "stands": stands, "one_shown": one_shown, "any_shown": any_shown, "any_row": any_row, "fills": fills,
         "HOME_ROW_GONE": " | ".join(f"[String.IsEqual(Window(home).Property(lm.home.row),{row}) + ![{part_is_there(row)}]]" for row in (*ROWS, FILES)),
         "HOME_ROWS_LEFT": " | ".join(f"[{part_is_there(row)}]" for row in ROWS),
         "HOME_FOOTER": HOME_FOOTER, "HOME_PLAYER_OFFSET": HOME_PLAYER_OFFSET}


def textures():
    return {}


def shape_textures(px):
    return {}
