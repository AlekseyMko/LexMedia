"""Cards, pills, circles and the faces of the type. A change here shows on every screen: keep the comparison of phase 1 green."""
import json
from dataclasses import dataclass

import numpy as np
from lexmedia import cartoons, home_places, libraries, order

from .. import layout, shapes
from ..template import fill
from ..tokens import ROOT

# name in the skin: (role in tokens.json, horizontal stretch that stands in for the letter spacing Kodi does not have)
FONTS = {"lm_section": ("sectionTitle", 1), "lm_header": ("headlineSmall", 1), "lm_menu": ("titleMedium", 1),
         "lm_title": ("titleSmall", 1.015), "lm_body": ("bodyLarge", 1.045), "lm_caption": ("bodySmall", 1.03),
         "lm_detail": ("bodySmall", 1.06), "lm_page_name": ("headlineMedium", 1)}
SHEET_FIELDS = ("detail", "choice", "value", "glyph", "chosen", "stamp")  # "icon" is a name of Kodi's own: it would be read once


def sheet_rows(name, count, command=None):
    """The rows of a side sheet that kodi.show_sheet fills: properties lm.<name>.<row>.<field> of Home."""
    def held(row, field):
        return f"$INFO[Window(home).Property(lm.{name}.{row}.{field})]"
    items = "".join(f"<item><label>{held(row, 'label')}</label><label2>{held(row, 'detail')}</label2>"
                    + "".join(f'<property name="{field}">{held(row, field)}</property>' for field in SHEET_FIELDS)
                    + f"<visible>!String.IsEmpty(Window(home).Property(lm.{name}.{row}.label))</visible>"
                    + f"<onclick>{f'LexMedia({command},{row})' if command else 'noop'}</onclick></item>\n" for row in range(count))
    return f"<content>\n{items}</content>"


QUARTER_GAP = 6  # between the four quarters of a folder's card and around them
QUARTER_ICONS = {"movie": "Movie", "tvshow": "Tv", "folder": "Folder", "song": "MusicNote"}  # what the helper calls a quarter without a picture: its icon


def quarter(width, height):
    """(width, height) of a quarter of the card of a folder."""
    return (width - 3 * QUARTER_GAP) / 2, (height - 3 * QUARTER_GAP) / 2


def quarters(width, height, words=("movie", "tvshow", "folder"), told="ListItem.Property(q{})"):
    """(property, left, top, when it names an icon) of the four in the order the helper fills them: along the rows."""
    wide, tall = quarter(width, height)
    found = []
    for number in range(4):
        info = told.format(number + 1)
        found.append((info, QUARTER_GAP + number % 2 * (wide + QUARTER_GAP), QUARTER_GAP + number // 2 * (tall + QUARTER_GAP),
                      " | ".join(f"String.IsEqual({info},{word})" for word in words)))
    return found


CUT = """<repeat info,x,y,icon="places">
			<control type="group">
				<left>{{x}}</left>
				<top>{{y}}</top>
				<control type="image">
					<width>{{w}}</width>
					<height>{{h}}</height>
					<texture colordiffuse="lm_surfaceHighest">lexmedia/[[mask]].png</texture>
				</control>
				<control type="image">
					<left>{{(w-side)/2}}</left>
					<top>{{(h-side)/2}}</top>
					<width>{{side}}</width>
					<height>{{side}}</height>
					<texture colordiffuse="lm_textMuted">$INFO[[[info]],lexmedia/quarter_,.png]</texture>
					<visible>[[icon]]</visible>
				</control>
				<control type="image">
					<width>{{w}}</width>
					<height>{{h}}</height>
					<aspectratio scalediffuse="false">scale</aspectratio>
					<texture background="true" diffuse="lexmedia/[[mask]].png">$INFO[[[info]]]</texture>
					<visible>!String.IsEmpty([[info]]) + ![ [[icon]] ]</visible>
				</control>
			</control>
			</repeat>"""


def cut_in_four(width, height, mask, words=("movie", "tvshow", "folder"), told="ListItem.Property(q{})"):
    """The four quarters of the card of a folder, each with its picture or the icon of its word. mask: the texture of a quarter."""
    wide, tall = quarter(width, height)
    return fill(CUT, {"places": quarters(width, height, words, told), "w": wide, "h": tall, "side": min(wide, tall) / 3, "mask": mask})


def music_quarters():
    """(name, side, what the helper tells) of the squares of Music that are cut in four: the cards and the cover of a page."""
    return [*((f"square_{density}", layout.size("square", density)[0], "ListItem.Property(q{})") for density in range(1, 6)),
            ("head", CoverPlace().size, "Window(home).Property(lm.page.q{})")]


@dataclass(frozen=True)
class HeaderPlace:
    """Where the header stands on every page, in dp."""
    left: int = 88
    top: int = 8
    height: int = 40
    gap: int = 8  # between the round buttons
    apart: int = 24  # between the last of them and the pill, which does not belong to the page as they do
    space: int = 16  # between the chips and the right part
    plain_clear: int = 16  # the clear start of the plain chip
    fade: int = 48  # the end of the chips that fades where they go on
    pad: int = 16  # inside the pill, at both ends
    icon: int = 40  # the box of the weather icon, whose picture is drawn in its middle half
    icon_left: int = 6  # from the start of the pill
    text_at: int = 44  # where the text of the pill with weather begins
    overlap: int = 20  # of the two pieces of the pill
    cap: int = 32  # the clear start of chip_end.png, which the piece before fills
    widest_status: str = "188°   88:88 PM"
    room_before_plain: int = 32  # after a chip that a plain one follows
    link_room: int = 32  # after a link chip, for 8 between the pills
    shade: int = 24  # below the header, over what is scrolled beneath it
    clear_border: int = 36  # of chip_clear.png: the 16 dp of its clear end and the round of the pill
    after_arrow: int = 12  # between the arrow and the name

    @property
    def under(self):
        """Where the room below the header begins."""
        return self.top * 2 + self.height

    @property
    def name_left(self):
        return self.left + self.height + self.after_arrow

    @property
    def wide(self):
        """Of the header, and of a list below it."""
        return layout.CONTENT

    @property
    def right(self):
        """Where the pill with the weather and the time ends on every page."""
        return self.left + layout.CONTENT

    @property
    def catch_left(self):
        """Where the part begins that takes the pointer, so that nothing under the header gets a click."""
        return self.left - self.plain_clear

    @property
    def weather_room(self):
        return self.text_at - self.pad

    def right_part(self, buttons, text):
        """The room of the right part with its pill at its widest, around a text of this width."""
        beside = buttons * (self.height + self.gap) - self.gap + self.apart if buttons else 0
        return beside + 2 * self.pad + self.weather_room + text

    def left_end(self, buttons, text):
        """Where the left part ends before that right part with its widest status. text: what says how wide a text of a size is."""
        widest = text(self.widest_status, 14) * 1.015  # in lm_title
        return int(self.right - self.space - self.right_part(buttons, widest))


@dataclass(frozen=True)
class CoverPlace:
    """Where the cover of a page with a list stands, in dp, and what is beside it: lines of 20 and a row of buttons of 48, in the middle of its height."""
    left: int = HeaderPlace.left
    top: int = 64
    size: int = 150
    icon: int = 60  # while there is no picture
    gap: int = 24  # to what stands beside it
    below: int = 16  # to the list
    line: int = 20
    button: int = 48
    clear: int = 8  # around the big button, which grows there

    @property
    def beside(self):
        return self.left + self.size + self.gap

    @property
    def beside_width(self):
        return self.left + layout.CONTENT - self.beside

    def tops(self, *lines):
        """Where lines of these heights begin, 6 apart, and the buttons 14 below them, all in the middle of the height of the cover."""
        whole = sum(lines) + 6 * (len(lines) - 1) + 14 + self.button
        top = self.top + (self.size - whole) / 2
        return *(top + sum(lines[:n]) + 6 * n for n in range(len(lines))), top + whole - self.button

    @property
    def list_top(self):
        return self.top + self.size + self.below


@dataclass(frozen=True)
class Chip:
    """A chip of a header. A plain one has no icon, a link one only leads somewhere and has no arrow for a sheet."""
    id: int
    style: str  # "icon", "plain" or "link"
    label: str
    click: str
    icon: str = ""
    shown: str = "true"
    tint: str = "lm_surfaceHigh"
    then: str = "noop"
    focus: str = "noop"  # on focus, beside what every control of a header does
    library: str = ""  # a string of the skin: the chip opens the library it names, in place of a click


@dataclass(frozen=True)
class Button:
    """A round button at the right of a header."""
    id: int
    icon: str
    click: str
    then: str = "noop"
    rest: str = "lm_surfaceHigh"
    focus: str = "noop"
    busy: str = "false"  # while this holds, a turning spinner stands in for the icon
    shown: str = "true"
    enabled: str = "true"  # without it the button is dimmed and takes no focus
    half: str = ""  # left or right: the button is this half of a switch between two views, see view_switch
    chosen: str = "false"  # when the view of this half is on


def view_switch(left, right, shown="true", then="noop"):
    """The two halves of one switch, each (id, icon, click, when its view is on)."""
    return tuple(Button(ident, icon, click, then, shown=shown, half=half, chosen=chosen) for half, (ident, icon, click, chosen) in (("left", left), ("right", right)))


MUSIC_REFRESHING = "Library.IsScanningMusic | !String.IsEmpty(Window(home).Property(lm.music.scan.next))"  # the second: a chosen folder waits for its turn
ARROW, EMPTY_PART = 9980, 5291  # the arrow back and what takes the pointer beside the controls of a header, the same on every page
PILL, PILL_ICON = 5290, 5292  # the weather and the time, and what takes the pointer over the icon of the weather for them
SWITCH = (52, 32)  # the size of a switch


@dataclass(frozen=True)
class Back:
    """The arrow back at the left of a header. left: where Left leads; focus: what is done as it gets the focus, beside what every control of a header does."""
    click: str = "SetFocus(9990)"
    then: str = "noop"
    left: str = "9000"
    focus: str = "noop"


@dataclass(frozen=True)
class Head:
    """The header of one page. below: the action that goes down from it; leave: what is done before, from the empty part only when leave_when holds, and then from there alone;
    remember_bar: when that way ends in the player bar, which then gives the focus back to where it came from.
    waits: ((condition, action), ...) as the focus comes to the empty part of the header; tap: the same for a click there.
    At its left it has chips or a `name`, on a page one goes into with the arrow `back` before it, which is None on every other one.
    on_back: the control that Back leads to from everything in the header, where it does not go the way of LM_PageBack, or ((condition, way), ...).
    left, right, up: where these lead from the empty part of the header, when not to what stands there.
    group: the row of the chips; default: the chip that takes the focus, 0 for the first that is shown.
    pill: whether the pill is part of the header. Without it the header keeps its room, for a page that has LM_HeaderPill_<page> elsewhere.
    beside_chips: how many of the buttons there are at most beside the full row of chips, 0 for all of them.
    before_pill: where Left leads from the pill, when not to the last button, the chips or the arrow.
    pill_focus: what is done as the pill gets the focus; pill_rests: what gives the focus to something else before the menu of the pill opens.
    sets:((condition, chips), ...) of which one holds, as `always` gives them for a page with one set."""
    below: str
    group: int = 0
    default: int = 0
    sets: tuple = ()
    name: str = ""
    name_grows: bool = False  # into the room of the buttons, which come and go together, while they are not there
    back: Back | None = None
    on_back: str | tuple = ""
    left: str = ""
    right: str = ""
    up: str = "noop"
    buttons: tuple = ()
    beside_chips: int = 0
    remember_bar: str = "false"
    leave: str = "noop"
    leave_when: str = "true"
    waits: tuple = ()
    tap: tuple = ()
    pill: bool = True
    before_pill: str = ""
    pill_focus: str = "noop"
    pill_rests: str = "noop"

    @property
    def at_left(self):
        return ARROW if self.back else self.group or "noop"

    @property
    def from_empty(self):
        """(left, right) of the empty part."""
        return self.left or self.at_left, self.right or (self.first_at_right if self.buttons else self.at_left)

    @property
    def left_of_pill(self):
        """What stands before the pill. On a first page that is only the side menu."""
        last = self.buttons[-1].id if self.buttons else self.at_left
        return self.before_pill or (9000 if last == "noop" else last)

    @property
    def pill_leave(self):
        return self.leave if self.leave_when == "true" else "noop"

    @property
    def ways_back(self):
        """((the condition as it is written, way), ...)"""
        ways = ((None, self.on_back),) if isinstance(self.on_back, str) else self.on_back
        return tuple((f' condition="{when}"' if when else "", way) for when, way in ways if way)

    @property
    def starts_plain(self):
        return bool(self.sets) and self.sets[0][1][0].style == "plain"

    @property
    def sets_and_room(self):
        """(the condition of an include of the set, ((chip, whether the room after it is wider, for the plain chip that follows), ...))."""
        def rooms(chips):
            return tuple((chip, after is not None and after.style == "plain") for chip, after in zip(chips, [*chips[1:], None]))
        return tuple((f' condition="{when}"' if when else "", rooms(chips)) for when, chips in self.sets)

    @property
    def buttons_and_ways(self):
        """(button, what is left of it, what is right of it): the order of the buttons gives them."""
        ids = [self.at_left, *(button.id for button in self.buttons), PILL]
        return tuple(zip(self.buttons, ids, ids[2:]))

    @property
    def rooms_of_name(self):
        """((how many buttons stand beside the name, when), ...)"""
        if not self.name_grows:
            return ((len(self.buttons), "true"),)
        when, = {button.shown for button in self.buttons}
        return (len(self.buttons), when), (0, f"![{when}]")

    @property
    def first_at_right(self):
        """Kodi goes on from a control that is hidden, so without the pill nothing is there."""
        return self.buttons[0].id if self.buttons else PILL


def always(*chips):
    """The one set of chips of a page, without a condition."""
    return ((None, chips),)


def first_page(name, content):
    """The header of a page the side menu opens: a name without the arrow. From its empty part every key leads to the content, a control."""
    way = f"SetFocus({content})"
    return Head(name=name, below=way, left=way, right=way, up=way)


FILES_NAME, FILES_LIST = "$VAR[LM_FilesHeading]", "$VAR[LM_FilesBelow]"
HAS_PICTURES, HAS_POSTERS = 5230, 5231  # the groups of Files that are there while the folder of an add-on has pictures, and while they are posters: others ask for these, because the conditions are long
HEADS = {"files": first_page(FILES_NAME, FILES_LIST),
         "files_folder": Head(name=FILES_NAME, name_grows=True, back=Back(click="Action(Back)"), below=f"SetFocus({FILES_LIST})", right=f"{ARROW}",
                              buttons=view_switch((5221, "Dashboard", "Skin.Reset(addon_list)", "!Skin.HasSetting(addon_list)"),
                                                  (5222, "SetListAll", "Skin.SetBool(addon_list)", "Skin.HasSetting(addon_list)"), f"Control.IsVisible({HAS_PICTURES})", "Container.SetViewMode(50)")),
         "favourites": first_page("$LOCALIZE[1036]", 50)}  # {page: Head}, as every area has them


# The helper prints what stands in each place of the side menu and of the chips of Home, without gaps, see libraries.printed. ((the control, the string of the skin), ...)
MENU_PLACES = tuple((9020 + place, f"entry_{place}") for place in range(1, libraries.ENTRIES + 1))
# The windows with the side menu, as Kodi's conditions and actions name them.
MENU_WINDOWS = ("home", "videos", "music", "radiochannels", "tvchannels", "tvguide", "radioguide", "favouritesbrowser", "filemanager", "addonbrowser", "eventlog", "systeminfo", "profiles", "settings", "skinsettings",
                "playersettings", "mediasettings", "pvrsettings", "servicesettings", "interfacesettings", "systemsettings", "gamesettings", 1107, 1140, 1141, 1143, 1144, 1160, 1161, 1163, 1165, 1166, 1167, 1170, 1171)
CHIP_PLACES = tuple((150 + place, f"lib_{place}") for place in range(1, libraries.VISIBLE + 1))
LIBRARY_NAMES = tuple(home_places.NAMES.items())
PLACE_NAMES = (*((place, LIBRARY_NAMES) for _, place in CHIP_PLACES),
               *((place, (*LIBRARY_NAMES, *libraries.NAMES.items())) for _, place in MENU_PLACES))


# see Startup.xml
NEVER_TOLD = " + ".join(["String.IsEmpty(Skin.String(entry_1))", f"[String.IsEmpty(Skin.String(library_order)) | String.IsEqual(Skin.String(library_order),{order.DEFAULT})]",
                         *(f"!Skin.HasSetting({name})" for name in (*libraries.SWITCHES, cartoons.HIDES))])
NO_SECTIONS = " + ".join(f"String.IsEmpty({home_places.string_of(home_places.setting(place))})" for place in range(1, home_places.COUNT + 1))


def usual_list():
    """((a string of the skin, its text, when it is laid down), ...), the first place of the side menu at the end."""
    state = libraries.from_settings("", ())
    rows, entries = home_places.printed(state, {}, lambda _: ""), libraries.printed(state, {})
    return (*((name, text, f"{NEVER_TOLD} + {NO_SECTIONS}") for name, text in rows.items() if text), *((name, text, NEVER_TOLD) for name, text in reversed([*entries.items()]) if text))


def names(string, *entries):
    """Whether a string of the skin names one of these entries."""
    return " | ".join(f"String.IsEqual(Skin.String({string}),{entry})" for entry in entries)


ENTRY = "$PARAM[entry]"  # of LM_OpensEntry, a place of the side menu
FOLDER_LEFT = " | ".join(f"[{names(ENTRY, name)} + !String.IsEmpty(Window(home).Property(lm.left.{name}))]" for name in ("music", "radio"))
WITH_CHIPS = " | ".join(["Window.IsActive(1140)", "Window.IsActive(tvchannels)", "Window.IsActive(tvguide)",
                         *(f"[Window.IsActive({window}) + {names(ENTRY, name)}]" for window, name in (("music", "music"), ("radiochannels", "radio")))])


def here_is(place):
    """Whether what stands in a place of the side menu is the section on the screen. The page of a library belongs to its own entry, else to "Libraries", see
    libraries.pages_of. Movies are also what window 1140 shows while no library is named."""
    entry, pages, library = f"Skin.String({place})", f"Skin.String({place}_for)", "Skin.String(library)"
    video = f"[!String.IsEmpty({library}) + String.Contains({pages},{library})] | [String.IsEmpty({library}) + String.Contains({pages},movies)]"
    others = (*(f"[$EXP[lm_at_{name}] + String.Contains({pages},{name})]" for name in libraries.KINDS if name not in libraries.WITH_RULES),
              *(f"[$EXP[lm_at_{name}] + String.IsEqual({entry},{name})]" for name in libraries.NAMES if name != libraries.JOINED))
    return f"!String.IsEmpty({entry}) + [" + " | ".join([f"[$EXP[lm_at_library] + [{video}]]", *others]) + "]"


def ends_in_bar(steps):
    """When a way that names the first part that is there leads to the player bar, its last step. The place it starts from is noted only then: the mouse can stop
    the music at any time, and the focus goes back to the place noted last."""
    *parts, (_, bar) = steps
    return " + ".join([bar, *(f"![{when}]" for _, when in parts)])


def nothing_in(container):
    """Whether a list of a window of Kodi has nothing in it. Kodi puts the entry ".." into every empty one, whatever its setting says, while a list that is not
    read yet has no entry at all. Such a list is drawn as nothing and disabled. Its own <visible> must not ask this: Kodi fills only a list that is visible."""
    return f"[!System.GetBool(filelists.showparentdiritems) + Container({container}).HasParent + Integer.IsEqual(Container({container}).NumItems,0)]"


NAMES = layout.names() | {"cut_in_four": cut_in_four, "music_quarters": music_quarters, "nothing_in": nothing_in, "ends_in_bar": ends_in_bar,"sheet_rows": sheet_rows,
                          "MENU_PLACES": MENU_PLACES, "MENU_WINDOWS": MENU_WINDOWS, "PLACE_NAMES": PLACE_NAMES, "USUAL_LIST": usual_list(), "here_is": here_is, "names": names,
                          "ENTRY": ENTRY, "FOLDER_LEFT": FOLDER_LEFT, "WITH_CHIPS": WITH_CHIPS,
                          "HAS_PICTURES": HAS_PICTURES, "HAS_POSTERS": HAS_POSTERS, "HEADER": HeaderPlace(), "COVER": CoverPlace(), "ARROW": ARROW, "PILL": PILL, "PILL_ICON": PILL_ICON}
PLAYED = 50  # steps of the bar on a card whose list is filled by the script: such an item has a property, no number for a progress bar


def textures():
    return {"white": shapes.tinted(np.ones((8, 8))), "circle": shapes.tinted(shapes.rounded(168, 168, 84)),
            "card_fade": shapes.tinted(shapes.ramp(256, [(0, 0), (0.7, 0), (1, 0.6)])[:, None].repeat(4, 1), (0, 0, 0)),
            "fade_right": shapes.tinted(1 - shapes.smoothstep((np.arange(288) + 0.5) / 288)[None, :].repeat(4, 0)),
            "fade_down": shapes.tinted(1 - shapes.smoothstep((np.arange(96) + 0.5) / 96)[:, None].repeat(4, 1)),
            "watched": watched(), "spinner": spinner()}


def watched():
    path = json.loads((ROOT / "src/areas/shared/icons.json").read_text())["CheckCircle"]
    disc, mark = shapes.rounded(66, 66, 33) * 0.55, shapes.icon(path, 66)
    alpha = mark + disc * (1 - mark)
    out = shapes.tinted(alpha)
    out[..., :3] = (mark / np.maximum(alpha, 1e-6) * 255).astype("uint8")[..., None]
    return out


def spinner():
    turn = np.arctan2(*(np.mgrid[0:216, 0:216] - 107.5)) / (2 * np.pi) % 1
    return shapes.tinted(shapes.ring(216, 216, 108, 15) * turn)


def shape_textures(px):
    put = {}
    for name, dp, radius in (("box6", 20, 6), ("box12", 40, 12), ("box10", 40, 10), ("box16", 52, 16), ("pill40", 44, 20), ("pill48", 52, 24)):
        height = 2 * radius if name.startswith("pill") else dp
        put[name] = shapes.rounded(px(dp), px(height), px(radius))
    put["ring12"] = shapes.ring(px(40), px(40), px(12), px(2))
    chip, inner = put["pill40"].copy(), px(2)
    hole = shapes.ring(chip.shape[1] - 2 * inner, chip.shape[0] - 2 * inner, px(18), px(2))
    chip[inner:-inner, inner:-inner] -= hole
    put["chip_focus"] = chip.clip(0, 1)
    put["bar6"] = shapes.rounded(px(6) + 4, px(6), px(6) / 2)
    long, high = px(layout.size("wide", 1)[0] - 20), px(6)
    for part in range(1, PLAYED + 1):
        bar = np.zeros((high, long))
        width = max(high, round(long * part / PLAYED))
        bar[:, :width] = shapes.rounded(width, high, high / 2)
        put[f"played_{part}"] = bar
    for shape in ("poster", "wide", "square"):
        for density in range(1, 6):
            width, height = layout.size(shape, density)
            put[f"mask_{shape}_{density}"] = shapes.rounded(px(width), px(height), px(12))
    return put
