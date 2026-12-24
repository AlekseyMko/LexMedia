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


def scanning_video():
    return xbmc.getCondVisibility("Library.IsScanningVideo")


def wait_while(scanning):
    monitor = xbmc.Monitor()
    for _ in range(SCAN_LIMIT_S):
        if not scanning() or monitor.waitForAbort(1):
            return


def scan_library():
    """New films and shows do not wait for the music, which can take much longer."""
    if not scanning_video():
        xbmc.executebuiltin("UpdateLibrary(video)")
    if not xbmc.getCondVisibility("Skin.HasSetting(hide_music)"):
        area_music.scan()
    xbmc.Monitor().waitForAbort(SCAN_START_S)
    wait_while(scanning_video)
    refresh("scanned")
    if area_music.scanning():
        wait_while(area_music.scanning)
        show_albums()


def show_albums():
    albums = [] if xbmc.getCondVisibility("Skin.HasSetting(hide_music)") else area_music.newest(continue_watching.LIMIT)
    show_row("albums", [*albums, ALL] if albums else [])


def refresh(what=""):
    """What "list" leaves out: the albums and the backdrops are not looked at. "all" scans the library for new files first, and only
    somebody who asks for it does that: the end of every scan comes here with "scanned", and a scan begun then would never be the last."""
    if what == "all":
        scan_library()
        return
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
        show_albums()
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
