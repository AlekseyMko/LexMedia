"""The settings pages: reading Kodi's settings into the skin, writing them back, the choice sheet."""
import json
import subprocess
from pathlib import Path
from threading import Lock

import xbmc
import xbmcgui
import xbmcvfs

from . import key_window, kodi, languages, library_folders, music, order, palette, settingmap, shortcuts, translations
from .profile_files import replace_contents
from .text import quoted

SHEET_WINDOW = 1168
MAP = Path(__file__).with_name("settings_map.json")
CHOICES = translations.ROOT / "choices.json"
COLOURS = "lookandfeel.skincolors"
THEME_LOCK = Lock()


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
    sync_theme()
    custom_sync()
    library_folders.publish(kodi.home().setProperty)
    music_scan_state()
    xbmc.Monitor().waitForAbort(0.3)
    xbmc.executebuiltin("SetProperty(lm.synced,1,home)")


def music_scan_state():
    from . import area_music
    try:
        enabled = area_music.local_music_scan_enabled()
    except OSError:
        kodi.home().setProperty("lm.local_music_scan", "")
        return False
    kodi.home().setProperty("lm.local_music_scan", "1" if enabled else "")
    return True


def local_music_scan(*_):
    from . import area_music
    texts = translations.HELPER["local_music_scan"]
    say = texts.get(kodi.spoken(), texts["en"])
    dialog = xbmcgui.Dialog()
    failed = False
    try:
        if area_music.local_music_scan_enabled():
            area_music.disable_local_music_scan()
        else:
            roots = area_music.configured_local_music_roots()
            if not roots:
                dialog.ok("LexMedia", say["empty"])
            elif dialog.yesno("LexMedia", say["ask"] + "\n\n" + "\n".join(roots)):
                if not area_music.enable_local_music_scan(roots):
                    dialog.ok("LexMedia", say["changed"])
    except OSError:
        failed = True
    if not music_scan_state() or failed:
        dialog.ok("LexMedia", xbmc.getLocalizedString(329))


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
        xbmc.executebuiltin("ActivateWindow(InterfaceSettings,locale.language)")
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
            choose_arrows(settingmap.skin_value(entry, value))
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
    xbmc.executebuiltin("Skin.SetBool(custom_made)" if made else "Skin.Reset(custom_made)")
    for role, value in palette.whole(six).items():
        if isinstance(value, str):
            mirror(f"custom_{role}", value)
    for role in palette.SIX:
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
    page = on_custom_page()
    keep_custom(six)
    if read_kodi(COLOURS) != "custom":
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
            mirror("k_theme", chosen)  # Kodi saves its settings with a skin string, not with a change over JSON-RPC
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
    apply_custom({**(saved_six() or starting_six()), role: code}, CUSTOM_FIRST_ROW + palette.SIX.index(role))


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


def owned_texts(bound, choices):
    """The file as LexMedia last wrote it: for these choices, or by the Up and Down on/off switch that the arrows choice replaced."""
    switch_era = {key_text(bound, {**choices, ARROWS: arrows, "ok_menu": False}) for arrows in SWITCH_ARROWS}
    return {key_text(bound, choices)} | switch_era


def key_prompt(name):
    texts = translations.HELPER["shortcuts"]["PROMPTS"]
    return texts.get(kodi.spoken(), texts["en"])[name]


def key_files(target):
    master = Path(xbmcvfs.translatePath("special://masterprofile/keymaps/"))
    return any(path != target for folder in {target.parent, master} if folder.exists() for path in folder.rglob("*.xml"))


def file_contents(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def apply_keys(previous_bound, previous, bound, choices):
    dialog = xbmcgui.Dialog()
    if not dialog.yesno("LexMedia", key_prompt("consent")):
        return False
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
        if new_text and key_files(target) and not dialog.yesno("LexMedia", key_prompt("conflict")):
            return False
        if target.is_symlink() or file_contents(target) != original:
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
            xbmc.executebuiltin("Action(reloadkeymaps)")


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
    xbmc.executebuiltin("Action(reloadkeymaps)")


def keys_reset(*_):
    with KEY_LOCK:
        if not apply_keys(bound_keys(), key_choices(), {}, USUAL_CHOICES):
            return
        for name in shortcuts.ACTIONS:
            xbmc.executebuiltin(f"Skin.Reset(key_{name})", True)
            for other in languages.CODES[1:]:
                xbmc.executebuiltin(f"Skin.Reset(key_{name}_{languages.slug(other)})", True)
        xbmc.executebuiltin("Action(reloadkeymaps)")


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
                music_scan_state()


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
COMMANDS = {"restore_theme": restore_pending_theme, "theme_saved": theme_saved, "manage_libraries": manage_libraries, "order_library": order_library, "keys_reset": keys_reset, "keys_changed": keys_changed, "rebind": rebind, "sync": sync, "toggle": toggle, "text": text, "choice": choice, "number": number, "pick_row": pick_row, "theme": theme,
            "library_folders": choose_folders, "local_music_scan": local_music_scan, "custom_colour": custom_colour, "custom_from": custom_from, "custom_sync": custom_sync, "custom_choose": custom_choose, "custom_start": custom_start}
