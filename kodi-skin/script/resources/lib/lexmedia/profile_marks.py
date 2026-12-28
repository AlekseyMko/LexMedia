"""What the helper has written on the Home window from the library and the files of one profile. Kodi keeps it there when another profile is loaded."""
import xbmcvfs

from . import kodi, library

OWNER, NOT_CLEARED = "lm.profile", "lm.profile.waited"
SERVICE_STEPS = 200
CARD = ("label", "subtitle", "thumb", "dbtype", "dbid", "played", "path", "node.type")
ROWS = {"albums": CARD, "continue": CARD, "genre": ("name", "colour", "thumb"), "plist": ("name", "subtitle", "file", "smart", "count"),
        "tree": ("name", "depth", "folder", "open", "loading", "thumb", "wide", "second", "facts", "watched", "turn"),
        "mtree": ("name", "depth", "folder", "open", "loading", "thumb", "second", "facts", "turn"),
        "season": ("name", "number", "id", "state", "card", "turn"),
        "r": ("name", "facts", "head", "first", "plot", "shape", "icon", "where", "kind", "ident", "thumb", "count", "digits", "seen", "played", "page")}
NAMES = (*(f"{kind}.{name}" for kind in ("chosen", "where", "filters", "held", "pages") for name in library.LIBRARIES), "filters.loaded", "pages", "pages.home", "pages.search",
         "albums", "albums.listed", "continue", "continue.listed", "genre.library", "plist.count", "tree.library", "tree.count", "tab.owner",
         "two.density", "two.rail", "two.wide", "folder.name", "folder.source", "folder.at", "folder.page", "folder.shown", "p.id", "season", "season.of", "season.at",
         "q.done", "q.found", "q.kinds", "q.many", "q.only", "files.path", "files.way", "files.media", "next.waiting",
         "mtree.first", "mtree.count", "music.pages", "folders.blank", "folders.covers", "folders.stamp", "left.music", "left.radio", "station.open", "radio.station", "opening",
         "page.path", "page.title", "page.facts", "page.artist", "page.cover", "page.covers", "page.q1", "page.q2", "page.q3", "page.q4", "page.songs", "page.station", "page.text",
         "now.path", "now.source", "now.blur", "now.opened", "now.from", "now.from.folder", "now.from.song", "last",
         "session", "session.length", "session.position", "session.seconds", "session.next")


def loaded():
    return xbmcvfs.translatePath("special://profile/")


def forget_another():
    """At the start of the service, before anything of the loaded profile is read or written."""
    home, profile = kodi.home(), loaded()
    owner = home.getProperty(OWNER)
    if owner == profile:
        return
    if owner:
        for name, fields in ROWS.items():
            kodi.write_rows(name, [], fields)
        for name in NAMES:
            home.clearProperty(f"lm.{name}")
    home.clearProperty(NOT_CLEARED)
    home.setProperty(OWNER, profile)


def wait_for_service():
    """A list runs in a script of its own, which can be there before the service has cleared the window. A service that does not come is waited for once."""
    home, profile = kodi.home(), loaded()
    if home.getProperty(OWNER) in ("", profile) or home.getProperty(NOT_CLEARED) == profile:
        return
    if not kodi.wait_for(lambda: home.getProperty(OWNER) == profile, SERVICE_STEPS):
        home.setProperty(NOT_CLEARED, profile)
