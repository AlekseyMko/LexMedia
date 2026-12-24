"""The home screen: the rows Kodi has no list for, to continue and the new albums, and the backdrops."""
import time
from pathlib import Path

import xbmc
import xbmcvfs

from . import area_music, backdrops, continue_watching, kodi, library, library_folders

BACKDROPS = "special://profile/addon_data/script.lexmedia/backdrops/"
FIELDS = ("label", "subtitle", "thumb", "dbtype", "dbid", "played", "path", "node.type")
ROWS = {"continue": 101, "albums": 104}  # their lists on Home
READ_AFTER_MS = 1100
ALL = {"node.type": "target_folder"}
HIDING ={"movies": "hide_movies", "cartoons": "hide_cartoons", "series": "hide_series"}


def show_row(name, rows):
    """The skin shows as many cards as the property lm.<name> says. Kodi reads the rest of the properties once a second, so new cards wait for that."""
    kodi.write_rows(name, rows, FIELDS)
    count, had = len(rows), int(kodi.home().getProperty(f"lm.{name}") or 0)
    if count > had:
        xbmc.sleep(READ_AFTER_MS)
    if count and not had:
        kodi.home().setProperty(f"lm.came.{ROWS[name]}", "1")
    kodi.home().setProperty(f"lm.{name}", str(count) if count else "")


def scan_library():
    """The service hears the end of each scan and calls refresh("scanned") or music_scanned()."""
    if not xbmc.getCondVisibility("Library.IsScanningVideo"):
        xbmc.executebuiltin("UpdateLibrary(video)")
    if not xbmc.getCondVisibility("Skin.HasSetting(hide_music)"):
        area_music.scan()


def tell_titles():
    """How many titles each library holds. Kodi refreshes only a list that has items, so the skin asks again for an empty one when this has changed."""
    home, selections = kodi.home(), library_folders.load()
    for name in library.LIBRARIES:
        method, asked, _ = library.question(name, [], selections=selections)
        total = kodi.call(method, {**asked, "limits": {"start": 0, "end": 1}}).get("limits", {}).get("total") or ""
        if str(total) != home.getProperty(f"lm.held.{name}").partition("-")[0]:
            home.setProperty(f"lm.held.{name}", f"{total}-{time.time()}" if total else "")


def show_albums():
    albums = [] if xbmc.getCondVisibility("Skin.HasSetting(hide_music)") else area_music.newest(continue_watching.LIMIT)
    show_row("albums", [*albums, ALL] if albums else [])


def music_scanned(_=""):
    if not area_music.music_scanned():
        show_albums()


def refresh(what=""):
    """What "list" leaves out: the albums and the backdrops are not looked at. "all" only starts a scan for new files, and its end
    comes here with "scanned": a scan begun then would never be the last."""
    if what == "all":
        scan_library()
        return
    tell_titles()
    hidden = {name for name, flag in HIDING.items() if xbmc.getCondVisibility(f"Skin.HasSetting({flag})")}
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
    kodi.home().setProperty("lm.albums.listed", "1")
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
COMMANDS = {"refresh": refresh, "music_scanned": music_scanned}
