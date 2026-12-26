"""Live TV (beta): the TV channels, the guide and the page that says what Live TV needs. Kodi draws TV and radio channels from one window file,
MyPVRChannels.xml of the music area, which shows these parts only while the TV channels are open."""
import numpy as np

from .. import layout
from .shared import Button, Chip, Head, always, first_page

FONTS = {}
LIST = 56  # the channel list; the radio's views are 50 and 51 in the same window
GRID = 50  # the guide, whose window has no other view
HINT = 1171  # the page without TV channels
ROW = 82
CHANNEL = 240  # the column of the channels in the guide
RULER = 32
GUIDE_ROW = 56
GUIDE_TOP = 64
GUIDE_HEIGHT = 440
DETAIL_TOP = GUIDE_TOP + GUIDE_HEIGHT + 16
TABS = "LexMedia(live_tv_sheet)"
GROUPS = "SendClick(28)"  # Kodi's own choice of the channel group, which the PVR windows answer for a click of button 28

def head(below, buttons=()):
    """The header of a Live TV page over `below`: the chip of the page, which opens the sheet of Channels and Guide, and the chip of the
    channel group, which opens Kodi's choice of groups."""
    return Head(group=549, default=541, below=f"SetFocus({below})",
                sets=always(Chip(541, "plain", "$VAR[LM_TvTabName]", TABS), Chip(543, "icon", "$VAR[LM_TvGroupName]", GROUPS, "lexmedia/icons/Category.png")),
                buttons=buttons)


HEADS = {"channels": head(LIST), "guide": head(GRID, (Button(544, "SetSchedule", "ActivateWindow(PVRGuideControls)"),)),
         "live_tv": first_page("$LOCALIZE[31942]", HINT)}

NAMES = {"TV_LIST": LIST, "TV_GRID": GRID, "TV_HINT": HINT, "TV_ROW": ROW, "TV_CHANNEL": CHANNEL, "TV_RULER": RULER, "TV_GUIDE_ROW": GUIDE_ROW,
         "TV_GUIDE_TOP": GUIDE_TOP, "TV_GUIDE_HEIGHT": GUIDE_HEIGHT, "TV_DETAIL_TOP": DETAIL_TOP,
         "TV_WIDTH": layout.SCREEN[0] - 88 - 48}


def textures():
    return {}


def shape_textures(px):
    """now_line: the guide's mark of the present, which Kodi stretches from the start of the hours to now: clear, with a line at its right end."""
    line = np.zeros((px(8), px(8)))
    line[:, -px(2):] = 1
    return {"now_line": line}
