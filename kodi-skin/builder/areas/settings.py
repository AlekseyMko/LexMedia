"""The settings pages, the side sheet and the numbers they are drawn with.

Pages are not written by hand: reference/settings.json (titles, order, options, both languages) plus src/areas/settings/mapping.json
(what each setting is here) give every window. `uv run python -m builder.areas.settings` writes the files that are kept in the tree
(SETTINGS.md, icons.json, the script's map and choice labels); a test fails when they are out of date.
"""
import json
import re
import sys
from functools import cache
from html import escape
from pathlib import Path

import numpy as np
from lexmedia import languages, palette, settingmap, shortcuts, translations

from .. import shapes
from ..template import units
from ..tokens import ROOT, tokens
from .shared import LIBRARY_ICONS, ORDER_NAMES, orders, order_when

SKIN = ROOT
AREA = ROOT / "src/areas/settings"
ICONS = ROOT / "reference/assets/icons/ui/svg"
HOWS = ("skin", "kodi", "page", "kodi_page", "dropped")
PAGES = ("hub", "general", "appearance", "theme", "custom_theme", "video_playback", "subtitle_styling", "manage_libraries", "keyboard_shortcuts", "player_buttons", "advanced")
WINDOWS = {"hub": "settings", "general": 1160, "appearance": 1161, "theme": 1162, "custom_theme": 1169, "video_playback": 1163, "subtitle_styling": 1164,
           "manage_libraries": 1165, "keyboard_shortcuts": 1166, "player_buttons": 1170, "advanced": 1167}


STRING_BLOCKS = ((31421, 179), (31612, 168))  # the free runs of the skin's string numbers: (first, how many)


def string_number(number):
    for first, count in STRING_BLOCKS:
        if number < count:
            return first + number
        number -= count
    raise ValueError("the settings have more texts than free string numbers")
TRANSLATIONS = AREA / "languages.json"
SHEET = 1168
FIRST_CONTROL = settingmap.SECTION_FIRST["manage_libraries"]
LIST = 5000
FALLBACK_ORDER = {"subtitle_font": [1, 99]}
FONTS = {"lm_set_head": ("labelLarge", 1, {"drawn": "Bold"}), "lm_set_title": ("titleLarge", 1, {"drawn": "Bold"})}
NAMES = {}

ROW, GAP, HEAD_SPACE, HEAD_LINE, HEAD_GAP, SLIDER = 56, 2, 14, 20, 8, 110
LEFT, WIDTH, TOP = 492, 760, 58
PAD_ICON, PAD_TITLE, PAD_RIGHT = 16, 54, 20
PAGE_WIDTH = {"manage_libraries": 640}
PANE_LEFT, PANE_WIDTH, PANE_TOP, PROFILE_HEIGHT, PANE = 88, 380, 58, 68, 5100
PANE_ROW = ROW + GAP
OUTER, INNER = 20, 5  # corner radius at the edge of a group and between its rows
PARENT = {"hub": "general", "theme": "appearance", "custom_theme": "appearance", "subtitle_styling": "video_playback"}
PAGE_TOP = {"manage_libraries": 74, "keyboard_shortcuts": 94, "custom_theme": 74, "player_buttons": 74}
CUSTOM_GAP, SWATCH, SWATCH_RING = 16, 30, 34
KEY_ROW, KEY_PILL, RESET = 62, 28, 199
BACK, BACK_SHIFT = 9980, 52

CAPTIONS = translations.read(AREA / "captions.json", AREA / "captions.overrides.json")
OWN = CAPTIONS["OWN"]
MODE_NOTES = {key: tuple(notes[str(i)] for i in range(3)) for key, notes in CAPTIONS["MODE_NOTES"].items()}
LIBRARIES = tuple((key, CAPTIONS["LIBRARIES"][key]) for key in ("movies", "series", "music", "radio", "cartoons"))
PLAY_IMMEDIATELY = CAPTIONS["PLAY_IMMEDIATELY"]
DENSITY_WORD = CAPTIONS["DENSITY_WORD"]
SHORTCUTS = (("play_pause", "Enter, Space"), ("volume_up", "+"), ("volume_down", "-"), ("seek_forward", "Right"), ("seek_backward", "Left"),
             ("chapter_next", "Up"), ("chapter_previous", "Down"), ("mute_toggle", "F8"), ("subtitle_toggle", "T"), ("subtitle_track_next", "L"), ("audio_track_next", "Ctrl + A"),
             ("speed_increase", "Alt + Right"), ("speed_decrease", "Alt + Left"))
VOLUME_ARROWS = "String.IsEqual(Skin.String(player_arrows),volume)"
CHAPTER_ARROWS = "String.IsEqual(Skin.String(player_arrows),chapters)"
CHOSEN_KEYS = {"play_pause": ("Skin.HasSetting(ok_menu)", "Space"), "volume_up": (VOLUME_ARROWS, "+, Up"), "volume_down": (VOLUME_ARROWS, "-, Down")}
KEY_SHOWN = {"chapter_next": CHAPTER_ARROWS, "chapter_previous": CHAPTER_ARROWS}
# (key, caption, icon, action, condition for showing the row; empty = always)
ADVANCED = (
    ("playersettings", CAPTIONS["ADVANCED"]["playersettings"], "play-circle", "ActivateWindow(playersettings)", ""),
    ("mediasettings", CAPTIONS["ADVANCED"]["mediasettings"], "video-library", "ActivateWindow(mediasettings)", ""),
    ("pvrsettings", CAPTIONS["ADVANCED"]["pvrsettings"], "live-tv", "ActivateWindow(pvrsettings)", ""),
    ("servicesettings", CAPTIONS["ADVANCED"]["servicesettings"], "sync", "ActivateWindow(servicesettings)", ""),
    ("interfacesettings", CAPTIONS["ADVANCED"]["interfacesettings"], "dashboard", "ActivateWindow(interfacesettings)", ""),
    ("systemsettings", CAPTIONS["ADVANCED"]["systemsettings"], "computer", "ActivateWindow(systemsettings)", ""),
    ("coreelec", CAPTIONS["ADVANCED"]["coreelec"], "coreelec", "RunAddon(service.coreelec.settings)", "System.AddonIsEnabled(service.coreelec.settings)"),
    ("gamesettings", CAPTIONS["ADVANCED"]["gamesettings"], "apps", "ActivateWindow(gamesettings)", ""),
    ("addonbrowser", CAPTIONS["ADVANCED"]["addonbrowser"], "category", "ActivateWindow(addonbrowser)", ""),
    ("profiles", CAPTIONS["ADVANCED"]["profiles"], "group", "ActivateWindow(profiles)", ""),
    ("systeminfo", CAPTIONS["ADVANCED"]["systeminfo"], "info", "ActivateWindow(systeminfo)", ""),
    ("eventlog", CAPTIONS["ADVANCED"]["eventlog"], "description", "ActivateWindow(eventlog)", ""),
    ("skinsettings", CAPTIONS["ADVANCED"]["skinsettings"], "tune", "ActivateWindow(skinsettings)", ""),
)


FROM = "SetProperty(lm.menu.from,$INFO[System.CurrentControlID],home)"


def own(name):
    return OWN[name] if name in OWN else palette.WORDS[name]


@cache
def setting_labels():
    catalog = json.loads(TRANSLATIONS.read_text(encoding="utf-8"))
    labels = {(row["en"], row["ru"]): row for row in catalog.values()}
    translations.merge(catalog, json.loads((AREA / "languages.overrides.json").read_text(encoding="utf-8")))
    return labels


def localized(node):
    """The same tree where every text of the original in English and Russian also has the words of every other language."""
    if isinstance(node, list):
        return [localized(one) for one in node]
    if not isinstance(node, dict):
        return node
    out = {key: localized(value) for key, value in node.items()}
    if isinstance(node.get("en"), str) and isinstance(node.get("ru"), str):
        said_in = setting_labels().get((node["en"], node["ru"]))
        if said_in:
            out |= {code: said_in[code] for code in languages.CODES}
    return out


@cache
def reference():
    return localized(json.loads((ROOT / "reference/settings.json").read_text()))


@cache
def mapping():
    return localized(json.loads((AREA / "mapping.json").read_text()))


@cache
def entries():
    mapped, others = mapping()["entries"], mapping()["other_reasons"]
    out = {}
    for index, row in enumerate(reference()["settings"]):
        name = row["id"]
        base = dict(row) | {"index": index}
        if name in mapped:
            out[name] = base | mapped[name]
        else:
            out[name] = base | {"how": "dropped", "why": others[name]}
        if out[name]["how"] == "dropped" and not out[name].get("why"):
            out[name]["why"] = "no counterpart"
    return out


def shown(item):
    return item["how"] != "dropped" and not item.get("hide")


def order_of(item):
    return item.get("order") or FALLBACK_ORDER.get(item["id"]) or [99, 99]


def spoken(value):
    return value if isinstance(value, dict) else {code: value for code in languages.CODES}


def said(text):
    """The part of a text dictionary that holds the words, one per language."""
    return {code: text[code] for code in languages.CODES}


def options(item):
    """The choices of a row in every language, the key of the original and what it is in Kodi or the skin."""
    if item["id"] == "language":
        names = {languages.slug(code): name for code, name in CAPTIONS["NATIVE_NAMES"].items()}
        return [{"value": key, **spoken(names[key])} for key in item["values"]]
    if item["kind"] == "colour":
        return [{"value": swatch["value"], **said(swatch)} for swatch in mapping()["swatches"]]
    out = []
    for option in item["options"]:
        if option["value"] not in item["values"]:
            continue
        piece = {"value": option["value"], **said(option["label"])}
        if option.get("description"):
            piece["detail"] = option["description"]
        out.append(piece)
    return out


def page_of(item):
    return item["page"]




def synthetic(page):
    if page == "general":
        return [{"id": "station_songs", "shape": "text", "page": "general", "order": [9, 1], "title": own("station_songs"), "description": own("station_songs_note"),
                 "icon": "folder", "click": "LexMedia(library_folders,radio)", "synthetic": True},
                {"id": "cache_art", "shape": "switch", "page": "general", "order": [9, 2], "title": own("cache_art"),
                 "icon": "video-library", "state": "Skin.HasSetting(cache_art)", "click": "Skin.ToggleSetting(cache_art)", "synthetic": True}]
    if page == "hub":
        return [{"id": "advanced", "shape": "page", "page": "hub", "order": [7, 99], "title": own("advanced"), "description": own("advanced_note"),
                 "icon": "advanced", "opens": "advanced", "sectionTitle": own("advanced"), "how": "page", "synthetic": True},
                {"id": "player_buttons", "shape": "page", "page": "hub", "order": [5, 2], "title": own("player_buttons"), "icon": "gamepad",
                 "opens": "player_buttons", "how": "page", "synthetic": True}]
    if page == "player_buttons":
        return [{"id": "own_keys", "shape": "switch", "page": "player_buttons", "order": [1, 0], "title": own("own_keys"), "description": own("own_keys_note"),
                 "icon": "gamepad", "state": "!Skin.HasSetting(no_own_keys)", "click": "Skin.ToggleSetting(no_own_keys)", "synthetic": True},
                {"id": "ok_menu", "shape": "switch", "page": "player_buttons", "order": [1, 2], "title": own("ok_menu"), "description": own("ok_menu_note"),
                 "icon": "tune", "state": "Skin.HasSetting(ok_menu)", "click": "LexMedia(keys_changed,ok_menu)", "synthetic": True}]
    if page == "video_playback":
        return [{"id": "next_episode", "shape": "switch", "page": "video_playback", "order": [7, 1.5], "title": own("next_episode"), "description": own("next_episode_note"),
                 "icon": "queue-play-next", "late": True, "state": "!Skin.HasSetting(no_next_episode)", "click": "Skin.ToggleSetting(no_next_episode)", "synthetic": True}]
    if page == "appearance":
        return [{"id": "quick_jumps", "shape": "switch", "page": "appearance", "order": [1, 3.5], "title": own("quick_jumps"), "description": own("quick_jumps_note"),
                 "icon": "speed", "late": True, "state": "!Skin.HasSetting(no_quick_jumps)", "click": "Skin.ToggleSetting(no_quick_jumps)", "synthetic": True},
                {"id": "menu_libraries", "shape": "switch", "page": "appearance", "order": [1, 3.6], "title": own("menu_libraries"), "description": own("menu_libraries_note"),
                 "icon": "video-library", "late": True, "state": "!Skin.HasSetting(no_menu_libraries)", "click": "Skin.ToggleSetting(no_menu_libraries)", "synthetic": True},
                {"id": "menu_favourites", "shape": "switch", "page": "appearance", "order": [1, 3.7], "title": own("menu_favourites"), "description": own("menu_favourites_note"),
                 "icon": "star", "late": True, "state": "Skin.HasSetting(menu_favourites)", "click": "Skin.ToggleSetting(menu_favourites)", "synthetic": True},
                {"id": "menu_live_tv", "shape": "switch", "page": "appearance", "order": [1, 3.8], "title": own("menu_live_tv"), "description": own("menu_live_tv_note"),
                 "icon": "live_tv", "late": True, "state": "!Skin.HasSetting(no_menu_live_tv)", "click": "Skin.ToggleSetting(no_menu_live_tv)", "synthetic": True}]
    return []


def group_title(rows):
    return next((row.get("sectionTitle") for row in rows if row.get("sectionTitle")), None)


def kind_of(item):
    how = item["how"]
    if how in ("page", "kodi_page"):
        return "page"
    kind = item["kind"]
    return {"bool": "switch", "choice": "choice", "colour": "choice", "number": "number", "text": "text", "slider": "slider"}[kind]


def rows_for(page):
    if page == "theme":
        return theme_rows()
    if page == "custom_theme":
        return custom_rows()
    if page == "manage_libraries":
        return [{"id": f"library_{key}", "title": title, "shape": "switch", "section": 1,
                 "state": f"!Skin.HasSetting(hide_{key})", "click": f"LexMedia(library_folders,{key})", "icon": "video-library", "library_icon": LIBRARY_ICONS[key]}
                for key, title in LIBRARIES]
    if page == "keyboard_shortcuts":
        labels = {row["action"]: row["label"] for row in reference()["keyboardShortcuts"]}
        return [{"id": f"key_{action}", "title": labels[action], "shape": "key", "section": 1, "keys": keys, "action": action}
                | ({"visible": KEY_SHOWN[action], "click": "noop"} if action in KEY_SHOWN else {"click": f"LexMedia(rebind,{action})"})
                for action, keys in SHORTCUTS]
    if page == "advanced":
        return [{"id": f"advanced_{key}", "title": title, "shape": "page", "section": 1, "heading": own("kodi"),
                 "click": click, "icon": icon} | ({"visible": visible} if visible else {}) for key, title, icon, click, visible in ADVANCED]
    rows = [item | {"shape": kind_of(item)} for item in entries().values() if item["page"] == page and shown(item)]
    rows += synthetic(page)
    for row in rows:
        row["section"] = order_of(row)[0]
    rows.sort(key=lambda row: (order_of(row), row.get("index", 999)))
    return rows


def theme_rows():
    out = []
    palettes = tokens()["themes"]["palettes"]
    for theme in reference()["themes"]:
        value = theme["value"]
        if value == "custom":
            out.append({"id": "theme_custom", "title": own("custom_title"), "description": own("custom_note"), "shape": "page", "section": 3, "icon": "palette",
                        "gap": CUSTOM_GAP, "click": f"ActivateWindow({WINDOWS['custom_theme']})"})
            continue
        group = own("built_in") if theme["group"] == "built in" else own("presets")
        colours = palettes.get(value, {"background": "FFFFFFFF", "accent": "FF000000"})
        out.append({"id": f"theme_{value}", "title": theme["label"], "shape": "theme", "section": 1 if theme["group"] == "built in" else 2,
                    "heading": group, "theme": value, "back": colours["background"], "dot": colours["accent"], "half": value == "system",
                    "state": f"String.IsEqual(Skin.String(k_theme),{value})",
                    "click": f"LexMedia(theme,{value})"})
    return out


def custom_rows():
    rows = [{"id": f"custom_{role}", "title": palette.ROLE_NAMES[role], "shape": "colour", "section": 1, "role": role,
             "click": f"LexMedia(custom_choose,{role})"} for role in palette.SIX]
    rows.append({"id": "custom_theme", "title": own("start_from"), "shape": "page", "section": 2, "icon": "palette", "click": "LexMedia(custom_start)"})
    rows.append({"id": "custom_contrast", "title": own("contrast"), "shape": "contrast", "section": 2, "click": ""})
    return rows


def text_key(text):
    return tuple(text[code] for code in languages.CODES)


@cache
def texts():
    """Assign one number to each distinct set of translations in page order."""
    found = {}

    def add(text):
        found.setdefault(text_key(text), (len(found), said(text)))

    for page in PAGES:
        add(page_title(page))
        for row in page_rows_raw(page):
            add(row["title"])
            for key in ("description", "heading", "sectionTitle"):
                if row.get(key):
                    add(row[key])
            for option in options(row) if row.get("how") in ("skin", "kodi") and row.get("kind") in ("choice", "colour") else []:
                add(spoken(option))
            for end in row.get("endLabels", []):
                add(end)
    add(own("unit_s"))
    add(own("unit_min"))
    add(own("usual"))
    add(own("not_created"))
    add(own("low_contrast"))
    add(own("switch_profile"))
    add(own("reset"))
    add(own("top"))
    add(own("bottom"))
    for notes in MODE_NOTES.values():
        for note in notes:
            add(note)
    add(DENSITY_WORD)
    add(PLAY_IMMEDIATELY)
    for theme in reference()["themes"]:
        add(own("custom") if theme["value"] == "custom" else theme["label"])
    return found


def strings():
    """{number: text in every language} of the settings texts, which the skin's language files hold."""
    return {string_number(number): text for number, text in texts().values()}


def spoken_option(option):
    return said(option)


def text_variable(text):
    return f"LMT_{texts()[text_key(text)][0]}"


def page_title(page):
    if page == "hub":
        return own("settings_title")
    if page == "theme":
        return own("theme")
    if page == "custom_theme":
        return own("custom_title")
    if page == "advanced":
        return own("advanced")
    if page == "keyboard_shortcuts":
        return own("shortcuts")
    if page == "player_buttons":
        return own("player_buttons")
    if page == "manage_libraries":
        return entries()["manage_libraries"]["title"]
    return entries()[{"video_playback": "playback"}.get(page, page)]["title"]


@cache
def page_rows_raw(page):
    return rows_for(page)


def heading_of(row):
    return row.get("heading") or row.get("sectionTitle")


def library_rows(digits):
    by_key = {row["id"]: row for row in page_rows_raw("manage_libraries")}
    rows = []
    for place, key in enumerate(order_names(digits), 1):
        rows.append(by_key[f"library_{key}"] | {"key": key, "place": place, "right": 301 if place == 1 else 200 + place,
                                                "stop": 400 + place})
    return rows


def library_page_rows(digits):
    """The four libraries in their order with Cartoons right after Movies; each row's switch is a stop of its own."""
    rows = page_rows("manage_libraries", digits)
    cartoons = {row["id"]: row for row in page_rows_raw("manage_libraries")}["library_cartoons"] | {
        "key": "cartoons", "place": 5, "right": "noop", "stop": 405, "control": 105, "width": PAGE_WIDTH["manage_libraries"]}
    rows.insert(next(number for number, row in enumerate(rows) if row["key"] == "movies") + 1, cartoons)
    return rows


def order_names(digits):
    return [ORDER_NAMES[digit] for digit in digits]


def page_rows(page, digits="1342"):
    """Every row of a page in its order, with its control id and the neighbours the remote moves to."""
    rows = [dict(row) for row in (library_rows(digits) if page == "manage_libraries" else page_rows_raw(page))]
    first = settingmap.SECTION_FIRST.get(page, FIRST_CONTROL)
    ids = iter(range(first, first + len(rows)))
    for row in rows:
        row["width"] = PAGE_WIDTH.get(page, WIDTH)
        if not row.get("late"):
            row["control"] = next(ids)
    for row in rows:
        if row.get("late"):
            row["control"] = next(ids)
    return rows


def key_of(item):
    return item["name"] if item["how"] == "skin" else "k_" + item["setting"].replace(".", "_") if item["how"] == "kodi" else ""


def state_name(item):
    return item["name"] if item["how"] == "skin" else "k_" + item["id"]


def on_state(item):
    if item["how"] == "skin":
        return f"!Skin.HasSetting({item['name']})" if item.get("invert") else f"Skin.HasSetting({item['name']})"
    return f"!String.IsEmpty(Skin.String(k_{item['id']}))"


def choice_state(item, option):
    if item["how"] == "kodi":
        return f"String.IsEqual(Skin.String(k_{item['id']}),{option['value']})"
    skin = item["values"][option["value"]]
    if item.get("as_bool"):
        return f"Skin.HasSetting({item['name']})" if skin else f"!Skin.HasSetting({item['name']})"
    return f"String.IsEmpty(Skin.String({item['name']}))" if skin == "" else f"String.IsEqual(Skin.String({item['name']}),{skin})"


def click_of(item):
    if item["how"] == "kodi_page":
        return f"ActivateWindow({item['opens']})"
    if item["how"] == "page":
        target = WINDOWS[item["opens"]]
        return f"ActivateWindow({target})"
    kind = item["kind"]
    if kind == "bool":
        return f"Skin.ToggleSetting({item['name']})" if item["how"] == "skin" else f"LexMedia(toggle,{item['id']})"
    if kind in ("choice", "colour"):
        return f"LexMedia(choice,{item['id']})"
    if kind == "number":
        return f"LexMedia(number,{item['id']})"
    if kind == "text":
        return f"LexMedia(text,{item['id']})"
    return ""


def icon_name(name):
    mapped = mapping()["icons"].get(name, name.replace("_", "-"))
    return "Set" + "".join(part.capitalize() for part in mapped.split("-"))


def icon_file(name):
    return mapping()["icons"].get(name, name.replace("_", "-"))


def icons_used():
    names = {"arrow-drop-down", "chevron-right", "check", "keyboard-arrow-down", "keyboard-arrow-up", "person"}
    for page in PAGES:
        for row in page_rows_raw(page):
            if row.get("icon"):
                names.add(icon_file(row["icon"]))
    return sorted(names)


def icon_source(file):
    """The reference's Material icon, or one of the skin's own icons when the reference has none."""
    stock = ICONS / f"{file}.svg"
    return stock if stock.exists() else AREA / "icons" / f"{file}.svg"


def icon_paths():
    out = {}
    for file in icons_used():
        out["Set" + "".join(part.capitalize() for part in file.split("-"))] = re.search(r' d="([^"]+)"', icon_source(file).read_text())[1]
    return out


def icon_ref(row):
    if row.get("library_icon"):
        return row["library_icon"]
    return icon_name(row["icon"]) if row.get("icon") else ""


def value_variables():
    out = []
    for page in PAGES:
        for row in page_rows_raw(page):
            if row.get("shape") == "key":
                action = row["action"]
                others = [code for code in languages.CODES if code != "en"]
                chosen = "".join(f'\t\t<value condition="$EXP[{languages.expression_name(code)}] + !String.IsEmpty(Skin.String(key_{action}_{languages.slug(code)}))">'
                                 f'$INFO[Skin.String(key_{action}_{languages.slug(code)})]</value>\n' for code in others)
                usual = "".join(f'\t\t<value condition="$EXP[{languages.expression_name(code)}]">{escape(shortcuts.translated(row["keys"], code))}</value>\n' for code in others)
                if action in CHOSEN_KEYS:
                    when, keys = CHOSEN_KEYS[action]
                    usual = ("".join(f'\t\t<value condition="$EXP[{languages.expression_name(code)}] + {escape(when)}">{escape(shortcuts.translated(keys, code))}</value>\n'
                                     for code in others)
                             + f'\t\t<value condition="{escape(when)}">{escape(keys)}</value>\n' + usual)
                out.append(f'\t<variable name="LMK_{action}">\n{chosen}'
                           f'\t\t<value condition="!String.IsEmpty(Skin.String(key_{action}))">$INFO[Skin.String(key_{action})]</value>\n'
                           f'{usual}\t\t<value>{escape(row["keys"])}</value>\n\t</variable>\n')
                continue
            if row.get("id") == "station_songs":
                out.append(f'\t<variable name="LMV_station_songs">\n\t\t<value condition="!String.IsEmpty(Window(home).Property(lm.folders.radio))">$INFO[Window(home).Property(lm.folders.radio)] · $LOCALIZE[31227]</value>\n'
                           f'\t\t<value condition="!String.IsEmpty(Skin.String(station_songs))">1 · $LOCALIZE[31227]</value>\n'
                           f'\t\t<value>$VAR[{text_variable(own("usual"))}]</value>\n\t</variable>\n')
                continue
            if row.get("how") not in ("skin", "kodi"):
                continue
            kind = row["kind"]
            if kind in ("choice", "colour"):
                values = []
                for option in options(row):
                    values.append((choice_state(row, option) if kind == "choice" else f"String.IsEqual(Skin.String(k_{row['id']}),{option['value']})",
                                   f"$VAR[{text_variable(spoken_option(option))}]"))
                default = values[0][1] if kind == "choice" and row["how"] == "kodi" else ""
                values += [(f"String.IsEqual(Skin.String(k_{row['id']}),{key})", word) for key, word in row.get("labels", {}).items()]
                body = "".join(f'\t\t<value condition="{escape(cond)}">{escape(text)}</value>\n' for cond, text in values)
                if default:
                    body += f"\t\t<value>{escape(default)}</value>\n"
                out.append(f'\t<variable name="LMV_{row["id"]}">\n{body}\t</variable>\n')
            elif kind == "text":
                out.append(f'\t<variable name="LMV_{row["id"]}">\n\t\t<value condition="!String.IsEmpty(Skin.String({row["name"]}))">$INFO[Skin.String({row["name"]})]</value>\n'
                           f'\t\t<value>$VAR[{text_variable(own("usual"))}]</value>\n\t</variable>\n')
            elif kind in ("number", "slider"):
                source = f"Skin.String({row['name']})" if row["how"] == "skin" else f"Skin.String(k_{row['id']})"
                unit = f" $VAR[{text_variable(own('unit_min' if row['unit'] == 'min' else 'unit_s'))}]" if row.get("unit") else ""
                fallback = str(row["min"]) if kind == "slider" else f"{row['default']}{unit}" if row.get("default") is not None and row["how"] == "skin" else ""
                ends = "".join(f'\t\t<value condition="String.IsEqual({source},{at})">$VAR[{text_variable(own(word))}]</value>\n'
                               for at, word in ((0, "top"), (100, "bottom"))) if row["id"] == "subtitle_position" else ""
                unit = "%" if row["id"] == "subtitle_position" else unit
                out.append(f'\t<variable name="LMV_{row["id"]}">\n{ends}\t\t<value condition="!String.IsEmpty({source})">$INFO[{source}]{unit}</value>\n'
                           + (f"\t\t<value>{fallback}</value>\n" if fallback else "") + "\t</variable>\n")
    out[:] = [immediate_variable(text) for text in out]
    for page in PAGES:
        for row in page_rows(page):
            if row.get("enabled"):
                out.append(dim_variable("LMI", row, f"$VAR[LM_SetInk_{row['control']}]"))
                out.append(dim_variable("LMM", row, f"$VAR[LM_SetMuted_{row['control']}]"))
    return "".join(out) + appearance_variables() + mode_note_variables() + pane_variables()


def pane_control(number):
    return PANE + 1 + number


def pane_variables():
    """Ink, muted ink and switch knob of every section button, the dimmed ones faint: Plezy shows a row whose setting is off dimmed and inert."""
    out = []
    for number, row in enumerate(pane_rows()):
        control = pane_control(number)
        if row.get("opens"):
            out.append(f'<variable name="LM_Section_{control}"><value condition="{selected(row["opens"])}">lm_accentRest</value><value>lm_surface</value></variable>\n')
        off = f'\t\t<value condition="!{escape(bracket(row["enabled"]))}">lm_textFaint</value>\n' if row.get("enabled") else ""
        out.append(f'\t<variable name="LM_SetInk_{control}">\n{off}\t\t<value condition="Control.HasFocus({control})">$VAR[LM_FocusInk]</value>\n\t\t<value>lm_text</value>\n\t</variable>\n'
                   f'\t<variable name="LM_SetMuted_{control}">\n{off}\t\t<value condition="Control.HasFocus({control}) + $EXP[lm_pointer]">lm_textMuted</value>\n'
                   f'\t\t<value condition="Control.HasFocus({control})">lm_onFocusMuted</value>\n\t\t<value>lm_textMuted</value>\n\t</variable>\n'
                   f'\t<variable name="LM_SetKnob_{control}">\n\t\t<value condition="Control.HasFocus({control}) + ![$EXP[lm_pointer]]">lm_focusFill</value>\n'
                   f'\t\t<value>lm_background</value>\n\t</variable>\n')
    return "".join(out)


def mode_note_variables():
    out = []
    for name, notes in MODE_NOTES.items():
        item = entries()[name]
        cases = [(choice_state(item, {"value": key}), note) for key, note in zip(("OFF", "BUTTON", "AUTO"), notes)]
        body = "".join(f'\t\t<value condition="{escape(cond)}">$VAR[{text_variable(note)}]</value>\n' for cond, note in cases[:1] + cases[2:])
        out.append(f'\t<variable name="LM_Note_{name}">\n{body}\t\t<value>$VAR[{text_variable(notes[1])}]</value>\n\t</variable>\n')
    return "".join(out)


def immediate_variable(text):
    if 'name="LMV_play_next_countdown"' not in text:
        return text
    now = f'\t\t<value condition="String.IsEqual(Skin.String(next_countdown),0)">$VAR[{text_variable(PLAY_IMMEDIATELY)}]</value>\n'
    return text.replace("\t\t<value condition", now + "\t\t<value condition", 1)


def dim_variable(prefix, row, normal):
    return (f'\t<variable name="{prefix}_{row["id"]}">\n\t\t<value condition="!{escape(bracket(row["enabled"]))}">lm_textFaint</value>\n'
            f'\t\t<value>{normal}</value>\n\t</variable>\n')


def appearance_variables():
    themes = [theme for theme in reference()["themes"]]
    themes = [theme | {"label": own("custom")} if theme["value"] == "custom" else theme for theme in themes]
    names = "".join(f'\t\t<value condition="String.IsEqual(Skin.String(k_theme),{theme["value"]})">$VAR[{text_variable(theme["label"])}]</value>\n' for theme in themes)
    names += f'\t\t<value>$VAR[{text_variable(next(theme for theme in themes if theme["value"] == "oled")["label"])}]</value>\n'
    density = "".join(f'\t\t<value condition="String.IsEqual(Skin.String(density),{step})">{step}</value>\n' for step in range(2, 6)) + "\t\t<value>1</value>\n"
    state = f'\t<variable name="LM_CustomState">\n\t\t<value condition="!Skin.HasSetting(custom_made)">$VAR[{text_variable(own("not_created"))}]</value>\n\t\t<value></value>\n\t</variable>\n'
    return (f'\t<variable name="LM_AppearanceTheme">\n{names}\t</variable>\n{state}\t<variable name="LM_AppearanceDensity">\n{density}\t</variable>\n'
            f'\t<variable name="LM_AppearanceLine">\n\t\t<value>$VAR[LM_AppearanceTheme] · $VAR[{text_variable(DENSITY_WORD)}] $VAR[LM_AppearanceDensity]/5</value>\n\t</variable>\n')


def setting_variables():
    out = []
    for number, _ in texts().values():
        out.append(f'\t<variable name="LMT_{number}">\n\t\t<value>$LOCALIZE[{string_number(number)}]</value>\n\t</variable>\n')
    return "".join(out) + value_variables()


def row_height(row):
    if row["shape"] == "slider":
        return SLIDER
    if row["shape"] == "key":
        return KEY_ROW
    return ROW + 6 if row.get("description") else ROW


def corner(position):
    return {"only": "only", "first": "first", "last": "last", "mid": "mid"}[position]


def positions(rows):
    out, group = [], []
    for number, row in enumerate(rows):
        previous = rows[number - 1]["section"] if number else None
        if previous != row["section"] and group:
            out.extend(group_positions(group))
            group = []
        group.append(row)
    return out + group_positions(group)


def group_positions(group):
    if len(group) == 1:
        return ["only"]
    return ["first"] + ["mid"] * (len(group) - 2) + ["last"]


def last_when(rows, number):
    """When a row ends its group although others follow: all of those can hide. Empty when it never does."""
    after = []
    for row in rows[number + 1:]:
        if row["section"] != rows[number]["section"]:
            break
        if not row.get("visible"):
            return ""
        after.append(f"![{row['visible']}]")
    return " + ".join(after)


class Canvas:
    def __init__(self, canvas):
        self.canvas = canvas

    def u(self, dp):
        return units(dp, self.canvas)

    def tex(self, name):
        return f"lexmedia/{self.canvas}/{name}.png"


WRAP = "<wrapmultiline>true</wrapmultiline>\n"


def label(c, x, y, width, height, font, colour, text, align="left", extra="", ident=""):
    named = f' id="{ident}"' if ident else ""
    return (f'<control type="label"{named}>\n<left>{c.u(x)}</left>\n<top>{c.u(y)}</top>\n<width>{c.u(width)}</width>\n<height>{c.u(height)}</height>\n'
            f'<aligny>center</aligny>\n<align>{align}</align>\n<font>{font}</font>\n<textcolor>{colour}</textcolor>\n<label>{text}</label>\n{extra}</control>\n')


def image(c, x, y, width, height, texture, colour, visible="", border=0):
    edge = f' border="{c.u(border)}"' if border else ""
    shown_when = f"<visible>{escape(visible)}</visible>\n" if visible else ""
    return (f'<control type="image">\n<left>{c.u(x)}</left>\n<top>{c.u(y)}</top>\n<width>{c.u(width)}</width>\n<height>{c.u(height)}</height>\n'
            f'<texture{edge} colordiffuse="{colour}">{texture}</texture>\n{shown_when}</control>\n')


def notch(c, x, y, width, edge, visible="", ident=""):
    """Background over the two corners at the top or bottom edge of a row: rounds them like the outside of a group, whatever its shape is."""
    named = f' id="{ident}"' if ident else ""
    shown_when = f"<visible>{escape(visible)}</visible>\n" if visible else ""
    return (f'<control type="image"{named}>\n<left>{c.u(x)}</left>\n<top>{c.u(y)}</top>\n<width>{c.u(width)}</width>\n<height>{c.u(OUTER)}</height>\n'
            f'<texture border="{c.u(OUTER)},0,{c.u(OUTER)},0" colordiffuse="lm_background">{c.tex("st_notch_" + edge)}</texture>\n{shown_when}</control>\n')


def slider_navigation(row, control):
    """Left and Right step the value at once; at an end they do nothing, and never leave to the side menu."""
    name, low, high = row["name"], int(row["min"]), int(row["max"])

    def at(step):
        same = f"String.IsEqual(Skin.String({name}),{step})"
        return f"{same} | String.IsEmpty(Skin.String({name}))" if step == low else same

    out = []
    for direction, move, end in (("onleft", -1, low), ("onright", 1, high)):
        for step in range(low, high + 1):
            target = step + move
            if target < low or target > high:
                out.append(f'<{direction} condition="{at(step)}">noop</{direction}>\n')
            else:
                out.append(f'<{direction} condition="{at(step)}">Skin.SetString({name},{target})</{direction}>\n')
        # Kodi checks every condition of a press before it runs the first action, so this one asks for the value before the step.
        moves = f"!{bracket(at(end))}"
        out += [f'<{direction} condition="{moves}">ReloadSkin()</{direction}>\n', f'<{direction} condition="{moves}">SetFocus({control})</{direction}>\n']
    return "".join(out)


def ways(tag, rows, number, step, end):
    """The way Up or Down leads: the nearest row that is there, so a row that can hide is passed over."""
    out, at = [], number + step
    alternatives = []
    while 0 <= at < len(rows):
        other = rows[at]
        if other.get("visible"):
            out.append(f'<{tag} condition="{escape(other["visible"])}">{other["control"]}</{tag}>\n')
            alternatives.append(other["visible"])
        else:
            out.append(f'<{tag}>{other["control"]}</{tag}>\n')
            return "".join(out)
        at += step
    if tag == "ondown" and end == "noop":
        when = " + ".join(f"![{condition}]" for condition in alternatives)
        out.append(f'<include content="LM_DownToMiniPlayer"><param name="when">{escape(when)}</param></include>\n'
                   if when else '<include content="LM_DownToMiniPlayer"/>\n')
    return "".join(out) + f"<{tag}>{end}</{tag}>\n"


def group_when(row):
    if not row.get("visible"):
        return ""
    # Only mapped settings can depend on values the helper is still syncing.
    if "how" in row:
        return f"<visible>[{escape(row['visible'])}] | String.IsEmpty(Window(home).Property(lm.synced))</visible>\n"
    return f"<visible>{escape(row['visible'])}</visible>\n"


def row_xml(c, row, number, rows, position):
    control, height, wide = row["control"], row_height(row), row["width"]
    up = ways("onup", rows, number, -1, row.get("up", "noop"))
    down = ways("ondown", rows, number, 1, "noop")
    ink, muted = f"$VAR[LM_SetInk_{control}]", f"$VAR[LM_SetMuted_{control}]"
    if row.get("enabled"):
        ink, muted = f"$VAR[LMI_{row['id']}]", f"$VAR[LMM_{row['id']}]"
    shown_when = f"<visible>{escape(row['visible'])}</visible>\n" if row.get("visible") else ""
    enabled = f"<enable>{escape(row['enabled'])}</enable>\n" if row.get("enabled") else ""
    out = [f'<control type="group">\n<width>{c.u(wide)}</width>\n<height>{c.u(height)}</height>\n{group_when(row)}']
    right = row.get("stop", row.get("right", "noop"))
    onleft = f"{row['leave']}<onright>{right}</onright>\n"
    click = row.get("click") or (click_of(row) if "how" in row else "")
    kind = row["shape"]
    if kind == "slider":
        onleft = slider_navigation(row, control)
        click = ""
    out.append(f'<control type="button" id="{control}">\n<width>{c.u(wide)}</width>\n<height>{c.u(height)}</height>\n'
               f'<texturefocus border="{c.u(20)}" colordiffuse="$VAR[LM_SetFill]">{c.tex("st_row_" + position)}</texturefocus>\n'
               f'<texturenofocus border="{c.u(20)}" colordiffuse="lm_surface">{c.tex("st_row_" + position)}</texturenofocus>\n<label/>\n'
               f"{shown_when}{enabled}{up}{down}{onleft}{row['enter']}"
               + (f"<onclick>{escape(click)}</onclick>\n" if click else "")
               + (f"<onclick>{escape(row['then'])}</onclick>\n" if row.get("then") and click else "") + "</control>\n")
    ends_group = last_when(rows, number)
    if ends_group:
        out.append(notch(c, 0, height - OUTER, wide, "bottom", ends_group))
    top = 0 if kind != "slider" else 0
    if row.get("icon") and kind not in ("theme", "key"):
        out.append(image(c, PAD_ICON, (ROW - 22) / 2 if kind != "slider" else 17, 22, 22, f"lexmedia/icons/{icon_ref(row)}.png", muted))
    if kind == "colour":
        out.append(label(c, 16, 0, 500, ROW, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]"))
        out.append(label(c, wide - 340, 0, 250, ROW, "lm_title", muted, f"$INFO[Skin.String(custom_{row['role']}_hex)]", "right"))
        out.append(image(c, wide - 16 - SWATCH_RING, (ROW - SWATCH_RING) / 2, SWATCH_RING, SWATCH_RING, "lexmedia/circle.png", muted))
        out.append(image(c, wide - 16 - SWATCH_RING + (SWATCH_RING - SWATCH) / 2, (ROW - SWATCH) / 2, SWATCH, SWATCH, "lexmedia/circle.png", f"$INFO[Skin.String(custom_{row['role']})]"))
    elif kind == "contrast":
        out.append(label(c, 16, 0, 500, ROW, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]"))
        out.append(label(c, wide - 136, 0, 120, ROW, "lm_title", muted, "$INFO[Skin.String(custom_contrast)]", "right"))
        out.append(label(c, wide - 136 - 330, 0, 320, ROW, "lm_title", "lm_error", f"$VAR[{text_variable(own('low_contrast'))}]", "right", extra="<visible>Skin.HasSetting(custom_low)</visible>\n"))
    elif kind == "theme":
        if row.get("half"):
            out.append(image(c, 14, 7, 42, 42, "lexmedia/circle.png", "FFFFFFFF"))
            out.append(image(c, 14, 7, 42, 42, "lexmedia/circle_half.png", "FF000000"))
        else:
            out.append(image(c, 14, 7, 42, 42, "lexmedia/circle.png", row["back"]))
            out.append(image(c, 14 + 14, 7 + 14, 14, 14, "lexmedia/circle.png", row["dot"]))
        out.append(label(c, 78, 0, 700, ROW, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]"))
        out.append(image(c, wide - 52, 17, 22, 22, "lexmedia/icons/SetCheck.png", ink, visible=row["state"]))
    elif kind == "key":
        out.append(label(c, 16, (KEY_ROW - 24) / 2, 540, 24, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]"))
    else:
        title_top, title_height = (9, 22) if row.get("description") else (0, ROW)
        if kind == "slider":
            title_top, title_height = 0, ROW
        beside = kind in ("choice", "number", "text", "slider") or row["id"] in ("theme", "theme_custom")
        title_width = wide - PAD_TITLE - 340 - 8 if beside else min(640, wide - PAD_TITLE - 90)
        if row.get("library_icon"):
            title_width = wide - PAD_TITLE - 202
        wrapped = "" if row.get("description") else WRAP
        out.append(label(c, PAD_TITLE, title_top, title_width, title_height, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]", extra=wrapped))
        if row.get("description"):
            line = "$VAR[LM_AppearanceLine]" if row["id"] == "appearance" else f"$VAR[LM_Note_{row['id']}]" if row["id"] in MODE_NOTES else f"$VAR[{text_variable(row['description'])}]"
            out.append(label(c, PAD_TITLE, 34, title_width if beside else min(780, wide - PAD_TITLE - 90), 20, "lm_caption", muted, line, ident=2000 + control))
    if kind == "choice":
        out.append(label(c, wide - 340, 0, 290, ROW, "lm_title", muted, f"$VAR[LMV_{row['id']}]", "right", ident=3000 + control))
        out.append(image(c, wide - 40, 17, 22, 22, "lexmedia/icons/SetArrowDropDown.png", ink))
    elif kind in ("number", "text"):
        out.append(label(c, wide - 340, 0, 290, ROW, "lm_title", muted, f"$VAR[LMV_{row['id']}]", "right", ident=3000 + control))
        out.append(image(c, wide - 40, 17, 22, 22, "lexmedia/icons/SetChevronRight.png", ink))
    elif kind == "page":
        if row["id"] == "theme":
            out.append(label(c, wide - 340, 0, 290, ROW, "lm_title", muted, "$VAR[LM_AppearanceTheme]", "right", ident=3000 + control))
        if row["id"] == "theme_custom":
            out.append(label(c, wide - 340, 0, 290, ROW, "lm_title", muted, "$VAR[LM_CustomState]", "right", ident=3000 + control))
        out.append(image(c, wide - 40, 17, 22, 22, "lexmedia/icons/SetChevronRight.png", ink))
    elif kind == "key":
        out.append(f'<control type="grouplist">\n<left>0</left>\n<top>{c.u((KEY_ROW - KEY_PILL) / 2)}</top>\n<width>{c.u(wide - 12)}</width>\n'
                   f'<height>{c.u(KEY_PILL)}</height>\n<align>right</align>\n<orientation>horizontal</orientation>\n<itemgap>0</itemgap>\n'
                   f'<control type="button" id="{300 + control}">\n<width min="{c.u(28)}" max="{c.u(320)}">auto</width>\n<height>{c.u(KEY_PILL)}</height>\n'
                   f'<textoffsetx>{c.u(10)}</textoffsetx>\n<align>center</align>\n<aligny>center</aligny>\n<font>lm_caption</font>\n'
                   f'<textcolor>$VAR[LM_SetMuted_{control}]</textcolor>\n<disabledcolor>$VAR[LM_SetMuted_{control}]</disabledcolor>\n<enable>false</enable>\n'
                   f'<texturefocus border="{c.u(8)}" colordiffuse="lm_outline">{c.tex("st_pill")}</texturefocus>\n'
                   f'<texturenofocus border="{c.u(8)}" colordiffuse="lm_outline">{c.tex("st_pill")}</texturenofocus>\n'
                   f'<label>$VAR[LMK_{row["action"]}]</label>\n</control>\n</control>\n')
    elif kind == "switch":
        state = row["state"] if "state" in row else on_state(row)
        if row.get("library_icon"):
            out.append(image(c, wide - 192, 17, 22, 22, "lexmedia/icons/SetFolder.png", muted))
            out.append(label(c, wide - 162, 0, 48, ROW, "lm_title", muted, f"$INFO[Window(home).Property(lm.folders.{row['key']})]"))
            out.append(image(c, wide - 108, 17, 22, 22, "lexmedia/icons/SetChevronRight.png", ink))
        if row.get("stop"):
            out.append(image(c, wide - 52 - 16 - 4, (ROW - 32) / 2 - 4, 60, 40, c.tex("st_track"), "$VAR[LM_FocusFill]", visible=f"Control.HasFocus({row['stop']})", border=16))
        out.append(image(c, wide - 52 - 16, (ROW + (6 if row.get("description") else 0) - 32) / 2, 52, 32, c.tex("st_track"), ink, visible=state))
        out.append(image(c, wide - 52 - 16, (ROW + (6 if row.get("description") else 0) - 32) / 2, 52, 32, c.tex("st_track_off"), muted, visible=f"!{bracket(state)}"))
        mid = (ROW + (6 if row.get("description") else 0) - 24) / 2
        out.append(image(c, wide - 52 - 16 + 24, mid, 24, 24, "lexmedia/circle.png", f"$VAR[LM_SetKnob_{control}]", visible=state))
        out.append(image(c, wide - 52 - 16 + 8, (ROW + (6 if row.get("description") else 0) - 16) / 2, 16, 16, "lexmedia/circle.png", muted, visible=f"!{bracket(state)}"))
    elif kind == "slider":
        out.append(label(c, wide - 320, 0, 300, ROW, "lm_title", muted, f"$VAR[LMV_{row['id']}]", "right"))
        out.append(slider_xml(c, row, ink, muted, control, wide))
    out.append("</control>\n")
    return "".join(out)


def bracket(state):
    return f"[{state}]"


def slider_xml(c, row, ink, muted, control, wide):
    low, high = int(row["min"]), int(row["max"])
    track_left, track_width = 16 + 8, wide - 32 - 16
    out = [image(c, track_left, 52, track_width, 16, c.tex("st_bar16"), "$VAR[LM_SetTrack]", border=8)]
    for step in range(low, high + 1):
        x = track_left + track_width * (step - low) / (high - low)
        out.append(image(c, x - 3, 57, 6, 6, "lexmedia/circle.png", muted))
    for step in range(low, high + 1):
        x = track_left + track_width * (step - low) / (high - low) - (3 if step > low else 0) - 2
        when = f"String.IsEqual(Skin.String({row['name']}),{step})" + (f" | String.IsEmpty(Skin.String({row['name']}))" if step == low else "")
        out.append(image(c, x, 41, 4, 44, "lexmedia/white.png", ink, visible=when))
    ends = row.get("endLabels", [])
    if ends:
        out.append(label(c, 16, 84, 300, 20, "lm_caption", muted, f"$VAR[{text_variable(ends[0])}]"))
        out.append(label(c, wide - 316, 84, 300, 20, "lm_caption", muted, f"$VAR[{text_variable(ends[1])}]", "right"))
    return "".join(out)


def profile_xml(c):
    ink, muted = "$VAR[LM_SetInk_100]", "$VAR[LM_SetMuted_100]"
    return (f'<control type="group">\n<left>{c.u(PANE_LEFT)}</left>\n<top>{c.u(PANE_TOP)}</top>\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(PROFILE_HEIGHT)}</height>\n'
            f'<control type="button" id="100">\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(PROFILE_HEIGHT)}</height>\n'
            f'<texturefocus border="{c.u(20)}" colordiffuse="$VAR[LM_SetFill]">{c.tex("st_row_only")}</texturefocus>\n'
            f'<texturenofocus border="{c.u(20)}" colordiffuse="lm_surface">{c.tex("st_row_only")}</texturenofocus>\n<label/>\n'
            f'<onup>noop</onup>\n<ondown>{PANE}</ondown>\n<onleft>{FROM}</onleft>\n<onleft>9000</onleft>\n<onright>noop</onright>\n<onclick>ActivateWindow(loginscreen)</onclick>\n</control>\n'
            + image(c, 16, 10, 48, 48, "lexmedia/circle.png", "FF4527A0") + image(c, 28, 22, 24, 24, "lexmedia/icons/SetPerson.png", "FFFFFFFF")
            + label(c, 80, 10, PANE_WIDTH - 96, 26, "lm_body", ink, "$INFO[System.ProfileName]")
            + label(c, 80, 36, PANE_WIDTH - 96, 22, "lm_caption", muted, f"$VAR[{text_variable(own('switch_profile'))}]")
            + "</control>\n")


def pane_rows():
    return page_rows("hub")


def section_control(page):
    page = PARENT.get(page, page)
    return next(pane_control(number) for number, row in enumerate(page_rows_raw("hub")) if row.get("opens") == page)


def back_target(page):
    return 9990 if page in PARENT and page != "hub" else section_control(page)


def up_one_level(page):
    return f"<onback>{back_target(page)}</onback>\n"


def leave_to_pane(page):
    return f"<onleft>SetFocus({section_control(page)})</onleft>\n{up_one_level(page)}"


def enter(page, control):
    """A control of a page that gets the focus opens its page and is where Right leads back to from the list of sections.

    A reload of the skin clears the properties of Home and then gives the focus back, so the page stays open then too."""
    return f"<onfocus>SetProperty(lm.settings.section,{page},home)</onfocus>\n<onfocus>SetProperty(lm.settings.row,{control},home)</onfocus>\n"


def selected(page):
    return f"String.IsEqual(Window(home).Property(lm.settings.section),{page})"


def pane_button_xml(c, row, number, steps, position):
    control = pane_control(number)
    resting = "lm_surface"
    ink, muted, knob = f"$VAR[LM_SetInk_{control}]", f"$VAR[LM_SetMuted_{control}]", f"$VAR[LM_SetKnob_{control}]"
    up = ways("onup", steps, number, -1, 100)
    down = ways("ondown", steps, number, 1, "noop")
    enabled = f"<enable>{escape(row['enabled'])}</enable>\n" if row.get("enabled") else ""
    if row.get("opens"):
        section = row["opens"]
        resting = f"$VAR[LM_Section_{control}]"
        right, first = "SetFocus($INFO[Window(home).Property(lm.settings.row)])", page_rows(section)[0]["control"]
        clicks = (f'<onfocus condition="!{selected(section)} | String.IsEmpty(Window(home).Property(lm.settings.row))">SetProperty(lm.settings.row,{first},home)</onfocus>\n'
                  f"<onfocus>SetProperty(lm.settings.section,{section},home)</onfocus>\n"
                  f"<onclick>{right}</onclick>\n")
    else:
        click = row.get("click") or click_of(row)
        right, clicks = "noop", f"<onclick>{escape(click)}</onclick>\n"
        if row.get("then"):
            clicks += f"<onclick>{escape(row['then'])}</onclick>\n"
    switch = row.get("shape") == "switch"
    out = [f'<control type="group">\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(PANE_ROW)}</height>\n',
           f'<control type="button" id="{control}">\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(ROW)}</height>\n'
           f'<texturefocus border="{c.u(20)}" colordiffuse="$VAR[LM_FocusFill]">{c.tex("st_row_" + position)}</texturefocus>\n'
           f'<texturenofocus border="{c.u(20)}" colordiffuse="{resting}">{c.tex("st_row_" + position)}</texturenofocus>\n<label/>\n'
           f'{enabled}{up}{down}<onleft>{FROM}</onleft>\n<onleft>9000</onleft>\n<onright>{right}</onright>\n{clicks}</control>\n',
           image(c, PAD_ICON, (ROW - 22) / 2, 22, 22, f"lexmedia/icons/{icon_ref(row)}.png", muted),
           label(c, PAD_TITLE, 0, PANE_WIDTH - PAD_TITLE - (84 if switch else 16), ROW, "lm_body", ink, f"$VAR[{text_variable(row['title'])}]", extra=WRAP)]
    if switch:
        state = row["state"] if "state" in row else on_state(row)
        left = PANE_WIDTH - 52 - 16
        out += [image(c, left, (ROW - 32) / 2, 52, 32, c.tex("st_track"), ink, visible=state),
                image(c, left, (ROW - 32) / 2, 52, 32, c.tex("st_track_off"), muted, visible=f"!{bracket(state)}"),
                image(c, left + 24, (ROW - 24) / 2, 24, 24, "lexmedia/circle.png", knob, visible=state),
                image(c, left + 8, (ROW - 16) / 2, 16, 16, "lexmedia/circle.png", muted, visible=f"!{bracket(state)}")]
    out.append("</control>\n")
    return "".join(out)


def player_scroll(group, threshold):
    return (f'<include content="LM_PlayerScroll"><param name="when">'
            f'Integer.IsGreater(Container({group}).Position,{threshold})</param></include>\n')


def pane_xml(c):
    rows = pane_rows()
    top = PANE_TOP + PROFILE_HEIGHT + GAP
    steps = [{"control": pane_control(number), "visible": row.get("enabled")} for number, row in enumerate(rows)]
    body, place = [], positions(rows)
    for number, row in enumerate(rows):
        new_section = number and rows[number - 1]["section"] != row["section"]
        title = heading_of(row) if number == 0 or new_section else None
        if title:
            body.append(heading_xml(c, title, PANE_WIDTH))
        elif new_section:
            body.append(f'<control type="group">\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(HEAD_SPACE + 10)}</height>\n</control>\n')
        body.append(pane_button_xml(c, row, number, steps, place[number]))
    # Scrolled down, the profile tile covers the top of a row: the notch keeps what shows below the tile round.
    mask = image(c, PANE_LEFT, 0, PANE_WIDTH, top, "lexmedia/white.png", "lm_background") + notch(c, PANE_LEFT, top, PANE_WIDTH, "top")
    return (f'<control type="grouplist" id="{PANE}">\n{player_scroll(PANE, 8)}\n<left>{c.u(PANE_LEFT)}</left>\n<top>{c.u(top)}</top>\n<width>{c.u(PANE_WIDTH)}</width>\n<height>{c.u(720 - top)}</height>\n'
              f'<orientation>vertical</orientation>\n<itemgap>0</itemgap>\n<usecontrolcoords>true</usecontrolcoords>\n<scrolltime tween="cubic" easing="out">200</scrolltime>\n'
              f'<onleft>{FROM}</onleft>\n<onleft>9000</onleft>\n<onright>noop</onright>\n{"".join(body)}</control>\n{mask}' + profile_xml(c))


def heading_xml(c, text, wide=WIDTH):
    return (f'<control type="group">\n<width>{c.u(wide)}</width>\n<height>{c.u(HEAD_SPACE + HEAD_LINE + HEAD_GAP)}</height>\n'
            + label(c, 16, HEAD_SPACE, wide - 16, HEAD_LINE, "lm_set_head", "lm_textMuted", f"$VAR[{text_variable(text)}]") + "</control>\n")


def reset_xml(c, first):
    return (f'<control type="grouplist">\n<left>{c.u(LEFT + WIDTH - 150)}</left>\n<top>{c.u(12)}</top>\n<width>{c.u(150)}</width>\n<height>{c.u(48)}</height>\n'
            f'<align>right</align>\n<orientation>horizontal</orientation>\n<itemgap>0</itemgap>\n<onleft>{BACK}</onleft>\n<onright>noop</onright>\n'
            f'<control type="button" id="{RESET}">\n<width min="{c.u(64)}" max="{c.u(150)}">auto</width>\n<height>{c.u(48)}</height>\n'
            f'<textoffsetx>{c.u(14)}</textoffsetx>\n<align>center</align>\n<aligny>center</aligny>\n<font>lm_body</font>\n'
            f'<textcolor>$VAR[LM_SheetInk]</textcolor>\n<focusedcolor>$VAR[LM_SheetFillInk]</focusedcolor>\n'
            f'<texturefocus border="{c.u(24)}" colordiffuse="$VAR[LM_SheetFill]">lexmedia/{c.canvas}/pill48.png</texturefocus>\n'
            f'<texturenofocus border="{c.u(24)}" colordiffuse="$VAR[LM_SheetHigh]">lexmedia/{c.canvas}/pill48.png</texturenofocus>\n'
            f'<label>$VAR[{text_variable(own("reset"))}]</label>\n<onclick>LexMedia(keys_reset)</onclick>\n<onup>{BACK}</onup>\n<ondown>{first}</ondown>\n{up_one_level("keyboard_shortcuts")}</control>\n</control>\n')


def back_xml(c, sections):
    targets = []
    for page in sections:
        condition = selected(page)
        target = back_target(page)
        targets.append(f'<onleft condition="{condition}">{target}</onleft>\n<onback condition="{condition}">{target}</onback>\n'
                       f'<ondown condition="{condition}">{page_rows(page)[0]["control"]}</ondown>\n')
    return (f'<include content="LM_BackButton">\n<param name="left">{c.u(LEFT)}</param>\n<param name="top">{c.u(7)}</param>\n</include>\n'
            f'<control type="button" id="{BACK}">\n<left>{c.u(LEFT)}</left>\n<top>{c.u(7)}</top>\n<width>{c.u(40)}</width>\n<height>{c.u(40)}</height>\n'
            f'<texturefocus/>\n<texturenofocus/>\n<label/>\n<onup>noop</onup>\n{"".join(targets)}'
            f'<onright condition="{selected("keyboard_shortcuts")}">{RESET}</onright>\n<onright>noop</onright>\n<onclick>Action(Back)</onclick>\n</control>\n')


def detail_rows(c, page, wide):
    rows = page_rows(page)
    if page == "keyboard_shortcuts":
        rows[0]["up"] = RESET
    else:
        rows[0]["up"] = BACK
    leave = leave_to_pane(page)
    for row in rows:
        row["enter"], row["leave"] = enter(page, row["control"]), leave
    body, place = [], positions(rows)
    headed = False
    for number, row in enumerate(rows):
        title = heading_of(row) if number == 0 or rows[number - 1]["section"] != row["section"] else None
        if title:
            body.append(heading_xml(c, title))
            headed = True
        elif number and rows[number - 1]["section"] != row["section"]:
            body.append(f'<control type="group">\n<width>{c.u(wide)}</width>\n<height>{c.u(row.get("gap", HEAD_SPACE + 10))}</height>\n</control>\n')
        body.append(row_xml(c, row, number, rows, place[number]))
        body.append(f'<control type="group">\n<width>{c.u(wide)}</width>\n<height>{c.u(GAP)}</height>\n{group_when(row)}</control>\n')
    return "".join(body), headed


def detail_xml(c, page):
    wide = PAGE_WIDTH.get(page, WIDTH)
    if page == "manage_libraries":
        headed = False
        body = [f'<include condition="{escape(order_when(digits))}">LM_Order_{digits}</include>\n' for digits in orders()]
        extra = "".join(f'<include condition="{escape(order_when(digits))}">LM_OrderCircles_{digits}</include>\n' for digits in orders())
        body = "".join(body)
    else:
        body, headed = detail_rows(c, page, wide)
        extra = ""
    group = settingmap.section_group(WINDOWS[page])
    top = PAGE_TOP.get(page) or (TOP if headed else 20)
    title = label(c, LEFT + BACK_SHIFT, 3, WIDTH - BACK_SHIFT, 48, "lm_section", "lm_text", f"$VAR[{text_variable(page_title(page))}]")
    if page == "keyboard_shortcuts":
        title += reset_xml(c, settingmap.SECTION_FIRST[page])
    mask = image(c, LEFT, 0, wide, top, "lexmedia/white.png", "lm_background")
    return (f'<control type="group">\n<visible>{selected(page)}</visible>\n'
            f'<control type="grouplist" id="{group}">\n{player_scroll(group, 16)}<left>{c.u(LEFT)}</left>\n<top>{c.u(top)}</top>\n<width>{c.u(wide)}</width>\n'
            f'<height>{c.u(720 - top)}</height>\n<orientation>vertical</orientation>\n<itemgap>0</itemgap>\n<usecontrolcoords>true</usecontrolcoords>\n'
            f'<scrolltime tween="cubic" easing="out">200</scrolltime>\n{leave_to_pane(page)}<onright>noop</onright>\n{body}</control>\n{extra}{mask}{title}</control>\n')


def section_includes(canvas):
    c = Canvas(canvas)
    return "".join(f'<include name="LM_Settings_{row["opens"]}">{detail_xml(c, row["opens"])}</include>\n'
                   for row in pane_rows() if row.get("opens"))


def page_window(page, canvas):
    c = Canvas(canvas)
    initial = "general" if page == "hub" else page
    nested = page in PARENT and page != "hub"
    sections = [row["opens"] for row in pane_rows() if row.get("opens")]
    if nested:
        sections.append(page)
    first = pane_control(0) if page == "hub" else page_rows(initial)[0]["control"]
    window_id = WINDOWS[page]
    head = f'<window type="window" id="{window_id}">\n' if isinstance(window_id, int) else "<window>\n"
    sync = "<onload>ClearProperty(lm.synced,home)</onload>\n<onload>LexMedia(sync)</onload>\n"
    if page != "hub":
        entering = (f"!String.IsEqual(Window(home).Property(lm.settings.page),{window_id}) | "
                    "!String.IsEmpty(Window(home).Property(lm.settings.reopen))")
        if nested:
            entering += f" | {selected(PARENT[page])}"
        sync += f'<onload condition="{entering}">SetProperty(lm.settings.section,{initial},home)</onload>\n'
    else:
        sync += '<onload condition="String.IsEmpty(Window(home).Property(lm.settings.section))">SetProperty(lm.settings.section,general,home)</onload>\n'
    sync += "<onload>ClearProperty(lm.settings.page,home)</onload>\n" if page == "hub" else f"<onload>SetProperty(lm.settings.page,{window_id},home)</onload>\n"
    if page != "hub":
        sync += f'<onload condition="!String.IsEmpty(Window(home).Property(lm.settings.reopen))">SetFocus({section_control(page)})</onload>\n'
    if page == "hub":
        sync += ('<onload condition="String.IsEqual(Window(home).Property(lm.settings.return),theme)">SetFocus(5102)</onload>\n'
                 f'<onload condition="String.IsEqual(Window(home).Property(lm.settings.return),theme)">SetFocus({settingmap.SECTION_FIRST["appearance"]})</onload>\n'
                 '<onload>ClearProperty(lm.settings.return,home)</onload>\n')
    sync += "<onload>ClearProperty(lm.settings.reopen,home)</onload>\n"
    details = ""
    for section in sections:
        details += detail_xml(c, section) if section == page else f'<include>LM_Settings_{section}</include>\n'
    details += back_xml(c, sections)
    back = ""
    if nested:
        sync += f'<onload condition="{selected(page)}">SetFocus({first})</onload>\n'
        back = (f'<control type="button" id="9990">\n<left>{c.u(-1300)}</left>\n<width>1</width>\n<height>1</height>\n<texturefocus/>\n<texturenofocus/>\n<label/>\n'
                '<onup>noop</onup>\n<ondown>noop</ondown>\n<onleft>noop</onleft>\n<onright>noop</onright>\n'
                f'<onfocus>SetFocus({first})</onfocus>\n'
                f'<onfocus>SetProperty(lm.settings.section,{PARENT[page]},home)</onfocus>\n'
                f'<onfocus condition="Window.Previous(settings)">SetProperty(lm.settings.return,{page},home)</onfocus>\n'
                f'<onfocus condition="Window.Previous(settings)">Action(PreviousMenu)</onfocus>\n'
                f'<onfocus condition="!Window.Previous(settings)">ReplaceWindow({WINDOWS[PARENT[page]]})</onfocus>\n</control>\n')
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n{head}<defaultcontrol>{first}</defaultcontrol>\n<backgroundcolor>lm_background</backgroundcolor>\n{sync}'
            f'<onunload>ClearProperty(lm.menu,home)</onunload>\n<onunload>ClearProperty(lm.settings.row,home)</onunload>\n<controls>\n'
            f'<control type="group" id="{LIST}">\n{pane_xml(c)}'
            f'<control type="group" id="{LIST + 1}">\n{details}</control>\n</control>\n'
            f'<include content="LM_SideMenu"><param name="content">{PANE}</param></include>\n{back}</controls>\n</window>\n')


def library_rows_xml(digits, canvas):
    c, rows = Canvas(canvas), library_page_rows(digits)
    rows[0]["up"] = BACK
    for row in rows:
        row["enter"], row["leave"] = enter("manage_libraries", row["control"]), leave_to_pane("manage_libraries")
    place = positions(rows)
    gap =f'<control type="group">\n<width>{c.u(PAGE_WIDTH["manage_libraries"])}</width>\n<height>{c.u(GAP)}</height>\n</control>\n'
    return "".join(row_xml(c, row, number, rows, place[number]) + gap for number, row in enumerate(rows))


def library_stops_xml(digits, canvas):
    c = Canvas(canvas)
    rows = library_page_rows(digits)
    wide = PAGE_WIDTH["manage_libraries"]
    out = [f'<control type="group">\n<visible>{escape(order_when(digits))}</visible>\n']
    for number, row in enumerate(rows):
        above = rows[number - 1]["stop"] if number else "noop"
        below = rows[number + 1]["stop"] if number + 1 < len(rows) else "noop"
        out.append(f'<control type="button" id="{row["stop"]}">\n<left>{c.u(LEFT + wide - 52 - 16)}</left>\n'
                   f'<top>{c.u(PAGE_TOP["manage_libraries"] + number * (ROW + GAP) + (ROW - 32) / 2)}</top>\n<width>{c.u(52)}</width>\n<height>{c.u(32)}</height>\n'
                   f'<texturefocus/>\n<texturenofocus/>\n<label/>\n<onleft>{row["control"]}</onleft>\n<onright>{row["right"]}</onright>\n'
                   f'<onup>{above}</onup>\n'
                   + ('<include content="LM_DownToMiniPlayer"/>\n' if below == "noop" else "")
                   + f'<ondown>{below}</ondown>\n<onclick>Skin.ToggleSetting(hide_{row["key"]})</onclick>\n{enter("manage_libraries", row["stop"])}{up_one_level("manage_libraries")}</control>\n')
    out.append("</control>\n")
    return "".join(out)


CIRCLE = 48
CIRCLE_LEFT = {"up": 1144, "down": 1204}


def circle_ways(way, place):
    """(left, right, up, down) of the circle of a way at a place, from 1 to 4."""
    row = FIRST_CONTROL + place - 1
    if way == "up":
        return row, 300 + place if place <= 3 else "noop", 200 + place - 1 if place >= 3 else "noop", 200 + place + 1 if place <= 3 else "noop"
    return 200 + place if place >= 2 else row, "noop", 300 + place - 1 if place >= 2 else "noop", 300 + place + 1 if place <= 2 else "noop"


def circle_xml(c, digits, place, way):
    ident = (200 if way == "up" else 300) + place
    below_movies = place > order_names(digits).index("movies") + 1
    left, top = CIRCLE_LEFT[way], PAGE_TOP["manage_libraries"] + (place - 1 + below_movies) * (ROW + GAP) + (ROW - CIRCLE) / 2
    icon = "SetKeyboardArrowUp" if way == "up" else "SetKeyboardArrowDown"
    faint = (way == "up" and place == 1) or (way == "down" and place == 4)
    out = []
    if faint:
        out.append(image(c, left, top, CIRCLE, CIRCLE, "lexmedia/circle.png", "lm_surfaceHigh"))
        out.append(image(c, left + 12, top + 12, 24, 24, f"lexmedia/icons/{icon}.png", "lm_text"))
        return (f'<control type="group">\n<animation effect="fade" start="38" end="38" time="0" condition="true">Conditional</animation>\n'
                + "".join(out) + "</control>\n")
    ways = circle_ways(way, place)
    name = order_names(digits)[place - 1]
    out.append(image(c, left, top, CIRCLE, CIRCLE, "lexmedia/circle.png", "lm_surfaceHigh", visible=f"!Control.HasFocus({ident})"))
    out.append(image(c, left, top, CIRCLE, CIRCLE, "lexmedia/circle.png", "$VAR[LM_FocusFill]", visible=f"Control.HasFocus({ident})"))
    out.append(image(c, left + 12, top + 12, 24, 24, f"lexmedia/icons/{icon}.png", "lm_text", visible=f"!Control.HasFocus({ident})"))
    out.append(image(c, left + 12, top + 12, 24, 24, f"lexmedia/icons/{icon}.png", "$VAR[LM_FocusInk]", visible=f"Control.HasFocus({ident})"))
    out.append(f'<control type="button" id="{ident}">\n<left>{c.u(left)}</left>\n<top>{c.u(top)}</top>\n<width>{c.u(CIRCLE)}</width>\n<height>{c.u(CIRCLE)}</height>\n'
               f'<texturefocus/>\n<texturenofocus/>\n<label/>\n<onleft>{400 + place if ways[0] == FIRST_CONTROL + place - 1 else ways[0]}</onleft>\n<onright>{ways[1]}</onright>\n<onup>{ways[2]}</onup>\n'
               + ('<include content="LM_DownToMiniPlayer"/>\n' if ways[3] == "noop" else "")
               + f'<ondown>{ways[3]}</ondown>\n<onclick>LexMedia(order_library,{name},{way})</onclick>\n{enter("manage_libraries", ident)}{up_one_level("manage_libraries")}</control>\n')
    return "".join(out)


def library_circles_xml(digits, canvas):
    c = Canvas(canvas)
    return "".join(circle_xml(c, digits, place, way) for place in range(1, 5) for way in ("up", "down"))


def sheet_window(canvas):
    return ""


def table():
    pages = {"hub": "first page", "general": "General", "appearance": "Appearance", "video_playback": "Video Playback",
             "subtitle_styling": "Subtitle Styling", "theme": "Theme", "account_preferences": "Account", "about": "About"}
    lines = ["# Settings: what happens to each of the 135 entries", "",
             "Generated by `uv run python -m builder.areas.settings` from `reference/settings.json` and `src/areas/settings/mapping.json`; a test keeps it current.", "",
             "The status `works` marks an implemented setting. A `table` entry stores a setting consumed by another area. "
             "The status `nearest` marks a Kodi equivalent, `stored` saves a value without a visible effect and `dropped` explains an omission.", "",
             "| entry | class | page | title | what happens | status | note |", "|---|---|---|---|---|---|---|"]
    for item in entries().values():
        lines.append(table_row(item, pages))
    return "\n".join(lines) + "\n"


def table_row(item, pages):
    how = item["how"]
    if how == "skin":
        kind = item["kind"]
        values = ", ".join(f"{key}={value or 'unset'}" for key, value in item["values"].items()) if kind == "choice" else ("set = on" if kind == "bool" and not item.get("invert") else "unset = on" if kind == "bool" else "number")
        what = f"skin setting `{item['name']}` ({values})"
        note = item.get("effect", "")
    elif how == "kodi":
        what = f"Kodi setting `{item['setting']}`"
        note = item.get("note", "") or item.get("effect", "")
    elif how == "kodi_page":
        what, note = f"opens Kodi's `{item['opens']}`", item.get("note", "")
    elif how == "page":
        what, note = f"opens page `{item.get('opens')}`", item.get("effect", "") or item.get("note", "")
    else:
        what, note = "dropped", item["why"]
    status = item.get("status", "dropped" if how == "dropped" else "works")
    title = item["title"]["en"] or "-"
    return f"| `{item['id']}` | {item['class'].split('/')[0]} | {item['page']} | {title} | {what} | {status} | {note.replace('|', '/')} |"


def script_entries():
    return {name: item for name, item in entries().items() if item["how"] in ("skin", "kodi") and shown(item)}


def script_map():
    out = {}
    for name, item in script_entries().items():
        piece = {key: item[key] for key in ("id", "how", "kind", "setting", "name", "values", "min", "max", "conv", "bit", "on", "off", "unit", "default", "invert", "reload", "as_bool", "keymap")
                 if key in item}
        out[name] = piece
    return json.dumps({"entries": out}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def script_choices():
    out = {}
    for name, item in script_entries().items():
        piece = {"title": spoken(item["title"])}
        if item["kind"] == "choice":
            piece["options"] = options(item)
        out[name] = piece
    return json.dumps({"entries": out, "swatches": mapping()["swatches"]}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def textures():
    half = shapes.rounded(168, 168, 84).copy()
    half[:, :84] = 0
    return {"circle_half": shapes.tinted(half)}


def row_shape(px, top_radius, bottom_radius):
    width, height = px(64), px(48)
    top, bottom = shapes.rounded(width, height, px(top_radius)), shapes.rounded(width, height, px(bottom_radius))
    out = np.zeros((height, width))
    out[:height // 2] = top[:height // 2]
    out[height // 2:] = bottom[height // 2:]
    return out


def canvas_textures(scale, px):
    put = {"st_row_only": row_shape(px, OUTER, OUTER), "st_row_first": row_shape(px, OUTER, INNER), "st_row_mid": row_shape(px, INNER, INNER),
           "st_row_last": row_shape(px, INNER, OUTER)}
    put["st_notch_top"], put["st_notch_bottom"] = 1 - put["st_row_only"][:px(OUTER)], 1 - put["st_row_only"][-px(OUTER):]
    track = shapes.rounded(px(52), px(32), px(16))
    inner = shapes.rounded(px(52) - 2 * px(2), px(32) - 2 * px(2), px(16) - px(2))
    ring = track.copy()
    ring[px(2):px(32) - px(2), px(2):px(52) - px(2)] -= inner
    put["st_track"], put["st_track_off"] = track, ring.clip(0, 1)
    pill = shapes.rounded(px(28) * 2, px(28), px(6))
    hollow = shapes.rounded(px(28) * 2 - 2 * px(1), px(28) - 2 * px(1), px(6) - px(1))
    ring_pill = pill.copy()
    ring_pill[px(1):px(28) - px(1), px(1):px(28) * 2 - px(1)] -= hollow
    put["st_pill"] = ring_pill.clip(0, 1)
    put["st_bar16"] = shapes.rounded(px(16) + 4, px(16), px(8))
    return put


def icons_json():
    return json.dumps(icon_paths(), indent=1, sort_keys=True) + "\n"


def files():
    return {AREA / "icons.json": icons_json(), ROOT / "SETTINGS.md": table(),
            ROOT / "script/resources/lib/lexmedia/settings_map.json": script_map(),
            ROOT / "script/resources/i18n/choices.json": script_choices()}


NAMES = {"section_includes": section_includes, "setting_variables": setting_variables, "page_window": page_window, "library_rows_xml": library_rows_xml,
         "library_circles_xml": library_circles_xml, "library_stops_xml": library_stops_xml}


def main():
    for path, text in files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)
    print(*files(), sep="\n")


if __name__ == "__main__":
    sys.exit(main())
