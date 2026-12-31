"""Layout rules of the original, in dp. Sources: reference/tokens.json, reference/screens/home.md.
A change here shows on every screen: keep the comparison of phase 1 green. Numbers of one area go to `areas/<area>.py`."""
from math import ceil

SCREEN = (1280, 720)
MINI_HEIGHT = 66
MINI_LEFT = 72
POWER_TOP = 645
CONTENT = 1144
GUTTER = 16
POSTER_COLUMNS = {1: 6, 2: 5, 3: 4, 4: 4, 5: 3}
WIDE_COLUMNS = {1: 5, 2: 4, 3: 3, 4: 3, 5: 3}
GROWTH = 1.06
GROWTH_LIMIT = 8
CAPTIONS = 10 + 20 + 16
FOCUS_ROOM = 12
DOT_MARGIN, DOT_SIZE, DOT_ICON = 8, 32, 20  # the three dots in the corner of a card


def card_width(columns):
    return (CONTENT - GUTTER * (columns - 1)) / columns


def size(shape, density):
    if shape == "wide":
        width = card_width(WIDE_COLUMNS[density])
        return width, width * 9 / 16
    width = card_width(POSTER_COLUMNS[density])
    return width, width * (1.5 if shape == "poster" else 1)


def growth(width, height):
    return round(100 * min(GROWTH, 1 + 2 * GROWTH_LIMIT / max(width, height)), 2)


def rows_seen(top, step, edge=SCREEN[1]):
    """How many rows of a list show above the edge, the one it cuts too. A list has to be as high as all of them: Kodi gives the focus only to a row that fits,
    and a press on one that does not opens the row before it."""
    return ceil(round((edge - top) / step, 3))


def last_row_lift(top, step, edge=SCREEN[1]):
    """How far such a list slides when the focus is in its last row, which then stands whole above the edge."""
    return min(0, edge - top - rows_seen(top, step, edge) * step)


def names():
    return {"size": size, "growth": growth, "rows_seen": rows_seen, "last_row_lift": last_row_lift, "GUTTER": GUTTER, "round": round, "min": min, "max": max, "int": int,
            "str": str, "range": range, "enumerate": enumerate, "len": len,
            "MINI_HEIGHT": MINI_HEIGHT, "MINI_LEFT": MINI_LEFT, "POWER_TOP": POWER_TOP, "SCREEN": SCREEN,
            "DOT_MARGIN": DOT_MARGIN, "DOT_SIZE": DOT_SIZE, "DOT_ICON": DOT_ICON}
