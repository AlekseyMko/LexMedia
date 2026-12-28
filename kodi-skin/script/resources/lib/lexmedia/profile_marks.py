"""What the helper has written on the Home window from the library and the files of one profile. Kodi keeps it there when another profile is loaded.

What is written anew each time before it is shown, such as the page of a film or a menu, is not here, nor is what belongs to Kodi's player and its queue."""
import xbmcvfs

from . import kodi, library

OWNER = "lm.profile"
ROWS = ("albums", "continue", "genre", "plist", "tree", "r", "mtree")
NAMES = (*(f"{kind}.{name}" for kind in ("chosen", "where", "filters", "held", "pages") for name in library.LIBRARIES), "filters.loaded", "pages", "pages.home", "pages.search",
         "albums", "albums.listed", "continue", "continue.listed", "genre.library", "plist.count", "tree.library", "tree.count", "tab.owner", "two.density",
         "folder.name", "folder.source", "folder.at", "folder.page", "folder.shown", "q.done", "q.found", "q.kinds", "q.many", "q.only",
         "mtree.first", "mtree.count", "music.pages", "folders.blank", "folders.covers", "folders.stamp", "left.music", "left.radio", "station.open", "radio.station",
         "page.path", "page.title", "page.facts", "now.path", "now.source", "now.blur", "now.from", "now.from.folder", "now.from.song", "last",
         "session", "session.length", "session.position", "session.seconds", "session.next")


def forget_another():
    """Before anything of the loaded profile is read or written: by the service, or by a list that Kodi asks for earlier."""
    home, profile = kodi.home(), xbmcvfs.translatePath("special://profile/")
    owner = home.getProperty(OWNER)
    if owner == profile:
        return
    if owner:
        for name in ROWS:
            kodi.forget_rows(name)
        for name in NAMES:
            home.clearProperty(f"lm.{name}")
    home.setProperty(OWNER, profile)
