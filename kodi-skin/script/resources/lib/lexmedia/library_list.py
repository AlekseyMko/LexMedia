"""The list of the libraries: its file in the profile, and its copy in the strings of the skin, which draws from them without the helper."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Lock

import xbmc
import xbmcvfs

from . import home_places, kodi, libraries, library_folders
from .profile_files import file_contents, replace_contents
from .text import as_json, quoted

SKIN = "skin.lexmedia"
ONE_AT_A_TIME = Lock()


def skin_settings():
    return Path(xbmcvfs.translatePath(f"special://profile/addon_data/{SKIN}/")) / "settings.xml"


def stored():
    return library_folders.profile().with_name("libraries.json")


def load():
    """The list, or None when there is no file or a broken one. An error of the disk is neither, and a new list would cost the viewer the own libraries."""
    try:
        return libraries.sound(json.loads(file_contents(stored()) or b""))
    except ValueError:
        return None


def save(state):
    replace_contents(stored(), as_json(json.dumps(state, ensure_ascii=False)))


def settings():
    """The order and the switches of the settings page. Kodi has those of the skin that is on, the others are in its file."""
    if xbmc.getSkinDir() == SKIN:
        return xbmc.getInfoLabel("Skin.String(library_order)"), [name for name in libraries.SWITCHES if xbmc.getCondVisibility(f"Skin.HasSetting({name})")]
    file = file_contents(skin_settings())
    said = {one.get("id"): one.text for one in ET.fromstring(file)} if file else {}
    return said.get("library_order") or "", [name for name in libraries.SWITCHES if said.get(name) == "true"]


def now():
    """(the list, the folders chosen for the built-in libraries), what the rules are made of. One task of the helper asks once."""
    return load() or libraries.from_settings(*settings()), library_folders.load()


def in_step():
    """The list as the settings page has it by now, which writes the settings of the skin only."""
    found = load()
    state = libraries.from_settings(*settings(), found)
    if state != found:
        save(state)
    return state


def strings(label):
    """label: what gives the text of a string of the skin, for the sections of Home are kept there."""
    state, folders = in_step(), library_folders.load()
    return {**libraries.printed(state, folders), **home_places.printed(state, folders, label)}


def home_is_old():
    """Home is on screen with other kinds of rows than the strings say."""
    return xbmc.getCondVisibility("Window.IsActive(home)") and home_places.is_old(kodi.home().getProperty("lm.home.kinds"), xbmc.getInfoLabel)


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
        said = strings(xbmc.getInfoLabel)
        if xbmc.getSkinDir() != SKIN:
            return
        told = [f"Skin.SetString({name},{quoted(text)})" if text else f"Skin.Reset({name})"
                for name, text in said.items() if text != xbmc.getInfoLabel(f"Skin.String({name})")]
        for command in told[:-1]:
            xbmc.executebuiltin(command)
        if told:
            kodi.run(told[-1])
    show_on_home(told)
