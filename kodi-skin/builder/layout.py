"""Layout rules of the original, in dp. Sources: reference/tokens.json, reference/screens/home.md.
A change here shows on every screen: keep the comparison of phase 1 green. Numbers of one area go to `areas/<area>.py`."""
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


def names():
    return {"size": size, "growth": growth, "GUTTER": GUTTER, "round": round, "min": min, "max": max, "int": int,
            "str": str, "range": range, "enumerate": enumerate, "len": len,
            "MINI_HEIGHT": MINI_HEIGHT, "MINI_LEFT": MINI_LEFT, "POWER_TOP": POWER_TOP, "SCREEN": SCREEN}
