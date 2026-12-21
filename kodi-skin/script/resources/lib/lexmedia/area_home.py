"""The home screen: the rows Kodi has no list for, to continue and the new albums, and the backdrops."""
from pathlib import Path

import xbmc
import xbmcvfs

from . import area_music, backdrops, continue_watching, kodi, library_folders

BACKDROPS = "special://profile/addon_data/script.lexmedia/backdrops/"
FIELDS = ("label", "subtitle", "thumb", "dbtype", "dbid", "played", "path", "node.type")
READ_AFTER_MS = 1100
ALL = {"node.type": "target_folder"}
SCAN_START_S = 2
SCAN_LIMIT_S = 30 * 60
HIDING ={"movies": "hide_movies", "cartoons": "hide_cartoons", "series": "hide_series"}


def show_row(name, rows):
    """The skin shows as many cards as the property lm.<name> says. Kodi reads the rest of the properties once a second, so new cards wait for that."""
    kodi.write_rows(name, rows, FIELDS)
    count, had = len(rows), int(kodi.home().getProperty(f"lm.{name}") or 0)
    if count > had:
        xbmc.sleep(READ_AFTER_MS)
    kodi.home().setProperty(f"lm.{name}", str(count) if count else "")


def scan_library():
    monitor = xbmc.Monitor()
    if not xbmc.getCondVisibility("Library.IsScanningVideo"):
        xbmc.executebuiltin("UpdateLibrary(video)")
    monitor.waitForAbort(SCAN_START_S)
    for _ in range(SCAN_LIMIT_S):
        if not xbmc.getCondVisibility("Library.IsScanningVideo") or monitor.waitForAbort(1):
            return


def refresh(what=""):
    """What "list" leaves out: the albums and the backdrops are not looked at. "all" scans the library for new files first."""
    if what == "all":
        scan_library()
    hidden = {library for library, flag in HIDING.items() if xbmc.getCondVisibility(f"Skin.HasSetting({flag})")}
    unified = not xbmc.getCondVisibility("Skin.HasSetting(home_per_library)")
    rows = []
    if unified:
        selections = library_folders.load()
        entries = continue_watching.collect(kodi.call, kodi.spoken(), selections)
        rows = [continue_watching.row(entry) for entry in continue_watching.shown(entries, hidden, selections)]
    show_row("continue", rows)
    kodi.home().setProperty("lm.continue.listed", "1")
    if what == "list":
        return
    if what or not kodi.home().getProperty("lm.albums"):
        albums = [] if xbmc.getCondVisibility("Skin.HasSetting(hide_music)") else area_music.newest(continue_watching.LIMIT)
        show_row("albums", [*albums, ALL] if albums else [])
    if kodi.home().getProperty("lm.baking"):
        return
    kodi.home().setProperty("lm.baking", "1")
    try:
        done, failed = backdrops.bake(kodi.call, Path(xbmcvfs.translatePath(BACKDROPS)), kodi.read, xbmc.Monitor().abortRequested)
    finally:
        kodi.home().clearProperty("lm.baking")
        kodi.home().setProperty("lm.baked", "1")
    if done or failed:
        xbmc.log(f"script.lexmedia: backdrops baked {done}, failed {failed}", xbmc.LOGINFO)


PAGES = {}
COMMANDS = {"refresh": refresh}
