"""New files of one library of videos or of all. Kodi has one scan of videos at a time and ends it when it is asked for another, so a library waits for its turn."""
import threading
from urllib.parse import quote

import xbmc

from . import category_paths, kodi, library, library_folders
from .text import quoted

EVERYTHING = "all"
TURNS = "lm.scan"  # the libraries in the order they were asked for; Kodi goes through the first. The buttons turn by it
ONE_AT_A_TIME, BEGUN = threading.Lock(), threading.Event()


def scan(name=EVERYTHING):
    with ONE_AT_A_TIME:
        waiting = turns()
        if {name, EVERYTHING} & set(waiting) or not waiting and running():
            return
        keep([*waiting, name])
        if not waiting:
            begin(name)


def scanned(_=""):
    """The end of a scan. Kodi tells of it a moment before it can begin another one."""
    with ONE_AT_A_TIME:
        waiting = turns()[1:]
        if waiting and not kodi.wait_for(lambda: not running()):
            waiting = []  # somebody else has begun one meanwhile
        keep(waiting)
        if waiting:
            begin(waiting[0])


def begin(name):
    found = folders(name)
    BEGUN.clear()
    xbmc.executebuiltin(f"UpdateLibrary(video,{quoted(joined(found))})" if found else "UpdateLibrary(video)")
    if not kodi.wait_for(BEGUN.is_set):
        keep([])


def running():
    return xbmc.getCondVisibility("Library.IsScanningVideo")


def turns():
    return [name for name in kodi.home().getProperty(TURNS).split(",") if name]


def keep(names):
    kodi.home().setProperty(TURNS, ",".join(names))


def joined(roots):
    """One path for Kodi, which takes it apart and goes through all of them in one scan."""
    return roots[0] if len(roots) == 1 else f"multipath://{'/'.join(quote(root, safe='') for root in roots)}/"


def folders(name):
    """Where new titles of a library can be: the folders chosen for it, else the sources but for those that hold other libraries alone. Nothing stands for
    everywhere, which is also right when some of its titles are outside all of these."""
    if name == EVERYTHING:
        return []
    selections = library_folders.load()
    if selections.get(name):
        return selections[name]

    def titles(one, roots=()):
        return library.held(kodi.call, one, selections, roots)

    found = []
    for source in kodi.call("Files.GetSources", {"media": "video"}).get("sources", []):
        roots = category_paths.roots([source["file"]])
        if titles(name, roots) or not any(titles(other, roots) for other in library.LIBRARIES):
            found += roots
    return found if titles(name, found) == titles(name) else []
