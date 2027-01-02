"""The library, the film and show pages, the person, the item menu and the search."""
import json
from typing import NamedTuple

import numpy as np
from lexmedia import letters, libraries
from lexmedia.home_places import NAMES as TEXTS

from .. import shapes
from ..layout import CAPTIONS, CONTENT, FOCUS_ROOM, GUTTER, MINI_HEIGHT, SCREEN, growth, size
from ..template import fill
from .shared import ARROW, MUSIC_REFRESHING, QUARTER_ICONS, Back, Button, Chip, Head, always, quarter, view_switch

COLUMNS = {1: 6, 2: 4, 3: 4, 4: 4, 5: 3}
RAIL = 40
TITLE_LINES = {1: 2, 2: 2, 3: 1, 4: 1, 5: 1}
PLOT_LINES = {1: 2, 2: 2, 3: 3, 4: 4, 5: 4}
LIST_ROW_PITCH = 122
LIST_ROW_TOP = 16
LIST_ROW_HEIGHT = 120
LETTER_FILTER_HEIGHT = 48
LIBRARIES = (*((name, f"$LOCALIZE[{TEXTS[name]}]") for name in libraries.WITH_RULES),
             *((slot, f"$INFO[Skin.String(name_{slot})]") for slot in libraries.SLOTS))  # what Skin.String(library) can say, and the name of each
LIBRARY_ROWS = [(place, 7000 + place) for place in range(1, libraries.VISIBLE + 1)]  # (place among the visible libraries, its row in the sheet)
SORTS = (("sorttitle", 31210), ("rating", 31211), ("dateadded", 31212), ("lastplayed", 31213), ("playcount", 31214), ("year", 31215),
         ("time", 31216), ("mpaa", 31217), ("random", 31218))
TABS = (("recommended", 31220), ("", 31221), ("folders", 31227), ("collections", 31222), ("playlists", 31266), ("genres", 31223))
ABOVE = {(columns, column): chip for columns, chips in ((6, (301, 303, 304, 305, 306, 307)), (4, (301, 304, 305, 306)), (3, (302, 305, 306)))
         for column, chip in enumerate(chips)}  # the control of the header that stands over a column of the grid
SEASONS = 30
RESULTS = 48
OVER_LETTERS = 6000  # the first of the buttons that take the pointer over the letters
LAST_LETTERS = " | ".join(["Integer.IsGreater(Container(60).Position,24)", *(f"Control.HasFocus({OVER_LETTERS + place})" for place in range(25, len(letters.BAR)))])  # the bar goes up for those behind the player

FONTS = {"lm_card": ("titleSmall", 1.015, {"line": 30}), "lm_text": ("bodyMedium", 1.032, {"line": 30}),
         "lm_small": ("bodySmall", 1.06, {"line": 24}), "lm_strong": ("labelLarge", 1.013, {"drawn": "Bold"}),
         "lm_plain": ("bodyMedium", 1.032), "lm_display": ("headlineLarge", 1, {"line": 60}), "lm_tracks": ("titleMedium", 1, {"size": 22.5}),
         "lm_letter": ("labelSmall", 1), "lm_letter_strong": ("labelSmall", 1, {"drawn": "Bold"}), "lm_long": ("bodyLarge", 1.045, {"line": 36})}


def card(density, rail):
    """(width, height) of a poster of the library's grid; the letters take a lane of their own."""
    columns = COLUMNS[density]
    width = (CONTENT - (RAIL if rail else 0) - GUTTER * (columns - 1)) / columns
    return width, width * 1.5


def grid_card(density, rail, lettered=False):
    filter_height = LETTER_FILTER_HEIGHT if lettered else 0
    width = min(card(density, rail)[0], (SCREEN[1] - MINI_HEIGHT - 68 - CAPTIONS - FOCUS_ROOM - 2 - filter_height) / 1.5)
    return width, width * 1.5


def row_step(density, height):
    return height + 10 + 20 * TITLE_LINES[density] + 16 + 16


def step(density, rail):
    return row_step(density, card(density, rail)[1])


def grid_step(density, rail, lettered=False):
    return row_step(density, grid_card(density, rail, lettered)[1])


def grid_slide(density, rail, top=68, lettered=False):
    gap = 2 if top == 68 and grid_card(density, rail, lettered)[1] < card(density, rail)[1] else 0
    filter_height = LETTER_FILTER_HEIGHT if lettered else 0
    return min(0, SCREEN[1] - top - filter_height - 2 * grid_step(density, rail, lettered) + 16 - gap)


ROWS_OUT = range(5, 10)  # the rows of a grid shown as a list that the page of a person or a collection slides up for


def grid_slid(kind, grid):
    """Whether the page of a person or a collection is up under the header: the conditions of its slides."""
    rows = " | ".join(f"Container({grid}).Row({row})" for row in ROWS_OUT)
    return (f"[String.IsEqual(Window(home).Property(lm.p.kind),{kind}) + [[Container({grid}).Row(0) + Container({grid}).HasPrevious]"
            f" | [![$EXP[lm_page_list]] + Container({grid}).Row(1)] | [[$EXP[lm_page_list]] + [{rows}]]]]")


def clip_card(density):
    """(density of the wide card of an add-on, width, height): at most four stand in a row."""
    density = max(density, 2)
    return density, *size("wide", density)


def clip_step(density):
    """The title of a clip has two lines, and a line of its own below them."""
    return 16 + clip_card(density)[2] + 10 + 40 + 20 + 16


CLIP_ROWS = 3  # that show above the edge of the screen, the one it cuts too
ASKED_ROWS = (*range(10), 12, 15, 19, 24, 30, 40, 55)  # of a folder of an add-on, for their pictures: folders without one may stand before the films
OWN_ART = ("poster", "thumb", "landscape")


def has_art(item, *keys):
    """Whether an add-on has given a row one of these pictures, and not the name of an icon of Kodi."""
    return " | ".join(f"[!String.IsEmpty({item}.Art({key})) + !String.StartsWith({item}.Art({key}),Default)]" for key in keys)


def any_art(*keys):
    """Whether one of the rows has such a picture. Kodi puts the rows of a folder into the view that is on before it asks which view it shall be, and empties the other one."""
    return " | ".join(has_art(f"Container({view}).ListItemAbsolute({row})", *keys) for view in (50, 51) for row in ASKED_ROWS)


def face(density):
    """The circle of a portrait: 80 % of the poster of the density."""
    return card(density, False)[0] * 0.8


def any_library(condition, among=tuple(name for name, _ in LIBRARIES)):
    """A condition on the library that is shown; `%s` is its name."""
    return " | ".join(f"[$EXP[lm_lib_{library}] + {condition.replace('%s', library)}]" for library in among)


FILLED_LISTS = (50, 121, 122)


def sorted_by(field):
    return f"$EXP[lm_by_{'title' if field == SORTS[0][0] else field}]"


def one_line(density, rail):
    return f"![$EXP[lm_two_{rail}]]" if TITLE_LINES[density] == 2 else "true"


def dense(densities):
    return " | ".join(f"[$EXP[lm_density_{density}]]" for density in densities)


def page_ways():
    """Where Up and Down lead between the parts of a page. A part may be missing, and Kodi does not pass over a hidden control, so each way names the
    first part that is there. ((name of the variable, the part itself, ((control, when it is there), ...)), ...)"""
    facts = tuple((890 + count, f"String.IsEqual(Window(home).Property(lm.p.facts),{count})") for count in (1, 2, 3))
    below = {"episodes": ((820, "$EXP[lm_has_seasons]"), (860, "$EXP[lm_has_episodes]")), "cast": ((880, "$EXP[lm_has_cast]"),), "set": ((875, "$EXP[lm_has_set]"),),
             "similar": ((870, "$EXP[lm_has_similar]"),), "facts": facts}
    above = below | {"episodes": ((860, "$EXP[lm_has_episodes]"), (820, "$EXP[lm_has_seasons]"))}
    order, own = ("episodes", "cast", "set", "similar", "facts"), {"episodes": 860, "cast": 880, "set": 875, "similar": 870}
    ways = [("Above_title", ARROW, ((801, "!String.IsEmpty(Window(home).Property(lm.p.plot.cut))"),)),
            ("Below_title", 802, sum((below[part] for part in order), ()) + ((8000, "Player.HasAudio"),))]
    for at, part in enumerate(order[:-1]):
        ways.append((f"Below_{part}", own[part], sum((below[other] for other in order[at + 1:]), ()) + ((8000, "Player.HasAudio"),)))
    for at, part in enumerate(order[1:], 1):
        ways.append((f"Above_{part}", 802, sum((above[other] for other in reversed(order[:at])), ())))
    return tuple(ways)


HERO_TOP = 60
UNDER_HEADER = 68  # where the content of a page begins that has been scrolled up to the header, below its fade


def hero_slides(top):
    """((dp, more of the condition), ...): how far below `top` the hero of a title ends, with the 24 dp under it. What it holds differs from title to title, and Kodi
    adds up the slides whose conditions hold. The hero goes up by them and the rows below it stand down by them."""
    def filled(*fields):
        return " | ".join(f"!String.IsEmpty(Window(home).Property(lm.p.{field}))" for field in fields)

    facts, actions, room = 36, 68, 24
    return ((HERO_TOP - top + facts + actions + room, ""),
            (30, f" + {filled('part')}"),
            (36, f" + [{filled('score', 'critics')}]"),
            *((12 + 20 * lines, f" + String.IsEqual(Window(home).Property(lm.p.plot.count),{lines})") for lines in (1, 2, 3)),
            (30, f" + {filled('plot.cut')}"),
            (12 + 20, f" + {filled('picture')}"))


class Picture(NamedTuple):
    """A picture in the rows of a tree of folders and the name beside it. when: the rows that have it; icon: the size of the icon in its place; folder: whether a folder
    can have it; text: where the text beside it begins; names: ((top, when), ...) of the name."""
    when: str
    width: float
    height: float
    mask: str
    icon: int
    folder: bool
    text: int
    names: tuple


class Tree(NamedTuple):
    """The rows of a tree of folders. rows: the properties lm.<rows>.<n>.<field> of Home that the helper fills; click: its command for OK on a row; high: a row without the 4 dp
    before the next; lines: ((top, field), ...) below the name; watched: whether the mark of a watched title stands at the right, else the `facts` do; shown: when the
    list is there; up: where Up of its first row leads; back: the include that says where Back leads; play: the command of the buttons of a row; hows: what it is told
    by Play and by Shuffle."""
    layout: str
    rows: str
    click: str
    fields: tuple
    high: int
    placeholder: str
    pictures: tuple
    lines: tuple
    watched: bool
    shown: str
    up: int
    back: str
    play: str
    hows: tuple

    @property
    def other_back(self):
        """Back of the buttons of a row where it is not that of a page, which they have unsaid."""
        return () if self.back == "LM_PageBack" else (self.back,)

    @property
    def pitch(self):
        return self.high + 4

    @property
    def slots(self):
        """How many whole rows Kodi shows, from below the header to the end of the screen."""
        return (SCREEN[1] - UNDER_HEADER) // self.pitch

    @property
    def over_bar(self):
        """How far the last of them goes to stand above the player bar."""
        return SCREEN[1] - MINI_HEIGHT - (UNDER_HEADER + (self.slots - 1) * self.pitch + self.high)


OF_FILE, OF_FOLDER = "String.IsEmpty(ListItem.Property(folder))", "!String.IsEmpty(ListItem.Property(folder))"
NARROW, NO_SECOND = "String.IsEmpty(ListItem.Property(wide))", "String.IsEmpty(ListItem.Property(second))"
TREES = {
    "films": Tree("LM_TreeLayout", "tree", "tree_ok", ("depth", "folder", "open", "loading", "wide", "second", "facts", "watched"), 88, "$VAR[LM_PlaceholderVideo]",
                  (Picture(NARROW, 48, 72, "mask_row_small", 16, True, 116, ((12, OF_FILE), (33, OF_FOLDER))),
                   Picture(f"!{NARROW}", 128, 72, "mask_tile", 24, False, 196, ((12, OF_FILE),))),
                  ((36, "second"), (56, "facts")), True, "$EXP[lm_folder_tree]", 302, "LM_PageBack", "tree_play", ("play", "shuffle")),
    "music": Tree("LM_MusicTreeLayout", "mtree", "music_tree_ok", ("depth", "folder", "open", "loading", "second", "facts"), 60, "$VAR[LM_PlaceholderSong]",
                  (Picture("", 48, 48, "mask_row_square", 24, True, 120, ((9, f"!{NO_SECOND}"), (19, NO_SECOND))),), ((31, "second"),), False,
                  "$EXP[lm_music_tree]", 512, "LM_MusicTreeBack", "music_tree_play", ("ordered", "shuffled"))}
STEPS = (0, 300, 301)  # where "Back" and "Load more" can stand
STEP_IS_FREE = "String.IsEmpty(Container(%s).ListItem.Property(turn)) | String.IsEmpty(Window(home).Property(lm.turning))"  # not while the focus is still to leave it
PAGED_ITEMS = """<repeat n="0..301">
					<item>
						<label>$INFO[Window(home).Property(lm.[[rows]].[[n]].name)]</label>
						<repeat thumb="thumbs"><thumb>$INFO[Window(home).Property(lm.[[rows]].[[n]].thumb)]</thumb></repeat>
						<repeat field="('stamp',) + fields + (('turn',) if n in STEPS else ())">
						<property name="[[field]]">$INFO[Window(home).Property(lm.[[rows]].[[n]].[[field]])]</property>
						</repeat>
						<visible>!String.IsEmpty(Window(home).Property(lm.[[rows]].[[n]].name))</visible>
						<onclick[[f' condition="{STEP_IS_FREE % number}"' if n in STEPS else '']]>LexMedia([[click]],$INFO[Container([[number]]).ListItem.Property(stamp)])</onclick>
					</item>
					</repeat>"""


def paged_items(number, rows, fields, click, thumbs=()):
    """The items of the list with this number that the helper fills by write_page: 300 rows, "Back" before and "Load more" after."""
    return fill(PAGED_ITEMS, {"number": number, "rows": rows, "fields": fields, "click": click, "thumbs": thumbs, "STEPS": STEPS, "STEP_IS_FREE": STEP_IS_FREE})


TREE_LIST = """<control type="group">
				<include content="LM_PlayerScroll"><param name="when">Container(55).Position([[tree.slots - 1]])</param><param name="offset">{{tree.over_bar}}</param></include>
				<control type="list" id="55">
					<left>{{72}}</left>
					<top>{{UNDER_HEADER}}</top>
					<width>{{1160}}</width>
					<height>{{SCREEN[1] - UNDER_HEADER}}</height>
					<orientation>vertical</orientation>
					<visible>[[tree.shown]]</visible>
					<onup condition="Integer.IsEqual(Container(55).CurrentItem,1)">[[tree.up]]</onup>
					<include content="LM_DownToMiniPlayer"/>
					<ondown>noop</ondown>
					<onleft>SetProperty(lm.menu.from,$INFO[System.CurrentControlID],home)</onleft>
					<onleft>9000</onleft>
					<repeat slot="slots">
					<onright condition="Integer.IsEqual(Container(55).Position,[[slot]]) + !String.IsEmpty(Container(55).ListItem.Property(folder))">[[5600 + slot]]</onright>
					</repeat>
					<onright>noop</onright>
					<include content="[[tree.back]]"/>
					<onfocus>ClearProperty(lm.menu,home)</onfocus>
					<onfocus>SetProperty(lm.at,tree,home)</onfocus>
					<scrolltime tween="cubic" easing="out">200</scrolltime>
					<include content="[[tree.layout]]"/>
					<content>
					[[items]]
					</content>
				</control>
				<repeat slot="slots">
				<repeat base,x,icon,how="(5600,1140,'PlayArrow',tree.hows[0]),(5610,1186,'Shuffle',tree.hows[1])">
				<include content="LM_RoundButton">
					<param name="id">[[base + slot]]</param>
					<param name="left">{{x}}</param>
					<param name="top">{{UNDER_HEADER + tree.pitch * slot + (tree.high - 40) / 2}}</param>
					<param name="icon">lexmedia/icons/[[icon]].png</param>
					<param name="visible">[[tree.shown]] + !String.IsEmpty(Container(55).ListItemPosition([[slot]]).Property(folder))</param>
					<param name="prev">[[55 if base == 5600 else 5600 + slot]]</param>
					<param name="next">[[5610 + slot if base == 5600 else 'noop']]</param>
					<param name="up">55</param>
					<param name="down">55</param>
					<param name="place">tree</param>
					<repeat back="tree.other_back">
					<param name="back">[[back]]</param>
					</repeat>
					<param name="click">LexMedia([[tree.play]],[[how]],$INFO[Container(55).ListItemPosition([[slot]]).Property(stamp)])</param>
				</include>
				</repeat>
				</repeat>
			</control>"""


def tree_list(name):
    """The list of a tree with Play and Shuffle of the folder in every row that is seen."""
    tree = TREES[name]
    return fill(TREE_LIST, {"tree": tree, "slots": range(tree.slots), "items": paged_items(55, tree.rows, tree.fields, tree.click, (True,)), "UNDER_HEADER": UNDER_HEADER, "SCREEN": SCREEN})


PICKER = "SetProperty(lm.sheet,library,home)"
BELOW_VIDEO = "SetFocus($VAR[LM_BelowHeader])"
BELOW_MUSIC = "SetFocus($VAR[LM_MusicBelow])"
BELOW_RADIO = "SetFocus($VAR[LM_RadioBelow])"
TO_SHEET = "ActivateWindow(1142)"
SORTABLE_VIDEO = "$EXP[lm_tab_browse] + $EXP[lm_not_grouped]"
BY_DATE = "String.StartsWith(Skin.String(music_sort),date)"
SCANS = "Window(home).Property(lm.scan)"  # the libraries that wait for a scan, the one that has it first; without them it is somebody else's, of everything
REFRESHING = f"{any_library(f'String.Contains({SCANS},%s)')} | String.Contains({SCANS},all) | [Library.IsScanningVideo + String.IsEmpty({SCANS})]"
HEADS = {
    "video": Head(group=310, default=302, below=BELOW_VIDEO, remember_bar="$EXP[lm_header_to_bar]",
                  sets=always(Chip(301, "icon", "$VAR[LM_LibraryName]", PICKER, "$VAR[LM_LibraryIcon]", then=TO_SHEET),
                              Chip(302, "plain", "$VAR[LM_TabName]", "SetProperty(lm.sheet,tab,home)", then=TO_SHEET),
                              Chip(303, "icon", "$VAR[LM_FilterName]", "LexMedia(filters)", "lexmedia/icons/FilterAlt.png", SORTABLE_VIDEO, "$VAR[LM_FilterTint]"),
                              Chip(304, "icon", "$VAR[LM_SortName]", "SetProperty(lm.sheet,sort,home)", "$VAR[LM_SortIcon]", SORTABLE_VIDEO, then=TO_SHEET),
                              Chip(305, "icon", "$VAR[LM_GroupingName]", "SetProperty(lm.sheet,grouping,home)", "lexmedia/icons/Category.png", "$EXP[lm_tab_browse]", then=TO_SHEET)),
                  beside_chips=3,
                  buttons=(*view_switch((311, "Dashboard", "LexMedia(folder_view,tiles)", "$EXP[lm_folder_tiles]"),
                                        (312, "SetListAll", "LexMedia(folder_view,tree)", "$EXP[lm_folder_tree]"), "$EXP[lm_tab_folders]"),
                           Button(306, "Shuffle", "LexMedia(shuffle,library)"),
                           Button(317, "Refresh", "LexMedia(library_refresh)", busy=REFRESHING),
                           Button(307, "MoreVert", "SetProperty(lm.sheet,more,home)", TO_SHEET))),
    "video_folder": Head(name="$INFO[Window(home).Property(lm.folder.name)]", back=Back(click="SetFocus($VAR[LM_FolderWait])", then="LexMedia(folder_up)"),
                         below=BELOW_VIDEO, remember_bar="$EXP[lm_header_to_bar]",
                         buttons=(Button(313, "PlayArrow", "LexMedia(folder_play,ordered)"), Button(314, "Shuffle", "LexMedia(folder_play,shuffled)"),
                                  Button(316, "Refresh", "LexMedia(library_refresh)", busy=REFRESHING),
                                  Button(315, "MoreVert", "SetProperty(lm.sheet,more,home)", TO_SHEET))),
    "music": Head(group=519, default=512, below=BELOW_MUSIC, remember_bar="$EXP[lm_bar] + $EXP[lm_music_tree_bare]",
                  sets=always(Chip(511, "icon", "$LOCALIZE[31412]", "LexMedia(music_sheet,library)", "lexmedia/icons/MusicNote.png"),
                              Chip(512, "plain", "$VAR[LM_MusicTabName]", "LexMedia(music_sheet,tab)"),
                              Chip(513, "icon", "$LOCALIZE[31401]", "LexMedia(music_sheet,sort)", "$VAR[LM_MusicSortIcon]", f"!{BY_DATE} + ![$EXP[lm_music_plist]]"),
                              Chip(510, "icon", "$LOCALIZE[31402]", "LexMedia(music_sheet,sort)", "$VAR[LM_MusicSortIcon]", f"{BY_DATE} + ![$EXP[lm_music_plist]]")),
                  buttons=(*view_switch((516, "Dashboard", "LexMedia(music_view,tiles)", "!$EXP[lm_music_tree]"),
                                        (517, "SetListAll", "LexMedia(music_view,tree)", "$EXP[lm_music_tree]"), "$EXP[lm_music_folders]"),
                           Button(514, "Shuffle", "LexMedia(music_all)"),
                           Button(518, "Refresh", "LexMedia(music_refresh)", busy=MUSIC_REFRESHING),
                           Button(515, "MoreVert", "LexMedia(music_sheet,more)"))),
    "radio": Head(group=529, default=521, below=BELOW_RADIO,
                  sets=always(Chip(521, "icon", "$LOCALIZE[31411]", "LexMedia(music_sheet,library)", "lexmedia/icons/Radio.png"),
                              Chip(522, "icon", "$VAR[LM_RadioSortName]", "LexMedia(music_sheet,radio_sort)", "$VAR[LM_RadioSortIcon]")),
                  buttons=view_switch((523, "Dashboard", "LexMedia(radio_view,50)", "Control.IsVisible(50)"), (520, "SetListAll", "LexMedia(radio_view,51)", "Control.IsVisible(51)"))),
    "page": Head(name="$INFO[Window(home).Property(lm.p.name)]", below="SetFocus($VAR[LM_Below_back])",
                 back=Back(click="SetProperty(lm.row,$VAR[LM_PageTop],home)", then="SetFocus(9990)", focus="SetProperty(lm.row,$VAR[LM_ArrowRow],home)"),
                 tap=(("$EXP[lm_below_hero]", "SetFocus(802)"),)),
    "editor": Head(name="$LOCALIZE[31287]", back=Back(), below="SetFocus($VAR[LM_Below_editor])", remember_bar="$EXP[lm_editor_to_bar]",
                   buttons=(Button(1401, "Check", "LexMedia(edit_save)", busy="!String.IsEmpty(Window(home).Property(lm.ed.saving))",
                                   enabled="!String.IsEmpty(Window(home).Property(lm.ed.dirty)) + String.IsEmpty(Window(home).Property(lm.ed.saving))"),)),
    "playlist": Head(name="$INFO[Window(home).Property(lm.pl.name)]", back=Back(), below="SetFocus($VAR[LM_PlaylistButton])"),
    "video_info": Head(name="$INFO[ListItem.Title]", back=Back(click="Action(close)", left="noop"), below="SetFocus(8)"),
    "search": Head(below="SetFocus($VAR[LM_Below_search])", left="2", up="2", right="noop", before_pill="3", remember_bar="$EXP[lm_search_to_bar]",
                   leave="SetProperty(lm.before.bar,2,home)", leave_when="$EXP[lm_search_to_bar]", waits=(("true", "ClearProperty(lm.menu,home)"),))}


CLOSE_SHEET = "Dialog.Close(1142)"
ZONE, CITY = "Window(home).Property(lm.clock.zone)", "Window(home).Property(lm.clock.city)"
NO_WEATHER, NO_WEATHER_ADDONS = "String.IsEmpty(Window(home).Property(lm.clock.weather))", "String.IsEmpty(Window(home).Property(lm.clock.addons))"  # none in use, none installed


class ClockRow(NamedTuple):
    """A row of the menu of the pill in the header. on: when its switch is on. close: CLOSE_SHEET for a row that opens something else, or the sheet stays and shows
    the new state. asks: for a row that leaves the window."""
    id: int
    label: str
    shown: str
    click: str
    on: str = ""
    value: str = ""
    close: str = "noop"
    then: str = "noop"
    asks: str = "false"


LEAVE_ASKS, WEATHER_ON = "$EXP[lm_leave_asks]", "Skin.Reset(no_weather)"
# (the caption of the settings above the rows, the rows). Only Kodi itself may change the weather add-on in use: it ends when the helper does while the pill is drawn.
# Its choice does not open while none is installed; the helper opens Kodi's page then. WEATHER_ON comes last because Kodi writes its settings to the disk with it.
CLOCK_MENU = (
    ("clock", (ClockRow(871, "$LOCALIZE[31191]", "true", "Skin.ToggleSetting(no_clock)", on="!Skin.HasSetting(no_clock)"),
               ClockRow(872, "$LOCALIZE[14107]", "true", "LexMedia(clock_hours)", value="$VAR[LM_ClockHours]"),
               ClockRow(873, "$LOCALIZE[31192]", f"!String.IsEmpty({ZONE})", "LexMedia(clock_zone)", value=f"$INFO[{ZONE}]", close=CLOSE_SHEET, asks=LEAVE_ASKS))),
    ("weather", (ClockRow(874, "$LOCALIZE[31195]", f"!{NO_WEATHER}", "Skin.ToggleSetting(no_weather)", on="!Skin.HasSetting(no_weather)"),
                 ClockRow(875, "$LOCALIZE[14105]", f"!{NO_WEATHER}", "LexMedia(clock_unit)", value="$INFO[System.TemperatureUnits]"),
                 ClockRow(876, "$LOCALIZE[31196]", f"!String.IsEmpty({CITY})", "LexMedia(weather_settings)", close=CLOSE_SHEET),
                 ClockRow(877, "$LOCALIZE[31197]", f"{NO_WEATHER} + !{NO_WEATHER_ADDONS}", "Addon.Default.Set(xbmc.python.weather)", close=CLOSE_SHEET, then=WEATHER_ON),
                 ClockRow(878, "$LOCALIZE[31197]", f"{NO_WEATHER} + {NO_WEATHER_ADDONS}", "LexMedia(weather_add)", close=CLOSE_SHEET, then=WEATHER_ON, asks=LEAVE_ASKS))))


NAMES = {"clip_card": clip_card, "clip_step": clip_step, "CLIP_ROWS": CLIP_ROWS, "OWN_ART": OWN_ART, "has_art": has_art, "any_art": any_art,
         "TREES": TREES, "tree_list": tree_list,"HERO_TOP": HERO_TOP,"CLOCK_MENU": CLOCK_MENU, "UNDER_HEADER": UNDER_HEADER, "hero_slides": hero_slides, "GRID_SLID": f"[{grid_slid('person', 910)} | {grid_slid('set', 920)}]", "ROWS_OUT": ROWS_OUT, "LIBRARY_ROWS": LIBRARY_ROWS,"any_library": any_library, "PAGE_WAYS": page_ways(), "BY_TITLE": any_library("[String.IsEmpty(Skin.String(sort_%s)) | String.IsEqual(Skin.String(sort_%s),sorttitle)]"),
         "LIBRARY_LIST": any_library("[String.IsEqual(Skin.String(view_%s),list) | [String.IsEmpty(Skin.String(view_%s)) + Skin.HasSetting(library_list)]]"),
         "FILLED_LISTS": FILLED_LISTS,
         "OWN_SHOWS": any_library("String.IsEqual(Skin.String(kind_%s),shows)", libraries.SLOTS),
         "grouped_by": lambda how: any_library(f"String.IsEqual(Skin.String(grouping_%s),{how})", ("shows", *libraries.SLOTS)),
         "OWN_BY": {how: any_library(f"String.IsEqual(Skin.String(by_%s),{how})", libraries.SLOTS) for how in libraries.BY},
         "ALL_ELSEWHERE": " | ".join(f"[$EXP[lm_lib_{kind}] + String.IsEqual(Skin.String(kind_{slot}),{kind}) + !String.IsEmpty(Window(home).Property(lm.held.{slot}))]"
                                     for kind in libraries.WITH_RULES for slot in libraries.SLOTS),
         "SORTED": any_library("!String.IsEmpty(Skin.String(sort_%s))"),
         "DESCENDING": any_library("String.IsEqual(Skin.String(order_%s),descending)"),
         "HOLDS_NOTHING": any_library("String.IsEmpty(Window(home).Property(lm.held.%s))"),
         "FILTERED": any_library("!String.IsEmpty(Window(home).Property(lm.filters.%s))"),
         "sorted_by": sorted_by, "one_line": one_line, "dense": dense, "card": card, "grid_card": grid_card, "step": step, "grid_step": grid_step, "grid_slide": grid_slide, "face": face, "growth_of": growth, "COLUMNS": COLUMNS, "TITLE_LINES": TITLE_LINES, "PLOT_LINES": PLOT_LINES,
         "LIST_ROW_PITCH": LIST_ROW_PITCH, "LIST_ROW_TOP": LIST_ROW_TOP, "LIST_ROW_HEIGHT": LIST_ROW_HEIGHT, "LETTER_FILTER_HEIGHT": LETTER_FILTER_HEIGHT,
         "LETTERS": tuple(letters.BAR), "OVER_LETTERS": OVER_LETTERS, "LAST_LETTERS": LAST_LETTERS, "LIBRARIES": LIBRARIES, "SORTS": SORTS, "ABOVE": ABOVE, "TABS": TABS, "SEASONS": SEASONS,
         "RESULTS": RESULTS, "RAIL": RAIL, "ENDS": {0: "", 1: "_rail"}}


def textures():
    from ..tokens import ROOT, tokens
    given = tokens()["gradients"]["detailBackdrop"]
    across = shapes.ramp(512, given["leftToRight"])[None, :].repeat(4, 0)
    down = shapes.ramp(512, given["topToBottom"])[:, None].repeat(64, 1)
    band = shapes.ramp(256, [(0, 1), (0.6, 1), (1, 0)])[:, None].repeat(64, 1)
    ring = shapes.ring(108, 108, 54, 12)
    turn = np.arctan2(*(np.mgrid[0:108, 0:108][::-1] - 53.5)[::1])
    share = ((np.pi - turn) / (2 * np.pi)) % 1
    drawn = json.loads((ROOT / "src/areas/shared/icons.json").read_text())
    out = {f"quarter_{word}": shapes.tinted(shapes.icon(drawn[name], 108)) for word, name in QUARTER_ICONS.items()}
    out |= {"page_left": shapes.tinted(across), "page_bottom": shapes.tinted(down), "page_band": shapes.tinted(band),
           "share_track": shapes.tinted(ring * 0.25)}
    return out | {f"share_{part}": shapes.tinted(ring * (share * 20 <= part)) for part in range(1, 21)}


ART_TILES = (("poster", 138.67, 208), ("wide", 212, 119.25), ("logo", 212, 84.8))
ART_PREVIEWS = (("poster", 40, 60), ("wide", 80, 45), ("logo", 80, 32))


def without_start(shape, width):
    out = shape.copy()
    out[:, :width] = 0
    return out


def fine_textures(px):
    """The shapes of the cards in the libraries, twice as fine as the windows, for a 4K screen. Those of the shelves are not: every one would take four times the memory."""
    put = {}
    for density in (1, 2, 5):
        for rail, end in ((False, ""), (True, "_rail")):
            for lettered in (False, True) if density == 5 and rail else (False,):
                width, height = grid_card(density, rail, lettered)
                name = f"{COLUMNS[density]}{end}{'_lettered' if lettered else ''}"
                put[f"mask_card_{name}"] = shapes.rounded(px(width), px(height), px(12))
                put[f"ring_card_{name}"] = shapes.ring(px(width), px(height), px(12), px(2))
                wide, tall = quarter(width, height)
                put[f"mask_quarter_{name}"] = shapes.rounded(px(wide), px(tall), px(6))
    for density in (1, 2, 5):
        side = px(face(density))
        put[f"face_{COLUMNS[density]}"] = shapes.rounded(side, side, side / 2)
        put[f"face_ring_{COLUMNS[density]}"] = shapes.ring(side, side, side / 2, px(2))
    for density in range(1, 6):
        width, height = size("wide", density)
        put[f"mask_episode_{density}"] = shapes.rounded(px(width), px(height), px(8))
        put[f"ring_episode_{density}"] = shapes.ring(px(width), px(height), px(8), px(2))
    put["mask_row"] = shapes.rounded(px(64), px(96), px(10))
    put["mask_row_small"] = shapes.rounded(px(48), px(72), px(10))
    put["mask_row_round"] = shapes.rounded(px(64), px(64), px(32))
    put["mask_row_square"] = shapes.rounded(px(64), px(64), px(8))
    put["mask_tile"] = shapes.rounded(px(card(1, False)[0]), px(100), px(12))
    put["mask_photo"] = shapes.rounded(px(80), px(80), px(40))
    put["play_start"] = shapes.rounded(px(96), px(48), px(24))[:, :px(48)]
    return put


def shape_textures(px):
    put = {}
    for name, width, height in ART_TILES:
        put[f"mask_art_{name}"] = shapes.rounded(px(width), px(height), px(8))
        put[f"ring_art_{name}"] = shapes.ring(px(width), px(height), px(8), px(2))
    for name, width, height in ART_PREVIEWS:
        put[f"mask_ed_{name}"] = shapes.rounded(px(width), px(height), px(4))
    put["mask_pl"] = shapes.rounded(px(60), px(90), px(8))
    put["mask_pl_square"] = shapes.rounded(px(90), px(90), px(8))
    put["pill28"] = shapes.rounded(px(28), px(28), px(8))
    put["pill24"] = shapes.rounded(px(28), px(24), px(12))
    put["outline"] = shapes.ring(px(44), px(40), px(20), px(1))
    put["outline_focus"] = shapes.ring(px(44), px(40), px(20), px(2))
    whole = shapes.rounded(px(96), px(40), px(20))
    inner = px(2)
    ringed = whole.copy()
    ringed[inner:-inner, inner:-inner] -= shapes.ring(whole.shape[1] - 2 * inner, whole.shape[0] - 2 * inner, px(18), inner)
    for name, shape in (("chip", whole), ("chip_on", ringed.clip(0, 1))):
        put[f"{name}_start"] = shape[:, :px(32)]
        put[f"{name}_end"] = without_start(shape, px(32) - 1)
        shifted = np.zeros((shape.shape[0], shape.shape[1] + px(16)))
        shifted[:, px(16):] = shape
        put[f"{name}_plain"] = shifted
        put[f"{name}_clear"] = without_start(shifted[:, ::-1], px(32) - 1)
    play = np.zeros((px(48), px(126)))
    play[:, :px(96)] = shapes.rounded(px(96), px(48), px(24))
    put["play_end"] = np.pad(without_start(play, px(48) - 1), ((px(8), px(8)), (0, 0)))
    return put
