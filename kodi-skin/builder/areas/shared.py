"""Cards, pills, circles and the faces of the type. A change here shows on every screen: keep the comparison of phase 1 green."""
import json
from dataclasses import dataclass
from itertools import permutations

import numpy as np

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
HEADS = {"files": first_page(FILES_NAME, FILES_LIST), "files_folder": Head(name=FILES_NAME, back=Back(click="Action(Back)"), below=f"SetFocus({FILES_LIST})"),
         "favourites": first_page("$LOCALIZE[1036]", 50)}  # {page: Head}, as every area has them


ORDER_NAMES = {"1": "movies", "2": "series", "3": "music", "4": "radio"}
ORDER_DEFAULT = "1342"


def orders():
    return ["".join(order) for order in permutations("1234")]


def order_when(digits):
    same = f"String.IsEqual(Skin.String(library_order),{digits})"
    return f"[String.IsEmpty(Skin.String(library_order)) | {same}]" if digits == ORDER_DEFAULT else same


def order_of(digits):
    return [ORDER_NAMES[digit] for digit in digits]


LIBRARY_ICONS = {"movies": "Movie", "cartoons": "Movie", "series": "Tv", "music": "MusicNote", "radio": "Radio", "podcasts": "Podcasts"}
MENU_LIBRARIES = {"cartoons": (9021, LIBRARY_ICONS["cartoons"], 31951, "Skin.SetString(library,cartoons)", True),
                  "movies": (9022, LIBRARY_ICONS["movies"], 31956, "Skin.SetString(library,movies)", True),
                  "music": (9023, LIBRARY_ICONS["music"], 31957, "ActivateWindow(Music,plugin://script.lexmedia/albums,return)", False),
                  "radio": (9024, LIBRARY_ICONS["radio"], 31958, "LexMedia(radio)", False),
                  "series": (9025, LIBRARY_ICONS["series"], 31959, "Skin.SetString(library,shows)", True)}
MENU_PLACES = {"movies": ("cartoons", "movies"), "music": ("music",), "radio": ("radio",), "series": ("series",)}


def menu_libraries(digits):
    """The library entries of the side menu in the order of the libraries: (name, id, icon, string, click, video) in a list of places."""
    names = [key for name in order_of(digits) for key in MENU_PLACES[name]]
    return [(key, *MENU_LIBRARIES[key]) for key in names]


def menu_ways(digits, at):
    """(up, down) as lists of (condition, target) pairs for the entry at a place of the library entries: the nearest visible one first."""
    entries = menu_libraries(digits)
    shown = lambda entry: f"$EXP[lm_menulib_{entry[0]}]"
    if at is None:
        return [], [(shown(entry), entry[1]) for entry in entries]
    if at == len(entries):
        return [(shown(entry), entry[1]) for entry in reversed(entries)], []
    return ([(shown(entry), entry[1]) for entry in reversed(entries[:at])], [(shown(entry), entry[1]) for entry in entries[at + 1:]])


def owner_of(key):
    """The name a library has in the skin string `library`, which also names its kept pages."""
    return {"series": "shows"}.get(key, key)


def ends_in_bar(steps):
    """When a way that names the first part that is there leads to the player bar, its last step. The place it starts from is noted only then: the mouse can stop
    the music at any time, and the focus goes back to the place noted last."""
    *parts, (_, bar) = steps
    return " + ".join([bar, *(f"![{when}]" for _, when in parts)])


def nothing_in(container):
    """Whether a list of a window of Kodi has nothing in it. Kodi puts the entry ".." into every empty one, whatever its setting says, while a list that is not
    read yet has no entry at all. Such a list is drawn as nothing and disabled. Its own <visible> must not ask this: Kodi fills only a list that is visible."""
    return f"[!System.GetBool(filelists.showparentdiritems) + Container({container}).HasParent + Integer.IsEqual(Container({container}).NumItems,0)]"


NAMES = layout.names() | {"cut_in_four": cut_in_four, "music_quarters": music_quarters, "owner_of": owner_of, "nothing_in": nothing_in, "ends_in_bar": ends_in_bar,"sheet_rows": sheet_rows, "ORDERS": orders(), "order_when": order_when, "order_of": order_of,
                          "menu_libraries": menu_libraries, "menu_ways": menu_ways,
                          "HEADER": HeaderPlace(), "COVER": CoverPlace(), "ARROW": ARROW, "PILL": PILL, "PILL_ICON": PILL_ICON}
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
