"""What the helper has written on the Home window from the library and the files of one profile. Kodi keeps it there when another profile is loaded."""
import xbmc
import xbmcvfs

from . import home_places, kodi, library

OWNER, NAME, NOT_CLEARED = "lm.profile", "lm.profile.name", "lm.profile.waited"
SERVICE_STEPS = 200
SEASONS, SEASON = 30, ("number", "id", "state", "card", "turn", "name")  # by its name a chip shows, so that is written last and is all that goes
# A row of a list shows as soon as its name is written, and Kodi reads the rest of it up to a second later. So all of it goes, or a row of this profile would come
# with a picture of another. The cards of Home are not here: they show by the number of the row, which area_home.show_row writes that second later.
ROWS = {"genre": ("name", "colour", "thumb"), "plist": ("name", "subtitle", "file", "smart", "count"),
        "tree": ("name", "depth", "folder", "open", "loading", "thumb", "wide", "second", "facts", "watched", "turn", "stamp"),
        "mtree": ("name", "depth", "folder", "open", "loading", "thumb", "second", "facts", "turn", "stamp"),
        "libs": ("name", "id", "icon", "by", "holds", "hidden", "detail"), "side": ("name", "on"), "tick": ("name", "detail", "count", "shape", "turn", "stamp"),
        "r": ("name", "facts", "head", "first", "plot", "shape", "icon", "where", "kind", "ident", "thumb", "count", "digits", "seen", "played", "page")}
NAMES = (*(f"{kind}.{name}" for kind in ("chosen", "where", "filters", "held", "pages") for name in library.LIBRARIES), *(f"held.{row}" for row in home_places.ROW_NUMBERS), "held.any", "filters.loaded", "pages", "pages.home", "pages.search", "pages.kept",
         "albums", "albums.listed", "continue", "continue.listed", "genre.library", "plist.count", "tree.library", "tree.count", "tick.count", "tab.owner",
         "two.density", "two.rail", "two.wide", "folder.name", "folder.source", "folder.at", "folder.page", "folder.shown", "p.id", "season", "season.of", "season.at",
         *(f"season.{at}.name" for at in range(SEASONS)),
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
    if owner not in ("", profile):
        for name, fields in ROWS.items():
            kodi.write_rows(name, [], fields)
        for name in NAMES:
            home.clearProperty(f"lm.{name}")
    if owner != profile:
        home.clearProperty(NOT_CLEARED)
        home.setProperty(OWNER, profile)
    tell_name()


def tell_name():
    """Home shows the rows of the helper only when this is the name of the profile that is loaded, for Kodi opens it before the service is there. The
    viewer can give the profile another name meanwhile. A call of the service before may still run when the next profile is loaded."""
    home, name = kodi.home(), xbmc.getInfoLabel("System.ProfileName")
    if home.getProperty(OWNER) == loaded():
        home.setProperty(NAME, name)


def wait_for_service():
    """A list runs in a script of its own, which can be there before the service has cleared the window. A service that does not come is waited for once."""
    home, profile = kodi.home(), loaded()
    if home.getProperty(OWNER) in ("", profile) or home.getProperty(NOT_CLEARED) == profile:
        return
    if not kodi.wait_for(lambda: home.getProperty(OWNER) == profile, SERVICE_STEPS):
        home.setProperty(NOT_CLEARED, profile)
