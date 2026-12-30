"""New files of one library of videos or of all. Kodi has one scan of videos at a time and ends it when it is asked for another, so a library waits for its turn."""
import threading

import xbmc

from . import category_paths, folders as film_folders, kodi, libraries, library_list
from .text import quoted

EVERYTHING = "all"
TURNS = "lm.scan"  # the libraries in the order they were asked for. The buttons turn by it
TITLES = {"movies": "VideoLibrary.GetMovies", "shows":"VideoLibrary.GetEpisodes", "musicvideos": "VideoLibrary.GetMusicVideos"}  # of a show Kodi tells one folder
NOT_IN_SOURCES = tuple(f"{scheme}://" for scheme in ("plugin", *film_folders.INSIDE))  # titles of add-ons, and those inside a file
ONE_AT_A_TIME = threading.Lock()
KODI = {"busy": False, "asked": False, "ours": False}  # as the service hears it: a scan runs, one of ours was asked for and has not begun, the one that runs is ours


def begun():
    KODI.update(busy=True, ours=KODI["asked"], asked=False)


def ended():
    """The word for `scanned`: whether it was a scan of ours."""
    ours = "ours" if KODI["ours"] else ""
    KODI.update(busy=False, ours=False)
    return ours


def scan(name=EVERYTHING):
    with ONE_AT_A_TIME:
        waiting = turns()
        if {name, EVERYTHING} & set(waiting) or name == EVERYTHING and not waiting and running():
            return
        keep([*waiting, name])
        if not waiting:
            begin()


def scanned(ours=""):
    """A scan is over, or a clean, which counts as one. Kodi tells of it a moment before it can begin another scan."""
    with ONE_AT_A_TIME:
        if ours:
            keep(turns()[1:])
        if turns():
            begin(kodi.wait_for(lambda: not running()))


def begin(draws=True):
    """The first library gets its turn, or after the end of what somebody else has begun meanwhile. draws: without it Kodi shows nothing at the moment, and its
    conditions stay what they were."""
    try:
        command = looks_for(turns()[0])
        if KODI["busy"] or draws and running():
            return
        KODI["asked"] = True
        xbmc.executebuiltin(command)
        if not kodi.wait_for(lambda: not KODI["asked"]) and not running():
            keep([])
    except Exception:
        keep([])
        raise


def looks_for(name):
    found = folders(name)
    return f"UpdateLibrary(video,{quoted(category_paths.joined(found))})" if found else "UpdateLibrary(video)"


def running():
    return xbmc.getCondVisibility("Library.IsScanningVideo")


def turns():
    return [name for name in kodi.home().getProperty(TURNS).split(",") if name]


def keep(names):
    kodi.home().setProperty(TURNS, ",".join(names))


def titles(kind, *rules):
    asked = {"properties": [], "limits": {"start": 0, "end": 1}}
    rule = category_paths.group("and", [one for one in rules if one])
    return kodi.call(TITLES[kind], {**asked, "filter": rule} if rule else asked).get("limits", {}).get("total", 0)


def chosen(name, state, selections):
    """The folders a library is made of, if it is."""
    own = state["own"].get(name)
    if own:
        return own["values"] if own["by"] == "folders" else []
    return selections.get(name, [])


def folders(name):
    """Where new titles of a library can be: the folders chosen for it, else every source with titles of its kind, films or episodes, or with nothing yet.
    Nothing stands for everywhere: for the first title of a kind, and when some of them are outside all of these. A tag or a genre comes with the scan and in
    any source, so for a library of those the folders of the others do not count."""
    state, selections = library_list.now()
    kind = libraries.kind(name, state)
    if not kind:  # all, or one that is gone
        return []
    mine = chosen(name, state, selections)
    if mine:
        return mine
    others = [] if name in state["own"] else libraries.of_kind(kind, state)
    elsewhere = category_paths.excluded(category_paths.roots(folder for other in others for folder in chosen(other, state, selections)))
    found = []
    for source in kodi.call("Files.GetSources", {"media": "video"}).get("sources", []):
        roots = category_paths.roots([source["file"]])
        inside = category_paths.included(roots)
        if titles(kind, inside, *elsewhere) or not any(titles(other, inside) for other in TITLES):
            found += roots
    reached = [*elsewhere, *category_paths.excluded(NOT_IN_SOURCES)]
    total = titles(kind, *reached)
    return found if total and titles(kind, category_paths.included(found), *reached) == total else []
