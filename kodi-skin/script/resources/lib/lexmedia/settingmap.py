"""Translate settings between the interface and Kodi."""
import re

from . import libraries
from .translations import HELPER

SEEK = "videoplayer.seeksteps"
BACKGROUND = "subtitles.backgroundtype"
UNDER_BACKGROUND = ("subtitles.bgopacity", "subtitles.bgcolorpick")  # Kodi shows them by the type of the background
PATTERNS = ("intro_pattern", "credits_pattern")
BOOLS = ("true", "True", "1")
OPTIONS = "options:"
KEPT = "kept:"  # what Kodi had before a switch of ours was turned off
SECTION_FIRST = {"manage_libraries": libraries.ROW, "keyboard_shortcuts": 106, "general": 193, "appearance": 122, "player_buttons": 119,
                 "video_playback": 142, "advanced": 168, "theme": 501, "custom_theme": 521, "subtitle_styling": 541}


KODI_PAGES = {"playersettings": "player", "mediasettings": "media", "pvrsettings": "pvr", "servicesettings": "services", "interfacesettings": "interface",
              "systemsettings": "system", "gamesettings": "games"}  # {window: its section of Kodi's settings}
KODI_ROWS = 10  # as many categories stand above the button for the level
LEVELS = ("basic", "standard", "advanced", "expert")


def level_of(guisettings):
    """The number of the level of the settings that Kodi uses, from the text of its guisettings.xml, where it keeps a new one at once."""
    found = re.search(r"<settinglevel[^>]*>([0-3])<", guisettings)
    return int(found[1]) if found else 1


def section_group(window):
    return window + 4000


def text_answer(answer):
    """What a typed text changes: None for nothing (Kodi answers empty after Back too), "" for the usual one (a single space), else the text."""
    return None if answer == "" else "" if answer == " " else answer


INVALID_PATTERN = HELPER["settingmap"]["INVALID_PATTERN"]


def pattern_answer(typed, language):
    """(typed, "") for a blank answer or a valid pattern, (None, what to tell) for one that does not compile."""
    if not typed.strip():
        return typed, ""
    try:
        re.compile(typed)
    except re.error:
        return None, INVALID_PATTERN.get(language, INVALID_PATTERN["en"])
    return typed, ""


RANGE_TEXT = HELPER["settingmap"]["RANGE_TEXT"]


def number_answer(typed, entry, language):
    """(value as text, "") for a number inside the range, (None, "") for nothing typed, (None, what to tell) for one outside."""
    if typed == "":
        return None, ""
    low, high = entry.get("min"), entry.get("max")
    try:
        value = int(typed)
    except ValueError:
        value = None
    if value is None or (low is not None and value < low) or (high is not None and value > high):
        return None, RANGE_TEXT.get(language, RANGE_TEXT["en"]).format(min=low, max=high)
    return str(value), ""


def clamp(value, entry):
    return min(max(value, entry.get("min", value)), entry.get("max", value))


def steps_each_way(kodi):
    """How far each press in a row goes, back and forward. Kodi's own page of settings lets the two differ."""
    steps = {int(step) for step in kodi.split(",") if step.strip()}
    return sorted(-step for step in steps if step < 0), sorted(step for step in steps if step > 0)


def seek_value(entry, kodi):
    back, forward = steps_each_way(kodi)
    steps = forward or back
    if not steps:
        return ""
    return str(steps[0] if entry["id"] == "seek_time_small" else steps[min(1, len(steps) - 1)])


def seek_write(entry, given, current):
    """Only the first or the second step changes. The later ones stay, but for those that the new step passes. A single step is both jumps at once."""
    value, held = int(clamp(int(given), entry)), current.get(SEEK, "")
    short = entry["id"] == "seek_time_small"
    if not short and value <= int(seek_value({"id": "seek_time_small"}, held) or 0):
        return {SEEK: held}

    def changed(steps):
        if short:
            return [value, *(step for step in steps[1:] or steps if step > value)]
        return steps if steps and value <= steps[0] else [*steps[:1], value, *(step for step in steps[2:] if step > value)]

    back, forward = map(changed, steps_each_way(held))
    return {SEEK: ",".join(map(str, [*(-step for step in reversed(back)), *forward]))}


def number_to_original(entry, kodi):
    value = float(kodi)
    conv = entry.get("conv")
    if conv == "margin":
        value = 100 - 2 * value
    elif conv == "border":
        value = value * 3 / 25
    elif conv == "tenths":
        value = max(value / 10, 1) if value else 0  # a pause of a part of a second is not Off
    return str(int(clamp(round(value), entry)))


def hidden_value(entry, background):
    """What Kodi's setting counts as while Kodi hides it and gives no value: the opacity of the subtitles' background while there is no background.
    Kodi hides it for a shadow too, and then the row has nothing to show."""
    return "0" if entry.get("conv") == "background" and background == "0" else None


def number_to_kodi(entry, given):
    value = clamp(float(given), entry)
    conv = entry.get("conv")
    if conv == "margin":
        return f"{(100 - value) / 2:g}"
    if conv == "border":
        return str(round(value * 25 / 3))
    if conv == "tenths":
        return str(round(value * 10))
    return str(int(value))


def to_original(entry, kodi):
    """The value as the original keeps it: "" for off, the option key for a choice (Kodi's own value when no option has it), the number as text."""
    if entry["setting"] == SEEK:
        return seek_value(entry, kodi)
    kind = entry["kind"]
    if "bit" in entry:
        return "1" if int(kodi or 0) & entry["bit"] else ""
    if kind == "bool":
        if entry.get("conv") == "list":
            return "1" if entry["shows"] in kodi.split(",") else ""
        if entry.get("conv") == "paired":
            return "1" if kodi in entry["on"].values() else ""
        if entry.get("conv") == "whitelist":
            return "1" if kodi else ""
        if "off" in entry:
            return "" if kodi == entry["off"] else "1"
        return "1" if kodi in BOOLS else ""
    if kind == "choice":
        return next((key for key, value in entry["values"].items() if value == kodi), kodi)
    if kind == "number":
        return number_to_original(entry, kodi)
    return kodi


def kept_setting(entry):
    return BACKGROUND if entry.get("conv") == "background" else entry["setting"]


def turns_on(entry, given):
    return int(given) > 0 if entry["kind"] == "number" else bool(given)


def is_on(entry, current):
    if entry.get("conv") == "background":
        return current[BACKGROUND] not in ("", "0")
    return bool(to_original(entry, current[entry["setting"]]))


def own_choice(setting, current):
    """What Kodi has, nothing when it is the whole list: another television may offer another one."""
    held = current[setting]
    return "" if set(held.split(",")) == set(current.get(OPTIONS + setting, "").split(",")) else held


def background_type(given, current):
    if int(given) <= 0:
        return "0"
    now = current.get(BACKGROUND, "")
    return now if now not in ("", "0") else current.get(KEPT + BACKGROUND, "") or "2"


def bool_write(entry, given, current):
    on = bool(given)
    kept = current.get(KEPT + entry["setting"], "")
    if entry.get("conv") == "list":
        ours, held = set(entry["on"].split(",")), set(filter(None, current.get(entry["setting"], "").split(",")))
        return {entry["setting"]: ",".join(sorted(held | ours if on else held - ours, key=int))}
    if entry.get("conv") == "paired":
        now = current.get(entry["setting"], "")
        return {entry["setting"]: entry["on" if on else "off"].get(now, now)}
    if entry.get("conv") == "whitelist":
        offered = current.get(OPTIONS + entry["setting"], "").split(",")
        return {entry["setting"]: ",".join([mode for mode in kept.split(",") if mode in offered] or offered) if on else ""}
    if "bit" in entry:
        mask, now = entry["bit"], int(current.get(entry["setting"], "0") or 0)
        return {entry["setting"]: str(now | mask if on else now & ~mask)}
    if "off" in entry:
        return {entry["setting"]: (kept or entry["on"]) if on else entry["off"]}
    return {entry["setting"]: "true" if on else "false"}


def writes(entry, given, current):
    """{Kodi setting: value as text} to write when the original's value becomes `given`; `current` holds what Kodi has now.
    A number confirmed as it is shown stays as it is, for Kodi may hold more than the row shows: a finer value, or another step back than forward."""
    held = current.get(entry["setting"])
    if held and entry["kind"] == "number" and entry.get("conv") != "background" and given == to_original(entry, held):
        return {entry["setting"]: held}
    if entry["setting"] == SEEK:
        return seek_write(entry, given, current)
    kind = entry["kind"]
    if kind == "bool":
        return bool_write(entry, given, current)
    if kind == "choice":
        return {entry["setting"]: entry["values"][given]}
    if kind == "number":
        out = {}
        if entry.get("conv") == "background":
            out[BACKGROUND] = background_type(given, current)
        out[entry["setting"]] = number_to_kodi(entry, given)
        return out
    return {entry["setting"]: given}


def theme_to_kodi(theme):
    return "SKINDEFAULT" if theme == "oled" else theme


def theme_from_kodi(colours):
    return "oled" if colours in ("SKINDEFAULT", "defaults", "") else colours


def language_pack(entry, given):
    """The id of the language add-on a choice of the language row needs, "" for any other row."""
    return entry["values"][given] if entry["id"] == "language" else ""


def skin_value(entry, given):
    """What the skin string holds for a choice of the original: unset for the default."""
    return entry["values"][given]


def skin_current(entry, skin):
    return next((key for key, value in entry["values"].items() if value == skin), "")
