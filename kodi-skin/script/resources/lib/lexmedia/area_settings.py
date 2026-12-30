"""The settings pages: reading Kodi's settings into the skin, writing them back, the choice sheet."""
import json
import subprocess
from pathlib import Path
from threading import Lock

import xbmc
import xbmcgui
import xbmcvfs

from . import home_places, key_window, kodi, languages, libraries, library_folders, library_list, music, own_keys, own_libraries, palette, settingmap, shortcuts, translations
from .profile_files import replace_contents
from .text import quoted

MAP = Path(__file__).with_name("settings_map.json")
CHOICES = translations.ROOT / "choices.json"
COLOURS = "lookandfeel.skincolors"
THEME_LOCK = Lock()
NAMED = [""]  # the last theme that was named here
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


def read_kodi(setting, hidden=""):
    """`hidden` for a setting that Kodi hides: it tells no value of it then and takes none."""
    value = kodi.call("Settings.GetSettingValue", {"setting": setting}).get("value")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join(str(item) for item in value)
    return hidden if value is None else str(value)


def show_rows(settings=None):
    """The rows of these settings of Kodi, of all without them: what each holds, and which have no setting to show."""
    cache, shown, put = {}, {}, kodi.home().setProperty

    def read(setting):
        if setting not in cache:
            cache[setting] = read_kodi(setting, hidden=None)
        return cache[setting]

    rows = [entry for entry in entries().values() if entry["how"] == "kodi" and (settings is None or entry["setting"] in settings)]
    said = kodi.skin_strings([f"k_{entry['id']}{tail}" for entry in rows for tail in (("", "_hex") if entry["kind"] == "colour" else ("",))])
    for entry in rows:
        held = read(entry["setting"])
        if held is None and entry.get("conv") == "background":
            held = settingmap.hidden_value(entry, read(settingmap.BACKGROUND))
        put(f"lm.absent.{entry['id']}", "1" if held is None else "")
        if held is not None:
            shown.update(strings_of(entry, settingmap.to_original(entry, held)))
    library_list.tell_skin(shown, said)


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


def open_kodi_page(window, category, setting):
    """A page of Kodi's settings with the focus on this setting. category: the number of the name of its category. Inside: the focus is among the settings of the category
    at once. Kodi gives it to the category instead when the page has no row for the setting now, or a disabled one."""
    for step in ("ClearProperty(lm.settings.through,home)", f"SetProperty(lm.settings.category,{quoted(xbmc.getLocalizedString(category))},home)",
                 "SetProperty(lm.settings.inside,1,home)", f"ActivateWindow({window},{setting})"):
        xbmc.executebuiltin(step)


def open_regional(setting):
    open_kodi_page("InterfaceSettings", 14222, setting)


def settings_level():
    """The number of the level of Kodi's settings that is chosen now."""
    try:
        return settingmap.level_of(Path(xbmcvfs.translatePath("special://profile/guisettings.xml")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settingmap.level_of("")


def kodi_page(section, category):
    """The settings that a category of Kodi's own pages shows now."""
    return kodi.call("Settings.GetSettings", {"level": settingmap.LEVELS[settings_level()], "filter": {"section": section, "category": category}}).get("settings", [])


def mirror(name, value):
    if value != skin_string(name):  # Kodi writes its settings to the disk with every string of the skin
        put_string(name, value)


def switched(name, on):
    if on != xbmc.getCondVisibility(f"Skin.HasSetting({name})"):
        xbmc.executebuiltin(f"Skin.SetBool({name})" if on else f"Skin.Reset({name})")


def put_string(name, value):
    """A value with a comma is quoted, or Kodi would cut one such as 17,9:1 there."""
    xbmc.executebuiltin(f"Skin.SetString({name},{quoted(value) if ',' in value else value})" if value else f"Skin.Reset({name})")


def strings_of(entry, value):
    return {f"k_{entry['id']}": value, **({f"k_{entry['id']}_hex": palette.display(palette.colour(value) or value)} if entry["kind"] == "colour" else {})}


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
    own_libraries.count_anew()
    if kodi.home().getProperty("lm.synced"):  # nothing waits for it then, so a page that opens or closes glides first
        xbmc.Monitor().waitForAbort(AFTER_GLIDE_S)
    library_list.tell_again()
    show_rows()
    sync_theme()
    custom_sync()
    library_folders.publish(kodi.home().setProperty)
    xbmc.Monitor().waitForAbort(0.3)
    xbmc.executebuiltin("SetProperty(lm.synced,1,home)")
    kodi_pages()


def kodi_pages(*_):
    """The categories of Kodi's own pages for the preview beside the page Advanced, as the level of the settings that is chosen now has them."""
    with PAGES_LOCK:
        level, put = settings_level(), kodi.home().setProperty
        for window, section in settingmap.KODI_PAGES.items():
            found = kodi.call("Settings.GetCategories", {"section": section, "level": settingmap.LEVELS[level]}).get("categories", [])
            names = [one["label"] for one in found if one.get("label")]
            for row in range(settingmap.KODI_ROWS + 1):
                put(f"lm.kodi.{window}.{row + 1}", names[row] if row < len(names) else "")
        put("lm.kodi.level", xbmc.getLocalizedString(10036 + level))


def apply(entry, given):
    """Gives the setting the value of the original; the skin string that the page shows follows what Kodi made of it, for Kodi may refuse the value."""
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
        open_regional("locale.language")
        return
    current = {setting: read_kodi(setting) for setting in {entry["setting"]}}
    if entry.get("conv") == "whitelist":
        current[settingmap.OPTIONS + entry["setting"]] = whitelist_modes(entry["setting"])
    if entry.get("keeps"):
        name, setting = f"kept_{entry['id']}", settingmap.kept_setting(entry)
        current[setting] = read_kodi(setting)
        if settingmap.turns_on(entry, given):
            current[settingmap.KEPT + setting] = skin_string(name)
        elif settingmap.is_on(entry, current):
            mirror(name, settingmap.own_choice(setting, current))
    for setting, text in settingmap.writes(entry, given, current).items():
        write_kodi(setting, text)
    show_rows({entry["setting"], *(settingmap.UNDER_BACKGROUND if entry.get("conv") == "background" else ())})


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
        change_keys(player_arrows=settingmap.skin_value(entry, value))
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
    ratio = palette.contrast(six["text"], six["background"]) if six else 0
    library_list.tell_skin({**{f"custom_{role}": value for role, value in palette.whole(six).items() if isinstance(value, str)},
                            **{f"custom_{role}_hex": palette.display(six[role]) if role in six else "" for role in palette.SIX},
                            "custom_contrast": palette.ratio(six["text"], six["background"], kodi.spoken()) if six else ""})
    switched("custom_low", bool(six) and ratio < palette.LOW_CONTRAST)


def custom_sync(_=""):
    saved = saved_six()
    mirror_custom(saved or starting_six(), made=bool(saved))


def apply_custom(six):
    with THEME_LOCK:
        keep_custom(six)
        if read_kodi(COLOURS) != "custom":
            write_kodi(COLOURS, "custom")
        name_theme("custom")


def name_theme(value):
    """The name is always written: Kodi may still have to take in the one before, and tells the older name until then."""
    NAMED[0] = value
    put_string("k_theme", value)


def theme(value):
    with THEME_LOCK:
        if value == "custom":
            keep_custom(saved_six() or starting_six())
        write_kodi(COLOURS, settingmap.theme_to_kodi(desktop_theme() if value == "system" else value))
        name_theme(value)


def sync_theme():
    with THEME_LOCK:
        if theme_pending().exists():
            return
        in_use = settingmap.theme_from_kodi(read_kodi(COLOURS))
        follows = (NAMED[0] or skin_string("k_theme")) == "system" and in_use in ("dark", "light")
        wanted = "system" if follows else in_use
        if wanted != skin_string("k_theme"):
            name_theme(wanted)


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
    """The colour of the code that somebody types, None when they leave or when it is the one that was shown."""
    before = palette.colour(shown)
    while True:
        typed = xbmcgui.Dialog().input(title, shown)
        if typed == "":
            return None
        code = palette.colour(typed)
        if code is not None:
            return None if code == before else code
        xbmcgui.Dialog().ok(title, word("bad_code"))
        shown = typed


def custom_code(role="", *_):
    if role not in palette.SIX:
        return
    title = palette.ROLE_NAMES[role].get(kodi.spoken()) or palette.ROLE_NAMES[role]["en"]
    code = typed_colour(title, palette.code((saved_six() or starting_six())[role]))
    if code is not None:
        custom_colour(role, code)


def colour_code(name="", *_):
    entry = entries().get(name)
    if entry is None or entry["kind"] != "colour":
        return
    code = typed_colour(settingmap_title(entry), palette.code(current_original(entry) or "FFFFFFFF"))
    if code is not None:
        apply(entry, code)


KEY_LOCK = Lock()


def key_prompt(name):
    texts = translations.HELPER["shortcuts"]["PROMPTS"]
    return texts.get(kodi.spoken(), texts["en"])[name]


def change_keys(**changed):
    done = own_keys.change(**changed)
    if not done:
        xbmcgui.Dialog().ok("LexMedia", key_prompt("failed"))
    return done


def keys_changed(switch="", *_):
    with own_keys.LOCK:  # two quick presses are two changes
        now = own_keys.choices()
        if switch == "ok_menu":
            menu = not own_keys.opens_menu(now)
            change_keys(ok_menu=menu, ok_pause=not menu)
        elif switch == "click_pauses":
            change_keys(click_pauses=not now["click_pauses"])


def rebind(name="", *_):
    if name not in shortcuts.ACTIONS:
        return
    with KEY_LOCK:
        key_window.ask(lambda code: bind_key(name, code))


def key_strings(name):
    """{string of the skin: the language in which it says the key of this action}."""
    return {f"key_{name}": languages.CODES[0], **{f"key_{name}_{languages.slug(other)}": other for other in languages.CODES[1:]}}


def bind_key(name, code):
    bound = own_keys.bound_keys()
    if any(other != name and value == code for other, value in bound.items()):
        xbmcgui.Dialog().ok("LexMedia", key_prompt("duplicate"))
        return
    if not change_keys(bound={**bound, name: code}):
        return
    library_list.tell_skin({string: shortcuts.name_of(code, language) for string, language in key_strings(name).items()})


def keys_reset(*_):
    with KEY_LOCK:
        if not change_keys(bound={}, player_arrows="", **dict.fromkeys(own_keys.SWITCHES, False)):
            return
        library_list.tell_skin({string: "" for name in shortcuts.ACTIONS for string in key_strings(name)})


def manage_libraries(_=""):
    if kodi.sheet_gone():
        xbmc.executebuiltin(f"ActivateWindowAndFocus(1165,{libraries.ROW},0)")


def choose_folders(name):
    label = home_places.NAMES.get(name)
    if not label:
        return
    media = "music" if name in ("music", "radio") else "video"
    sources = kodi.call("Files.GetSources", {"media": media}).get("sources", [])
    if name == "radio":
        title = music.texts(kodi.spoken())["root_title"]
    else:
        title = xbmc.getLocalizedString(label) + " · " + xbmc.getLocalizedString(31227)
    legacy = skin_string("station_songs") if name == "radio" else ""
    if library_folders.choose(name, sources, xbmcgui.Dialog(), title, kodi.home(), legacy, kodi.spoken()):
        if legacy:
            xbmc.executebuiltin("Skin.Reset(station_songs)")
        put = kodi.home().setProperty
        library_folders.publish(put)
        if media == "video":
            library_list.moved()
        else:
            put("lm.page.path", "")
            put("lm.page.facts", "")
            if name == "music":
                put("lm.albums", "")
        library_list.publish()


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


def library_shown(name):
    library_list.change(libraries.toggled, name, where="hidden")


def in_menu(place):
    library_list.change(libraries.tick_at, int(place))


def menu_move(place, step):
    library_list.change(libraries.move_entry_at, int(place), step=int(step))


def out_of_menu(entry):
    library_list.change(libraries.set_in_menu, entry, inside=False)


def library_move(place, step):
    """The skin has moved the focus by now."""
    library_list.change(libraries.move_at, int(place), step=int(step))


PAGES = {}
COMMANDS = {"restore_theme": restore_pending_theme, "theme_saved": theme_saved, "manage_libraries": manage_libraries, "keys_reset": keys_reset, "keys_changed": keys_changed, "rebind": rebind, "sync": sync, "toggle": toggle, "text": text, "number": number, "theme": theme,
            "library_folders": choose_folders, "custom_colour": custom_colour, "custom_from": custom_from, "custom_sync": custom_sync, "custom_code": custom_code, "colour_code": colour_code, "set": set_value, "library_shown": library_shown, "in_menu": in_menu, "menu_move": menu_move, "out_of_menu": out_of_menu,
            "library_move": library_move, "library_form": own_libraries.begin, "library_open": own_libraries.open_form, "library_set": own_libraries.choose, "library_tick": own_libraries.tick, "library_count": own_libraries.count,"library_folder": own_libraries.another_folder,
            "library_name": own_libraries.rename, "library_delete": own_libraries.delete, "kodi_pages": kodi_pages, "leave_kodi": leave_kodi}
