"""Compares two 3840x2160 pictures of the same scene, box by box. Numbers in dp, 3 px each; numpy only."""
import numpy as np

PX = 3
BOX_TOLERANCE = 3
COLOUR_TOLERANCE = 2
PICTURE_TOLERANCE = 3
MOTION_TOLERANCE = 40
FILM_RATE = 60
SIDES = ("left", "top", "right", "bottom")


def region(pixels, box):
    left, top, right, bottom = (round(value * PX) for value in box)
    return pixels[top:bottom, left:right]


def found_box(pixels, box, level=110, least=2):
    """Edges in px of what is brighter than `level` inside the region; None when nothing is."""
    part = region(pixels, box).max(axis=2) > level
    columns, rows = np.flatnonzero(part.sum(axis=0) >= least), np.flatnonzero(part.sum(axis=1) >= least)
    if not len(columns) or not len(rows):
        return None
    left, top = round(box[0] * PX), round(box[1] * PX)
    return int(left + columns[0]), int(top + rows[0]), int(left + columns[-1] + 1), int(top + rows[-1] + 1)


def moved(box, shift):
    return [box[0] + shift[0], box[1] + shift[1], box[2] + shift[0], box[3] + shift[1]]


def at_border(found, box):
    """The sides of the region itself: the thing goes on beyond them, so they measure nothing."""
    edges = [round(value * PX) for value in box]
    return {side for side, value, edge in zip(SIDES, found, edges) if value == edge}


def box_result(reference, ours, check):
    shift = check.get("shift", [0, 0])
    level = check.get("level", 110)
    one = found_box(reference, check["box"], level)
    two = found_box(ours, moved(check["box"], shift), level)
    if one is None or two is None:
        return {"ok": False, "detail": f"nothing found: Plezy {one}, ours {two}"}
    watched = check.get("sides", SIDES)
    cut = (at_border(one, check["box"]) | at_border(two, moved(check["box"], shift)))
    needed = set(watched) | ({"left", "right"} if "width" in watched else set()) | ({"top", "bottom"} if "height" in watched else set())
    if cut & needed:
        return {"ok": False, "detail": f"not measured, reaches the edge of its region: {', '.join(sorted(cut & needed))}"}
    two = tuple(value - shift[n % 2] * PX for n, value in enumerate(two))
    off = {side: round(b - a) for side, a, b in zip(SIDES, one, two)}
    off |= {"width": off["right"] - off["left"], "height": off["bottom"] - off["top"]}
    worst = max((abs(off[side]) for side in watched))
    return {"ok": worst <= BOX_TOLERANCE, "detail": ", ".join(f"{side} {off[side]:+d}" for side in watched) + " px"}


def colour_result(reference, ours, check):
    shift = check.get("shift", [0, 0])
    one = np.median(region(reference, check["flat"]).reshape(-1, 3), axis=0)
    two = np.median(region(ours, moved(check["flat"], shift)).reshape(-1, 3), axis=0)
    worst = int(np.abs(one - two).max())
    return {"ok": worst <= COLOUR_TOLERANCE, "detail": f"Plezy {one.astype(int).tolist()}, ours {two.astype(int).tolist()}"}


def compare(reference, ours, checks):
    if reference.shape != ours.shape:
        raise ValueError("the pictures differ in size")
    return [{"name": check["name"]} | (colour_result if "flat" in check else box_result)(reference, ours, check) for check in checks]


def sign_result(rest, shown, check):
    """A pill over a film that stands still: what changed between the two pictures is the pill."""
    changed = np.abs(shown.astype(int) - rest.astype(int)).max(axis=2) > 12
    rows, columns = np.flatnonzero(changed.sum(axis=1) >= 20), np.flatnonzero(changed.sum(axis=0) >= 20)
    if not len(rows) or not len(columns):
        return {"ok": False, "detail": "no sign in the picture"}
    left, right, top, bottom = columns[0], columns[-1] + 1, rows[0], rows[-1] + 1
    off = {"centre x": (left + right) / 2 - check["centre"][0] * PX, "centre y": (top + bottom) / 2 - check["centre"][1] * PX,
           "height": bottom - top - check["height"] * PX}
    behind = rest[top:bottom, left:right].astype(float)
    bright = behind.min(axis=2) > 60
    shade = float(np.median(1 - shown[top:bottom, left:right][bright] / behind[bright])) if bright.any() else 0.0
    good = max(abs(value) for value in off.values()) <= BOX_TOLERANCE and abs(shade - check["shade"]) <= 0.02
    return {"ok": bool(good), "detail": ", ".join(f"{name} {value:+.0f}" for name, value in off.items()) + f" px, shade {shade:.2f}"}


def picture_result(reference, ours, masked):
    difference = picture_difference(reference, ours, masked)
    return {"name": "whole picture", "ok": difference < PICTURE_TOLERANCE, "detail": f"mean difference {difference:.2f} of 255"}


def picture_difference(reference, ours, masked):
    """Mean difference of 255 outside the masked dp boxes."""
    keep = np.ones(reference.shape[:2], bool)
    for box in masked:
        region(keep, box)[:] = False
    return float(np.abs(reference.astype(int) - ours.astype(int)).mean(axis=2)[keep].mean())


def moving_frames(frames, share=0.001, step=24):
    """Numbers of the frames that differ from the one before; a slow fade behind the cards stays under `step`."""
    parts = (np.abs(b.astype(int) - a.astype(int)) > step for a, b in zip(frames, frames[1:]))
    return {number + 1 for number, part in enumerate(parts) if part.mean() > share}


def motion_ms(table, key=0, quiet=150, moving=None):
    """How long the screen moves after a key, from a recording's .tsv: first to last moving frame before it rests for
    `quiet` ms. `moving` holds the numbers of the film's frames that moved. The wait before the first one is left out: it holds the recorder's and the key's own delay."""
    rows = [line.split("\t") for line in table.splitlines()[1:] if line]
    keys = [int(at) for at, what in rows if what.startswith("key ")]
    start = keys[key]
    until = keys[key + 1] if key + 1 < len(keys) else float("inf")
    times = (int(at) for at, what in rows if what.startswith("frame ")) if moving is None else (number * 1000 / FILM_RATE for number in sorted(moving))
    frames = [at for at in times if start < at < until]
    if not frames:
        return None
    last = frames[0]
    for at in frames[1:]:
        if at - last > quiet:
            break
        last = at
    return round(last - frames[0])
