"""The keys that can be chosen: names, what is refused and the keymap file, without Kodi."""
import re
import xml.etree.ElementTree as ET

from .translations import HELPER

ACTIONS = {"play_pause": "PlayPause", "volume_up": "VolumeUp", "volume_down": "VolumeDown", "seek_forward": "StepForward", "seek_backward": "StepBack",
           "mute_toggle": "Mute", "subtitle_toggle": "ShowSubtitles", "subtitle_track_next": "NextSubtitle", "audio_track_next": "AudioNextLanguage",
           "speed_increase": "PlayerControl(TempoUp)", "speed_decrease": "PlayerControl(TempoDown)"}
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


UP_DOWN = {"menu": ("OSD", "OSD"), "volume": ("VolumeUp", "VolumeDown"), "chapters": ("ChapterOrBigStepForward", "ChapterOrBigStepBack")}
OK = {"menu": "OSD", "pause": "PlayPause"}
WINDOW = "FullscreenVideo"
REMOTE = {"back": "escape", "select": "return", "up": "up", "down": "down", "title": "menu", "menu": "menu"}


# For Kodi a long press on a touch screen is the right button of the mouse, which leaves the full screen, and a film that is left ends. Its Escape closes a
# side sheet on every level.
WITH_KODIS_KEYS = "".join(["<keymap>", *(f"<{window}><touch><longpress>noop</longpress></touch></{window}>" for window in (WINDOW, "VideoOSD")),
                           '<window1142><touch><swipe direction="up">NotifyAll(script.lexmedia,turn_page|Down)</swipe>',
                           '<swipe direction="down">NotifyAll(script.lexmedia,turn_page|Up)</swipe></touch><keyboard><escape>Back</escape></keyboard></window1142></keymap>'])


def keymap(usual, ok, arrows, click, bound):
    """The file for userdata/keymaps. With the keys of Kodi it holds what was chosen, a long press that does not end the film, the swipes over a long text, and
    Escape as Back in the side sheet.

    usual: the keys of LexMedia as bytes, None for those of Kodi. ok ("menu", "pause") and arrows (a key of UP_DOWN): what OK, Up and Down do, "" for the usual.
    """
    keys = {}
    if ok in OK:
        keys.update({"return": OK[ok], "enter": OK[ok]})
    if arrows in UP_DOWN:
        keys.update(zip(("up", "down"), UP_DOWN[arrows]))
    codes = [(code, ACTIONS[name]) for name, code in bound.items() if name in ACTIONS]
    if usual and not (keys or codes or click):
        return usual
    root = ET.fromstring(usual or WITH_KODIS_KEYS)
    for device, chosen in (("keyboard", keys), ("remote", for_remote(keys)), ("mouse", {"leftclick": "PlayPause"} if click else {})):
        for key, action in chosen.items():
            section = part(part(root, WINDOW), device)
            place = next((node for node in section.findall(key) if not node.get("mod")), None)
            (ET.SubElement(section, key) if place is None else place).text = action
    for code, action in codes:
        ET.SubElement(part(part(root, WINDOW), "keyboard"), "key", id=str(code)).text = action
    return ET.tostring(root, encoding="utf-8")


def for_remote(keys):
    """The remote of a TV, over HDMI-CEC, sends names that Kodi keeps apart from the keys of a keyboard: they do what the keys do."""
    return {button: keys[key] for button, key in REMOTE.items() if key in keys}


def part(root, name):
    found = root.find(name)
    return ET.SubElement(root, name) if found is None else found


PAIR = r"<up>(\w+)</up><down>(\w+)</down>"
WRITTEN = re.compile(
    r'<\?xml version="1\.0" encoding="UTF-8"\?>\n<keymap>\n<FullscreenVideo>'
    rf'(?:<keyboard>(?:<return>OSD</return><enter>OSD</enter>)?(?:{PAIR})?((?:<key id="\d+">[^<]+</key>)*)</keyboard>)?'
    rf"(?:<remote>(?:<select>OSD</select>)?(?:{PAIR})?</remote>)?(?:<mouse><leftclick>PlayPause</leftclick></mouse>)?"
    r"</FullscreenVideo>\n</keymap>\n")


def written_before(text):
    """(arrows, {code: action}) of a file of choices as LexMedia wrote it up to 0.2.0, None for any other text."""
    text = text.replace("\r\n", "\n")
    found = WRITTEN.fullmatch(text)
    if not found:
        return ("", {}) if text == "<keymap/>\n" else None
    pair = found.group(1, 2)
    arrows = "" if pair == (None, None) else next((name for name, does in UP_DOWN.items() if does == pair), None)
    return None if arrows is None else (arrows, {int(code): action for code, action in re.findall(r'<key id="(\d+)">([^<]+)</key>', found[3] or "")})
