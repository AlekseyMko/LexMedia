"""The list of the libraries: its file in the profile, and its copy in the strings of the skin, which draws from them without the helper."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Lock

import xbmc
import xbmcvfs

from . import home_places, kodi, languages, libraries, library_folders, profile_marks
from .profile_files import file_contents, replace_contents
from .text import as_json, quoted
from .translations import HELPER

SKIN = "skin.lexmedia"
TEXT = HELPER["libraries"]["TEXT"]
ONE_AT_A_TIME = Lock()


def skin_settings():
    return Path(xbmcvfs.translatePath(f"special://profile/addon_data/{SKIN}/")) / "settings.xml"


def stored():
    return library_folders.profile().with_name("libraries.json")


def load():
    """The list, or None when there is no file or a broken one. An error of the disk is neither, and a new list would cost the viewer the own libraries."""
    try:
        found = json.loads(file_contents(stored()) or b"")
    except ValueError:
        return None
    return libraries.sound(found) if isinstance(found, dict) else None


def save(state):
    replace_contents(stored(), as_json(json.dumps(state, ensure_ascii=False)))


def settings():
    """The order and the switches an older version kept. Kodi has those of the skin that is on, the others are in its file."""
    if xbmc.getSkinDir() == SKIN:
        return xbmc.getInfoLabel("Skin.String(library_order)"), [name for name in libraries.SWITCHES if xbmc.getCondVisibility(f"Skin.HasSetting({name})")]
    file = file_contents(skin_settings())
    said = {one.get("id"): one.text for one in ET.fromstring(file)} if file else {}
    return said.get("library_order") or "", [name for name in libraries.SWITCHES if said.get(name) == "true"]


def now():
    """(the list, the folders chosen for the built-in libraries), what the rules are made of. One task of the helper asks once."""
    return load() or libraries.from_settings(*settings()), library_folders.load()


def held():
    """The list, made of those settings when there is none. From then on they are only written."""
    state = load()
    if state is None:
        state = libraries.from_settings(*settings())
        save(state)
    return state


def in_settings(state, label):
    """{setting of the skin: its text, or whether it is on}. label: what gives the text of a string of the skin, for the sections of Home are kept there."""
    folders, (digits, on) = library_folders.load(), libraries.to_settings(state)
    return {**libraries.printed(state, folders), **home_places.printed(state, folders, label), "library_order": digits, **{name: name in on for name in libraries.SWITCHES}}


def called(name, state):
    """The name of any library in the language of Kodi."""
    return xbmc.getLocalizedString(home_places.NAMES[name]) if name in home_places.NAMES else libraries.name_of(name, state)


def tell(state=None):
    """The rows of the page Manage libraries: every library, hidden ones too. `by` is empty for the radio, whose folders are on the page General."""
    state, folders, say, rows = state or now()[0], library_folders.load(), languages.said(TEXT, kodi.spoken()), []
    for name in libraries.in_order(state):
        kind, own = libraries.kind(name, state), state["own"].get(name)
        by, values = (own["by"], own["values"]) if own else ("" if name == "radio" else "built_in", folders.get(name, []))
        holds = libraries.said(by, values)
        rows.append({"name": called(name, state), "id": name, "icon": libraries.ICONS[kind], "by": by, "holds": holds, "hidden": "1" if name in state["hidden"] else "",
                     "detail": f"{called(kind, state)} · {say[by].format(holds)}" if own else ""})
    kodi.write_rows("libs", rows, profile_marks.ROWS["libs"])
    kodi.home().setProperty("lm.libs.full", "1" if libraries.is_full(state) else "")


def write(state):
    """Whether anything differed in the strings."""
    if xbmc.getSkinDir() != SKIN:
        return False
    tell(state)
    told = []
    for name, value in in_settings(state, xbmc.getInfoLabel).items():
        if value != (xbmc.getCondVisibility(f"Skin.HasSetting({name})") if isinstance(value, bool) else xbmc.getInfoLabel(f"Skin.String({name})")):
            told.append(f"Skin.SetBool({name})" if value is True else f"Skin.SetString({name},{quoted(value)})" if value else f"Skin.Reset({name})")
    for command in told[:-1]:
        xbmc.executebuiltin(command)
    if told:
        kodi.run(told[-1])
    return bool(told)


def home_is_old():
    """Home is on screen with other kinds of rows than the strings say."""
    return (xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility("Window.IsActive(home)")
            and home_places.is_old(kodi.home().getProperty("lm.home.kinds"), xbmc.getInfoLabel))


def show_on_home(changed):
    """Rows of another kind come only as Home is opened, and Kodi opens no window under a dialog: the end of the side sheet publishes again then. All others change with
    the strings, and what they hold is counted anew."""
    if home_is_old():
        if not xbmc.getCondVisibility("System.HasActiveModalDialog"):
            kodi.home().setProperty("lm.home.anew", "1")  # the same page with other rows does not fade in
            kodi.call("GUI.ActivateWindow", {"window": "home"})
    elif changed and xbmc.getCondVisibility("Window.IsActive(home)"):
        xbmc.executebuiltin("NotifyAll(script.lexmedia,refresh|list)")


def publish(_=""):
    with ONE_AT_A_TIME:
        written = write(held())
    show_on_home(written)


def moved():
    """Titles may stand in other libraries now. The lists of Kodi follow the strings; what the helper has read of a library is read again when it is shown."""
    from . import area_library
    area_library.invalidate_trees()
    kodi.home().setProperty("lm.genre.library", "")


def step_aside(before, state):
    """The library page that lies behind shows the first visible library of the same kind when its own one is gone or hidden now. Without one it looks for itself."""
    shown = xbmc.getInfoLabel("Skin.String(library)") or "movies"
    others = libraries.visible_of(libraries.kind(shown, before), state)
    if shown in libraries.visible(before) and shown not in others and others:
        xbmc.executebuiltin(f"Skin.SetString(library,{others[0]})")


def change(how, *given, **named):
    """how: a function of libraries that gives a new state, with what it is given beside the state."""
    with ONE_AT_A_TIME:
        before = held()
        state = how(*given, state=before, **named)
        if state != before:
            save(state)
        written = write(state)
    if state != before:
        moved()
        if xbmc.getSkinDir() == SKIN:
            step_aside(before, state)
    show_on_home(written)
