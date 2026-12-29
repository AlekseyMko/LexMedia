"""The list of the libraries: its file in the profile, and its copy in the strings of the skin, which draws from them without the helper."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Lock

import xbmc
import xbmcvfs

from . import kodi, libraries, library_folders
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


def held():
    """The list, made of those settings when there is none. From then on they are only written."""
    state = load()
    if state is None:
        state = libraries.from_settings(*settings())
        save(state)
    return state


def in_settings(state):
    """{setting of the skin: its text, or whether it is on}"""
    digits, on = libraries.to_settings(state)
    return {**libraries.printed(state, library_folders.load()), "library_order": digits, **{name: name in on for name in libraries.SWITCHES}}


def write(state):
    if xbmc.getSkinDir() != SKIN:
        return
    told = []
    for name, value in in_settings(state).items():
        if value != (xbmc.getCondVisibility(f"Skin.HasSetting({name})") if isinstance(value, bool) else xbmc.getInfoLabel(f"Skin.String({name})")):
            told.append(f"Skin.SetBool({name})" if value is True else f"Skin.SetString({name},{quoted(value)})" if value else f"Skin.Reset({name})")
    for command in told[:-1]:
        xbmc.executebuiltin(command)
    if told:
        kodi.run(told[-1])


def publish(_=""):
    with ONE_AT_A_TIME:
        write(held())


def change(how, *given, **named):
    """how: a function of libraries that gives a new state, with what it is given beside the state."""
    with ONE_AT_A_TIME:
        before = held()
        state = how(*given, state=before, **named)
        if state != before:
            save(state)
        write(state)
