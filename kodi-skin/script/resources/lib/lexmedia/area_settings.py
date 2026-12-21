"""The settings pages: reading Kodi's settings into the skin, writing them back, the choice sheet."""
import json
import subprocess
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from . import key_window, kodi, languages, order, palette, settingmap, shortcuts, translations

SHEET_WINDOW = 1168
MAP = Path(__file__).with_name("settings_map.json")
CHOICES = translations.ROOT / "choices.json"
COLOURS = "lookandfeel.skincolors"
INSTALL_STEPS = 4800  # of 25 ms: Kodi asks, downloads and installs a language pack


def choice_texts():
    return json.loads(CHOICES.read_text(encoding="utf-8"))


def entries():
    entries = json.loads(MAP.read_text(encoding="utf-8"))["entries"]
    choices = choice_texts()
    for name, entry in entries.items():
        entry.update(choices["entries"][name])
        if entry["kind"] == "colour":
            entry["options"] = choices["swatches"]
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
        value = [int(part) if part.isdigit() else part for part in text.split(",") if part]
    elif isinstance(current, int):
        value = int(float(text))
    elif isinstance(current, float):
        value = float(text)
    else:
        value = text
    kodi.call("Settings.SetSettingValue", {"setting": setting, "value": value})


def mirror(name, value):
    xbmc.executebuiltin(f"Skin.SetString({name},{value})" if value else f"Skin.Reset({name})")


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
    cache = {}
    for entry in entries().values():
        if entry["how"] != "kodi":
            continue
        setting = entry["setting"]
        if setting not in cache:
            cache[setting] = read_kodi(setting)
        if cache[setting] != "":
            mirror(f"k_{entry['id']}", settingmap.to_original(entry, cache[setting]))
    in_use = settingmap.theme_from_kodi(read_kodi(COLOURS))
    if not (skin_string("k_theme") == "system" and in_use in ("dark", "light")):
        mirror("k_theme", in_use)
    custom_sync()
    xbmc.Monitor().waitForAbort(0.3)
    xbmc.executebuiltin("SetProperty(lm.synced,1,home)")


def apply(entry, given):
    """Gives the setting the value of the original; the skin string that the page shows follows."""
    if entry["how"] == "skin":
        value = settingmap.skin_value(entry, given) if entry["kind"] == "choice" else given
        if entry.get("as_bool"):
            xbmc.executebuiltin(f"Skin.SetBool({entry['name']})" if value else f"Skin.Reset({entry['name']})")
        elif entry["kind"] == "text" and value:
            quoted = value.replace('"', '\\"')
            xbmc.executebuiltin(f'Skin.SetString({entry["name"]},"{quoted}")')
        else:
            mirror(entry["name"], value)
        return
    pack = settingmap.language_pack(entry, given)
    if pack and not xbmc.getCondVisibility(f"System.HasAddon({pack})"):
        xbmc.executebuiltin(f"InstallAddon({pack})")
        if not kodi.wait_for(lambda: xbmc.getCondVisibility(f"System.HasAddon({pack})"), INSTALL_STEPS):
            return
    current = {setting: read_kodi(setting) for setting in {entry["setting"]}}
    if entry.get("conv") == "whitelist":
        current[settingmap.OPTIONS + entry["setting"]] = whitelist_modes(entry["setting"])
    for setting, text in settingmap.writes(entry, given, current).items():
        write_kodi(setting, text)
    mirror(f"k_{entry['id']}", given)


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
        typed = xbmcgui.Dialog().numeric(0, title, shown)
        value, said = settingmap.number_answer(typed, entry, kodi.spoken())
        if not said:
            break
        xbmcgui.Dialog().ok(title, said)
        shown = typed
    if value is not None:
        apply(entry, value)


def settingmap_title(entry):
    return entry["title"].get(kodi.spoken()) or entry["title"]["en"]


def choice(name):
    entry = entries()[name]
    home = kodi.home()
    home.setProperty("lm.set", name)
    home.setProperty("lm.set.title", settingmap_title(entry))
    kodi.show_sheet(SHEET_WINDOW, "set", settingmap.sheet_rows(entry, current_original(entry), kodi.spoken()))


def pick(value):
    name = kodi.home().getProperty("lm.set")
    if name.startswith("custom:"):
        pick_custom(name, value)
        return
    entry = entries().get(name)
    if entry and entry.get("keymap"):
        # Kodi ignores reloadkeymaps during the sheet's closing animation.
        try:
            apply(entry, value)
            keys_changed(arrows=settingmap.skin_value(entry, value))
        finally:
            xbmc.executebuiltin(f"Dialog.Close({SHEET_WINDOW})")
        return
    xbmc.executebuiltin(f"Dialog.Close({SHEET_WINDOW})")
    if entry is None:
        return
    apply(entry, value)
    if entry.get("reload"):
        xbmc.executebuiltin("ReloadSkin()")


def pick_row(row):
    home = kodi.home()
    if home.getProperty(f"lm.set.{row}.label"):
        pick(home.getProperty(f"lm.set.{row}.value"))


CUSTOM_PAGE = 1169
CUSTOM_FIRST_ROW = settingmap.SECTION_FIRST["custom_theme"]
DATA = "special://profile/addon_data/script.lexmedia/"
CUSTOM_FILE = "special://skin/colors/custom.xml"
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
    return found if all(palette.colour(found.get(role)) == found.get(role) for role in palette.SIX) else {}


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


def write_custom_file(six):
    data = colour_data()
    target = Path(xbmcvfs.translatePath(CUSTOM_FILE))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(palette.file(data["stock"], six, data["roles"]), encoding="utf-8")


def keep_custom(six):
    saved_path().parent.mkdir(parents=True, exist_ok=True)
    saved_path().write_text(json.dumps(six), encoding="utf-8")
    write_custom_file(six)
    mirror_custom(six)


def mirror_custom(six, made=True):
    xbmc.executebuiltin("Skin.SetBool(custom_made)" if made else "Skin.Reset(custom_made)")
    for role in palette.SIX:
        mirror(f"custom_{role}", six.get(role, ""))
        mirror(f"custom_{role}_hex", palette.display(six[role]) if role in six else "")
    ratio = palette.contrast(six["text"], six["background"]) if six else 0
    mirror("custom_contrast", palette.ratio(six["text"], six["background"]) if six else "")
    xbmc.executebuiltin("Skin.SetBool(custom_low)" if six and ratio < palette.LOW_CONTRAST else "Skin.Reset(custom_low)")


def custom_sync(_=""):
    saved = saved_six()
    mirror_custom(saved or starting_six(), made=bool(saved))


def on_custom_page():
    return kodi.home().getProperty("lm.settings.page") == str(CUSTOM_PAGE)


def apply_custom(six, row):
    """Makes this the colours in use: the file first, then Kodi's setting, which reloads the skin when it changes; the focus goes back to the row."""
    page = on_custom_page()
    keep_custom(six)
    if read_kodi(COLOURS) == "custom":
        xbmc.executebuiltin("ReloadSkin()")
    else:
        write_kodi(COLOURS, "custom")
    mirror("k_theme", "custom")
    if page:
        xbmc.Monitor().waitForAbort(0.5)
        kodi.wait_for(lambda: xbmc.getCondVisibility(f"Window.IsActive({CUSTOM_PAGE})"))
        xbmc.executebuiltin(f"SetFocus({row})")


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


def theme_at_start():
    """The desktop may have changed its side since the last start; the own theme's file is gone after a deploy."""
    chosen, in_use = skin_string("k_theme"), read_kodi(COLOURS)
    if chosen == "system":
        wanted = settingmap.theme_to_kodi(desktop_theme())
        if wanted != in_use:
            write_kodi(COLOURS, wanted)
        return
    saved = saved_six()
    if not saved:
        return
    target = Path(xbmcvfs.translatePath(CUSTOM_FILE))
    missing = not target.exists()
    if missing:
        write_custom_file(saved)
    if missing and in_use == "custom":
        xbmc.executebuiltin("ReloadSkin()")


def custom_colour(role="", given="", *_):
    code = palette.colour(given)
    if role not in palette.SIX or code is None:
        return
    apply_custom((saved_six() or starting_six()) | {role: code}, CUSTOM_FIRST_ROW + palette.SIX.index(role))


def custom_from(name="", *_):
    found = colour_data()["themes"].get(name)
    if found is None:
        return
    apply_custom(dict(found), CUSTOM_FIRST_ROW + len(palette.SIX))


def sheet_choice(name, title, rows):
    home = kodi.home()
    home.setProperty("lm.set", name)
    home.setProperty("lm.set.title", title)
    kodi.show_sheet(SHEET_WINDOW, "set", rows)


def custom_choose(role="", *_):
    if role not in palette.SIX:
        return
    language, now = kodi.spoken(), (saved_six() or starting_six())[role]
    rows = [{"value": swatch["value"], "label": swatch[language] if language in swatch else swatch["en"], "detail": palette.display(swatch["value"]),
             "chosen": swatch["value"] == now} for swatch in choice_texts()["swatches"]]
    rows.append({"value": "code", "label": word("enter_code"), "detail": palette.display(now)})
    sheet_choice(f"custom:{role}", palette.ROLE_NAMES[role].get(language, palette.ROLE_NAMES[role]["en"]), rows)


def custom_start(*_):
    language = kodi.spoken()
    rows = [{"value": name, "label": names.get(language, names["en"])} for name, names in palette.THEME_NAMES.items()]
    sheet_choice("custom:from", word("start_from"), rows)


def word(name):
    return palette.WORDS[name].get(kodi.spoken()) or palette.WORDS[name]["en"]


def enter_code(role):
    title = palette.ROLE_NAMES[role].get(kodi.spoken()) or palette.ROLE_NAMES[role]["en"]
    shown = palette.display((saved_six() or starting_six())[role]).split(" ")[0]
    while True:
        typed = xbmcgui.Dialog().input(title, shown)
        if typed == "":
            return
        code = palette.colour(typed)
        if code is not None:
            custom_colour(role, code)
            return
        xbmcgui.Dialog().ok(title, word("bad_code"))
        shown = typed


def pick_custom(name, value):
    xbmc.executebuiltin(f"Dialog.Close({SHEET_WINDOW})")
    kind = name.split(":", 1)[1]
    if kind == "from":
        custom_from(value)
    elif value == "code":
        enter_code(kind)
    else:
        custom_colour(kind, value)


KEYMAP = "special://profile/keymaps/zz-lexmedia-choices.xml"
KEYS = "special://profile/addon_data/script.lexmedia/keys.json"
FLAGS = ("player_arrows", "click_pauses", "ok_menu")


def bound_keys():
    try:
        found = json.loads(Path(xbmcvfs.translatePath(KEYS)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {name: code for name, code in found.items() if name in shortcuts.ACTIONS and isinstance(code, int)}


def keys_changed(*_, arrows=None):
    if arrows is None:
        arrows = skin_string("player_arrows")
    on = {flag: xbmc.getCondVisibility(f"Skin.HasSetting({flag})") for flag in ("click_pauses", "ok_menu")}
    text = shortcuts.keymap(arrows, on["click_pauses"], bound_keys(), on["ok_menu"])
    target = Path(xbmcvfs.translatePath(KEYMAP))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text or "<keymap/>\n", encoding="utf-8")
    xbmc.executebuiltin("Action(reloadkeymaps)")


def rebind(name="", *_):
    if name in shortcuts.ACTIONS:
        key_window.ask(lambda code: bind_key(name, code))


def bind_key(name, code):
    found = bound_keys() | {name: code}
    path = Path(xbmcvfs.translatePath(KEYS))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found), encoding="utf-8")
    mirror(f"key_{name}", shortcuts.name_of(code))
    for other in languages.CODES[1:]:
        mirror(f"key_{name}_{languages.slug(other)}", shortcuts.name_of(code, other))
    keys_changed()


def keys_reset(*_):
    Path(xbmcvfs.translatePath(KEYS)).unlink(missing_ok=True)
    for name in shortcuts.ACTIONS:
        xbmc.executebuiltin(f"Skin.Reset(key_{name})", True)
        for other in languages.CODES[1:]:
            xbmc.executebuiltin(f"Skin.Reset(key_{name}_{languages.slug(other)})", True)
    for flag in FLAGS:
        xbmc.executebuiltin(f"Skin.Reset({flag})", True)
    keys_changed()


def manage_libraries(_=""):
    if kodi.wait_for(lambda: not xbmc.getCondVisibility("Window.IsVisible(1142) | Window.IsVisible(1152)")):
        xbmc.executebuiltin("ActivateWindowAndFocus(1165,5104,0,101,0)")


def order_library(name, way):
    changed = order.moved(skin_string("library_order"), name, way)
    place = order.read(changed).index(name) + 1
    mirror("library_order", changed)
    xbmc.executebuiltin("ReloadSkin()")
    xbmc.Monitor().waitForAbort(0.4)
    kodi.wait_for(lambda: xbmc.getCondVisibility(f"Control.IsVisible({settingmap.section_group(1165)})"))
    faint = (way == "up" and place == 1) or (way == "down" and place == 4)
    xbmc.executebuiltin(f"SetFocus({(300 if way == 'up' else 200) + place if faint else (200 if way == 'up' else 300) + place})")


PAGES = {}
COMMANDS = {"manage_libraries": manage_libraries, "order_library": order_library, "keys_reset": keys_reset, "keys_changed": keys_changed, "rebind": rebind, "sync": sync, "toggle": toggle, "text": text, "choice": choice, "number": number, "pick_row": pick_row, "theme": theme,
            "custom_colour": custom_colour, "custom_from": custom_from, "custom_sync": custom_sync, "custom_choose": custom_choose, "custom_start": custom_start}
