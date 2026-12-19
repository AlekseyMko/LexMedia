"""Music, radio, what is playing, the queue and the mini player."""
import numpy as np

from .. import shapes

FONTS = {"lm_music_bar": ("bodyLarge", 1.06, {"drawn": "Bold"}), "lm_music_title": ("headlineMedium", 1), "lm_music_row": ("labelLarge", 1.013, {"drawn": "Bold"}), "lm_music_lyrics": ("titleLarge", 1, {"drawn": "Regular", "size": 54})}
BAR, BAR_GAP, BARS = 5.13, 1.3, 18
HEAD = 252
ROW = 72
BEAT = ((0, 40, 520, 55), (1, 100, 470, 100), (2, 60, 560, 75))  # number, start %, ms, height while paused


NAMES = {"BAR": BAR, "BAR_GAP": BAR_GAP, "BARS": BARS, "HEAD": HEAD, "ROW": ROW, "BEAT": BEAT}
COVER, NOW_COVER = 180, 396.6667


def textures():
    y, x = np.mgrid[-1:1:256j, -1:1:256j]
    glow = shapes.smoothstep((1 - np.hypot(x, y)) / 0.75)
    return {"clear": shapes.tinted(np.zeros((8, 8))), "station_glow": shapes.tinted(glow)}


def canvas_textures(scale, px):
    disc, inner = shapes.rounded(px(40), px(40), px(20)), px(2)
    disc[inner:-inner, inner:-inner] -= shapes.ring(px(40) - 2 * inner, px(40) - 2 * inner, px(18), inner)
    return {"circle_focus": disc.clip(0, 1), "mask_mini": shapes.rounded(px(44), px(44), px(8)), "mask_head": shapes.rounded(px(COVER), px(COVER), px(16)), "mask_info": shapes.rounded(px(240), px(240), px(16)),
            "mask_now": shapes.rounded(px(NOW_COVER), px(NOW_COVER), px(16)), "mask_now_paused": shapes.rounded(px(NOW_COVER), px(NOW_COVER), px(28)),
            "box28": shapes.rounded(px(80), px(80), px(28)), "box4": shapes.rounded(px(20), px(20), px(4)), "bar": shapes.rounded(px(BAR), px(BARS), px(2)),
            "knob14": shapes.rounded(px(14), px(14), px(7))}
