"""Derive theme colours from the six user-selected colours."""
import re

from .translations import HELPER

DECIMAL_POINT = ("en", "ja", "ko", "zh", "zh-Hant")  # every other language writes 4,5
SIX = ("background", "surface", "outline", "text", "textMuted", "accent")
ERROR = "FFFF453A"
LOW_CONTRAST = 4.5
SURFACE_HIGH, SURFACE_HIGHEST, TONAL, FAINT, BORDER = 0.118, 0.177, 0.118, 0.38, 0.5
ACCENT_REST, PRIMARY_REST_DARK, PRIMARY_REST_LIGHT = 0.3, 0.4, 0.5
ON_FOCUS_MUTED, ON_FOCUS_SOFT = 0.6, 0.85
WHITE = "FFFFFFFF"
ROLE_NAMES = HELPER["palette"]["ROLE_NAMES"]
THEME_NAMES = HELPER["palette"]["THEME_NAMES"]
WORDS = HELPER["palette"]["WORDS"]
CODE = re.compile(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{8})")


def colour(text):
    """AARRGGBB of a typed colour (RRGGBB or AARRGGBB, with or without a #), None when it is not one."""
    found = CODE.fullmatch((text or "").strip())
    if not found:
        return None
    digits = found[1].upper()
    return "FF" + digits if len(digits) == 6 else digits


def channels(value):
    return [int(value[at:at + 2], 16) for at in (2, 4, 6)]


def alpha(value):
    return int(value[:2], 16)


def pack(alpha_part, rgb):
    return f"{alpha_part:02X}" + "".join(f"{part:02X}" for part in rgb)


def rounded(number):
    return round(number)


def mixed(top, bottom, share):
    return [rounded(a * share + b * (1 - share)) for a, b in zip(channels(top), channels(bottom))]


def luminance(value):
    def linear(part):
        part /= 255
        return part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4
    red, green, blue = (linear(part) for part in channels(value))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def on_focus(background):
    """Icons and second lines on focusFill, in the settings and in lists. They follow the theme: in a light one focusFill is dark."""
    return {name: pack(rounded(alpha(background) * share), channels(background)) for name, share in (("onFocusMuted", ON_FOCUS_MUTED), ("onFocusSoft", ON_FOCUS_SOFT))}


def whole(six):
    """Every role of a theme from the six, with the rules of derivedRules in reference/tokens.json."""
    background, text, accent = six["background"], six["text"], six["accent"]
    light = luminance(background) > 0.5
    rest = PRIMARY_REST_LIGHT if light else PRIMARY_REST_DARK
    on_accent = background if contrast(background, accent) >= contrast(WHITE, accent) else WHITE
    return {
        **six,
        "dark": not light,
        "onAccent": on_accent,
        "surfaceHigh": pack(255, mixed(text, background, SURFACE_HIGH)),
        "surfaceHighest": pack(255, mixed(text, background, SURFACE_HIGHEST)),
        "tonalRest": pack(rounded(alpha(text) * TONAL), channels(text)),
        "textFaint": pack(rounded(alpha(text) * FAINT), channels(text)),
        "fieldBorder": pack(rounded(alpha(text) * BORDER), channels(text)),
        "accentRest": pack(255, mixed(accent, background, ACCENT_REST)),
        "primaryRest": pack(255, mixed(accent, background, rest)),
        "focusFill": text,
        "onFocusFill": background,
        **on_focus(background),
        "error": ERROR,
    }


def file(stock, six, roles):
    """The colour file of a theme: every name of stock, `lm_<role>` for every role, and the names of roles (stock name -> role) replaced."""
    made = whole(six)
    given = {**stock, **{f"lm_{name}": value for name, value in made.items() if isinstance(value, str)},
             **{name: made[role] for name, role in roles.items()}}
    return "<colors>\n" + "".join(f'\t<color name="{name}">{value}</color>\n' for name, value in given.items()) + "</colors>\n"


def system(answer):
    """The theme of the desktop from what the portal says: 2 is a light scheme, everything else dark."""
    numbers = re.findall(r"\d+", answer or "")
    return "light" if numbers and numbers[-1] == "2" else "dark"


def display(value):
    """The colour as shown beside its row: #RRGGBB, with the opacity in per cent when it is not full."""
    base = "#" + value[2:]
    return base if alpha(value) == 255 else f"{base} {rounded(alpha(value) * 100 / 255)}%"


def code(value):
    """What colour() reads back as this colour: #RRGGBB, or #AARRGGBB when the opacity is not full."""
    return "#" + (value[2:] if alpha(value) == 255 else value)


def ratio(first, second, language="en"):
    said = f"{contrast(first, second):.1f}:1"
    return said if language in DECIMAL_POINT else said.replace(".", ",")
