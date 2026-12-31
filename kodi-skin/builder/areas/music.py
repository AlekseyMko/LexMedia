"""Music, radio, what is playing, the queue and the mini player."""
import numpy as np

from .. import shapes
from ..now_playing import BELOW, BESIDE, QUEUE_BACK, STEPS_BACK
from .shared import Back, Button, CoverPlace, Head

FONTS = {"lm_music_bar": ("bodyLarge", 1.06, {"drawn": "Bold"}), "lm_music_title": ("headlineMedium", 1), "lm_music_row": ("labelLarge", 1.013, {"drawn": "Bold"}), "lm_music_lyrics": ("titleLarge", 1, {"drawn": "Regular", "size": 54})}
MUSIC_QUEUE = "Window.IsActive(musicplaylist)"  # Kodi draws its video playlist from the same file
HEADS = {"music_page": Head(name="$VAR[LM_MusicPageName]", below="SetFocus($VAR[LM_MusicPageBelow])", back=Back(click="LexMedia(music_back)"),
                           buttons=(Button(618, "PlayArrow", "LexMedia(music_play,ordered)", shown="$EXP[lm_page_of_tiles]"),
                                    Button(619, "Shuffle", "LexMedia(music_play,shuffled)", shown="$EXP[lm_page_of_tiles]"),
                                    Button(616, "MoreVert", "LexMedia(music_menu,page)", shown="$EXP[lm_page_of_tiles]"))),
         "playing": Head(name="$LOCALIZE[31944]", below="SetFocus($VAR[LM_NowBelow])", back=Back(click="Action(Back)", left="noop"), pill=False,
                         before_pill="SetFocus($VAR[LM_NowBeforePill])", pill_rests="SetFocus($VAR[LM_NowPillRests])",
                         on_back=tuple((f"$EXP[lm_queue_open] + {when}", way) for when, way in QUEUE_BACK),
                         buttons=(Button(717, "Album", "LexMedia(now_layout,usual)", rest="$VAR[LM_NowTint_717]", shown=MUSIC_QUEUE),
                                  Button(718, "QueueMusic", "LexMedia(now_layout,beside)", rest="$VAR[LM_NowTint_718]", shown=MUSIC_QUEUE),
                                  Button(709, "MoreVert", "LexMedia(music_sheet,now)", enabled="!$EXP[lm_idle]")))}
BAR, BAR_GAP, BARS = 5.13, 1.3, 18
COVER = CoverPlace()
HEAD = COVER.list_top
ROW = 72
ROWS_BEFORE = 5  # of a list whose cover is shown; the next row takes the list up under the header
BEAT = ((0, 40, 520, 55), (1, 100, 470, 100), (2, 60, 560, 75))  # number, start %, ms, height while paused


NAMES = {"QUEUE_BACK": QUEUE_BACK, "BAR": BAR, "BAR_GAP": BAR_GAP, "BARS": BARS, "HEAD": HEAD, "ROW": ROW, "ROWS_BEFORE": ROWS_BEFORE, "BEAT": BEAT, "BELOW": BELOW, "BESIDE": BESIDE, "STEPS_BACK": STEPS_BACK}


def textures():
    y, x = np.mgrid[-1:1:256j, -1:1:256j]
    glow = shapes.smoothstep((1 - np.hypot(x, y)) / 0.75)
    return {"clear": shapes.tinted(np.zeros((8, 8))), "station_glow": shapes.tinted(glow)}


def shape_textures(px):
    cover = px(BELOW.cover.wide)
    return {"mask_mini": shapes.rounded(px(44), px(44), px(8)), "mask_head": shapes.rounded(px(COVER.size), px(COVER.size), px(16)), "mask_info": shapes.rounded(px(240), px(240), px(16)),
            "mask_now": shapes.rounded(cover, cover, px(16)), "mask_now_paused": shapes.rounded(cover, cover, px(28)),
            "box4": shapes.rounded(px(20), px(20), px(4)), "mask_quarter": shapes.rounded(px(80), px(80), px(6)), "bar": shapes.rounded(px(BAR), px(BARS), px(2)),
            "knob14": shapes.rounded(px(14), px(14), px(7))}
