"""The home screen: the rows Kodi has no list for, to continue and the new albums, and the backdrops."""
import threading
import time
from pathlib import Path

import xbmc
import xbmcvfs

from . import area_music, backdrops, continue_watching, home_places, home_sections, kodi, libraries, library, library_folders, library_list, profile_marks, video_scan

BACKDROPS = "special://profile/addon_data/script.lexmedia/backdrops/"
ALBUM_BACKDROPS = BACKDROPS + "albums/"
ONE_AT_A_TIME = threading.Lock()
UNREADABLE = set()
FIELDS = ("label", "subtitle", "thumb", "dbtype", "dbid", "played", "path", "node.type")
READ_AFTER_MS = 1100
ALL = {"node.type": "target_folder"}
HIDING ={"movies": "hide_movies", "cartoons": "hide_cartoons", "series": "hide_series"}


def show_row(name, rows):
    """The skin shows as many cards as the property lm.<name> says. Kodi reads the rest of the properties once a second, so new cards wait for that."""
    kodi.write_rows(name, rows, FIELDS)
    count, had = len(rows), int(kodi.home().getProperty(f"lm.{name}") or 0)
    if count > had:
        xbmc.sleep(READ_AFTER_MS)
    kodi.home().setProperty(f"lm.{name}", str(count) if count else "")


def scan_library():
    """The service hears the end of each scan and calls refresh("scanned") or music_scanned()."""
    video_scan.scan()
    if not xbmc.getCondVisibility("Skin.HasSetting(hide_music)"):
        area_music.scan()


def titles(names, state, folders, **more):
    """(key of the answer, the answer) for what libraries of one kind hold together."""
    (method, key), rule = library.METHODS[library.LIBRARIES[libraries.kind(names[0], state)]], libraries.any_of(names, state, folders)
    return key, kodi.call(method, {"properties": [], **({"filter": rule} if rule else {}), **more})


def tell_titles():
    """How many titles each library holds, and the same of every row. Kodi refreshes only a list that has items, so the skin asks again for an empty one when this
    has changed."""
    home, state, folders = kodi.home(), libraries.sound(library_list.load()), library_folders.load()
    for name in (*libraries.WITH_RULES, "cartoons", *libraries.SLOTS):
        total = titles([name], state, folders, limits={"start": 0, "end": 1})[1].get("limits", {}).get("total") or "" if libraries.kind(name, state) else ""
        if str(total) != home.getProperty(f"lm.held.{name}").partition("-")[0]:
            home.setProperty(f"lm.held.{name}", f"{total}-{time.time()}" if total else "")
    for row, inside in home_places.sections(xbmc.getInfoLabel, state):
        home.setProperty(f"lm.held.{row}", "".join(home.getProperty(f"lm.held.{name}") for name in inside))


def show_albums():
    albums = [] if xbmc.getCondVisibility("Skin.HasSetting(hide_music)") else area_music.newest(continue_watching.LIMIT)
    show_row("albums", [*albums, ALL] if albums else [])


def bake(pictures, folder, flag, first=tuple):
    """With the property `flag` the skin asks for the pictures, also for those that are not there yet."""
    kodi.home().setProperty(flag, "1")
    done, failed, replaced = backdrops.bake(pictures, Path(xbmcvfs.translatePath(folder)), kodi.read, xbmc.Monitor().abortRequested, first)
    if done or failed:
        xbmc.log(f"script.lexmedia: backdrops baked {done}, failed {failed}", xbmc.LOGINFO)
    return replaced


def row_fields(name, *fields):
    home = kodi.home()
    return [tuple(home.getProperty(f"lm.{name}.{at}.{field}") for field in fields) for at in range(int(home.getProperty(f"lm.{name}") or 0))]


def first_videos():
    """The names of what stands in the rows of videos, from the top."""
    names, state, folders = ["-".join(card) for card in row_fields("continue", "dbtype", "dbid")], libraries.sound(library_list.load()), library_folders.load()
    for _, inside in home_places.sections(xbmc.getInfoLabel, state):
        if inside and libraries.kind(inside[0], state) in libraries.WITH_RULES:
            key, found = titles(inside, state, folders, sort={"method": "dateadded", "order": "descending"}, limits={"start": 0, "end": continue_watching.LIMIT})
            names += [f"{key[:-1]}-{item[key[:-1] + 'id']}" for item in found.get(key, [])]
    return list(dict.fromkeys(names))


def bake_albums():
    """The backdrops of the albums the row shows by now: another call may have filled it anew in the meantime."""
    with ONE_AT_A_TIME:
        albums = [{"dbid": number, "thumb": cover} for number, cover in row_fields("albums", "dbid", "thumb") if number]
        UNREADABLE.update(bake(backdrops.of_albums(kodi.call_each, albums, UNREADABLE), ALBUM_BACKDROPS, "lm.baked.albums"))


def bake_videos():
    home = kodi.home()
    if home.getProperty("lm.baking"):
        return
    home.setProperty("lm.baking", "1")
    try:
        bake(backdrops.wanted(kodi.call), BACKDROPS, "lm.baked", first_videos)
    finally:
        home.clearProperty("lm.baking")


def music_scanned(_=""):
    if not area_music.music_scanned():
        show_albums()
        bake_albums()


def refresh(what=""):
    """What "list" leaves out: the albums and the backdrops are not looked at. "marks" is a "list" after which every library holds the titles it held.
    "all" only starts a scan for new files, and its end comes here with "scanned": a scan begun then would never be the last."""
    if what == "all":
        scan_library()
        return
    profile_marks.tell_name()
    if what != "marks":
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
    if what in ("list", "marks"):
        return
    changed = what or not kodi.home().getProperty("lm.albums")
    if changed:
        show_albums()
    kodi.home().setProperty("lm.albums.listed", "1")
    albums = threading.Thread(target=bake_albums)
    if changed:
        albums.start()
    bake_videos()
    if changed:
        albums.join()


PAGES = {}
COMMANDS = {"refresh": refresh, "music_scanned": music_scanned, "videos_scanned": video_scan.scanned,
            "sections": home_sections.menu, "sections_move": home_sections.move, "sections_open": home_sections.open_section, "sections_new": home_sections.new_section,
            "sections_press": home_sections.press, "sections_delete": home_sections.delete, "sections_back": home_sections.back, "sections_done": home_sections.done,
            "sections_first": home_sections.first, "libraries": library_list.publish}
