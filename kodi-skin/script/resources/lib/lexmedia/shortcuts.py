"""The keys that can be chosen: names, what is refused and the keymap file, without Kodi."""
import re

from .translations import HELPER

ACTIONS = {"play_pause": "PlayPause", "volume_up": "VolumeUp", "volume_down": "VolumeDown", "seek_forward": "StepForward", "seek_backward": "StepBack",
           "mute_toggle": "Mute", "subtitle_toggle": "ShowSubtitles", "subtitle_track_next": "NextSubtitle", "audio_track_next": "AudioNextLanguage",
           "speed_increase": "PlayerControl(TempoUp)", "speed_decrease": "PlayerControl(TempoDown)"}
WINDOWS = ("FullscreenVideo",)
CTRL, SHIFT, ALT = 0x10000, 0x20000, 0x40000
ASCII = 0xF100
ARROWS = {0x80: "Up", 0x81: "Down", 0x82: "Left", 0x83: "Right"}
PLAIN = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x1B: "Escape", 0x20: "Space"}
REFUSED = {0x0D, 0x1B, 0xB0, *ARROWS}
KEY_NAMES = HELPER["shortcuts"]["KEY_NAMES"]


def key_names(language):
    return KEY_NAMES.get(language, KEY_NAMES["en"])


def translated(text, language):
    """A key label written with the English names, in the words of the language."""
    names = key_names(language)
    return re.sub(r"[A-Za-z]{2,}", lambda word: names.get(word.group(), word.group()), text)


def name_of(code, language="en"):
    names = key_names(language)
    key = code & 0xFF
    if code & 0xFF00 == ASCII:
        base = chr(key).upper()
    elif 0x90 <= key <= 0x9B:
        base = f"F{key - 0x8F}"
    elif key in ARROWS:
        base = names[ARROWS[key]]
    elif key in PLAIN:
        base = names[PLAIN[key]]
    elif 0x30 <= key <= 0x39 or 0x41 <= key <= 0x5A:
        base = chr(key)
    else:
        base = names["unknown"].format(f"{key:#04x}")
    mods = [names[word] for bit, word in ((CTRL, "Ctrl"), (SHIFT, "Shift"), (ALT, "Alt")) if code & bit]
    return " + ".join([*mods, base])


def refused(code):
    return code & 0xFF in REFUSED and not code & (CTRL | SHIFT | ALT)


UP_DOWN = {"": [], "volume": ["<up>VolumeUp</up>", "<down>VolumeDown</down>"],
          "chapters": ["<up>ChapterOrBigStepForward</up>", "<down>ChapterOrBigStepBack</down>"]}
REMOTE = {"back": "escape", "select": "return", "up": "up", "down": "down", "title": "menu", "menu": "menu"}


def for_remote(keyboard):
    """The remote of a TV, over HDMI-CEC, sends names that Kodi keeps apart from the keys of a keyboard: they do what the keys do."""
    does = dict(re.findall(r"<(\w+)>([^<]+)</", keyboard))
    return [f"<{button}>{does[key]}</{button}>" for button, key in REMOTE.items() if key in does]


def keymap(arrows, click, bound, menu):
    """The file for userdata/keymaps, or "" when nothing departs from the usual.

    arrows: what Up and Down do, "" for the panel, "volume" or "chapters" as in Kodi. menu: OK opens the panel as in Kodi.
    """
    keys = [f'<key id="{code}">{ACTIONS[name]}</key>' for name, code in bound.items() if name in ACTIONS]
    if not keys and not UP_DOWN.get(arrows) and not click and not menu:
        return ""
    ok = ["<return>OSD</return>", "<enter>OSD</enter>"] if menu else []
    keyboard = ok + UP_DOWN.get(arrows, []) + keys
    mouse = ["<leftclick>PlayPause</leftclick>"] if click else []
    inner = "".join(f"<{device}>{''.join(found)}</{device}>" for device, found in (("keyboard", keyboard), ("remote", for_remote("".join(keyboard))), ("mouse", mouse)) if found)
    window = WINDOWS[0]
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<keymap>\n<{window}>{inner}</{window}>\n</keymap>\n'
