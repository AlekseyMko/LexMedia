"""The home screen: the rows Kodi has no list for, to continue and the new albums, and the backdrops."""
import threading
import time
from pathlib import Path

import xbmc
import xbmcvfs

from . import area_music, backdrops, continue_watching, home_places, home_sections, kodi, libraries, library, library_list, profile_marks, video_scan

BACKDROPS = "special://profile/addon_data/script.lexmedia/backdrops/"
ALBUM_BACKDROPS = BACKDROPS + "albums/"
ONE_AT_A_TIME, VIDEOS_AT_A_TIME, WAITS_FOR_VIDEOS = threading.Lock(), threading.Lock(), threading.Lock()  # an album that is slow to read does not hold the films
COUNTING, COUNTED = threading.RLock(), []  # the list of the libraries whose titles were counted last
UNREADABLE = set()
FIELDS = ("label", "subtitle", "thumb", "fanart", "dbtype", "dbid", "played", "path", "node.type")
READ_AFTER_MS = 1100
ASKED_ANEW_MS = 300
ALL = {"node.type": "target_folder"}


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
    if music_shows():
        area_music.scan()


def music_shows():
    return "music" in libraries.visible(library_list.now()[0])


def tell_titles():
    """How many titles each library holds, and the same of every row of Home and of any library. Kodi refreshes only a list that has items, so the skin asks again
    for an empty one when this has changed."""
    with COUNTING:
        home, (state, folders) = kodi.home(), library_list.now()
        for name in library.LIBRARIES:
            one = [name] if libraries.kind(name, state) else []
            total = library.together(kodi.call, one, {"properties": [], "limits": {"start": 0, "end": 1}}, state, folders).get("limits", {}).get("total") or ""
            if str(total) != home.getProperty(f"lm.held.{name}").partition("-")[0]:
                home.setProperty(f"lm.held.{name}", f"{total}-{time.time()}" if total else "")
        for mark, inside in (*home_places.sections(kodi.skin_strings(home_places.SAID).get, state), ("any", library.LIBRARIES)):
            home.setProperty(f"lm.held.{mark}", "".join(home.getProperty(f"lm.held.{name}") for name in inside))
        COUNTED[:] = [(state, folders)]


def count_titles(_=""):
    """After a change of the list. Several quick ones wait for the count that runs, and the first of them counts for all."""
    with COUNTING:
        if COUNTED != [library_list.now()]:
            tell_titles()


def show_albums():
    albums = area_music.newest(continue_watching.LIMIT) if music_shows() else []
    show_row("albums", [*albums, ALL] if albums else [])


def on_the_screen(file):
    """Whether this is the picture that LM_Backdrop of the skin names for the card with the focus."""
    row = kodi.home().getProperty("lm.row") or "101"
    if not row.isdigit():
        return False
    kind, number, dbtype, dbid = (xbmc.getInfoLabel(f"Container({row}).ListItem.{field}") for field in ("Property(dbtype)", "Property(dbid)", "DBTYPE", "DBID"))
    return file in map(backdrops.file_of, (number, f"{kind}-{number}", f"{dbtype}-{dbid}"))


def bake(pictures, folder, flag):
    """With the property `flag` the skin asks for the pictures, also for those that are not there yet. Kodi asks only once for one that is missing, so the one of the card
    with the focus is asked for anew."""
    home = kodi.home()

    def appeared(file):
        if on_the_screen(file):
            home.clearProperty(flag)
            xbmc.sleep(ASKED_ANEW_MS)
            home.setProperty(flag, "1")

    home.setProperty(flag, "1")
    done, failed, replaced = backdrops.bake(pictures, Path(xbmcvfs.translatePath(folder)), kodi.read, xbmc.Monitor().abortRequested, appeared)
    if done or failed:
        xbmc.log(f"script.lexmedia: backdrops baked {done}, failed {failed}", xbmc.LOGINFO)
    return replaced


def row_fields(name, *fields):
    home = kodi.home()
    return [tuple(home.getProperty(f"lm.{name}.{at}.{field}") for field in fields) for at in range(int(home.getProperty(f"lm.{name}") or 0))]


def videos_of_rows():
    """(name, picture address) of what stands in the rows of videos, from the top."""
    state, folders = library_list.now()
    found = {f"{kind}-{number}": picture for kind, number, picture in row_fields("continue", "dbtype", "dbid", "fanart")}
    asked = {"properties": ["art"], "sort": {"method": "dateadded", "order": "descending"}, "limits": {"start": 0, "end": continue_watching.LIMIT}}
    for _, inside in home_places.sections(kodi.skin_strings(home_places.SAID).get, state):
        if inside and libraries.kind(inside[0], state) in libraries.WITH_RULES:
            _, key = library.METHODS[libraries.kind(inside[0], state)]
            found.update({f"{key[:-1]}-{item[key[:-1] + 'id']}": item.get("art", {}).get("fanart") for item in library.together(kodi.call, inside, asked, state, folders).get(key, [])})
    yield from ((name, picture) for name, picture in found.items() if picture)


def bake_albums():
    """The backdrops of the albums the row shows by now: another call may have filled it anew in the meantime."""
    with ONE_AT_A_TIME:
        albums = [{"dbid": number, "thumb": cover} for number, cover in row_fields("albums", "dbid", "thumb") if number]
        UNREADABLE.update(bake(backdrops.of_albums(kodi.call_each, albums, UNREADABLE), ALBUM_BACKDROPS, "lm.baked.albums"))


def bake_videos(_=""):
    """Whoever comes while others are baked waits, and looks then at what the rows show by now. One that waits looks for all who come after it."""
    if WAITS_FOR_VIDEOS.acquire(blocking=False):
        with VIDEOS_AT_A_TIME:
            WAITS_FOR_VIDEOS.release()
            bake(videos_of_rows(), BACKDROPS, "lm.baked")


def music_scanned(_=""):
    if not area_music.music_scanned():
        show_albums()
        bake_albums()


def refresh(what=""):
    """What "list" leaves out: the albums are not looked at, and the backdrops only by a call of their own, for which nobody waits. "marks" is a "list" after which every library holds the titles it held.
    "all" only starts a scan for new files, and its end comes here with "scanned": a scan begun then would never be the last."""
    if what == "all":
        scan_library()
        return
    profile_marks.tell_name()
    if what != "marks":
        tell_titles()
    per_library = xbmc.getCondVisibility("Skin.HasSetting(home_per_library)")
    entries = [] if per_library else continue_watching.collect(kodi.call, *library_list.now(), kodi.spoken())
    show_row("continue", [continue_watching.row(entry) for entry in entries])
    kodi.home().setProperty("lm.continue.listed", "1")
    if what in ("list", "marks"):
        if xbmc.getCondVisibility("Window.IsActive(home)"):
            xbmc.executebuiltin("NotifyAll(script.lexmedia,home_pictures)")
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
COMMANDS = {"refresh": refresh, "home_pictures": bake_videos, "count_titles": count_titles, "music_scanned": music_scanned, "videos_scanned": video_scan.scanned,
            "sections": home_sections.menu, "sections_move": home_sections.move, "sections_open": home_sections.open_section, "sections_new": home_sections.new_section,
            "sections_press": home_sections.press, "sections_delete": home_sections.delete, "sections_back": home_sections.back, "sections_done": home_sections.done,
            "sections_first": home_sections.first, "libraries": library_list.publish}
