"""The entry ".." of Kodi's lists. The setting for it is Kodi's own: LexMedia begins with it off, and what the viewer chooses then holds. Another skin gets
back the value it had. A file keeps both values, whose value Kodi holds, and whether Kodi has saved it."""
import json
from contextlib import suppress
from pathlib import Path
from threading import Event, Lock

import xbmc
import xbmcvfs

from . import area_settings
from .profile_files import file_contents, replace_contents

SKIN = "skin.lexmedia"
SETTING = "filelists.showparentdiritems"
FILE = "special://profile/addon_data/script.lexmedia/parent_items.json"
HERE, ELSEWHERE = "here", "elsewhere"
KODI_BEGINS_WITH = True
DAMAGED = {}
LOCK = Lock()
SAVED_BY_KODI = Event()  # and the file does not say so yet


class NoAnswer(Exception):
    """Kodi did not say what the setting is."""


def read_file():
    """None before LexMedia was ever the skin."""
    contents = file_contents(Path(xbmcvfs.translatePath(FILE)))
    if contents is None:
        return None
    try:
        kept = json.loads(contents.decode("utf-8"))
        whole = kept["holds"] in (HERE, ELSEWHERE) and all(isinstance(kept[name], bool) for name in (HERE, ELSEWHERE, "saved"))
    except (ValueError, KeyError, TypeError):
        return DAMAGED
    return kept if whole else DAMAGED


def write_file(kept):
    replace_contents(Path(xbmcvfs.translatePath(FILE)), json.dumps(kept).encode("utf-8"))


def is_shown():
    answer = area_settings.read_kodi(SETTING)
    if answer not in ("true", "false"):
        raise NoAnswer
    return answer == "true"


def put(shown):
    """An open list gets or loses the entry only when it is read anew."""
    if shown != is_shown():
        area_settings.write_kodi(SETTING, "true" if shown else "false")
        if xbmc.getCondVisibility("Window.IsMedia"):
            xbmc.executebuiltin("Container.Refresh")
    xbmc.executebuiltin("Skin.Reset(parent_items)")  # Kodi saves its settings with it, not after a change over JSON-RPC. There is no such setting, so no skin gets one


def take(side):
    """Gives Kodi the value of this side. It is noted before it is done, so that after an end in between the next start does it again and takes nothing for a choice of the viewer."""
    kept = read_file()
    if kept and SAVED_BY_KODI.is_set():
        kept["saved"] = True
    if kept is None and side == ELSEWHERE or kept and kept["holds"] == side and kept["saved"]:
        return
    if kept is None:
        kept = {ELSEWHERE: is_shown(), HERE: False}
    elif not kept:
        now = is_shown()
        kept = {ELSEWHERE: now if side == ELSEWHERE else KODI_BEGINS_WITH, HERE: now}
    elif kept["holds"] != side and kept["saved"]:
        kept[kept["holds"]] = is_shown()
    write_file({**kept, "holds": side, "saved": False})
    SAVED_BY_KODI.clear()
    put(kept[side])
    area_settings.ask_after_queue("parent_items_saved")


def note_saved():
    kept = read_file()
    if kept:
        write_file({**kept, "saved": True})
    SAVED_BY_KODI.clear()


def saved(_=""):
    with LOCK:
        SAVED_BY_KODI.set()
        note_saved()


def toggle(_=""):
    with LOCK:
        put(not is_shown())


class Keeper:
    """Kodi has no word for a change of the skin, so the service asks again and again. As it ends nothing is given back: it also ends with Kodi."""

    def __init__(self):
        self.seen = self.settled = None
        self.failed = False

    def settle(self, skin):
        side = HERE if skin == SKIN else ELSEWHERE
        steady, self.seen = side == self.seen, side  # while Kodi changes the profile, its settings are those of neither for a moment
        if side == self.settled:
            if SAVED_BY_KODI.is_set():
                with suppress(OSError), LOCK:  # logged when it failed first
                    note_saved()
            return
        if not steady or area_settings.skin_in_question():
            return
        try:
            with LOCK:
                take(side)
            self.settled, self.failed = side, False
        except (OSError, NoAnswer) as problem:
            if not self.failed:
                xbmc.log(f"script.lexmedia: the setting for parent folder items could not be kept: {type(problem).__name__}", xbmc.LOGWARNING)
            self.failed = True
