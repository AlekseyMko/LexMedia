"""Live TV (beta): the TV channels, the guide and the page that says what Live TV needs. Kodi draws TV and radio channels from one window file,
MyPVRChannels.xml of the music area, which shows these parts only while the TV channels are open."""
import numpy as np

from .. import layout
from .shared import Head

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
    return Head(group=549, default=541, own="true", below=f"SetFocus({below})", button_down=str(below), right_to=buttons[0][0] if buttons else "noop",
                down=((f"Integer.IsGreater(Container({below}).NumItems,0)", str(below)), ("", "noop")),
                chips=((541, "plain", "", "$VAR[LM_TvTabName]", "true", "lm_surfaceHigh", "", TABS, "noop"),
                       (543, "icon", "lexmedia/icons/Category.png", "$VAR[LM_TvGroupName]", "true", "lm_surfaceHigh", "", GROUPS, "noop")),
                buttons=buttons)


HEADS = {"channels": head(LIST), "guide": head(GRID, ((544, "SetSchedule", "ActivateWindow(PVRGuideControls)", 549, "noop", "noop", "lm_surfaceHigh"),))}

NAMES = {"TV_LIST": LIST, "TV_GRID": GRID, "TV_HINT": HINT, "TV_ROW": ROW, "TV_CHANNEL": CHANNEL, "TV_RULER": RULER, "TV_GUIDE_ROW": GUIDE_ROW,
         "TV_GUIDE_TOP": GUIDE_TOP, "TV_GUIDE_HEIGHT": GUIDE_HEIGHT, "TV_DETAIL_TOP": DETAIL_TOP, "TV_HEADS": HEADS,
         "TV_WIDTH": layout.SCREEN[0] - 88 - 48}


def textures():
    return {}


def shape_textures(px):
    """now_line: the guide's mark of the present, which Kodi stretches from the start of the hours to now: clear, with a line at its right end."""
    line = np.zeros((px(8), px(8)))
    line[:, -px(2):] = 1
    return {"now_line": line}
