"""The settings pages: reading Kodi's settings into the skin, writing them back, the choice sheet."""
import json
import re
import subprocess
from pathlib import Path
from threading import Lock

import xbmc
import xbmcgui
import xbmcvfs

from . import key_window, kodi, languages, library_folders, music, own_keys, palette, settingmap, shortcuts, translations
from .profile_files import file_contents, replace_contents
from .text import quoted

MAP = Path(__file__).with_name("settings_map.json")
CHOICES = translations.ROOT / "choices.json"
COLOURS = "lookandfeel.skincolors"
THEME_LOCK = Lock()
ORDER_LOCK = Lock()
PAGES_LOCK = Lock()
AFTER_GLIDE_S = 0.5
GLIDE_S = 0.25  # a little more than the page takes
LEAVES = [0]


def choice_texts():
    return json.loads(CHOICES.read_text(encoding="utf-8"))


def entries():
    entries = json.loads(MAP.read_text(encoding="utf-8"))["entries"]
    choices = choice_texts()
    for name, entry in entries.items():
        entry.update(choices["entries"][name])
    return entries


def read_kodi(setting):
    value = kodi.call("Settings.GetSettingValue", {"setting": setting}).get("value")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join(str(item) for item in value)
    return "" if value is None else str(value)


def write_kodi(setting, text):
    current = kodi.call("Settings.GetSettingValue", {"setting": setting}).get("value")
    if isinstance(current, bool):
        value = text == "true"
    elif isinstance(current, list):
        value = [int(part) if part.lstrip("-").isdigit() else part for part in text.split(",") if part]
    elif isinstance(current, int):
        value = int(float(text))
    elif isinstance(current, float):
        value = float(text)
    else:
        value = text
    kodi.call("Settings.SetSettingValue", {"setting": setting, "value": value})


def mirror(name, value):
    if value != skin_string(name):  # Kodi writes its settings to the disk with every string of the skin
        put_string(name, value)


def switched(name, on):
    if on != xbmc.getCondVisibility(f"Skin.HasSetting({name})"):
        xbmc.executebuiltin(f"Skin.SetBool({name})" if on else f"Skin.Reset({name})")


def put_string(name, value):
    """A value with a comma is quoted, or Kodi would cut one such as 17,9:1 there."""
    xbmc.executebuiltin(f"Skin.SetString({name},{quoted(value) if ',' in value else value})" if value else f"Skin.Reset({name})")


def mirror_setting(entry, value):
    mirror(f"k_{entry['id']}", value)
    if entry["kind"] == "colour":
        mirror(f"k_{entry['id']}_hex", palette.display(palette.colour(value) or value))


def skin_string(name):
    return xbmc.getInfoLabel(f"Skin.String({name})")


def current_original(entry):
    if entry["how"] == "skin":
        if entry.get("as_bool"):
            return "1" if xbmc.getCondVisibility(f"Skin.HasSetting({entry['name']})") else ""
        if entry["kind"] == "choice":
            return settingmap.skin_current(entry, skin_string(entry["name"]))
        return skin_string(entry["name"])
    return skin_string(f"k_{entry['id']}")


def sync(_=""):
    if kodi.home().getProperty("lm.synced"):  # nothing waits for it then, so a page that opens or closes glides first
        xbmc.Monitor().waitForAbort(AFTER_GLIDE_S)
    cache = {}
    for entry in entries().values():
        if entry["how"] != "kodi":
            continue
        setting = entry["setting"]
        if setting not in cache:
            cache[setting] = read_kodi(setting) or settingmap.hidden_value(entry)
        if cache[setting] != "":
            mirror_setting(entry, settingmap.to_original(entry, cache[setting]))
    sync_theme()
    custom_sync()
    library_folders.publish(kodi.home().setProperty)
    xbmc.Monitor().waitForAbort(0.3)
    xbmc.executebuiltin("SetProperty(lm.synced,1,home)")
    kodi_pages()


def kodi_pages(*_):
    """The categories of Kodi's own pages for the preview beside the page Advanced, as the level of the settings that is chosen now has them."""
    with PAGES_LOCK:
        try:
            level = settingmap.level_of(Path(xbmcvfs.translatePath("special://profile/guisettings.xml")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            level = settingmap.level_of("")
        put = kodi.home().setProperty
        for window, section in settingmap.KODI_PAGES.items():
            found = kodi.call("Settings.GetCategories", {"section": section, "level": settingmap.LEVELS[level]}).get("categories", [])
            names = [one["label"] for one in found if one.get("label")]
            for row in range(settingmap.KODI_ROWS + 1):
                put(f"lm.kodi.{window}.{row + 1}", names[row] if row < len(names) else "")
        put("lm.kodi.level", xbmc.getLocalizedString(10036 + level))


def apply(entry, given):
    """Gives the setting the value of the original; the skin string that the page shows follows."""
    if entry["how"] == "skin":
        value = settingmap.skin_value(entry, given) if entry["kind"] == "choice" else given
        if entry.get("as_bool"):
            xbmc.executebuiltin(f"Skin.SetBool({entry['name']})" if value else f"Skin.Reset({entry['name']})")
        elif entry["kind"] == "text" and value:
            xbmc.executebuiltin(f"Skin.SetString({entry['name']},{quoted(value)})")
        else:
            mirror(entry["name"], value)
        return
    pack = settingmap.language_pack(entry, given)
    if pack and not xbmc.getCondVisibility(f"System.HasAddon({pack})"):
        category = quoted(xbmc.getLocalizedString(14222))  # inside: the focus is among the settings of this category at once
        for step in ("ClearProperty(lm.settings.through,home)", f"SetProperty(lm.settings.category,{category},home)", "SetProperty(lm.settings.inside,1,home)",
                     "ActivateWindow(InterfaceSettings,locale.language)"):
            xbmc.executebuiltin(step)
        return
    current = {setting: read_kodi(setting) for setting in {entry["setting"]}}
    if entry.get("conv") == "whitelist":
        current[settingmap.OPTIONS + entry["setting"]] = whitelist_modes(entry["setting"])
    for setting, text in settingmap.writes(entry, given, current).items():
        write_kodi(setting, text)
    if entry["setting"] == settingmap.SEEK:
        held = read_kodi(settingmap.SEEK)
        for one in entries().values():
            if one.get("setting") == settingmap.SEEK:
                mirror_setting(one, settingmap.to_original(one, held))
        return
    mirror_setting(entry, given)


def whitelist_modes(setting):
    found = kodi.call("Settings.GetSettings", {"level": "expert", "filter": {"section": "system", "category": "display"}}).get("settings", [])
    return ",".join(str(option["value"]) for one in found if one["id"] == setting for option in one.get("definition", {}).get("options", []))


def text(name):
    entry = entries()[name]
    title, shown = settingmap_title(entry), skin_string(entry["name"])
    while True:
        typed = xbmcgui.Dialog().input(title, shown)
        if name not in settingmap.PATTERNS:
            break
        said = settingmap.pattern_answer(typed, kodi.spoken())[1]
        if not said:
            break
        xbmcgui.Dialog().ok(title, said)
        shown = typed
    answer = settingmap.text_answer(typed)
    if answer is not None:
        apply(entry, answer)


def toggle(name):
    entry = entries()[name]
    apply(entry, "" if current_original(entry) else "1")


def number(name):
    entry = entries()[name]
    title = settingmap_title(entry)
    shown = current_original(entry) or str(entry.get("default", entry.get("min", 0)))
    while True:
        typed = kodi.ask_number(title, shown)
        value, said = settingmap.number_answer(typed, entry, kodi.spoken())
        if not said:
            break
        xbmcgui.Dialog().ok(title, said)
    if value is not None:
        apply(entry, value)


def set_value(name="", value="", *_):
    """A value from the list of a setting."""
    entry = entries().get(name)
    if entry is None:
        return
    if entry.get("keymap"):
        choose_arrows(settingmap.skin_value(entry, value))
    else:
        apply(entry, value)
        if entry.get("reload"):  # the library keeps the layout of its items otherwise
            xbmc.executebuiltin("ReloadSkin()")


def settingmap_title(entry):
    return entry["title"].get(kodi.spoken()) or entry["title"]["en"]


DATA = "special://profile/addon_data/script.lexmedia/"
PORTAL = ("gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop", "--object-path", "/org/freedesktop/portal/desktop",
          "--method", "org.freedesktop.portal.Settings.Read", "org.freedesktop.appearance", "color-scheme")
PORTAL_LIMIT_S = 2


def colour_data():
    return json.loads(Path(__file__).with_name("colours.json").read_text(encoding="utf-8"))


def saved_path():
    return Path(xbmcvfs.translatePath(DATA)) / "custom_theme.json"


def saved_six():
    try:
        found = json.loads(saved_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict) or not all(isinstance(found.get(role), str) and found[role] and
                                             palette.colour(found[role]) == found[role] for role in palette.SIX):
        return {}
    return {role: found[role] for role in palette.SIX}


def desktop_theme():
    try:
        answer = subprocess.run(PORTAL, capture_output=True, text=True, timeout=PORTAL_LIMIT_S, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        answer = ""
    return palette.system(answer)


def theme_now():
    chosen = skin_string("k_theme")
    return settingmap.theme_from_kodi(read_kodi(COLOURS)) if chosen in ("", "system") else chosen


def starting_six():
    found = saved_six()
    name = theme_now()
    return found if name == "custom" and found else colour_data()["themes"].get(name) or colour_data()["themes"]["oled"]


def keep_custom(six):
    replace_contents(saved_path(), json.dumps(six).encode("utf-8"))
    mirror_custom(six)


def mirror_custom(six, made=True):
    switched("custom_made", made)
    for role, value in palette.whole(six).items():
        if isinstance(value, str):
            mirror(f"custom_{role}", value)
    for role in palette.SIX:
        mirror(f"custom_{role}_hex", palette.display(six[role]) if role in six else "")
    ratio = palette.contrast(six["text"], six["background"]) if six else 0
    mirror("custom_contrast", palette.ratio(six["text"], six["background"], kodi.spoken()) if six else "")
    switched("custom_low", bool(six) and ratio < palette.LOW_CONTRAST)


def custom_sync(_=""):
    saved = saved_six()
    mirror_custom(saved or starting_six(), made=bool(saved))


def apply_custom(six):
    keep_custom(six)
    if read_kodi(COLOURS) != "custom":
        write_kodi(COLOURS, "custom")
    mirror("k_theme", "custom")


def theme(value):
    if value == "system":
        write_kodi(COLOURS, settingmap.theme_to_kodi(desktop_theme()))
    elif value == "custom":
        six = saved_six() or starting_six()
        keep_custom(six)
        write_kodi(COLOURS, "custom")
    else:
        write_kodi(COLOURS, settingmap.theme_to_kodi(value))
    mirror("k_theme", value)


def sync_theme():
    if theme_pending().exists():
        return
    in_use = settingmap.theme_from_kodi(read_kodi(COLOURS))
    if not (skin_string("k_theme") == "system" and in_use in ("dark", "light")):
        mirror("k_theme", in_use)


def theme_pending():
    """This file exists from the moment another skin is active until the theme is back, across restarts of Kodi and of the helper."""
    return saved_path().with_name("theme_pending")


def expect_theme_reset():
    with THEME_LOCK:
        try:
            replace_contents(theme_pending(), b"")
        except OSError:
            xbmc.log("script.lexmedia: the skin change could not be recorded", xbmc.LOGWARNING)


def ask_after_queue(command):
    """Kodi calls back with the command once its own thread is through with what is queued there now, such as the load of a skin or a save.

    Waiting for that thread instead would hang when Kodi stops the helper: it holds a lock that the thread needs.
    """
    xbmc.executebuiltin(f"NotifyAll(script.lexmedia,{command})")


def skin_in_question():
    return xbmc.getCondVisibility("Window.IsActive(yesnodialog)")


def restore_pending_theme(_=""):
    """A colour change while Kodi asks whether to keep the skin would refuse the skin."""
    with THEME_LOCK:
        if theme_pending().exists() and xbmc.getSkinDir() == "skin.lexmedia" and not skin_in_question():
            chosen = skin_string("k_theme")
            restore_theme()
            put_string("k_theme", chosen)  # Kodi saves its settings with a skin string, not with a change over JSON-RPC
            ask_after_queue("theme_saved")


def theme_saved(_=""):
    with THEME_LOCK:
        if xbmc.getSkinDir() == "skin.lexmedia":
            theme_pending().unlink(missing_ok=True)


def restore_theme():
    if xbmc.getSkinDir() != "skin.lexmedia" or read_kodi(COLOURS) != "SKINDEFAULT":
        return
    chosen = skin_string("k_theme")
    if chosen == "system":
        write_kodi(COLOURS, settingmap.theme_to_kodi(desktop_theme()))
    elif chosen == "custom":
        saved = saved_six()
        if saved:
            mirror_custom(saved)
            write_kodi(COLOURS, "custom")
    elif chosen in palette.THEME_NAMES and chosen != "oled":
        write_kodi(COLOURS, settingmap.theme_to_kodi(chosen))


def theme_at_start():
    if theme_pending().exists():
        return
    chosen, in_use = skin_string("k_theme"), read_kodi(COLOURS)
    if chosen == "system":
        wanted = settingmap.theme_to_kodi(desktop_theme())
        if wanted != in_use:
            write_kodi(COLOURS, wanted)
        return
    saved = saved_six()
    if saved:
        mirror_custom(saved)


def custom_colour(role="", given="", *_):
    code = palette.colour(given)
    if role not in palette.SIX or code is None:
        return
    apply_custom({**(saved_six() or starting_six()), role: code})


def custom_from(name="", *_):
    found = colour_data()["themes"].get(name)
    if found is None:
        return
    apply_custom(dict(found))


def word(name):
    return palette.WORDS[name].get(kodi.spoken()) or palette.WORDS[name]["en"]


def typed_colour(title, shown):
    """The colour of the code that somebody types, None when they leave."""
    while True:
        typed = xbmcgui.Dialog().input(title, shown)
        if typed == "":
            return None
        code = palette.colour(typed)
        if code is not None:
            return code
        xbmcgui.Dialog().ok(title, word("bad_code"))
        shown = typed


def custom_code(role="", *_):
    if role not in palette.SIX:
        return
    title = palette.ROLE_NAMES[role].get(kodi.spoken()) or palette.ROLE_NAMES[role]["en"]
    code = typed_colour(title, palette.display((saved_six() or starting_six())[role]).split(" ")[0])
    if code is not None:
        custom_colour(role, code)


def colour_code(name="", *_):
    entry = entries().get(name)
    if entry is None or entry["kind"] != "colour":
        return
    code = typed_colour(settingmap_title(entry), palette.display(current_original(entry) or "FFFFFFFF").split(" ")[0])
    if code is not None:
        apply(entry, code)


KEYMAP = "special://profile/keymaps/zz-lexmedia-choices.xml"
KEYS = "special://profile/addon_data/script.lexmedia/keys.json"
ARROWS = "player_arrows"
SWITCHES = ("click_pauses", "ok_menu")
USUAL_CHOICES = {ARROWS: "", "click_pauses": False, "ok_menu": False}
SWITCH_ARROWS = ("", "volume")
KEY_LOCK = Lock()


def bound_keys():
    try:
        found = json.loads(Path(xbmcvfs.translatePath(KEYS)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {name: code for name, code in found.items() if name in shortcuts.ACTIONS and isinstance(code, int)} if isinstance(found, dict) else {}


def key_choices():
    return {ARROWS: skin_string(ARROWS), **{name: xbmc.getCondVisibility(f"Skin.HasSetting({name})") for name in SWITCHES}}


def key_text(bound, choices):
    return shortcuts.keymap(choices[ARROWS], choices["click_pauses"], bound, choices["ok_menu"])


def without_remote(text):
    """The files written up to 0.2.0 had no keys for the remote of a TV."""
    return re.sub("<remote>.*</remote>", "", text)


def owned_texts(bound, choices):
    """The file as LexMedia last wrote it: for these choices, without the remotes, or by the Up and Down on/off switch that the arrows choice replaced."""
    text = key_text(bound, choices)
    switch_era = {without_remote(key_text(bound, {**choices, ARROWS: arrows, "ok_menu": False})) for arrows in SWITCH_ARROWS}
    return {text, without_remote(text)} | switch_era


def key_prompt(name):
    texts = translations.HELPER["shortcuts"]["PROMPTS"]
    return texts.get(kodi.spoken(), texts["en"])[name]


def apply_keys(previous_bound, previous, bound, choices):
    dialog = xbmcgui.Dialog()
    target = Path(xbmcvfs.translatePath(KEYMAP))
    state = Path(xbmcvfs.translatePath(KEYS))
    owned = {(text or "<keymap/>\n").encode("utf-8") for text in owned_texts(previous_bound, previous)}
    new_text = key_text(bound, choices)
    try:
        if target.is_symlink():
            dialog.ok("LexMedia", key_prompt("foreign"))
            return False
        original = file_contents(target)
        if original is not None and original not in owned | {text.replace(b"\n", b"\r\n") for text in owned}:
            dialog.ok("LexMedia", key_prompt("foreign"))
            return False
        replace_contents(target, new_text.encode("utf-8") if new_text else None)
        if previous_bound != bound:
            try:
                replace_contents(state, json.dumps(bound).encode("utf-8") if bound else None)
            except OSError:
                replace_contents(target, original)
                raise
    except OSError:
        dialog.ok("LexMedia", key_prompt("failed"))
        return False
    for name in sorted(name for name in choices if choices[name] != previous[name]):
        if name == ARROWS:
            mirror(name, choices[name])
        else:
            xbmc.executebuiltin(f"Skin.SetBool({name})" if choices[name] else f"Skin.Reset({name})", True)
    return True


def change_choices(changed):
    with KEY_LOCK:
        bound, choices = bound_keys(), key_choices()
        if apply_keys(bound, choices, bound, {**choices, **changed(choices)}):
            own_keys.reload()


def renew_keys():
    """A file from before the remotes gets them. It says nothing: the viewer has not asked for anything."""
    with KEY_LOCK:
        text = key_text(bound_keys(), key_choices())
        target = Path(xbmcvfs.translatePath(KEYMAP))
        old, new = without_remote(text).encode("utf-8"), text.encode("utf-8")
        try:
            if old == new or target.is_symlink() or file_contents(target) not in (old, old.replace(b"\n", b"\r\n")):
                return
            replace_contents(target, new)
        except OSError:
            return
        own_keys.reload()


def keys_changed(switch="", *_):
    if switch in SWITCHES:
        change_choices(lambda choices: {switch: not choices[switch]})


def choose_arrows(arrows):
    change_choices(lambda _: {ARROWS: arrows})


def rebind(name="", *_):
    if name not in shortcuts.ACTIONS:
        return
    with KEY_LOCK:
        key_window.ask(lambda code: bind_key(name, code))


def bind_key(name, code):
    bound, choices = bound_keys(), key_choices()
    if any(other != name and value == code for other, value in bound.items()):
        xbmcgui.Dialog().ok("LexMedia", key_prompt("duplicate"))
        return
    if not apply_keys(bound, choices, {**bound, name: code}, choices):
        return
    mirror(f"key_{name}", shortcuts.name_of(code))
    for other in languages.CODES[1:]:
        mirror(f"key_{name}_{languages.slug(other)}", shortcuts.name_of(code, other))
    own_keys.reload()


def keys_reset(*_):
    with KEY_LOCK:
        if not apply_keys(bound_keys(), key_choices(), {}, USUAL_CHOICES):
            return
        for name in shortcuts.ACTIONS:
            xbmc.executebuiltin(f"Skin.Reset(key_{name})", True)
            for other in languages.CODES[1:]:
                xbmc.executebuiltin(f"Skin.Reset(key_{name}_{languages.slug(other)})", True)
        own_keys.reload()


def manage_libraries(_=""):
    if kodi.wait_for(lambda: not xbmc.getCondVisibility("Window.IsVisible(1142) | Window.IsVisible(1152)")):
        xbmc.executebuiltin("ActivateWindowAndFocus(1165,5104,0,101,0)")


def choose_folders(name):
    from . import area_library
    labels = {"cartoons": 31951, "movies": 31956, "music": 31957, "radio": 31958, "series": 31959}
    if name not in labels:
        return
    media = "music" if name in ("music", "radio") else "video"
    sources = kodi.call("Files.GetSources", {"media": media}).get("sources", [])
    if name == "radio":
        title = music.texts(kodi.spoken())["root_title"]
    else:
        title = xbmc.getLocalizedString(labels[name]) + " · " + xbmc.getLocalizedString(31227)
    legacy = skin_string("station_songs") if name == "radio" else ""
    if library_folders.choose(name, sources, xbmcgui.Dialog(), title, kodi.home(), legacy, kodi.spoken()):
        if legacy:
            xbmc.executebuiltin("Skin.Reset(station_songs)")
        put = kodi.home().setProperty
        library_folders.publish(put)
        if media == "video":
            area_library.invalidate_trees()
            put("lm.genre.library", "")
        else:
            put("lm.page.path", "")
            put("lm.page.facts", "")
            if name == "music":
                put("lm.albums", "")


def leave_kodi(key="", *_):
    """Closes a page of Kodi once it has glided away, or at once for another key, which the page behind it then gets."""
    LEAVES[0] += 1
    mine = LEAVES[0]
    if not key:
        xbmc.Monitor().waitForAbort(GLIDE_S)
    if mine == LEAVES[0] and kodi.home().getProperty("lm.settings.leaving"):
        xbmc.executebuiltin("Action(PreviousMenu)")
        if key:
            xbmc.executebuiltin(f"Action({key})")


def put_down(*_):
    """Puts the library down that the page for their order holds. The side menu of the open window is built for one order, so a new one needs a reload."""
    home = kodi.home()
    with ORDER_LOCK:
        before = home.getProperty("lm.settings.lifted")
        home.clearProperty("lm.settings.lifted")
    if before and before != skin_string("library_order"):
        mirror("settings_page", "library_order")
        xbmc.executebuiltin("ReloadSkin()")


PAGES = {}
COMMANDS = {"restore_theme": restore_pending_theme, "theme_saved": theme_saved, "manage_libraries": manage_libraries, "keys_reset": keys_reset, "keys_changed": keys_changed, "rebind": rebind, "sync": sync, "toggle": toggle, "text": text, "number": number, "theme": theme,
            "library_folders": choose_folders, "custom_colour": custom_colour, "custom_from": custom_from, "custom_sync": custom_sync, "custom_code": custom_code, "colour_code": colour_code, "set": set_value, "put_down": put_down, "kodi_pages": kodi_pages, "leave_kodi": leave_kodi}
