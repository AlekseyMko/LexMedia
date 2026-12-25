"""The seek bar, the scrims, the pictures of the chapters and the windows that a video goes on under."""
import numpy as np

from .. import shapes
from ..tokens import tokens


def shown(*windows):
    return " | ".join(f"Window.IsActive({window})" for window in windows)


def pvr(*pages):
    return [f"{kind}{page}" for kind in ("tv", "radio") for page in pages]


FONTS = {}
HEADS = {}
NAMES = {"FILM_BESIDE": shown("videoplaylist", "musicplaylist", "screensaver", "screencalibration", *pvr("channels", "guide")),
         "RECORDING_LISTS": shown(*pvr("search", "recordings", "timers", "timerrules"))}
SKIP, NEXT = "M4,18l8.5,-6L4,6v12zM13,6v12l8.5,-6L13,6z", "M6,18l8.5,-6L6,6v12zM16,6v12h2V6h-2z"


def textures():
    down = shapes.ramp(432, tokens()["gradients"]["playerScrim"]["stops_fromEdgeInward"])[:, None].repeat(64, 1)
    return {"scrim_top": shapes.tinted(down, (0, 0, 0)), "scrim_bottom": shapes.tinted(down[::-1], (0, 0, 0))}


def prompt(px, path):
    """A white pill with a black icon at its start: one picture, because a button as wide as its text cannot carry an icon beside it."""
    out = shapes.tinted(shapes.rounded(px(96), px(48), px(24)))
    mark, left, top = shapes.icon(path, px(20)), px(20), px(14)
    out[top:top + mark.shape[0], left:left + mark.shape[1], :3] = np.rint(255 * (1 - mark))[..., None]
    return out


def shape_textures(px):
    put = {f"bar{bar}": shapes.rounded(px(bar) + 4, px(bar), px(bar) / 2) for bar in (4, 8)}
    put |= {f"chapter{bar}": np.ones((px(bar), px(2))) for bar in (4, 6, 8)}
    put |= {f"thumb{thumb}": shapes.rounded(px(thumb), px(thumb), px(thumb) / 2) for thumb in (12, 16)}
    put |= {f"prompt_{name}": prompt(px, path) for name, path in (("skip", SKIP), ("next", NEXT))}
    put["mask_chapter"] = shapes.rounded(px(96), px(54), px(6))
    put["mask_still"] = shapes.rounded(px(376), px(212), px(12))
    halo, thumb = shapes.rounded(px(32), px(32), px(32) / 2) * 0.24, shapes.rounded(px(20), px(20), px(20) / 2)
    edge = (px(32) - px(20)) // 2
    inside = slice(edge, edge + px(20))
    halo[inside, inside] = np.maximum(halo[inside, inside], thumb)
    put["thumb32"] = halo
    return put
