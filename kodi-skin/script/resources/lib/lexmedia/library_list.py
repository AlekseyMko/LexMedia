"""The list of the libraries: its file in the profile, and its copy in the strings of the skin, which draws from them without the helper."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Lock

import xbmc
import xbmcvfs

from . import cartoons, home_places, kodi, languages, libraries, library_folders, profile_marks, titles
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


def kept_settings():
    """The settings of the skin in the file of the profile. Kodi does not mind a name that is not UTF-8 there."""
    file = file_contents(skin_settings())
    return {} if file is None else {one.get("id"): one.text for one in ET.fromstring(file.decode(errors="replace"))}


def is_whole():
    try:
        kept_settings()
    except ET.ParseError:
        return False
    return True


def made():
    """(the list for a profile without one, what the strings of the skin are to say besides). The settings an older version kept come from the file: after a change of the
    profile Kodi starts the service before it has loaded those of the new one, and tells those of the profile before. It writes the file half a second after a change and
    empties it for that, so one that is not whole is looked at again. A new installation has no such file, and a broken list was made once before. Cartoons are in use
    by their folders or by one film; an error of Kodi says nothing of the films, so it counts as one."""
    kodi.wait_for(is_whole)
    said = kept_settings()
    state = libraries.from_settings(said.get("library_order") or "", [name for name in libraries.SWITCHES if said.get(name) == "true"])
    if stored().exists() or not skin_settings().exists():
        return state, {}
    folders = library_folders.load()
    asked = {"properties": [], "filter": cartoons.tagged(folders), "limits": {"start": 0, "end": 1}}
    used = not cartoons.are_away(said, folders) and (folders.get(cartoons.OLD) or kodi.call("VideoLibrary.GetMovies", asked).get("limits", {}).get("total") != 0)
    return cartoons.brought(state, said, folders, titles.texts(kodi.spoken())["lib_cartoons"] if used else "")


def now():
    """(the list, the folders chosen for the built-in libraries), what the rules are made of. One task of the helper asks once."""
    return load() or made()[0], library_folders.load()


def held():
    """The list, made of those settings when there is none. From then on they are only written. The last broken one is kept beside it."""
    state = load()
    if state is None:
        state, strings = made()
        if strings:
            if xbmc.getSkinDir() != SKIN:
                return state  # Kodi takes strings only for the skin that is loaded, so all of it waits for ours
            from . import area_library
            tell_skin(strings)
            filters = area_library.kept_filters(cartoons.OLD)
            if filters and cartoons.SLOT in state["own"]:
                area_library.apply_filters(cartoons.SLOT, filters[cartoons.OLD])
        if stored().exists():
            stored().replace(stored().with_name("libraries.json.broken"))
        save(state)
    return state


def in_settings(state, label):
    """{setting of the skin: its text, or whether it is on}. label: what gives the text of a string of the skin, for the sections of Home are kept there."""
    folders, (digits, on) = library_folders.load(), libraries.to_settings(state)
    return {**libraries.printed(state, folders), **home_places.printed(state, folders, label), "library_order": digits, **{name: name in on for name in libraries.SWITCHES}}


def called(name, state):
    """The name of any entry of the side menu in the language of Kodi."""
    texts = {**home_places.NAMES, **libraries.NAMES}
    return xbmc.getLocalizedString(texts[name]) if name in texts else libraries.name_of(name, state)


def tell(state):
    """The rows of the list "Side menu", and those of the page Manage libraries: every library, hidden ones too. `by` is empty for the radio, whose folders are on the
    page General."""
    kodi.write_rows("side", [{"name": called(entry, state), "on": "" if entry in state["no_menu"] else "1"} for entry in libraries.listed(state)], profile_marks.ROWS["side"])
    folders, say, rows = library_folders.load(), languages.said(TEXT, kodi.spoken()), []
    for name in libraries.in_order(state):
        kind, own = libraries.kind(name, state), state["own"].get(name)
        by, values = (own["by"], own["values"]) if own else ("" if name == "radio" else "built_in", folders.get(name, []))
        holds = libraries.said(by, values)
        rows.append({"name": called(name, state), "id": name, "icon": libraries.ICONS[kind], "by": by, "holds": holds, "hidden": "1" if name in state["hidden"] else "",
                     "detail": f"{called(kind, state)} · {say[by].format(holds)}" if own else ""})
    kodi.write_rows("libs", rows, profile_marks.ROWS["libs"])
    kodi.home().setProperty("lm.libs.full", "1" if libraries.is_full(state) else "")


def tell_again():
    """For a page that opens. An arrow goes by the place that is shown, so an older order is not to come after the one of a press."""
    with ONE_AT_A_TIME:
        tell(now()[0])


def write(state):
    """Whether anything differed in the strings."""
    if xbmc.getSkinDir() != SKIN:
        return False
    tell(state)
    return tell_skin(in_settings(state, kodi.skin_strings(home_places.SAID).get))


def tell_skin(settings, said=None):
    """Those of the skin that say something else, and whether there were any. said: what the strings said before the values were read, when that takes a while: what the
    viewer chooses meanwhile stays."""
    told = []
    if said is None:
        said = kodi.skin_strings([name for name, value in settings.items() if not isinstance(value, bool)])
    for name, value in settings.items():
        if value != (xbmc.getCondVisibility(f"Skin.HasSetting({name})") if isinstance(value, bool) else said[f"Skin.String({name})"]):
            told.append(f"Skin.SetBool({name})" if value is True else f"Skin.SetString({name},{quoted(value)})" if value else f"Skin.Reset({name})")
    for command in told[:-1]:
        xbmc.executebuiltin(command)
    if told:
        kodi.run(told[-1])
    return bool(told)


def home_is_old():
    """Home is on screen with other kinds of rows than the strings say."""
    return (xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility("Window.IsActive(home)")
            and home_places.is_old(kodi.home().getProperty("lm.home.kinds"), kodi.skin_strings(home_places.KINDS).get))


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
    """Titles stand in other libraries now. The lists of Kodi follow the strings; what the helper has read of a library is read again when it is shown. How many titles
    each one holds tells an empty library why it is empty; Home counts them with its rows, see show_on_home."""
    from . import area_library
    area_library.invalidate_trees()
    kodi.home().setProperty("lm.genre.library", "")
    if not xbmc.getCondVisibility("Window.IsActive(home)"):
        xbmc.executebuiltin("NotifyAll(script.lexmedia,count_titles)")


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
    elsewhere = libraries.holdings(state) != libraries.holdings(before)
    if elsewhere:
        moved()
        if xbmc.getSkinDir() == SKIN:
            step_aside(before, state)
    show_on_home(written and elsewhere)
