"""Kodi's own dialogs and windows in the look of the skin.

Their parts are in src/areas/dialogs/pieces and are written into the windows themselves, not into Kodi includes.
"""
import re
from functools import cache

import numpy as np

from .. import layout, shapes
from ..template import fill
from ..tokens import ROOT
from . import settings
from .shared import Back, Head

SOURCE = ROOT / "src/areas/dialogs/pieces"
ICONS = ROOT / "reference/assets/icons/ui/svg"
USED = ("add", "lock", "person", "remove", "tune")
SWITCH = (52, 32)
BOX = 24
TRACK = (160, 20)
CHECK = "M9,16.17L4.83,12l-1.42,1.41L9,19 21,7l-1.41,-1.41z"

FONTS = {}


def window_head(name, below="5000", left="Action(Back)", **given):
    """The header of a window of Kodi, whose arrow does what Back does. below: its content as a whole, which knows where the focus was."""
    return Head(name=name, back=Back(click="Action(Back)", left=left), below=below, **given)


MANAGER_UP = 5003  # the file manager goes up in the list with the focus and closes from any other control, so Back in its header leads through this button
MANAGER_LIST = "SetFocus($INFO[Window(home).Property(lm.manager.list)])"
HEADS = {"profiles": window_head("$LOCALIZE[10034]"), "systeminfo": window_head("$LOCALIZE[10007]"), "eventlog": window_head("$LOCALIZE[14111]"),
         "skinsettings": window_head("LexMedia"), "addonbrowser": window_head("$VAR[LM_AddonsTitle]"),
         "filemanager": window_head("$LOCALIZE[7]", MANAGER_LIST, "9000", on_back=str(MANAGER_UP))}

SHEET_ROW_PALETTE = {"row_fill": "$VAR[LM_SheetFill]", "row_focus_ink": "$VAR[LM_SheetFillInk]",
                     "row_ink": "$VAR[LM_SheetInk]", "row_muted": "$VAR[LM_SheetMuted]", "row_faint": "$VAR[LM_SheetFaint]"}
NATIVE_ROW_PALETTE = {"row_fill": "$VAR[LM_FocusFill]", "row_focus_ink": "$VAR[LM_FocusInk]",
                      "row_ink": "lm_text", "row_muted": "lm_textMuted", "row_faint": "lm_textFaint"}


@cache
def source(name):
    return (SOURCE / f"{name}.xml").read_text().rstrip("\n")


def piece(name, native=False, **given):
    """The text of a part, filled with its numbers and with what the window hands it."""
    palette = NATIVE_ROW_PALETTE if native else SHEET_ROW_PALETTE
    return fill(source(name), NAMES | layout.names() | palette | {"native": native} | given)


BUTTONS = 400  # room for Defaults, Cancel and OK under a settings page: 373 dp in Dutch, the longest language
PILL_PADDING, SWITCH_EDGE = 20, 12  # space before the text and space around the switch of a pill
SWITCH_ROOM = SWITCH_EDGE + SWITCH[0] + SWITCH_EDGE
SWITCH_INSET = SWITCH_ROOM - PILL_PADDING  # Kodi pads a label equally on both sides, so the pill in pill48_switch begins this much later than its button
SWITCH_BLANK = "\N{NO-BREAK SPACE}" * 15  # as wide as SWITCH_INSET in lm_title
PANE_LEFT, PANE_WIDTH, PAGE_LEFT, PAGE_WIDTH = 88, 380, 492, 760  # the two columns of Kodi's own windows
NAMES = {"piece": piece, "BUTTONS": BUTTONS, "PILL_PADDING": PILL_PADDING, "SWITCH_BLANK": SWITCH_BLANK, "SWITCH": SWITCH, "SWITCH_EDGE": SWITCH_EDGE, "SWITCH_ROOM": SWITCH_ROOM,
         "SWITCH_INSET": SWITCH_INSET, "settings_pane_left": PANE_LEFT, "settings_pane_width": PANE_WIDTH,
         "settings_left": PAGE_LEFT, "settings_width": PAGE_WIDTH, "settings_top": settings.TOP,
         "settings_row": settings.ROW, "settings_gap": settings.GAP, "group_title": 36, "OUTER": settings.OUTER, "notch": settings.notch,
         "COLUMN": settings.WIDTH, "STEP": settings.STEP, "LEAVING": settings.LEAVING, "SCROLL_MS": settings.SCROLL_MS, "advanced_copy": settings.advanced_copy,
         "kodi_slides": settings.kodi_slides, "kodi_columns": settings.kodi_columns, "kodi_dimmed": settings.kodi_dimmed, "kodi_strip": settings.kodi_strip, "strip": settings.strip_xml, "kodi_hidden": settings.kodi_hidden,
         "kodi_still": settings.kodi_still, "kodi_leave": settings.kodi_leave, "kodi_leave_button": settings.kodi_leave_button, "kodi_opens": settings.kodi_opens, "kodi_way_up": settings.kodi_way_up, "crossing_xml": settings.crossing_xml,
         "kodi_catcher": settings.kodi_catcher, "KODI_UP": settings.KODI_UP, "kodi_note_category": settings.kodi_note_category, "FORGET_CATEGORY": settings.FORGET_CATEGORY, "FORGET_SETTING": settings.FORGET_SETTING,
         "FORGET_INSIDE": settings.FORGET_INSIDE, "MANAGER_UP": MANAGER_UP, "MANAGER_LIST": MANAGER_LIST}


def picture(name):
    return "".join(part.capitalize() for part in name.split("-"))


def path_of(name):
    return re.search(r' d="([^"]+)"', (ICONS / f"{name}.svg").read_text())[1]


def framed(width, height, inner, left, top):
    out = np.zeros((height, width))
    out[top:top + inner.shape[0], left:left + inner.shape[1]] = inner
    return out


def switch(px, on):
    width, height = px(SWITCH[0]), px(SWITCH[1])
    knob = shapes.rounded(px(24), px(24), px(24) / 2) if on else shapes.rounded(px(16), px(16), px(16) / 2)
    place = framed(width, height, knob, px(24) if on else px(8), px(4) if on else px(8))
    track = shapes.rounded(width, height, height / 2)
    if on:
        return track * (1 - place)
    edge = shapes.ring(width, height, height / 2, px(2))
    return np.maximum(track * 0.13, np.maximum(edge, place) * 0.56)


def tick_box(px, on):
    size = px(BOX)
    if on:
        return shapes.rounded(size, size, px(3)) * (1 - shapes.icon(CHECK, size))
    return shapes.ring(size, size, px(3), px(2))


def line(width, height, thickness):
    out = np.zeros((height, width))
    top = (height - thickness) // 2
    out[top:top + thickness] = 1
    return out


def knob():
    """Light with a dark edge: it lies on a dark row and, with the focus, on a light one, and Kodi gives it one colour for both."""
    body, core = shapes.rounded(30, 60, 12), framed(30, 60, shapes.rounded(18, 48, 8), 6, 6)
    out = shapes.tinted(body, (0, 0, 0))
    out[..., :3] = np.rint(core * 255)[..., None]
    return out


GREY = (128, 128, 128)


def stock():
    """Estuary's own button, list and switch pictures drawn again in our shapes, written over the stock files: windows that are not redesigned follow."""
    out = {}
    for name, strength in (("button-nofo", 0.16), ("dialogbutton-nofo", 0.10), ("button-alt-nofo", 0.14)):
        out[f"../buttons/{name}"] = shapes.tinted(shapes.rounded(80, 80, 24) * strength, GREY)
    for name in ("button-fo", "dialogbutton-fo"):
        out[f"../buttons/{name}"] = shapes.tinted(shapes.rounded(80, 80, 32))
    out["../lists/focus"] = shapes.tinted(shapes.rounded(470, 77, 18))
    scale = 120 / SWITCH[0]
    def px(dp):
        return int(dp * scale + 0.5)
    out["../buttons/radio-button-on"] = shapes.tinted(switch(px, True))
    out["../buttons/radio-button-off"] = shapes.tinted(switch(px, False))
    out["../buttons/slider-back"] = shapes.tinted(shapes.rounded(150, 28, 14) * 0.5, GREY)
    out["../buttons/slider-nib"] = shapes.tinted(shapes.rounded(28, 28, 14))
    return out


def textures():
    icons = {f"dialogs/{picture(name)}": shapes.tinted(shapes.icon(path_of(name), 108)) for name in USED}
    return stock() | icons | {"dialogs/knob": knob(), "dialogs/track": shapes.tinted(line(480, 60, 12) * 0.7, (140, 140, 140))}


def shape_textures(px):
    drawn = {"switch_on": switch(px, True), "switch_off": switch(px, False), "tick_on": tick_box(px, True), "tick_off": tick_box(px, False),
             "pill48_switch": framed(px(SWITCH_INSET + 52), px(48), shapes.rounded(px(52), px(48), px(24)), px(SWITCH_INSET), 0),
             "ring8": shapes.ring(px(24), px(24), px(8), px(2))}
    return {f"dialogs/{name}": alpha for name, alpha in drawn.items()}
