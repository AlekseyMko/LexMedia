"""Music, radio, what is playing, the queue and the mini player."""
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from .. import shapes
from .shared import Back, Button, CoverPlace, Head

FONTS = {"lm_music_bar": ("bodyLarge", 1.06, {"drawn": "Bold"}), "lm_music_title": ("headlineMedium", 1), "lm_music_row": ("labelLarge", 1.013, {"drawn": "Bold"}), "lm_music_lyrics": ("titleLarge", 1, {"drawn": "Regular", "size": 54})}
FROM_THE_SCREEN = "String.IsEmpty(Window(home).Property(lm.np.queue))"  # else the queue was opened from the player bar
QUEUE_BACK = ((FROM_THE_SCREEN, 708), (f"!{FROM_THE_SCREEN}", "Action(PreviousMenu)"), (f"!{FROM_THE_SCREEN}", "SetFocus($VAR[LM_QueueFrom])"))  # ((condition, way), ...)
HEADS = {"music_page": Head(name="$VAR[LM_MusicPageName]", below="SetFocus($VAR[LM_MusicPageBelow])", back=Back(click="LexMedia(music_back)"),
                           buttons=(Button(618, "PlayArrow", "LexMedia(music_play,ordered)", shown="$EXP[lm_page_of_tiles]"),
                                    Button(619, "Shuffle", "LexMedia(music_play,shuffled)", shown="$EXP[lm_page_of_tiles]"),
                                    Button(616, "MoreVert", "LexMedia(music_menu,page)", shown="$EXP[lm_page_of_tiles]"))),
         "playing": Head(name="$LOCALIZE[31944]", below="SetFocus($VAR[LM_NowBelow])", back=Back(click="Action(Back)", left="noop"), pill=False,
                         before_pill="SetFocus($VAR[LM_NowBeforePill])", pill_rests="SetFocus($VAR[LM_NowPillRests])", 
                         on_back=tuple((f"$EXP[lm_queue_open] + {when}", way) for when, way in QUEUE_BACK),
                         buttons=(Button(709, "MoreVert", "LexMedia(music_sheet,now)", enabled="!$EXP[lm_idle]"),))}
BAR, BAR_GAP, BARS = 5.13, 1.3, 18
COVER = CoverPlace()
HEAD = COVER.list_top
ROW = 72
ROWS_BEFORE = 5  # of a list whose cover is shown; the next row takes the list up under the header
BEAT = ((0, 40, 520, 55), (1, 100, 470, 100), (2, 60, 560, 75))  # number, start %, ms, height while paused


class Spot(NamedTuple):
    """Where something stands, in dp, and how wide it is."""
    left: float
    top: float
    wide: float


def ways(*steps):
    """((the condition as it is written, way), ...) of steps (condition, way)."""
    return tuple((f' condition="{when}"' if when else "", way) for when, way in steps)


NOWHERE = ways(("", "noop"))


@dataclass(frozen=True)
class Press:
    """A round button of the playing screen."""
    id: int
    spot: Spot
    icon: str
    clicks: tuple  # ((action, when), ...)
    down: tuple
    up: str = "701"
    left: str = "noop"
    right: tuple = NOWHERE
    shown: str = "true"
    enabled: str = "true"
    lit: str = "false"
    focus: tuple = ()
    back: tuple = ()
    radio_shift: float = 0

    @property
    def glyph(self):
        return {46: 22, 56: 28}[self.spot.wide]


@dataclass(frozen=True)
class Rows:
    """The list of the queue. widths: ((of the box of a row, of its texts, when), ...); buttons: where in a row its round buttons begin."""
    spot: Spot
    edge: float  # the list ends there
    widths: tuple
    buttons: float
    boxed: bool  # a row has its box without the focus too
    opens: bool  # the focus in the queue brings it up from below
    back: str
    up: str
    left: tuple
    right: tuple


@dataclass(frozen=True)
class Lyrics:
    spot: Spot  # of the text
    high: float
    align: str
    bar: float  # left of the scroll bar
    right: str


@dataclass(frozen=True)
class NowPlaying:
    """One of the layouts of the screen Now playing."""
    name: str
    cover: Spot
    bars: tuple  # the places of the moving bars before the source, one or none
    source: Spot
    title: Spot
    title_font: str
    artist: Spot
    seek: Spot
    times_in: float  # from both ends of the seek bar
    times_top: float
    buttons: tuple
    play: Spot
    play_down: tuple
    play_focus: tuple
    lyrics: Lyrics
    rows: Rows


RADIO, SONGS = "$EXP[lm_bar_radio]", "Integer.IsGreater(Container(50).NumItems,0)"
WAITING_SONG = "SetFocus(50,$INFO[Window(home).Property(lm.queue.at)],absolute)"


def transport(spots, down, right):
    """Shuffle, Previous, Next and Repeat. down: by number; right: of Repeat."""
    def step(end):
        return f"PVR.IsPlayingRadio | ![$EXP[{end}] | $EXP[lm_idle_radio]]"

    def plays(action, idle):
        return (action, "Player.HasAudio"), (f"LexMedia({idle})", "$EXP[lm_idle]")
    return (Press(702, spots[702], "lexmedia/icons/Shuffle.png", (("LexMedia(music_shuffle)", "true"),), down[702], right=ways(("", "703")), shown=f"!{RADIO}", lit="Playlist.IsRandom(music)"),
            Press(703, spots[703], "lexmedia/icons/SkipPrevious.png", plays("PlayerControl(Previous)", "music_resume,-1"), down[703], left="702", right=ways(("", "704")), enabled=step("lm_queue_first")),
            Press(705, spots[705], "lexmedia/icons/SkipNext.png", plays("PlayerControl(Next)", "music_resume,1"), down[705], left="704", right=ways(("", "706")), enabled=step("lm_queue_last")),
            Press(706, spots[706], "$VAR[LM_RepeatIcon]", plays("PlayerControl(Repeat)", "music_repeat"), down[706], left="705", right=right, shown=f"!{RADIO}", lit="Playlist.IsRepeat(music) | Playlist.IsRepeatOne(music)"))


LYRICS_SHOWN = "!String.IsEmpty(Window(home).Property(lm.lyrics))"
TO_QUEUE = ways((f"$EXP[lm_queue_waits] + {SONGS}", WAITING_SONG), (f"!$EXP[lm_queue_waits] + {SONGS}", "50"), (f"!{SONGS}", "911"))
BELOW = NowPlaying(
    name="below", cover=Spot(106.6667, 162, 396.6667), bars=(Spot(602, 202.3, BARS),), source=Spot(628, 199.3, 534), title=Spot(602, 243.3, 622), title_font="lm_music_title",
    artist=Spot(602, 283.3, 622), seek=Spot(604, 339.3, 618), times_in=6, times_top=27.7,
    buttons=(*transport({702: Spot(759.3, 420.7, 46), 703: Spot(813.3, 415.3, 56), 705: Spot(957.3, 415.3, 56), 706: Spot(1021.3, 420.7, 46)},
                        {702: ways(("", "707")), 703: ways((f"{RADIO} | $EXP[lm_idle]", "708"), ("", "707")), 705: ways((f"{RADIO} | $EXP[lm_idle]", "708"), ("", "708")), 706: ways(("", "708"))}, NOWHERE),
             Press(707, Spot(859.3, 487.3, 46), "lexmedia/icons/Lyrics.png",
                   (("SetProperty(lm.lyrics,1,home)", "String.IsEmpty(Window(home).Property(lm.lyrics)) + !String.IsEmpty(MusicPlayer.Lyrics)"),
                    ("SetFocus(7061)", "String.IsEmpty(Window(home).Property(lm.lyrics)) + !String.IsEmpty(MusicPlayer.Lyrics)"), ("ClearProperty(lm.lyrics,home)", LYRICS_SHOWN)),
                   TO_QUEUE, up="704", right=ways(("", "708")), shown=f"!{RADIO}", lit=LYRICS_SHOWN, back=ways((LYRICS_SHOWN, "704"))),
             Press(708, Spot(921.3, 487.3, 46), "lexmedia/icons/QueueMusic.png", (("SetFocus(50)", f"!$EXP[lm_queue_waits] + {SONGS}"), (WAITING_SONG, f"$EXP[lm_queue_waits] + {SONGS}"), ("SetFocus(911)", f"!{SONGS}")),
                   TO_QUEUE, up="704", left="707", focus=("ClearProperty(lm.np.queue,home)", "ClearProperty(lm.queue.open,home)"), radio_shift=-31)),
    play=Spot(877.3, 407.3, 72), play_down=ways(("", "708")), play_focus=(),
    lyrics=Lyrics(Spot(16, 32, 466), 580, "center", 486, "704"),
    rows=Rows(Spot(106.6667, 84, 1066.6667), 660, ((878, 700, ""),), 890, boxed=True, opens=True, back="LM_QueueBack", up="911", left=NOWHERE, right=ways((SONGS, "813"), ("", "noop"))))
NOW = (BELOW,)

NAMES = {"QUEUE_BACK": QUEUE_BACK, "BAR": BAR, "BAR_GAP": BAR_GAP, "BARS": BARS, "HEAD": HEAD, "ROW": ROW, "ROWS_BEFORE": ROWS_BEFORE, "BEAT": BEAT, "NOW": NOW}


def textures():
    y, x = np.mgrid[-1:1:256j, -1:1:256j]
    glow = shapes.smoothstep((1 - np.hypot(x, y)) / 0.75)
    return {"clear": shapes.tinted(np.zeros((8, 8))), "station_glow": shapes.tinted(glow)}


def shape_textures(px):
    return {"mask_mini": shapes.rounded(px(44), px(44), px(8)), "mask_head": shapes.rounded(px(COVER.size), px(COVER.size), px(16)), "mask_info": shapes.rounded(px(240), px(240), px(16)),
            "mask_now": shapes.rounded(px(BELOW.cover.wide), px(BELOW.cover.wide), px(16)), "mask_now_paused": shapes.rounded(px(BELOW.cover.wide), px(BELOW.cover.wide), px(28)),
            "box4": shapes.rounded(px(20), px(20), px(4)), "mask_quarter": shapes.rounded(px(80), px(80), px(6)), "bar": shapes.rounded(px(BAR), px(BARS), px(2)),
            "knob14": shapes.rounded(px(14), px(14), px(7))}
