"""The settings pages, the side sheet and the numbers they are drawn with.

Pages are not written by hand: reference/settings.json (titles, order, options, both languages) plus src/areas/settings/mapping.json
(what each setting is here) give every window. `uv run python -m builder.areas.settings` writes the files that are kept in the tree
(SETTINGS.md, icons.json, the script's map and choice labels); a test fails when they are out of date.
"""
import json
import re
import sys
from functools import cache, partial
from html import escape
from pathlib import Path

import numpy as np
from lexmedia import home_places, languages, libraries, palette, settingmap, shortcuts, translations

from .. import shapes
from ..layout import MINI_HEIGHT, POWER_TOP
from ..fontmetrics import load
from ..template import units
from ..tokens import ROOT, tokens
from .library import paged_items
from .shared import ARROW, EMPTY_PART, PILL, PILL_ICON, SWITCH, Back, Head

SKIN = ROOT
AREA = ROOT / "src/areas/settings"
ICONS = ROOT / "reference/assets/icons/ui/svg"
HOWS = ("skin", "kodi", "page", "kodi_page", "dropped")
PAGES = ("hub", "general", "appearance", "theme", "custom_theme", "video_playback", "subtitle_styling", "manage_libraries", "library_page", "library_form", "keyboard_shortcuts", "player_buttons", "advanced")
WINDOWS = {"hub": "settings", "general": 1160, "appearance": 1161, "video_playback": 1163, "manage_libraries": 1165, "keyboard_shortcuts": 1166,
           "player_buttons": 1170, "advanced": 1167}

OWN_KEYS = "Skin.HasSetting(own_keys)"
STRING_BLOCKS = ((31421, 179), (31612, 168))  # the free runs of the skin's string numbers: (first, how many)


def string_number(number):
    for first, count in STRING_BLOCKS:
        if number < count:
            return first + number
        number -= count
    raise ValueError("the settings have more texts than free string numbers")
TRANSLATIONS = AREA / "languages.json"
LIST = 5000
CATCHER, WAY_IN, WAY_UP = 5001, 5002, 5003
FALLBACK_ORDER = {"subtitle_font": [1, 99]}
FONTS = {"lm_set_head": ("labelLarge", 1, {"drawn": "Bold"}), "lm_set_title": ("titleLarge", 1, {"drawn": "Bold"})}

ROW, GAP, HEAD_SPACE, HEAD_LINE, HEAD_GAP = 56, 2, 14, 20, 8
SECTION_GAP = 24  # before a group without a title
LEFT, WIDTH, TOP = 88, 570, 58  # of a column; every one is 44.5 % as wide as the screen
SWITCH_LEFT = WIDTH - 16 - SWITCH[0]  # where the switch of a row stands
SIGN = 24  # the circle or the box of a choice
SIGN_LEFT = WIDTH - 16 - SIGN
ROUND, ROUND_GAP = 48, 12  # a round button beside a row, and the room before it
STEP = WIDTH + 24  # how far the pages move when a level opens
PROFILE, PROFILE_HEIGHT, PANE = 100, 68, 5100
OUTER, INNER = 20, 5  # corner radius at the edge of a group and between its rows
SLIDE_MS = 200
SCROLL_MS = 180
GLIDE = f'time="{SLIDE_MS}" tween="sine" easing="inout"'  # the same backwards: both ways feel alike, and a movement that is turned round goes on from where it is
AT_ONCE = 'time="0"'
MOTIONS = ((GLIDE, "![$EXP[lm_reduced]]"), (AT_ONCE, "$EXP[lm_reduced]"))
TITLE, TITLE_ICON, TITLE_THEME = 16, 54, 78  # where the name of a row begins: alone, after an icon, after the colours of a theme
SWATCH, SWATCH_RING = 30, 34
MENU_ROWS, RESET = 185, 199

CAPTIONS = translations.read(AREA / "captions.json", AREA / "captions.overrides.json")
OWN = CAPTIONS["OWN"]
HELP = CAPTIONS["HELP"]
SHORT_TITLES = {"pick_language": "language_short", "pick_display_switch_delay": "delay_display", "pick_play_next_countdown": "delay", "pick_auto_skip_delay": "delay"}  # {list of values: its text in HELP}
UNDER = {"pick_sub_ass_override": "under_ass", "pick_skip_intro_mode": "under_intro", "pick_skip_credits_mode": "under_credits"}  # below a list
DESCRIBED = ("play_next_countdown", "rewind_on_resume", "display_switch_delay", "auto_skip_delay")  # the description of these stands below their list
VALUE_HELP = {("skip_intro_mode", "AUTO"): "intro_auto", ("skip_credits_mode", "AUTO"): "credits_auto"}  # beside a value
SHORTCUTS = (("play_pause", "Enter, Space"), ("volume_up", "+"), ("volume_down", "-"), ("seek_forward", "Right"), ("seek_backward", "Left"),
             ("chapter_next", "Up"), ("chapter_previous", "Down"), ("mute_toggle", "F8"), ("subtitle_toggle", "T"), ("subtitle_track_next", "L"), ("audio_track_next", "Ctrl + A"),
             ("speed_increase", "Alt + Right"), ("speed_decrease", "Alt + Left"))
OK_MENU = f"Skin.HasSetting(ok_menu) | [!{OWN_KEYS} + !Skin.HasSetting(ok_pause)]"  # nothing chosen: as the keys in use have it
VOLUME_ARROWS = "String.IsEqual(Skin.String(player_arrows),volume)"
CHAPTER_ARROWS = f"String.IsEqual(Skin.String(player_arrows),chapters) | [String.IsEmpty(Skin.String(player_arrows)) + !{OWN_KEYS}]"
CHOSEN_KEYS = {"play_pause": (OK_MENU, "Space"), "volume_up": (VOLUME_ARROWS, "+, Up"), "volume_down": (VOLUME_ARROWS, "-, Down")}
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
    ("libreelec", CAPTIONS["ADVANCED"]["libreelec"], "settings", "RunAddon(service.libreelec.settings)", "System.AddonIsEnabled(service.libreelec.settings)"),
    ("gamesettings", CAPTIONS["ADVANCED"]["gamesettings"], "apps", "ActivateWindow(gamesettings)", ""),
    ("addonbrowser", CAPTIONS["ADVANCED"]["addonbrowser"], "category", "ActivateWindow(addonbrowser)", ""),
    ("profiles", CAPTIONS["ADVANCED"]["profiles"], "group", "ActivateWindow(profiles)", ""),
    ("systeminfo", CAPTIONS["ADVANCED"]["systeminfo"], "info", "ActivateWindow(systeminfo)", ""),
    ("eventlog", CAPTIONS["ADVANCED"]["eventlog"], "description", "ActivateWindow(eventlog)", ""),
    ("skinsettings", CAPTIONS["ADVANCED"]["skinsettings"], "tune", "ActivateWindow(skinsettings)", ""),
)


# A setting of Kodi that LexMedia begins with off, in the words that Kodi has for it.
PARENT_ITEMS = {"id": "parent_items", "label": "$LOCALIZE[13306]", "shape": "switch", "section": 2, "icon": "folder", "state": "System.GetBool(filelists.showparentdiritems)", "click": "LexMedia(parent_items)"}


def has_desktop():
    """Kodi has nothing behind it to be minimized to on a system whose own settings it offers."""
    return " + ".join(f"!{visible}" for key, _, _, _, visible in ADVANCED if key in ("coreelec", "libreelec"))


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
        out.append(piece)
    return out


def off_label():
    return next(said(option["label"]) for option in entries()["skip_intro_mode"]["options"] if option["value"] == "OFF")


def page_of(item):
    return item["page"]




def synthetic(page):
    if page == "general":
        return [{"id": "station_songs", "shape": "text", "page": "general", "order": [9, 1], "title": own("station_songs"),
                 "icon": "folder", "click": "LexMedia(library_folders,radio)", "synthetic": True},
                {"id": "cache_art", "shape": "switch", "page": "general", "order": [9, 2], "title": own("cache_art"),
                 "icon": "video-library", "state": "Skin.HasSetting(cache_art)", "click": "Skin.ToggleSetting(cache_art)", "synthetic": True}]
    if page == "hub":
        return [{"id": "advanced", "shape": "page", "page": "hub", "order": [7, 99], "title": own("advanced"),
                 "icon": "advanced", "opens": "advanced", "sectionTitle": own("advanced"), "how": "page", "synthetic": True},
                {"id": "player_buttons", "shape": "page", "page": "hub", "order": [5, 2], "title": own("player_buttons"), "icon": "gamepad",
                 "opens": "player_buttons", "how": "page", "synthetic": True}]
    if page == "player_buttons":
        return [{"id": "own_keys", "shape": "switch", "page": "player_buttons", "order": [1, 0], "title": own("own_keys"),
                 "icon": "gamepad", "state": OWN_KEYS, "click": "Skin.ToggleSetting(own_keys)", "synthetic": True},
                {"id": "ok_menu", "shape": "switch", "page": "player_buttons", "order": [1, 2], "title": own("ok_menu"),
                 "icon": "tune", "state": OK_MENU, "click": "LexMedia(keys_changed,ok_menu)", "synthetic": True}]
    if page == "video_playback":
        return [{"id": "next_episode", "shape": "switch", "page": "video_playback", "order": [7, 1.5], "title": own("next_episode"),
                 "icon": "queue-play-next", "state": "!Skin.HasSetting(no_next_episode)", "click": "Skin.ToggleSetting(no_next_episode)", "synthetic": True}]
    if page == "appearance":
        return [{"id": "theme_custom", "shape": "page", "page": "appearance", "order": [1, 1.5], "title": own("custom_title"), "icon": "palette", "opens": "custom_theme", "synthetic": True},
                {"id": "quick_jumps", "shape": "switch", "page": "appearance", "order": [4, 0], "title": own("quick_jumps"),
                 "sectionTitle": entries()["show_unwatched_count"]["sectionTitle"], "icon": "speed", "state": "!Skin.HasSetting(no_quick_jumps)", "click": "Skin.ToggleSetting(no_quick_jumps)", "synthetic": True},
                {"id": "clock", "shape": "switch", "page": "appearance", "order": [4, 0.3], "title": own("clock"), "icon": "schedule",
                 "state": "!Skin.HasSetting(no_clock)", "click": "Skin.ToggleSetting(no_clock)", "synthetic": True},
                {"id": "weather", "shape": "switch", "page": "appearance", "order": [4, 0.6], "title": own("weather"), "icon": "light-mode",
                 "state": "!Skin.HasSetting(no_weather)", "click": "Skin.ToggleSetting(no_weather)", "visible": "!String.IsEmpty(Weather.Plugin)", "synthetic": True}]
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
    if page.startswith("pick_"):
        return value_rows(page)
    if page == "manage_libraries":
        return library_rows()
    if page == "library_page":
        return library_page_rows()
    if page == "library_form":
        return library_form_rows()
    if page == "keyboard_shortcuts":
        labels = {row["action"]: row["label"] for row in reference()["keyboardShortcuts"]}
        return [{"id": f"key_{action}", "title": labels[action], "shape": "key", "section": 1, "keys": keys, "action": action}
                | ({"visible": KEY_SHOWN[action], "click": "noop"} if action in KEY_SHOWN else {"click": f"LexMedia(rebind,{action})"})
                for action, keys in SHORTCUTS] + [{"id": "keys_reset", "title": HELP["reset_all"], "shape": "action", "section": 2, "control": RESET, "click": "LexMedia(keys_reset)"}]
    if page == "advanced":
        return [{"id": f"advanced_{key}", "title": title, "shape": "page", "section": 1, "heading": own("kodi"),
                 "click": click, "icon": icon} | ({"visible": visible} if visible else {}) for key, title, icon, click, visible in ADVANCED] + [PARENT_ITEMS]
    rows = [item | {"shape": kind_of(item)} for item in entries().values() if item["page"] == page and shown(item)]
    rows += synthetic(page)
    for row in rows:
        if row["shape"] in ("choice", "slider", "number"):
            row["opens"] = f"pick_{row['id']}"
        if row.get("kind") == "colour":
            row["dot"] = f"$INFO[Skin.String(k_{row['id']})]"
        row["section"] = order_of(row)[0]
        if row.get("how") == "kodi":
            present = f"String.IsEmpty(Window(home).Property(lm.absent.{row['id']}))"
            row["visible"] = f"[{row['visible']}] + {present}" if row.get("visible") else present
    rows.sort(key=lambda row: (order_of(row), row.get("index", 999)))
    return rows


def theme_rows():
    out = []
    for theme in reference()["themes"]:
        value = theme["value"]
        if value == "custom":
            continue
        built_in = theme["group"] == "built in"
        out.append({"id": f"theme_{value}", "title": theme["label"], "shape": "pick", "section": 1 if built_in else 2, "heading": own("built_in") if built_in else own("presets"),
                    "theme": value, "state": f"String.IsEqual(Skin.String(k_theme),{value})", "click": [leave_mark("theme"), f"LexMedia(theme,{value})"]})
    out.append({"id": "theme_custom", "title": own("custom"), "shape": "pick", "section": 3, "theme": "custom",
                "visible": "Skin.HasSetting(custom_made) | String.IsEqual(Skin.String(k_theme),custom)",
                "state": "String.IsEqual(Skin.String(k_theme),custom)", "click": [leave_mark("theme"), "LexMedia(theme,custom)"]})
    return out


def custom_rows():
    rows = [{"id": f"custom_{role}", "title": palette.ROLE_NAMES[role], "shape": "colour", "section": 1, "role": role, "dot": f"$INFO[Skin.String(custom_{role})]",
             "opens": f"pick_custom_{role}"} for role in palette.SIX]
    rows.append({"id": "custom_theme", "title": own("start_from"), "shape": "page", "section": 2, "icon": "palette", "opens": "pick_custom_theme"})
    rows.append({"id": "custom_contrast", "title": own("contrast"), "shape": "contrast", "section": 2, "click": ""})
    return rows


@cache
def value_openers():
    """{list of values: the row that opens it}"""
    return {row["opens"]: row for page in PAGES for row in page_rows_raw(page) if row.get("opens", "").startswith("pick_")}


def value_rows(page):
    """The values of a setting, each with the condition under which it applies."""
    opener = value_openers()[page]
    if opener["shape"] == "colour" or opener.get("kind") == "colour":
        rows = colour_rows(page, opener)
    elif opener["id"] == "custom_theme":  # a start and not a value: nothing says later where the colours came from
        rows = [{"title": names, "theme": name, "click": [leave_mark(page), f"LexMedia(custom_from,{name})"]} for name, names in palette.THEME_NAMES.items()]
    elif opener["shape"] == "slider":
        low, high, name = int(opener["min"]), int(opener["max"]), opener["name"]
        tags = dict(zip((low, high), opener["endLabels"]))
        rows = [{"label": f"$NUMBER[{step}]", "state": f"String.IsEqual(Skin.String({name}),{step})" + (f" | String.IsEmpty(Skin.String({name}))" if step == low else ""),
                 "click": f"Skin.SetString({name},{step})"} | ({"tag": tags[step]} if step in tags else {}) for step in range(low, high + 1)]
    elif opener["shape"] == "number":
        rows = number_rows(opener)
    else:
        rows = [{"title": said(option), "state": value_state(opener, number, option), "click": set_value(page, opener, option["value"]), "help": VALUE_HELP.get((opener["id"], option["value"]))}
                for number, option in enumerate(options(opener))]
    return [{"id": f"{page}_{number}", "shape": "pick", "section": 1} | row for number, row in enumerate(rows)]


def value_state(item, number, option):
    """Until the helper has read the settings of Kodi, the first value counts as chosen, as in the row that opens the list."""
    return choice_state(item, option) + (f" | String.IsEmpty(Skin.String(k_{item['id']}))" if item["how"] == "kodi" and not number else "")


def set_value(page, item, value):
    if item["how"] == "skin" and not item.get("keymap") and not item.get("reload"):
        return choose(item, item["values"][value])
    return ([leave_mark(page)] if item["id"] == "language" or item.get("reload") else []) + [f"LexMedia(set,{item['id']},{value})"]


def text_below(page):
    """What stands below the rows of a list, empty for most of them."""
    opener = value_openers().get(page, {})
    return HELP[UNDER[page]] if page in UNDER else said(opener["description"]) if opener.get("id") in DESCRIBED else {}


def number_source(item):
    return f"Skin.String({item['name']})" if item["how"] == "skin" else f"Skin.String(k_{item['id']})"


def number_words(item):
    """The numbers that a list says with a word."""
    if item["id"] == "subtitle_position":
        return {0: own("top"), 100: own("bottom")}
    return {0: off_label()} if 0 in item.get("steps", ()) else {}


def unit_text(item):
    unit = item.get("unit")
    return f" {text_label(own(f'unit_{unit}'))}" if unit in ("s", "min") else unit or ""


def number_label(item, value):
    """A number with its unit or the word for it. On its own Kodi would take one for the number of a text."""
    words, unit = number_words(item), unit_text(item)
    return text_label(words[value]) if value in words else f"{value}{unit}" if unit else f"$NUMBER[{value}]"


def number_rows(item):
    """The steps of a number, and at the end the row for any other one, unless the steps are all there is."""
    source, usual = number_source(item), item.get("default") if item["how"] == "skin" else None  # a setting of the skin is empty until someone changes it
    states = [f"String.IsEqual({source},{step})" + (f" | String.IsEmpty({source})" if step == usual else "") for step in item["steps"]]
    rows = [{"label": number_label(item, step), "state": state, "click": choose(item, str(step)) if item["how"] == "skin" else f"LexMedia(set,{item['id']},{step})"}
            for step, state in zip(item["steps"], states)]
    if len(rows) > item["max"] - item["min"]:
        return rows
    return [*rows, other_row(HELP["own_number"], source, states, f"$VAR[LMV_{item['id']}]", f"LexMedia(number,{item['id']})")]


def other_row(title, source, states, value, click):
    """The last row of a list: asks for a value that the list does not have. While such a value applies, it is this row that shows it, with the check."""
    state = " + ".join([f"!String.IsEmpty({source})", *(f"![{state}]" for state in states)])
    return {"title": title, "state": state, "value": value, "value_when": state, "click": click}


def choose(item, value):
    if item.get("as_bool"):
        return f"Skin.SetBool({item['name']})" if value else f"Skin.Reset({item['name']})"
    return f"Skin.SetString({item['name']},{value})" if value else f"Skin.Reset({item['name']})"


def colour_rows(page, opener):
    """The colours of a list. One of the six of an own theme or one of a setting of Kodi."""
    role = opener.get("role")
    source = f"Skin.String(custom_{role})" if role else f"Skin.String(k_{opener['id']})"
    colours = mapping()["swatches"]
    states = [f"String.IsEqual({source},{swatch['value']})" for swatch in colours]
    mark = [leave_mark(page)] if role else []
    rows = [{"title": said(swatch), "state": state, "dot": swatch["value"], "tag": palette.display(swatch["value"]),
             "click": [*mark, f"LexMedia(custom_colour,{role},{swatch['value']})" if role else f"LexMedia(set,{opener['id']},{swatch['value']})"]} for swatch, state in zip(colours, states)]
    return [*rows, other_row(own("enter_code"), source, states, f"$INFO[{source[:-1]}_hex)]", [*mark, f"LexMedia(custom_code,{role})" if role else f"LexMedia(colour_code,{opener['id']})"])]


# --- the libraries. The helper writes a row for each of them, in the order of all, see library_list.tell. What moves is the order itself: a row belongs to its place.
# The page of a library and the form that makes one stand to the right of the list also while the focus is in them.

PAGE_UP, FORM_UP = 5462, 5463  # lead from there to the row that opened them
RIGHT = {"library_page": PAGE_UP, "library_form": FORM_UP}
IN_RIGHT = "String.IsEqual(Window(home).Property(lm.settings.1),manage_libraries)"
ARROWS_UP, ARROWS_DOWN = 5420, 5440  # the arrows of the first library
CHOSEN = "Window(home).Property(lm.settings.library)"  # the row whose library the page beside the list shows
OPENER = "lm.settings.opener"  # the control that leads to the form
OF_LIBRARY = "$VAR[LM_Chosen_id]"
HAS_ROOM = "String.IsEmpty(Window(home).Property(lm.libs.full))"
NOT_MADE = "String.IsEmpty(Window(home).Property(lm.form.slot))"
MADE_OF = {"genres": (135, "TheaterComedy"), "tags": (31297, "Label"), "folders": (31227, "Folder")}  # what an own library can be made of: its name and its icon


def of_library(place, field):
    return f"Window(home).Property(lm.libs.{place}.{field})"


def chosen(place):
    return f"String.IsEqual({CHOSEN},{libraries.ROW + place})"


def stands_open(place):
    """Whether the page or the form of a row of the list stands beside it while the list has not the focus. The pointer alone leaves the level at that of the list.
    None: "Add library", until the first tick makes one."""
    inside = f"!String.IsEqual({AT},0) + [String.IsEqual({AT},2) | !ControlGroup({list_of('manage_libraries')}).HasFocus]"
    form = "String.IsEqual(Window(home).Property(lm.settings.2),library_form)"
    if place is None:
        return f"{inside} + {form} + {NOT_MADE}"
    return f"{inside} + [[!{form} + {chosen(place)}] | [{form} + !{NOT_MADE} + String.IsEqual(Window(home).Property(lm.form.slot),{of_library(place, 'id')})]]"


def chosen_expressions():
    """lm_chosen_BY: what the library on the page beside the list is made of. lm_chosen_hidden: whether it is hidden."""
    out = ""
    for name, when in (*((by, f"String.IsEqual(%s,{by})") for by in (*MADE_OF, "built_in")), ("hidden", "!String.IsEmpty(%s)")):
        places = " | ".join(f"[{chosen(place)} + {when % of_library(place, 'hidden' if name == 'hidden' else 'by')}]" for place in range(libraries.VISIBLE))
        out += f'\t<expression name="lm_chosen_{name}">{places}</expression>\n'
    return out


def chosen_variables():
    return "".join(variable_xml(f"LM_Chosen_{field}", [(chosen(place), f"$INFO[{of_library(place, field)}]") for place in range(libraries.VISIBLE)]) for field in ("id", "name", "holds"))


def form_opens(opener, *slot):
    """OK on a row that leads to the form. The helper writes it first and then gives it the focus, unless another key or click has said its own way meanwhile."""
    return [f"SetProperty({OPENER},{opener},home)", way_to(libraries.TO_FORM), f"SetFocus({libraries.WAITS})", f"LexMedia({','.join(('library_open', *slot))})"]


def library_page_rows():
    """Of an own library, and what a built-in one has of it. kept: only the group around a row hides with it, for Kodi refuses the focus to a control that was hidden in
    the last picture, and a click on another library leads to a row that was."""
    is_own, holds = " | ".join(f"$EXP[lm_chosen_{by}]" for by in MADE_OF), "$VAR[LM_Chosen_holds]"
    rows = [{"id": "own_name", "label": "$LOCALIZE[31986]", "icon": "edit", "shape": "text", "value": "$VAR[LM_Chosen_name]", "visible": is_own, "click": f"LexMedia(library_name,{OF_LIBRARY})"},
            *({"id": f"own_{by}", "label": f"$LOCALIZE[{words}]", "icon_picture": f"lexmedia/icons/{icon}.png", "shape": "choice", "value": holds, "visible": f"$EXP[lm_chosen_{by}]", "deeper": True}
              for by, (words, icon) in MADE_OF.items()),
            {"id": "folders", "label": "$LOCALIZE[31227]", "icon": "folder", "shape": "text", "value": holds, "visible": "$EXP[lm_chosen_built_in]", "click": f"LexMedia(library_folders,{OF_LIBRARY})"},
            {"id": "library_shown", "title": own("shown"), "icon": "visibility", "shape": "switch", "state": "![$EXP[lm_chosen_hidden]]", "click": f"LexMedia(library_shown,{OF_LIBRARY})"},
            {"id": "own_delete", "label": "$LOCALIZE[31983]", "icon": "delete", "shape": "action", "section": 2, "visible": is_own, "click": f"LexMedia(library_delete,{OF_LIBRARY})"}]
    return [{"section": 1, "room": 300, "kept": True} | row | ({"click": form_opens(control, OF_LIBRARY)} if row.get("deeper") else {}) for control, row in enumerate(rows, first_control("library_page"))]


def landing(place):
    """OK on a library: to the first row of its page."""
    by = of_library(place, "by")
    firsts = ((" | ".join(f"String.IsEqual({by},{one})" for one in MADE_OF), "own_name"), (f"String.IsEqual({by},built_in)", "folders"), (f"String.IsEmpty({by})", "library_shown"))
    return [f"SetProperty(lm.settings.library,{libraries.ROW + place},home)", way_to(2), *((when, f"SetFocus({control_of('library_page', row)})") for when, row in firsts)]


def library_form_rows():
    def choice(what, value, label, icon):
        return {"id": f"form_{value}", "label": f"$LOCALIZE[{label}]", "icon_picture": f"lexmedia/icons/{icon}.png", "shape": "radio", "enabled": NOT_MADE,
                "state": f"String.IsEqual(Window(home).Property(lm.form.{what}),{value})", "click": f"LexMedia(library_set,{what},{value})"}
    rows = [*({"section": 1, "heading": "$LOCALIZE[31984]"} | choice("kind", kind, home_places.NAMES[kind], libraries.ICONS[kind]) for kind in libraries.WITH_RULES),
            *({"section": 2, "heading": "$LOCALIZE[31985]"} | choice("by", by, *of) for by, of in MADE_OF.items())]
    return [*rows[:-1], rows[-1] | {"down": libraries.TICKS}]


def library_rows():
    rows = [{"id": f"library_{place + 1}", "place": place, "label": f"$INFO[{of_library(place, 'name')}]", "detail": f"$INFO[{of_library(place, 'detail')}]",
             "with_detail": f"!String.IsEmpty({of_library(place, 'detail')})", "muted": f"!String.IsEmpty({of_library(place, 'hidden')})", "icon_picture": f"$INFO[{of_library(place, 'icon')},lexmedia/icons/,.png]",
             "shape": "library", "section": 1, "opens": "library_page", "notes": landing(place)[:1]}
            | ({"visible": f"!String.IsEmpty({of_library(place, 'name')})"} if place >= len(libraries.KINDS) else {}) for place in range(libraries.VISIBLE)]
    rows.append({"id": "library_add", "label": "$LOCALIZE[31982]", "detail": "$LOCALIZE[31987]", "with_detail": f"!{HAS_ROOM}", "muted": f"!{HAS_ROOM}", "icon_picture": "lexmedia/icons/Add.png",
                 "shape": "library", "section": 2, "opens": "library_form", "enabled": HAS_ROOM, "notes": [f"SetProperty({OPENER},{libraries.ADD},home)", "LexMedia(library_form)"]})
    return rows + [{"id": name, "title": own(name), "shape": "switch", "section": 3, "heading": HELP["side_menu"], "icon": icon, "state": state, "click": f"LexMedia(in_menu,{entry})",
                    "control": MENU_ROWS + number} for number, (name, icon, state, entry) in enumerate((
                        ("menu_libraries", "video-library", "!Skin.HasSetting(no_menu_libraries)", "libraries"),
                        ("menu_favourites", "star", "Skin.HasSetting(menu_favourites)", "favourites"),
                        ("menu_live_tv", "live_tv", "!Skin.HasSetting(no_menu_live_tv)", "live_tv")))]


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
            if row.get("title"):
                add(row["title"])
            for key in ("heading", "sectionTitle"):
                if isinstance(row.get(key), dict):
                    add(row[key])
            for option in options(row) if row.get("how") in ("skin", "kodi") and row.get("kind") in ("choice", "colour") else []:
                add(spoken(option))
    add(own("unit_s"))
    add(own("unit_min"))
    add(own("usual"))
    add(own("enter_code"))
    for end in entries()["library_density"]["endLabels"]:
        add(end)
    add(own("low_contrast"))
    add(own("switch_profile"))
    add(own("top"))
    add(own("bottom"))
    for words in (*HELP.values(), *palette.THEME_NAMES.values(), *(said(swatch) for swatch in mapping()["swatches"])):
        add(words)
    for label in theme_labels().values():
        add(label)
    add(off_label())
    for name in DESCRIBED:
        add(said(entries()[name]["description"]))
    return found


def strings():
    """{number: text in every language} of the settings texts, which the skin's language files hold."""
    return {string_number(number): text for number, text in texts().values()}


def spoken_option(option):
    return said(option)


def text_label(text):
    """Not a variable: Kodi has room for 2499 of them, and every window counts its own."""
    return text if isinstance(text, str) else f"$LOCALIZE[{string_number(texts()[text_key(text)][0])}]"


def label_of(row):
    return row.get("label") or text_label(row["title"])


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
    if page == "manage_libraries" or page in RIGHT:
        return entries()["manage_libraries"]["title"]
    if page in SHORT_TITLES:
        return HELP[SHORT_TITLES[page]]
    if page.startswith("pick_"):
        return value_openers()[page]["title"]
    return entries()[{"video_playback": "playback"}.get(page, page)]["title"]


@cache
def page_rows_raw(page):
    return rows_for(page)


def heading_of(row):
    return row.get("heading") or row.get("sectionTitle")


def page_rows(page):
    """Every row of a page in its order, with its control id."""
    return [{"control": first_control(page) + number} | row for number, row in enumerate(page_rows_raw(page))]


def control_of(page, name):
    return next(row["control"] for row in page_rows(page) if row["id"] == name)


@cache
def first_control(page):
    if page == "hub":
        return PANE + 1
    if page in settingmap.SECTION_FIRST:
        return settingmap.SECTION_FIRST[page]
    if page == "library_page":
        return 6001
    if page == "library_form":
        return libraries.FORM
    lists = list(value_openers())
    return 6021 + sum(len(page_rows_raw(one)) for one in lists[:lists.index(page)])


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
    chosen = f"String.IsEmpty(Skin.String({item['name']}))" if skin == "" else f"String.IsEqual(Skin.String({item['name']}),{skin})"
    usual = item.get("usual", {}).get(option["value"])
    return f"{chosen} | [String.IsEmpty(Skin.String({item['name']})) + {usual}]" if usual else chosen


def click_of(item):
    if item["how"] == "kodi_page":
        return f"ActivateWindow({item['opens']})"
    kind = item["kind"]
    if kind == "bool":
        return f"Skin.ToggleSetting({item['name']})" if item["how"] == "skin" else f"LexMedia(toggle,{item['id']})"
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
    names = {"arrow-drop-down", "chevron-right", "check", "person"}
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


def picture_of(row):
    return row.get("icon_picture") or (f"lexmedia/icons/{icon_name(row['icon'])}.png" if row.get("icon") else "")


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
                    when = bracket(when)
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
                           f'\t\t<value>{text_label(own("usual"))}</value>\n\t</variable>\n')
                continue
            if row.get("how") not in ("skin", "kodi"):
                continue
            kind = row["kind"]
            if kind == "choice":
                values = [(choice_state(row, option), text_label(spoken_option(option))) for option in options(row)]
                default = ""
                if row["how"] == "kodi":
                    default, source = values[0][1], f"Skin.String(k_{row['id']})"
                    values += [(f"String.IsEqual({source},{key})", word) for key, word in row.get("labels", {}).items()]
                    values.append((f"!String.IsEmpty({source})", row.get("other_label", f"$INFO[{source}]")))
                body = "".join(f'\t\t<value condition="{escape(cond)}">{escape(text)}</value>\n' for cond, text in values)
                if default:
                    body += f"\t\t<value>{escape(default)}</value>\n"
                out.append(f'\t<variable name="LMV_{row["id"]}">\n{body}\t</variable>\n')
            elif kind == "text":
                out.append(f'\t<variable name="LMV_{row["id"]}">\n\t\t<value condition="!String.IsEmpty(Skin.String({row["name"]}))">$INFO[Skin.String({row["name"]})]</value>\n'
                           f'\t\t<value>{text_label(own("usual"))}</value>\n\t</variable>\n')
            elif kind in ("number", "slider"):
                source = number_source(row)
                words = "".join(f'\t\t<value condition="String.IsEqual({source},{at})">{text_label(word)}</value>\n' for at, word in number_words(row).items())
                usual = row["min"] if kind == "slider" else row.get("default") if row["how"] == "skin" else None
                out.append(f'\t<variable name="LMV_{row["id"]}">\n{words}\t\t<value condition="!String.IsEmpty({source})">$INFO[{source}]{unit_text(row)}</value>\n'
                           + (f"\t\t<value>{number_label(row, usual)}</value>\n" if usual is not None else "") + "\t</variable>\n")
    return "".join(out) + appearance_variables() + chosen_variables() + title_variable() + kodi_variables()


@cache
def theme_labels():
    return {theme["value"]: own("custom") if theme["value"] == "custom" else theme["label"] for theme in reference()["themes"]}


def appearance_variables():
    names = [(f"String.IsEqual(Skin.String(k_theme),{value})", text_label(label)) for value, label in theme_labels().items()]
    return variable_xml("LM_AppearanceTheme", [*names, ("", text_label(theme_labels()["oled"]))])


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


def none_shown(rows):
    """When all of these rows are hidden. Empty when one of them never is, or there are none."""
    return " + ".join(f"![{row['visible']}]" for row in rows) if all(row.get("visible") for row in rows) else ""


def first_when(rows, number):
    """When a row begins its group although others stand above."""
    return none_shown([row for row in rows[:number] if row["section"] == rows[number]["section"]])


def last_when(rows, number):
    """When a row ends its group although others follow."""
    return none_shown([row for row in rows[number + 1:] if row["section"] == rows[number]["section"]])


def any_shown(rows):
    """When a group has a row to show. Empty when it always has."""
    return " | ".join(bracket(row["visible"]) for row in rows) if all(row.get("visible") for row in rows) else ""


def tex(name):
    return f"lexmedia/xml/{name}.png"


def label(x, y, width, height, font, colour, text, align="left", extra="", ident=""):
    named = f' id="{ident}"' if ident else ""
    return (f'<control type="label"{named}>\n<left>{units(x)}</left>\n<top>{units(y)}</top>\n<width>{units(width)}</width>\n<height>{units(height)}</height>\n'
            f'<aligny>center</aligny>\n<align>{align}</align>\n<font>{font}</font>\n<textcolor>{colour}</textcolor>\n<label>{text}</label>\n{extra}</control>\n')


def image(x, y, width, height, texture, colour, visible="", border=0):
    edge = f' border="{units(border)}"' if border else ""
    shown_when = f"<visible>{escape(visible)}</visible>\n" if visible else ""
    return (f'<control type="image">\n<left>{units(x)}</left>\n<top>{units(y)}</top>\n<width>{units(width)}</width>\n<height>{units(height)}</height>\n'
            f'<texture{edge} colordiffuse="{colour}">{texture}</texture>\n{shown_when}</control>\n')


def notch(x, y, width, edge, visible="", ident=""):
    """Background over the two corners at the top or bottom edge of a row: rounds them like the outside of a group, whatever its shape is."""
    named = f' id="{ident}"' if ident else ""
    shown_when = f"<visible>{escape(visible)}</visible>\n" if visible else ""
    return (f'<control type="image"{named}>\n<left>{units(x)}</left>\n<top>{units(y)}</top>\n<width>{units(width)}</width>\n<height>{units(OUTER)}</height>\n'
            f'<texture border="{units(OUTER)},0,{units(OUTER)},0" colordiffuse="lm_background">{tex("st_notch_" + edge)}</texture>\n{shown_when}</control>\n')


def ways(tag, rows, number, step, end):
    """The way Up or Down leads: the nearest row that can have the focus, so one that hides or is dimmed is passed over."""
    out, at = [], number + step
    alternatives = []
    while 0 <= at < len(rows):
        other = rows[at]
        when = " + ".join(bracket(other[key]) if other.get("visible") and other.get("enabled") else other[key] for key in ("visible", "enabled") if other.get(key))
        if when:
            out.append(f'<{tag} condition="{escape(when)}">{other["control"]}</{tag}>\n')
            alternatives.append(when)
        else:
            out.append(f'<{tag}>{other["control"]}</{tag}>\n')
            return "".join(out)
        at += step
    if tag == "ondown" and end == "noop":
        when = " + ".join(f"![{condition}]" for condition in alternatives)
        out.append(f'<include content="LM_DownToMiniPlayer"><param name="when">{escape(when)}</param></include>\n'
                   if when else '<include content="LM_DownToMiniPlayer"/>\n')
    return "".join(out) + f"<{tag}>{end}</{tag}>\n"


def actions_xml(tag, actions):
    """An action alone, or (when it happens, action)."""
    pairs = [action if isinstance(action, tuple) else ("", action) for action in actions]
    return "".join(f'<{tag} condition="{escape(when)}">{escape(str(what))}</{tag}>\n' if when else f"<{tag}>{escape(str(what))}</{tag}>\n" for when, what in pairs)


def group_when(row):
    if not row.get("visible"):
        return ""
    # Only mapped settings can depend on values the helper is still syncing.
    if "how" in row:
        return f"<visible>[{escape(row['visible'])}] | String.IsEmpty(Window(home).Property(lm.synced))</visible>\n"
    return f"<visible>{escape(row['visible'])}</visible>\n"


def text_units(words, size):
    """How wide a text gets in our regular face. The characters of the Chinese, Japanese and Korean fonts are as wide as the text is high."""
    font = load(ROOT / "src/fonts/NotoSans-Regular.ttf")
    return sum(size if ord(char) >= 0x2E80 else font.advance(char) * size for char in words)


def bracket(state):
    return f"[{state}]"


def text_room(texts, size):
    """How much width a row needs for the longest of these texts in any language."""
    return max(text_units(text[code] if isinstance(text, dict) else text, size) for text in texts for code in languages.CODES) * 1.07 + 4


# The pages form a tree. The one with the focus stands in the left column, and what belongs to its row with the focus stands dimmed in the right one. All
# of them lie beside each other on one surface, which moves by one column for every level. Properties of Home: lm.settings.at is the level with the
# focus, lm.settings.1 and so on name what is open or shown on each level. A reload of the skin clears them. A choice that causes one leaves its page
# in the skin setting settings_page before, so that the settings come back where they were and do not move.
AT = "Window(home).Property(lm.settings.at)"
ROW_WITH_FOCUS = "Window(home).Property(lm.settings.row)"
AFTER_RELOAD = "Skin.String(settings_page)"
DEEPEST = 3  # the last level that can have the focus


@cache
def tree():
    """{page: (level, page above, control of the row that opens it, or what leads to that one)}"""
    out, pages = {"hub": (0, "", 0)}, ["hub"]
    while pages:
        page = pages.pop(0)
        for row in page_rows(page):
            if row.get("opens") and row["opens"] not in out and not kodi_window(row):
                out[row["opens"]] = (out[page][0] + 1, page, RIGHT.get(row["opens"], row["control"]))
                pages.append(row["opens"])
    return out


def level_of(page):
    return tree()[page][0]


def above(page):
    """The row one level up that Left and Back lead to: the one that opens the page."""
    return tree()[page][2]


def trail(page):
    """The pages from the first level down to this one."""
    return [] if page == "hub" else [*trail(tree()[page][1]), page]


@cache
def reloading():
    """The pages on which a choice makes Kodi reload the skin."""
    return [page for page in tree() if any(one == leave_mark(page) for row in page_rows(page) for one in clicks_of(row))]


def leave_mark(page):
    return f"Skin.SetString(settings_page,{page})"


def shown_at(level):
    return f"Window(home).Property(lm.settings.{level})"


def after_reload(pages):
    return "".join(f" | [String.IsEmpty({AT}) + String.IsEqual({AFTER_RELOAD},{page})]" for page in pages)


def level_expressions():
    """lm_set_N: the focus is on level N or deeper. lm_menu_blocked: a page of the settings below the first one is open."""
    return "".join(f'\t<expression name="lm_set_{level}">'
                   + " | ".join(f"String.IsEqual({AT},{deeper})" for deeper in range(level, DEEPEST + 1))
                   + after_reload(page for page in reloading() if level_of(page) >= level) + "</expression>\n" for level in range(1, DEEPEST + 1)) \
        + f'\t<expression name="lm_menu_blocked">Control.IsVisible({CATCHER}) + $EXP[lm_set_1]</expression>\n'


def on_level(level):
    return f"$EXP[lm_set_{level}]" if level else "true"


def kodi_window(row):
    """The window of Kodi that a row opens, empty for every other row."""
    if row.get("how") == "kodi_page":
        return row["opens"]
    found = re.fullmatch(r"ActivateWindow\((\w+)\)", row["click"]) if isinstance(row.get("click"), str) else None
    return found[1] if found and row["id"].startswith("advanced_") else ""


def help_name(row):
    """The text on the right for a row that opens nothing: only where the name of the row is not enough."""
    return row.get("help") or (row["id"] if row["id"] in HELP else "")


def beside(row):
    """What stands to the right of a row that has the focus: the name of a page, of a text or of the sample of a theme. Empty for nothing."""
    if row.get("opens") in tree():
        return row["opens"]
    if row.get("theme"):
        return f"sample_{row['theme']}"
    if row["id"].startswith("advanced_") and kodi_window(row) in settingmap.KODI_PAGES:
        return f"kodi_{kodi_window(row)}"
    return f"text_{help_name(row)}" if help_name(row) else ""


def place_of(page, right, control):
    """What says that the focus is on a page, and what stands beside it."""
    level = level_of(page)
    actions = [f"SetProperty(lm.settings.{number},{one},home)" for number, one in enumerate(trail(page), 1)]
    actions.append(f"SetProperty(lm.settings.{level + 1},{right},home)" if right else f"ClearProperty(lm.settings.{level + 1},home)")
    return [*actions, f"SetProperty(lm.settings.at,{level},home)", way_to(level), f"SetProperty(lm.settings.row,{control},home)"]


def way_to(level):
    """A key or a click that leads to a level says so before the focus goes there."""
    return f"SetProperty(lm.settings.way,{level},home)"


def came(level):
    """Whether a key or a click led to this level, or nothing is known yet. The pointer gives the focus to whatever it passes, and in the right column that alone
    is not to move the pages. Nothing but this may look at the property: Kodi remembers for a whole picture what a condition was."""
    way = "Window(home).Property(lm.settings.way)"
    return f"String.IsEmpty({way}) | String.IsEqual({way},{level})"


def entered(page, right, control, notes=()):
    """What a control does when it gets the focus. All of it is set every time, so that the settings are right after a reload too. notes: what it does besides."""
    return actions_xml("onfocus", [(came(level_of(page)), action) for action in (*place_of(page, right, control), *notes)]) + f'<onfocus condition="!String.IsEmpty({AFTER_RELOAD})">Skin.Reset(settings_page)</onfocus>\n'


def clicked(page, row):
    """A click in the right column brings its page to the left first. One on a row that opens a page goes there anyway."""
    level = level_of(page)
    return actions_xml("onclick", [(f"![{came(level)}]", action) for action in place_of(page, beside(row), row["control"])]) if level and row.get("opens") not in tree() else ""


def into(tag, page):
    """OK and Right on the row that opens a page: its list gives the focus to the row that had it last, or to the first one when that is gone. A list of values
    begins at the one that applies."""
    rows, way = page_rows(page), actions_xml(tag, [way_to(level_of(page))])
    if not any(row["shape"] == "pick" for row in rows):
        return way + f"<{tag}>SetFocus({list_of(page)})</{tag}>\n"
    states = [(row["state"], row["control"]) for row in rows if row["shape"] == "pick" and row.get("state")]
    none = " + ".join(f"!{bracket(state)}" for state, _ in states)
    out = way + "".join(f'<{tag} condition="{escape(state)}">SetFocus({control})</{tag}>\n' for state, control in states)
    first = next((row["control"] for row in rows if row["shape"] == "pick" and not row.get("state")), rows[0]["control"]) if states else rows[0]["control"]
    return out + (f'<{tag} condition="{escape(none)}">' if none else f"<{tag}>") + f"SetFocus({first})</{tag}>\n"


def up_a_level(page):
    """Left and Back: the row that opened the page, from the first page the side menu."""
    return "".join(actions_xml(tag, ways_up(page)) for tag in ("onleft", "onback"))


def ways_up(page):
    return (FROM, 9000) if page == "hub" else (way_to(level_of(page) - 1), above(page))


def clicks_of(row):
    click = row["click"] if "click" in row else click_of(row) if "how" in row and row["how"] != "page" else ""
    return [one for one in ([*click] if isinstance(click, list) else [click]) + [row.get("then")] if one]


def slide(x, when):
    return "".join(f'<animation effect="slide" end="{units(x)},0" {time} condition="[{when}] + {motion}">Conditional</animation>\n' for time, motion in MOTIONS)


def faded(end, when):
    return "".join(f'<animation effect="fade" start="100" end="{end}" {time} condition="[{when}] + {motion}">Conditional</animation>\n' for time, motion in MOTIONS)


def dimmed(level, share):
    """What only shows what belongs to the row with the focus is darker."""
    return faded(share, f"![{on_level(level)}]")


def group_xml(*parts):
    return '<control type="group">\n' + "".join(parts) + "</control>\n"


def stands_at(level, name):
    """When this page, text or sample is the one of a level."""
    return f"String.IsEqual({shown_at(level)},{name}){after_reload(page for page in reloading() if name in trail(page))}"


def variable_xml(name, values):
    """A variable of the skin: (condition, value) in the order Kodi asks them, an empty condition for the one that is left."""
    rows = "".join(f'\t\t<value condition="{when}">{value}</value>\n' if when else f"\t\t<value>{value}</value>\n" for when, value in values)
    return f'\t<variable name="{name}">\n{rows}\t</variable>\n'


def title_variable():
    """The name in the header: of the page on the level with the focus. A level whose property names no page leaves it to the one above. After a reload only the
    skin setting knows the page."""
    levels = range(DEEPEST, 0, -1)
    named = [(f"String.IsEqual({AFTER_RELOAD},{page})", text_label(page_title(page))) for page in reloading()]
    out = variable_xml("LM_SettingsTitle", [(f"String.IsEmpty({AT}) + !String.IsEmpty({AFTER_RELOAD})", "$VAR[LM_SettingsTitleReload]"),
                                            *((on_level(level), f"$VAR[LM_SettingsTitle{level}]") for level in levels)])
    out += variable_xml("LM_SettingsTitleReload", named)
    for level in levels:
        values = [(f"String.IsEqual({shown_at(level)},{page})", text_label(page_title(page))) for page in tree() if page != "hub" and level_of(page) == level]
        out += variable_xml(f"LM_SettingsTitle{level}", values + ([("", f"$VAR[LM_SettingsTitle{level - 1}]")] if level > 1 else []))
    return out


def column_xml(name, level, share, *parts):
    """One column on the surface. The one on the right stays until the surface has moved when the focus goes back by a level, and changes at once otherwise."""
    there, before = stands_at(level, name), on_level(level - 1)
    return group_xml(f"<left>{units(level * STEP)}</left>\n<visible>[{there}] + [{before}]</visible>\n",
                     f'<animation effect="fade" start="100" end="100" time="{SLIDE_MS}" condition="![{before}] + ![$EXP[lm_reduced]]">Hidden</animation>\n' if level > 1 else "",
                     dimmed(level, share) if share < 100 else "", *parts)


def twice(control, draw, enabled=""):
    """Kodi colours only what belongs to a button itself for the focus. Everything else is there twice, which needs no variable of its own, see text_label."""
    here = f"Control.HasFocus({control})"
    return (draw("lm_textMuted", f"!{here}" + (f" + {bracket(enabled)}" if enabled else "")) + draw("$VAR[LM_SetMuted]", here)
            + (draw("lm_textFaint", f"!{bracket(enabled)}") if enabled else ""))


def value_of(row):
    """(the text of the value of a row, the width it needs)"""
    if row["id"] == "theme":
        return "$VAR[LM_AppearanceTheme]", text_room(theme_labels().values(), 14)
    if row["shape"] == "colour":
        return f"$INFO[Skin.String(custom_{row['role']}_hex)]", 112
    if row.get("kind") == "colour":
        return f"$INFO[Skin.String(k_{row['id']}_hex)]", 112
    if row["shape"] == "contrast":
        return "$INFO[Skin.String(custom_contrast)]", 60
    if row.get("tag"):
        return text_label(row["tag"]) if isinstance(row["tag"], dict) else row["tag"], text_room([row["tag"]], 14)
    if row.get("value"):
        return row["value"], row.get("room", 150)
    if row["shape"] in ("choice", "number", "text", "slider"):
        return f"$VAR[LMV_{row['id']}]", 150
    return "", 0


def signs_xml(row):
    """What stands at the right end of a row, from the edge to the left: a sign, a colour, the value. (controls, where they begin)"""
    control, kind, enabled = row["control"], row["shape"], row.get("enabled", "")
    icons = {"page": "SetChevronRight", "choice": "SetChevronRight", "number": "SetChevronRight", "slider": "SetChevronRight", "colour": "SetChevronRight"}
    out, edge = "", {"switch": SWITCH_LEFT, "pick": WIDTH - 38, "radio": SIGN_LEFT}.get(kind, WIDTH - 16)
    if kind in icons:
        left = edge = WIDTH - 40
        out += twice(control, lambda ink, when: image(left, (ROW - 22) / 2, 22, 22, f"lexmedia/icons/{icons[kind]}.png", ink, when), enabled)
    if edge < WIDTH - 16:
        edge -= 10
    if row.get("dot"):
        rim = edge = edge - SWATCH_RING
        known = re.search(r"Skin\.String\(\w+\)", row["dot"])
        only = f" + !String.IsEmpty({known[0]})" if known else ""
        inside = (SWATCH_RING - SWATCH) / 2
        out += twice(control, lambda ink, when: image(rim, (ROW - SWATCH_RING) / 2, SWATCH_RING, SWATCH_RING, "lexmedia/circle.png", ink, when + only))
        out += image(rim + inside, (ROW - SWATCH) / 2, SWATCH, SWATCH, "lexmedia/circle.png", row["dot"], only[3:])
        edge -= 10
    if kind == "key":
        out += key_xml(row, edge)
        edge -= 162
    value, room = value_of(row)
    name = 0
    if kind == "choice" and row.get("kind") == "choice":
        name, room = shares(row["id"], edge - (TITLE_ICON if picture_of(row) else TITLE) - 12)
    if value:
        only = f" + {bracket(row['value_when'])}" if row.get("value_when") else ""
        end = edge
        out += twice(control, lambda ink, when: label(end - room, 0, room, ROW, "lm_title", ink, value, "right", f"<visible>{escape(when + only)}</visible>\n"), enabled)
        edge -= room + 12
    if kind == "contrast":
        out += label(end - 46 - 240, 0, 240, ROW, "lm_title", "lm_error", text_label(own("low_contrast")), "right", "<visible>Skin.HasSetting(custom_low)</visible>\n")
    return out, max(edge, (TITLE_ICON if picture_of(row) else TITLE) + name)


@cache
def shares(name, whole):
    """(width of the name, width of the value) of a row with choices, so that in as few languages as possible one of them is cut. Together they may be wider
    than the row, because the longest name and the longest value are hardly ever of the same language, but in no language do they overlap.
    A value may also have a name of Kodi, whose width is not known here: then the two share the row, and the value gets all that the name does not need."""
    item = entries()[name]
    kodis = "labels" in item or "other_label" in item
    needed = [tuple(text_units(text, size) * 1.07 + 4 for text, size in ((item["title"][code], 16), (max((one[code] for one in options(item)), key=len), 14))) for code in languages.CODES]
    sizes = range(80, int(whole) + 1, 6)
    fitting = [(names, values) for names in sizes for values in sizes
               if (names + values <= whole if kodis else all(min(first, names) + min(second, values) <= whole for first, second in needed))]
    return min(fitting, key=lambda pair: (sum(first > pair[0] or second > pair[1] for first, second in needed), -pair[1 if kodis else 0]))


def key_xml(row, edge):
    """The keys of a function in a frame that is as wide as they are."""
    ids = iter((6300 + row["control"], 6400 + row["control"]))  # Kodi wants one for every button, although this one never has the focus

    def framed(ink, when):
        return (f'<control type="button" id="{next(ids)}">\n<width min="{units(28)}" max="{units(150)}">auto</width>\n<height>{units(28)}</height>\n<visible>{escape(when)}</visible>\n<enable>false</enable>\n'
                f"<font>lm_title</font>\n<textoffsetx>{units(10)}</textoffsetx>\n<align>center</align>\n<aligny>center</aligny>\n<textcolor>{ink}</textcolor>\n<disabledcolor>{ink}</disabledcolor>\n"
                f'<texturefocus/>\n<texturenofocus border="{units(8)}" colordiffuse="{ink}">{tex("st_pill")}</texturenofocus>\n<label>$VAR[LMK_{row["action"]}]</label>\n</control>\n')
    return (f'<control type="grouplist">\n<left>{units(edge - 150)}</left>\n<top>{units((ROW - 28) / 2)}</top>\n<width>{units(150)}</width>\n<height>{units(28)}</height>\n'
            f'<align>right</align>\n<orientation>horizontal</orientation>\n<itemgap>0</itemgap>\n{twice(row["control"], framed)}</control>\n')


def theme_colours(theme):
    """None for the theme that follows the system. The own colours are known only in Kodi."""
    if theme == "custom":
        return {role: f"$INFO[Skin.String(custom_{role})]" for role in palette.SIX}
    return tokens()["themes"]["palettes"].get(theme)


def theme_xml(theme):
    """The colours of a theme, half white and half black for the one that follows the system."""
    colours = theme_colours(theme)
    circle = [image(14, 7, 42, 42, "lexmedia/circle.png", colours["background"]), image(28, 21, 14, 14, "lexmedia/circle.png", colours["accent"])] if colours else \
        [image(14, 7, 42, 42, "lexmedia/circle.png", "FFFFFFFF"), image(14, 7, 42, 42, "lexmedia/circle_half.png", "FF000000")]
    return "".join(circle) + image(14, 7, 42, 42, tex("st_ring42"), "FF8A8A8A")


def radio_xml(row):
    """The sign of a row that is on or off: a switch, the circle of a choice, or the check of the value that applies."""
    if row["shape"] == "switch":
        left, (width, height), pictures = SWITCH_LEFT, SWITCH, {state: tex(f"dialogs/switch_{state}") for state in ("on", "off")}
    elif row["shape"] == "radio":
        left, width, height, pictures = SIGN_LEFT, SIGN, SIGN, {state: tex(f"st_radio_{state}") for state in ("on", "off")}
    else:
        left, width, height, pictures = WIDTH - 38, 22, 22, {"on": "lexmedia/icons/SetCheck.png", "off": ""}
    out = "".join(f'<textureradio{state}{focus} colordiffuse="{ink}">{picture}</textureradio{state}{focus}>\n' if picture else f"<textureradio{state}{focus}/>\n" for state, picture in pictures.items()
                  for focus, ink in (("focus", "$VAR[LM_FocusInk]"), ("nofocus", "lm_text"), ("disabled", "lm_textFaint")))
    return out + f"<radiowidth>{units(width)}</radiowidth>\n<radioheight>{units(height)}</radioheight>\n<radioposx>{units(left)}</radioposx>\n<selected>{escape(state_of(row) or 'false')}</selected>\n"


def row_xml(page, row, number, rows, position):
    """A row: its icon, its name, what it is set to, and a sign. A switch switches, the value that applies has a check, an arrow leads to the right."""
    control, kind, picture = row["control"], row["shape"], picture_of(row)
    signs, edge = signs_xml(row)
    start = TITLE_THEME if row.get("theme") else TITLE_ICON if picture else TITLE
    if row.get("opens") in tree():
        moves = into("onclick", row["opens"]) + into("onright", row["opens"])
    else:
        clicks = [*through(row), *clicks_of(row)]
        opening = kodi_window(row) or row["id"].startswith("advanced_") or row.get("deeper")  # CoreELEC and LibreELEC open an add-on, no window of Kodi
        moves = actions_xml("onclick", clicks) + actions_xml("onright", clicks if opening else ["noop"])
    moves = clicked(page, row) + moves + "".join(actions_xml(tag, [way_to(level_of(page))]) for tag in ("onup", "ondown") if level_of(page))
    moves += ways("onup", rows, number, -1, row.get("up", ARROW if level_of(page) else "noop")) + ways("ondown", rows, number, 1, row.get("down", "noop")) + up_a_level(page)
    look = "radiobutton" if kind in ("switch", "pick", "radio") else "button"
    begins_group, ends_group = first_when(rows, number), last_when(rows, number)
    out = (f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(ROW)}</height>\n{group_when(row)}'
           f'<control type="{look}" id="{control}">\n<width>{units(WIDTH)}</width>\n<height>{units(ROW)}</height>\n'
           f"<font>lm_body</font>\n<textcolor>lm_text</textcolor>\n<focusedcolor>$VAR[LM_FocusInk]</focusedcolor>\n<disabledcolor>lm_textFaint</disabledcolor>\n"
           f"<textoffsetx>{units(start)}</textoffsetx>\n<textwidth>{units(edge - start)}</textwidth>\n<aligny>center</aligny>\n"
           f'<texturefocus border="{units(20)}" colordiffuse="$VAR[LM_FocusFill]">{tex("st_row_" + position)}</texturefocus>\n'
           f'<texturenofocus border="{units(20)}" colordiffuse="lm_surface">{tex("st_row_" + position)}</texturenofocus>\n'
           + (radio_xml(row) if look == "radiobutton" else "") + f"<label>{label_of(row)}</label>\n"
           + (f"<visible>{escape(row['visible'])}</visible>\n" if row.get("visible") and not row.get("kept") else "") + (f"<enable>{escape(row['enabled'])}</enable>\n" if row.get("enabled") else "")
           + moves + entered(page, beside(row), control) + "</control>\n"
           + (notch(0, 0, WIDTH, "top", begins_group) if begins_group else "")
           + (notch(0, ROW - OUTER, WIDTH, "bottom", ends_group) if ends_group else ""))
    if row.get("theme"):
        out += theme_xml(row["theme"])
    elif picture:
        out += twice(control, lambda ink, when: image(16, (ROW - 22) / 2, 22, 22, picture, ink, when), row.get("enabled", ""))
    return out + signs + "</control>\n"


def lifted(when):
    """The name of a row goes up while a second line stands below it."""
    return f'<animation effect="slide" end="0,{units(-9)}" time="0" condition="{escape(when)}">Conditional</animation>\n'


def library_row_xml(page, row, number, rows, position):
    """A library in the order of all, or "Add library": its icon, its name with what it holds below, and beside a library the two arrows that move it."""
    control, place, wide = row["control"], row.get("place"), WIDTH - 2 * (ROUND + ROUND_GAP)
    here, leave, last = way_to(level_of(page)), ways_up(page), libraries.VISIBLE - 1
    opens = form_opens(control) if place is None else landing(place)
    moves = (actions_xml("onclick", opens) + actions_xml("onright", opens if place is None else [ARROWS_UP + place if place else ARROWS_DOWN])
             + "".join(actions_xml(tag, [here]) for tag in ("onup", "ondown")) + ways("onup", rows, number, -1, ARROW) + ways("ondown", rows, number, 1, "noop") + up_a_level(page))
    ends_group = f"![{rows[number + 1]['visible']}]" if place is not None and place < last and rows[number + 1].get("visible") else ""
    room, focus = wide - TITLE_ICON - 16, f"Control.HasFocus({control})"
    names = [("lm_text", f"!{focus} + !{bracket(row['muted'])}"), ("$VAR[LM_FocusInk]", f"{focus} + !{bracket(row['muted'])}"), ("lm_textMuted", f"!{focus} + {bracket(row['muted'])}"), ("$VAR[LM_SetMuted]", f"{focus} + {bracket(row['muted'])}")]
    out = (f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(ROW)}</height>\n{group_when(row)}'
           f'<control type="button" id="{control}">\n<width>{units(wide)}</width>\n<height>{units(ROW)}</height>\n'
           f'<texturefocus border="{units(20)}" colordiffuse="$VAR[LM_FocusFill]">{tex("st_row_" + position)}</texturefocus>\n'
           f'<texturenofocus border="{units(20)}" colordiffuse="lm_surface">{tex("st_row_" + position)}</texturenofocus>\n<label/>\n'
           + "".join(f"<{tag}>{escape(row[key])}</{tag}>\n" for tag, key in (("visible", "visible"), ("enable", "enabled")) if row.get(key))
           + moves + entered(page, beside(row), control, row["notes"]) + "</control>\n"
           + image(0, 0, wide, ROW, tex("st_row_" + position), "lm_surfaceHigh", f"!{focus} + {stands_open(place)}", border=20)
           + (notch(0, ROW - OUTER, wide, "bottom", ends_group) if ends_group else "")
           + twice(control, lambda ink, when: image(16, (ROW - 22) / 2, 22, 22, picture_of(row), ink, when), f"!{bracket(row['muted'])}")
           + "".join(label(TITLE_ICON, 0, room, ROW, "lm_body", ink, label_of(row), extra=f"<visible>{escape(when)}</visible>\n" + lifted(row["with_detail"])) for ink, when in names)
           + twice(control, lambda ink, when: label(TITLE_ICON, 30, room, 20, "lm_caption", ink, row["detail"], extra=f"<visible>{escape(when + ' + ' + row['with_detail'])}</visible>\n")))
    if place is not None:
        out += row_arrows(place, libraries.VISIBLE, wide + ROUND_GAP, (ROW - ROUND) / 2, control, ARROWS_UP + place, ARROWS_DOWN + place, libraries.ADD, lambda at: rows[at].get("visible", ""),
                          "library_move", above=ARROW, right=landing(place), here=[here], leave=leave, more=lambda arrow: entered(page, beside(row), arrow, row["notes"]),
                          pressed=lambda arrow, at: [(f"![{came(level_of(page))}]", action) for action in (*place_of(page, beside(row), arrow), *rows[at]["notes"])])
    return out + "</control>\n"


def row_arrows(at, count, left, top, name, up, down, below, there, command, above="noop", right=("noop",), here=(), leave=(), more=lambda control: "", pressed=lambda control, place: ()):
    """The two arrows beside a row of a list whose length only Kodi knows, up to `count`. In the first and the last row one of them is dimmed, and what would lead to that
    one leads to the other. The focus goes along with the row that moves. name, up, down: the controls of the row; below: what stands under the list; there: when a row
    is there, empty for one that always is; here: what every key does first; leave: Back; more: the rest of an arrow; pressed: what a click does for the arrow that gets
    the focus, see `clicked`."""
    before = [("", up - 1 if at > 1 else down - at)]
    two_below = there(at + 2) if at + 2 < count else None
    after = [("", up + 1)] if two_below is None else [(two_below, down + 1), (f"!{two_below}", up + 1)] if two_below else [("", down + 1)]

    def arrow(control, step, to, when="", **leads):
        moves = actions_xml("onclick", [*((f"{when} + {asks}" if asks else when, action) for asks, number in to for when, action in pressed(number, at + step)),
                                        f"LexMedia({command},{at},{step})", *((asks, f"SetFocus({number})") for asks, number in to)])
        moves += "".join(actions_xml(f"on{tag}", [*here, *way]) for tag, way in leads.items()) + (actions_xml("onback", leave) if leave else "") + more(control)
        return round_arrow(left if step < 0 else left + ROUND + ROUND_GAP, top, step, control, moves, when)

    first, last = at == 0, at == count - 1
    return ((round_arrow(left, top, -1) if first else arrow(up, -1, before, up=before, down=[below if last else up + 1], left=[name], right=right if last else [down]))
            + (round_arrow(left + ROUND + ROUND_GAP, top, 1) if last
               else arrow(down, 1, after, there(at + 1), up=[above if first else down - 1], down=after, left=[name if first else up], right=right)))


def round_arrow(left, top, step, control="", moves="", there=""):
    """The round arrow that moves a row up (-1) or down (1). Without a control, or while `there` does not hold, it leads nowhere and is dimmed."""
    picture, when, never = f"lexmedia/icons/Arrow{'Up' if step < 0 else 'Down'}.png", f"{there} + " if there else "", f"!{bracket(there)}" if there else ""

    def sign(ink, seen=""):
        return image(left + 12, top + 12, 24, 24, picture, ink, seen)
    dimmed = image(left, top, ROUND, ROUND, "lexmedia/circle.png", "lm_surfaceHigh", never) + sign("lm_textFaint", never) if there or not control else ""
    if not control:
        return dimmed
    return (f'{dimmed}<control type="button" id="{control}">\n<left>{units(left)}</left>\n<top>{units(top)}</top>\n<width>{units(ROUND)}</width>\n<height>{units(ROUND)}</height>\n'
            f'<texturefocus colordiffuse="$VAR[LM_FocusFill]">lexmedia/circle.png</texturefocus>\n<texturenofocus colordiffuse="lm_surfaceHigh">lexmedia/circle.png</texturenofocus>\n<label/>\n'
            + (f"<visible>{escape(there)}</visible>\n" if there else "") + moves + "</control>\n"
            + sign("lm_text", f"{when}!Control.HasFocus({control})") + sign("$VAR[LM_FocusInk]", f"Control.HasFocus({control})"))


def state_of(row):
    return row["state"] if "state" in row else on_state(row) if row["shape"] == "switch" else ""


def profile_xml():
    """The first row of the first page."""
    def words(ink, when):
        return label(80, 36, WIDTH - 96, 22, "lm_caption", ink, text_label(own("switch_profile")), extra=f"<visible>{when}</visible>\n")
    here = f"Control.HasFocus({PROFILE})"
    return (f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(PROFILE_HEIGHT)}</height>\n'
            f'<control type="button" id="{PROFILE}">\n<width>{units(WIDTH)}</width>\n<height>{units(PROFILE_HEIGHT)}</height>\n'
            f'<texturefocus border="{units(20)}" colordiffuse="$VAR[LM_FocusFill]">{tex("st_row_only")}</texturefocus>\n'
            f'<texturenofocus border="{units(20)}" colordiffuse="lm_surface">{tex("st_row_only")}</texturenofocus>\n<label/>\n'
            f'<onup>{PILL}</onup>\n<ondown>{page_rows("hub")[0]["control"]}</ondown>\n{up_a_level("hub")}<onright>noop</onright>\n<onclick>LexMedia(switch_profile)</onclick>\n'
            f'{entered("hub", "", PROFILE)}</control>\n'
            + image(16, 10, 48, 48, "lexmedia/circle.png", "FF4527A0") + image(28, 22, 24, 24, "lexmedia/icons/SetPerson.png", "FFFFFFFF")
            + "".join(label(80, 10, WIDTH - 96, 26, "lm_body", ink, "$INFO[System.ProfileName]", extra=f"<visible>{when}</visible>\n") for ink, when in (("lm_text", f"!{here}"), ("$VAR[LM_FocusInk]", here)))
            + twice(PROFILE, words) + "</control>\n" + space(GAP))


def space(height, row=None):
    return f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(height)}</height>\n{group_when(row or {})}</control>\n'


def stacked(page, rows):
    """(the rows below each other, the title of the first group). That title stands above the list and not in it, so that every list begins with its first row."""
    out, place = [], positions(rows)
    for number, row in enumerate(rows):
        if number and rows[number - 1]["section"] != row["section"]:
            title = heading_of(row)
            when = any_shown([one for one in rows if one["section"] == row["section"]])
            out.append(heading_xml(title, when) if title else space(row.get("gap", SECTION_GAP), {"visible": when}))
        draw = library_row_xml if row["shape"] == "library" else row_xml
        out.append(draw(page, row, number, rows, place[number]) + space(GAP, row))
    if text_below(page):
        out.append(f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(80)}</height>\n<control type="textbox">\n<left>{units(16)}</left>\n<top>{units(14)}</top>\n'
                   f"<width>{units(WIDTH - 32)}</width>\n<height>{units(66)}</height>\n<font>lm_title</font>\n<textcolor>lm_textMuted</textcolor>\n<label>{text_label(text_below(page))}</label>\n</control>\n</control>\n")
    return "".join(out), heading_of(rows[0])


def heading_xml(text, when=""):
    return (f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(HEAD_SPACE + HEAD_LINE + HEAD_GAP)}</height>\n{group_when({"visible": when})}'
            + label(16, HEAD_SPACE, WIDTH - 16, HEAD_LINE, "lm_set_head", "lm_textMuted", text_label(text)) + "</control>\n")


def list_of(page):
    """The number of the list of a page."""
    return PANE if page == "hub" else settingmap.section_group(WINDOWS[page]) if page in WINDOWS else 5300 + [one for one in tree() if one not in WINDOWS].index(page)


def list_xml(page, body):
    """The scrolling list of a page. While music plays it moves up when the player bar would cover the row with the focus."""
    return (f'<control type="grouplist" id="{list_of(page)}">\n<include content="LM_PlayerScroll"><param name="when">Integer.IsGreater(Container({list_of(page)}).Position,13)</param></include>\n'
            f'<top>{units(TOP)}</top>\n<width>{units(WIDTH)}</width>\n<height>{units(720 - TOP)}</height>\n<orientation>vertical</orientation>\n<itemgap>0</itemgap>\n'
            f'<usecontrolcoords>true</usecontrolcoords>\n<scrolltime tween="cubic" easing="out">{SCROLL_MS}</scrolltime>\n{up_a_level(page)}<onright>noop</onright>\n{body}</control>\n')


def fading(when):
    return f"<visible>{when}</visible>\n" + "".join(f'<animation effect="fade" start="{start}" end="{100 - start}" {GLIDE} condition="![$EXP[lm_reduced]]">{kind}</animation>\n'
                                                    for start, kind in ((0, "Visible"), (100, "Hidden")))


def strip_xml():
    """Hides rows that moved up. The header lies above it."""
    return image(0, 0, WIDTH, TOP, "lexmedia/white.png", "lm_background")


def above_the_list(page, first, first_shown=""):
    """The title of the first group, while the page is the right column and its list is not scrolled."""
    level = level_of(page)
    in_the_right = ("" if page in RIGHT else f"![{on_level(level)}] + ") + f"!Container({list_of(page)}).HasPrevious" + (f" + [{first_shown}]" if first_shown else "")
    return strip_xml() + (label(16, 20, WIDTH - 16, 36, "lm_set_head", "lm_textMuted", text_label(first), extra=fading(in_the_right)) if first and level else "")


def page_xml(page):
    rows = page_rows(page)
    if page == "hub":
        rows[0]["up"] = PROFILE
    body, first = stacked(page, rows)
    first_shown = any_shown([row for row in rows if row["section"] == rows[0]["section"]])
    whole = list_xml(page, (profile_xml() if page == "hub" else "") + body)
    if page == "library_form":
        whole = group_xml(above_the_bar(), whole, ticks_xml(rows))
    whole += above_the_list(page, first, first_shown)
    return group_xml(whole) if page == "hub" else column_xml(page, level_of(page), 50, whole)


TICK_ROWS = 5  # as many as fit below the choices of the form
TICK_TOP = 720 + GAP - TICK_ROWS * (ROW + GAP)
TICKS_CLEAR = (720 - MINI_HEIGHT - TICK_TOP + GAP) // (ROW + GAP)  # as many of them end above the player bar
COUNT_WIDTH = 48  # five digits


def above_the_bar():
    """While a tick that the player bar would cover has the focus the whole form moves up, the choices under the header as when a list scrolls. The list knows its place also
    after the focus has gone back to the choices or to the page before."""
    return (f'<include content="LM_PlayerScroll"><param name="when">{on_level(level_of("library_form"))} + Integer.IsGreater(Container({libraries.TICKS}).Position,{TICKS_CLEAR - 1}) + '
            f'!ControlGroup({list_of("library_form")}).HasFocus</param></include>\n')


def ticks_xml(choices):
    """The genres, tags or folders of the form. Which of them are ticked the helper says in one property of Home, for the conditions of a row look there in every picture and
    at the properties of its item only once a second. No text of a row may come from Home: Kodi keeps it until the item changes."""
    rows, focus, stamp = libraries.TICKS, f"Control.HasFocus({libraries.TICKS})", "ListItem.Property(stamp)"
    detail, shape = "ListItem.Property(detail)", "ListItem.Property(shape)"
    ticked = f"[!String.IsEmpty({stamp}) + String.Contains(Window(home).Property(lm.ticks),{stamp})]"
    leaves, stays = f"!{ticked} + !String.IsEmpty({detail})", f"{ticked} + !String.IsEmpty(Window(home).Property(lm.ticks.last))"
    other, count_left = f"String.IsEqual({shape},other)", SIGN_LEFT - 12 - COUNT_WIDTH

    def line(text, ink, when):
        return label(TITLE, 30, count_left - TITLE - 8, 20, "lm_caption", ink, text, extra=f"<visible>{escape(when)}</visible>\n")

    def look(ink, muted, fill, when):
        signs = {"dialogs/tick_on": ticked, "dialogs/tick_off": f"!{ticked} + !{other} + String.IsEmpty(ListItem.Property(turn))"}
        return group_xml(f"<visible>{when}</visible>\n", image(0, 0, WIDTH, ROW, tex("st_row_mid"), fill, f"String.IsEmpty({shape})", border=20), image(0, 0, WIDTH, ROW, tex("st_row_last"), fill, other, border=20),
                         image(0, 0, WIDTH, ROW, f"$INFO[{shape},lexmedia/xml/st_row_,.png]", fill, f"!String.IsEmpty({shape}) + !{other}", border=20),
                         label(TITLE, 0, count_left - TITLE - 8, ROW, "lm_body", ink, "$INFO[ListItem.Label]", extra=lifted(f"[{leaves}] | [{stays}]")),
                         line(f"$INFO[{detail}]", muted, leaves), line("$LOCALIZE[31988]", muted, stays),
                         label(count_left, 0, COUNT_WIDTH, ROW, "lm_caption", muted, "$INFO[ListItem.Property(count)]", align="right"),
                         *(image(SIGN_LEFT, (ROW - SIGN) / 2, SIGN, SIGN, tex(name), ink, shown) for name, shown in signs.items()),
                         image(SIGN_LEFT, (ROW - SIGN) / 2, SIGN, SIGN, "lexmedia/icons/Add.png", ink, other))

    plain, picked = (partial(look, *colours) for colours in (("lm_text", "lm_textMuted", "lm_surface"), ("$VAR[LM_FocusInk]", "$VAR[LM_SetMuted]", "$VAR[LM_FocusFill]")))
    size = f'width="{units(WIDTH)}" height="{units(ROW + GAP)}"'
    keys = (actions_xml("onup", [way_to(level_of("library_form"))]) + ways("onup", choices, len(choices), -1, ARROW) + '<include content="LM_DownToMiniPlayer"/>\n<ondown>noop</ondown>\n'
            + up_a_level("library_form") + "<onright>noop</onright>\n" + entered("library_form", "", rows))
    heads = "".join(label(16, TICK_TOP - HEAD_GAP - HEAD_LINE, WIDTH - 16, HEAD_LINE, "lm_set_head", "lm_textMuted", f"$LOCALIZE[{words}]",
                          extra=f"<visible>String.IsEqual(Window(home).Property(lm.form.by),{by})</visible>\n") for by, (words, _) in MADE_OF.items())
    return (heads + label(16, TICK_TOP, WIDTH - 32, ROW, "lm_body", "lm_textMuted", "$INFO[Window(home).Property(lm.form.nothing)]")
            + f'<control type="list" id="{rows}">\n<top>{units(TICK_TOP)}</top>\n<width>{units(WIDTH)}</width>\n<height>{units(TICK_ROWS * (ROW + GAP))}</height>\n<orientation>vertical</orientation>\n'
              f'<visible>!String.IsEmpty(Window(home).Property(lm.tick.0.name))</visible>\n<scrolltime tween="cubic" easing="out">{SCROLL_MS}</scrolltime>\n{keys}'
              f"<itemlayout {size}>\n{plain('true')}</itemlayout>\n<focusedlayout {size}>\n{plain(f'!{focus}')}{picked(focus)}</focusedlayout>\n"
              f'<content>\n{paged_items(rows, "tick", ("detail", "count", "shape"), "library_tick")}</content>\n</control>\n')


def text_xml(name, level, text):
    return column_xml(name, level, 100, f'<control type="textbox">\n<left>{units(16)}</left>\n<top>{units(TOP + 6)}</top>\n<width>{units(WIDTH - 32)}</width>\n<height>{units(400)}</height>\n'
                      f"<font>lm_body</font>\n<textcolor>lm_text</textcolor>\n<label>{text}</label>\n</control>\n")


def sample_xml(name, level, theme):
    """How a theme looks: its background, a text on it, a surface and the accent. Not dimmed, or its colours would be others."""
    colours = theme_colours(theme) or tokens()["themes"]["palettes"]["dark"]  # the system decides between light and dark
    bars = "".join(image(22, TOP + 50 + 27 * number, 214, 18, tex("st_bar16"), colours[role], border=8) for number, role in enumerate(("surface", "accent", "surface")))
    return column_xml(name, level, 100, image(0, TOP, 258, 146, tex("box16"), colours["textMuted"], border=16) + image(1.5, TOP + 1.5, 255, 143, tex("box16"), colours["background"], border=16)
                      + label(22,TOP + 16, 220, 26,"lm_body", colours["text"], text_label(HELP["sample"])) + bars)


FOLD_MENU = "ClearProperty(lm.menu,home)"
TO_THE_ROW = [(f"!String.IsEmpty({ROW_WITH_FOCUS})", f"SetFocus($INFO[{ROW_WITH_FOCUS}])"), (f"String.IsEmpty({ROW_WITH_FOCUS})", f"SetFocus({PANE})")]


OUT_OF_REACH = f"<left>{units(-1300)}</left>\n"  # of the pointer, which would take a step by itself in the corner of the screen


def unseen_button(control, width, height, *parts):
    return f'<control type="button" id="{control}">\n<width>{width}</width>\n<height>{height}</height>\n<texturefocus/>\n<texturenofocus/>\n<label/>\n' + "".join(parts) + "</control>\n"


def crossing_xml(control, actions, else_to=PANE):
    """A button that only passes the focus on. The side menu is folded again, since the focus is no longer there."""
    return unseen_button(control, 1, 1, OUT_OF_REACH, actions_xml("onfocus", [FOLD_MENU, *actions]), *(actions_xml(tag, [else_to]) for tag in ("onup", "ondown", "onleft", "onright")))


def way_in_xml():
    """Everything that leads to the pages from beside them goes to their group, and this gives the focus to the row that had it last. The group itself forgets
    the row as soon as the pointer moves over nothing."""
    return crossing_xml(WAY_IN, TO_THE_ROW)


def way_up_xml():
    """Left and Back beside the pages do what they do on the row that had the focus last. The key has no Action of its own, because Kodi would run it before the
    focus moves, and Back closes the window unless it leads to a control."""
    return crossing_xml(WAY_UP, [*TO_THE_ROW, "Action(Left)"])


def library_ways_xml():
    """The ways back from the page of a library and from the form, and what has the focus while the helper writes the form."""
    opener = f"Window(home).Property({OPENER})"
    from_page = " | ".join(f"String.IsEqual({opener},{control_of('library_page', f'own_{by}')})" for by in MADE_OF)

    def to(name):
        return [(f"!String.IsEmpty({name})", f"SetFocus($INFO[{name}])"), (f"String.IsEmpty({name})", f"SetFocus({libraries.ROW})")]
    return (crossing_xml(PAGE_UP, to(CHOSEN)) + crossing_xml(FORM_UP, [(from_page, way_to(level_of("library_page"))), *to(opener)])
            + unseen_button(libraries.WAITS, 1, 1, OUT_OF_REACH, *(actions_xml(tag, ["noop"]) for tag in ("onup", "ondown", "onright")), up_a_level("library_form")))


def catcher_xml(control=CATCHER, below=LIST, click=f"SetFocus({LIST})", way_up=WAY_UP):
    """The pointer takes the focus from a row when it moves over nothing. Kodi would then begin at the first row with the next key, or leave the settings with
    Back. This button below everything has the focus instead."""
    return unseen_button(control, units(1280), units(720),actions_xml("onfocus", [FOLD_MENU]), *(actions_xml(tag, [below]) for tag in ("onup", "ondown", "onright")),
                         *(actions_xml(tag, [way_up]) for tag in ("onleft", "onback")), actions_xml("onclick", [click]))


def settings_head(name, below, way_up=WAY_UP, arrow=True, **given):
    """A header whose click on the arrow, Left and Back all go one step up in the settings, by way of a button that does it."""
    way = str(way_up)
    return Head(name=name, back=Back(click=f"SetFocus({way})", left=way) if arrow else None, below=below, on_back=way, left=way,
                before_pill="" if arrow else way, waits=(("true", FOLD_MENU),), **given)


def headers_xml():
    """The header of the first page and that of every page below it. They stand beside the surface, so they stay while the pages move."""
    return "".join(group_xml(f"<visible>{when}</visible>\n", f"<include>LM_Header_{name}</include>\n") for when, name in ((f"![{on_level(1)}]", "settings"), (on_level(1), "settings_page")))


def surface_xml():
    """Every page, text and sample, one column further to the right for every level."""
    out = []
    for page in tree():
        out.append(page_xml(page))
        for name, row in {beside(row): row for row in page_rows(page)}.items():
            if name.startswith("text_"):
                out.append(text_xml(name, level_of(page) + 1, text_label(HELP[help_name(row)])))
            elif name.startswith("kodi_"):
                out.append(column_xml(name, level_of(page) + 1, 50, kodi_preview(kodi_window(row))))
            elif name.startswith("sample_"):
                out.append(sample_xml(name, level_of(page) + 1, row["theme"]))
    return group_xml(f"<left>{units(LEFT)}</left>\n", *(slide(-STEP, on_level(level) + (f" + !{IN_RIGHT}" if level == level_of("library_page") else "")) for level in range(1, DEEPEST + 1)), *out)


# Kodi's own pages of settings are windows. They hold a copy of the page Advanced, so that opening and leaving them looks like one more level.
THROUGH = "Window(home).Property(lm.settings.through)"  # set by a row of Advanced: the window opens from there
INSIDE = "Window(home).Property(lm.settings.inside)"  # the settings of a category were opened


def in_the_header():
    return " | ".join(f"Control.HasFocus({control})" for control in (ARROW, EMPTY_PART, PILL, PILL_ICON))


KODI_CATCHER = 9602  # what CATCHER is on our own pages, which are known by the number of that one


def beside_the_columns():
    return f"{in_the_header()} | Control.HasFocus({KODI_CATCHER})"


# The settings of a category, not when the pointer only passes them. Kodi can count the chosen category as focused meanwhile, and the header, the menu or the player bar may have the focus.
KODI_INSIDE = f"!String.IsEmpty({INSIDE}) + [ControlGroup(5).HasFocus | {beside_the_columns()} | [!ControlGroup(3).HasFocus + !Control.HasFocus(20)]]"
LEAVING = "!String.IsEmpty(Window(home).Property(lm.settings.leaving))"  # Left or Back on the categories: they glide away, and only then the window closes
LEAVE = 9600  # has the focus meanwhile. A window that closes takes no keys, so the movement is over before
KODI_UP = 9601  # what WAY_UP is on our own pages
KODI_BELOW = "SetFocus($VAR[LM_KodiSettingsBelow])"  # what is open: the settings of a category or the categories
FORGET_INSIDE = "ClearProperty(lm.settings.inside,home)"


def through(row):
    """What a row does before it opens a page of Kodi."""
    return ["SetProperty(lm.settings.through,1,home)" if row["id"].startswith("advanced_") else "ClearProperty(lm.settings.through,home)", FORGET_INSIDE] if kodi_window(row) in settingmap.KODI_PAGES else []


def kodi_place(window):
    return f"Window(home).Property(lm.kodi.at.{window})"


def kodi_keep_place():
    """Kodi begins at the first category whenever the window opens, so the one that is left is kept here."""
    return [(f"!String.IsEmpty({THROUGH}) + Window.IsActive({window})", f"SetProperty(lm.kodi.at.{window},$INFO[System.CurrentControlID],home)") for window in settingmap.KODI_PAGES]


def kodi_back_to_place():
    """Only for a window that Advanced opened: what a page of Kodi opens itself comes back to it, and Kodi knows the place then."""
    return actions_xml("onload", [(f"!String.IsEmpty({THROUGH}) + Window.IsActive({window}) + !String.IsEmpty({kodi_place(window)})", f"SetFocus($INFO[{kodi_place(window)}])") for window in settingmap.KODI_PAGES])


def kodi_opens():
    """Kodi gives the focus back to where it was when the window closed, which is not to be the header."""
    return actions_xml("onload", [(beside_the_columns(), KODI_BELOW)]) + kodi_back_to_place()


# Kodi numbers the categories it makes from the pattern.
KODI_CATEGORIES = range(-200, -180)
# A group forgets its control as soon as the pointer moves over nothing, and would then give the focus to its first one. A category that gets the focus has its settings built anew.
KODI_CATEGORY, FORGET_CATEGORY = "Window(home).Property(lm.kodi.category)", "ClearProperty(lm.kodi.category,home)"


def has_focus(number):
    """Control.HasFocus never holds for a negative number: Kodi cuts its upper bits off."""
    return f"String.IsEqual(System.CurrentControlID,{number})"


def kodi_note_category():
    """A category notes that it has the focus. Kodi also gives it to the chosen one in every picture while something else really has it, so the variable says which has."""
    return actions_xml("onfocus", ["SetProperty(lm.kodi.category,$VAR[LM_KodiCategory],home)"])


def kodi_catcher():
    return catcher_xml(KODI_CATCHER, KODI_BELOW, KODI_BELOW, KODI_UP)


def kodi_way_up():
    """Click, Left and Back beside the columns: from the settings of a category to the categories, from there what Left does on a category."""
    return crossing_xml(KODI_UP, [(f"!String.IsEmpty({INSIDE})", FORGET_INSIDE), (f"!String.IsEmpty({KODI_CATEGORY})", f"SetFocus($INFO[{KODI_CATEGORY}])"),
                                  (f"String.IsEmpty({KODI_CATEGORY})", "SetFocus(3)"), (f"String.IsEmpty({INSIDE})", "Action(Left)")], 3)


def kodi_variables():
    """The name in the header, which is that of the page Advanced as soon as the window glides away, where Down leads from there, and the category with the focus."""
    names = ((LEAVING, text_label(page_title("advanced"))), (KODI_INSIDE, "$INFO[Window(home).Property(lm.settings.category)]"), ("", "$INFO[Control.GetLabel(2)]"))
    below = ((f"!String.IsEmpty({INSIDE})", 5), (f"!String.IsEmpty({KODI_CATEGORY})", f"$INFO[{KODI_CATEGORY}]"), ("", 3))
    category = (*((has_focus(number), number) for number in KODI_CATEGORIES), ("", f"$INFO[{KODI_CATEGORY}]"))
    return "".join(variable_xml(name, values) for name, values in (("LM_KodiSettingsTitle", names), ("LM_KodiSettingsBelow", below), ("LM_KodiCategory", category)))


def leave_when():
    """When Left and Back glide: the window was opened from Advanced and movements are wanted."""
    return f"!String.IsEmpty({THROUGH}) + ![$EXP[lm_reduced]]"


def kodi_leave():
    """Left on the categories. Back does the same, except that Kodi itself closes the window when nothing glides. Kodi remembers for a whole picture what a condition
    was, so the way to the helper cannot depend on the property that is set here."""
    glide = leave_when()
    start = [*kodi_keep_place(), (glide, "SetProperty(lm.settings.leaving,1,home)"), (glide, "LexMedia(leave_kodi)")]
    return actions_xml("onleft", [*start, (f"![{glide}]", "Action(Back)"), (glide, LEAVE)]) + actions_xml("onback", [*start, (glide, LEAVE)])


def kodi_leave_button():
    """Right and OK turn round, every other key closes the window at once and is given on to the page Advanced."""
    back = actions_xml("onclick", ["ClearProperty(lm.settings.leaving,home)", "SetFocus(3)"]) + actions_xml("onright", ["ClearProperty(lm.settings.leaving,home)", 3])
    on = "".join(actions_xml(f"on{key.lower()}", [f"LexMedia(leave_kodi,{key})"]) for key in ("Up", "Down", "Left"))
    return unseen_button(LEAVE, 1, 1, back, on, actions_xml("onback", ["LexMedia(leave_kodi,Left)", 3]))


def kodi_opening(start):
    """A column gets brighter while the window opens."""
    return f'<animation effect="fade" start="{start}" end="100" {GLIDE} reversible="false" condition="{leave_when()}">WindowOpen</animation>\n'


def kodi_columns():
    """The column of the categories: dimmed while it goes back to the right."""
    return faded(50, LEAVING) + kodi_opening(50)


def kodi_hidden(when):
    return f'<animation effect="fade" start="100" end="0" time="0" condition="{when}">Conditional</animation>\n'


def kodi_still():
    """The categories without the focus, as the page Advanced shows them next: they take the place of the real ones while those glide away."""
    return group_xml(kodi_hidden(f"![{LEAVING}]"), *(group_xml(f"<visible>Window.IsActive({window})</visible>\n", kodi_preview(window)) for window in settingmap.KODI_PAGES))


def kodi_preview(window):
    """The categories of a page of Kodi as they stand in its window without the focus: every row has the small corners, and notches round the first and the last."""
    def name(row):
        return f"Window(home).Property(lm.kodi.{window}.{row})"
    out, low = [], POWER_TOP - 8
    for row in range(1, settingmap.KODI_ROWS + 1):
        top, there = TOP + (row - 1) * (ROW + GAP), f"!String.IsEmpty({name(row)})"
        out.append(image(0, top, WIDTH, ROW, tex("st_row_mid"), "lm_surface", there, border=20)
                   + label(16, top, WIDTH - 32, ROW, "lm_body", "lm_text", f"$INFO[{name(row)}]") + notch(0, top + ROW - OUTER, WIDTH, "bottom", f"{there} + String.IsEmpty({name(row + 1)})"))
    out.append(notch(0, TOP, WIDTH, "top") + image(0, low, WIDTH, 720 - low, "lexmedia/white.png", "lm_background"))
    out.append(image(0, low + 8, WIDTH, 48, tex("st_row_only"), "lm_surface", border=20) + image(14, low + 20, 24, 24, "lexmedia/dialogs/Tune.png", "lm_textMuted")
               + label(48,low + 8, WIDTH - 64, 48, "lm_title", "lm_textMuted", "$INFO[Window(home).Property(lm.kodi.level)]"))
    return group_xml(f"<visible>!String.IsEmpty({name(1)})</visible>\n", *out)  # nothing at all without categories


def kodi_slides():
    return (f'<animation effect="slide" start="{units(STEP)},0" end="0,0" {GLIDE} reversible="false" condition="{leave_when()}">WindowOpen</animation>\n'
            + slide(STEP, LEAVING) + slide(-STEP, KODI_INSIDE))


def kodi_dimmed():
    return faded(50, f"![{KODI_INSIDE}]") + faded(0, LEAVING)


def kodi_strip():
    """The strip over the settings of a category. While they are the right column the title of their first group stands there."""
    return group_xml(fading(KODI_INSIDE), strip_xml())


def advanced_copy():
    """The page Advanced to the left of the categories. It is seen only while the window opens and closes, with the row that leads here."""
    rows = page_rows("advanced")
    out = []

    def sign(row, ink, when):
        if row["shape"] != "switch":
            return image(WIDTH - 40, (ROW - 22) / 2, 22, 22, "lexmedia/icons/SetChevronRight.png", ink, when)
        return "".join(image(SWITCH_LEFT, (ROW - SWITCH[1]) / 2, *SWITCH, tex(f"dialogs/switch_{state}"), "lm_text", shown) for state, shown in (("on", row["state"]), ("off", f"!{bracket(row['state'])}")))

    for number, (row, position) in enumerate(zip(rows, positions(rows))):
        window = kodi_window(row)
        here = f"Window.IsActive({window})" if window else "false"
        shape = tex("st_row_" + position)
        if number and rows[number - 1]["section"] != row["section"]:
            out.append(space(SECTION_GAP))
        out.append(f'<control type="group">\n<width>{units(WIDTH)}</width>\n<height>{units(ROW + GAP)}</height>\n' + (f"<visible>{escape(row['visible'])}</visible>\n" if row.get("visible") else "")
                   + image(0, 0, WIDTH, ROW, shape, "lm_surface", f"!{here}", border=20) + (image(0, 0, WIDTH, ROW, shape, "$VAR[LM_FocusFill]", here, border=20) if window else "")
                   + "".join(image(16, (ROW - 22) / 2, 22, 22, picture_of(row), muted, when) + sign(row, muted, when)
                             + label(TITLE_ICON,0, WIDTH - 120, ROW, "lm_body", ink, label_of(row), extra=f"<visible>{when}</visible>\n")
                             for ink, muted, when in (("lm_text", "lm_textMuted", f"!{here}"), ("$VAR[LM_FocusInk]", "$VAR[LM_SetMuted]", here))[:1 + bool(window)])
                   + "</control>\n")
    return group_xml(f"<left>{units(-STEP)}</left>\n<visible>!String.IsEmpty({THROUGH})</visible>\n",
                     f'<control type="grouplist">\n<top>{units(TOP)}</top>\n<width>{units(WIDTH)}</width>\n<height>{units(720 - TOP)}</height>\n<orientation>vertical</orientation>\n<itemgap>0</itemgap>\n'
                     + "".join(out) + "</control>\n")


def menu_strip():
    """What moves out to the left passes below the side menu."""
    return image(0, 0, LEFT - 8, 720, "lexmedia/white.png", "lm_background")


def page_window(page):
    """Every window holds all pages; one other than the first only starts on its own page, for whoever opens it from outside."""
    window_id = WINDOWS[page]
    head = f'<window type="window" id="{window_id}">\n' if isinstance(window_id, int) else "<window>\n"
    top = page_rows(page)[0]
    first = list_of(page) if top.get("visible") else top["control"]
    sync ="<onload>LexMedia(sync)</onload>\n"  # lm.synced stays, or rows that hide would show for a moment whenever the window opens
    if page == "hub":
        # Out of another window of the settings: Kodi gives the focus to the row that had it when this one closed, but the way still belongs to the other window.
        across = "!String.IsEmpty(Window(home).Property(lm.settings.page)) + [!String.IsEmpty(Window(home).Property(lm.settings.reopen)) | !String.IsEmpty(Window(home).Property(lm.settings.way))]"
        sync += f'<onload condition="{across}">SetFocus({list_of("hub")})</onload>\n<onload>ClearProperty(lm.settings.page,home)</onload>\n'
    else:
        entering = f"!String.IsEqual(Window(home).Property(lm.settings.page),{window_id}) | !String.IsEmpty(Window(home).Property(lm.settings.reopen))"
        sync += (f'<onload condition="{entering}">SetProperty(lm.settings.1,{page},home)</onload>\n<onload>SetProperty(lm.settings.page,{window_id},home)</onload>\n'
                 f'<onload condition="!String.IsEmpty(Window(home).Property(lm.settings.reopen))">SetFocus({above(page)})</onload>\n')
    sync += "<onload>ClearProperty(lm.settings.reopen,home)</onload>\n"
    # Kodi gives the focus back to where it was when the window closed: in the side menu, in the header, or on nothing with the pointer.
    beside = f"Control.HasFocus({CATCHER}) | {in_the_header()} | ControlGroup(9000).HasFocus"
    remembered = f'<onload condition="{beside}">SetFocus({LIST if page == "hub" else first})</onload>\n'
    sync = "<onload>ClearProperty(lm.settings.way,home)</onload>\n" + remembered + sync
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n{head}<defaultcontrol>{first}</defaultcontrol>\n<backgroundcolor>lm_background</backgroundcolor>\n{sync}'
            f'<onunload>ClearProperty(lm.menu,home)</onunload>\n<onunload>ClearProperty(lm.settings.way,home)</onunload>\n<controls>\n{catcher_xml()}{way_up_xml()}{library_ways_xml()}<control type="group" id="{LIST}">\n<defaultcontrol always="true">{WAY_IN}</defaultcontrol>\n{way_in_xml()}<include>LM_SettingsSurface</include>\n</control>\n{menu_strip()}{headers_xml()}'
            f'<include content="LM_SideMenu"><param name="content">{LIST}</param></include>\n</controls>\n</window>\n')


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
        piece = {key: item[key] for key in ("id", "how", "kind", "setting", "name", "values", "min", "max", "conv", "bit", "on", "off", "unit", "default", "invert", "reload", "as_bool", "keymap", "keeps", "shows")
                 if key in item}
        out[name] = piece
    return json.dumps({"entries": out}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def script_choices():
    out = {}
    for name, item in script_entries().items():
        out[name] = {"title": spoken(item["title"])}
    return json.dumps({"entries": out}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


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


def shape_textures(px):
    put = {"st_row_only": row_shape(px, OUTER, OUTER), "st_row_first": row_shape(px, OUTER, INNER), "st_row_mid": row_shape(px, INNER, INNER),
           "st_row_last": row_shape(px, INNER, OUTER)}
    put["st_notch_top"], put["st_notch_bottom"] = 1 - put["st_row_only"][:px(OUTER)], 1 - put["st_row_only"][-px(OUTER):]
    pill = shapes.rounded(px(28) * 2, px(28), px(6))
    hollow = shapes.rounded(px(28) * 2 - 2 * px(1), px(28) - 2 * px(1), px(6) - px(1))
    ring_pill = pill.copy()
    ring_pill[px(1):px(28) - px(1), px(1):px(28) * 2 - px(1)] -= hollow
    put["st_pill"] = ring_pill.clip(0, 1)
    put["st_ring42"] = shapes.ring(px(42), px(42), px(21), px(1))
    put["st_radio_off"] = shapes.ring(px(SIGN), px(SIGN), px(SIGN) / 2, px(2))
    put["st_radio_on"] = shapes.ring(px(SIGN), px(SIGN), px(SIGN) / 2, px(2))
    dot, inside = shapes.rounded(px(12), px(12), px(12) / 2), px(SIGN) // 2 - px(12) // 2
    put["st_radio_on"][inside:inside + px(12), inside:inside + px(12)] = dot
    put["st_bar16"] = shapes.rounded(px(16) + 4, px(16), px(8))
    return put


def icons_json():
    return json.dumps(icon_paths(), indent=1, sort_keys=True) + "\n"


def files():
    return {AREA / "icons.json": icons_json(), ROOT / "SETTINGS.md": table(),
            ROOT / "script/resources/lib/lexmedia/settings_map.json": script_map(),
            ROOT / "script/resources/i18n/choices.json": script_choices()}


NAMES = {"ROUND": ROUND, "ROUND_GAP": ROUND_GAP, "surface_xml": surface_xml, "level_expressions": level_expressions, "chosen_expressions": chosen_expressions, "setting_variables": value_variables,
         "page_window": page_window, "menu_strip": menu_strip, "has_desktop": has_desktop, "own_label": lambda name: text_label(own(name))}
HEADS = {"settings": settings_head(text_label(page_title("hub")), str(WAY_IN), arrow=False, right=str(LIST), up=str(LIST)),
         "settings_page": settings_head("$VAR[LM_SettingsTitle]", str(WAY_IN)),
         "kodi_settings": settings_head("$VAR[LM_KodiSettingsTitle]", KODI_BELOW, KODI_UP)}


def main():
    for path, text in files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)
    print(*files(), sep="\n")


if __name__ == "__main__":
    sys.exit(main())
