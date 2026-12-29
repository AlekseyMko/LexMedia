"""The menu "Sections" of Home, three levels of one side sheet: the list, a section, a new section. It works on a draft: what the viewer has changed is stored once,
as the menu closes. What can be done with the sections is in home_places."""
from threading import Lock
from xml.sax.saxutils import escape

import xbmc

from . import home_places as places
from . import kodi, languages, library_list, profile_files
from .translations import HELPER

TEXT = HELPER["sections"]["TEXT"]
FIELDS = ("name", "label", "detail", "on")
LIST, SECTION, NEW = "list", "section", "new"
MENU = {"level": "", "rows": [], "stored": [], "shown": (), "place": 0, "home_is_old": False}
ONE_AT_A_TIME = Lock()  # two quick presses are two changes


def on_level(*levels):
    """A press that was meant for the level before does nothing. Without a level the helper was started anew under an open menu, which it closes."""
    def only(command):
        def run(*given):
            with ONE_AT_A_TIME:
                if MENU["level"] in levels:
                    command(*(int(one) for one in given if one))
                elif not MENU["level"]:
                    xbmc.executebuiltin("Dialog.Close(1142)")
        return run
    return only


def names(libraries):
    return ", ".join(xbmc.getLocalizedString(places.NAMES[name]) for name in libraries)


def name_of(row):
    return names(places.names_of(row, MENU["shown"]))


def line(name, detail="", on=False):
    """A row of the menu. Its button says the name when that is all, else the two lines stand on it."""
    return {"name": name, "label": "" if detail else name, "detail": detail, "on": "1" if on else ""}


def go(sheet, focus):
    kodi.home().setProperty("lm.sheet", sheet)
    xbmc.executebuiltin(f"SetFocus({focus})")


def write_list():
    rows, shown, found = MENU["rows"], MENU["shown"], []
    for place in places.listed(rows, shown):
        inside = places.seen(rows[place], shown)
        found.append(line(name_of(rows[place]), names(inside) if len(inside) > 1 else ""))
    kodi.write_rows("sections", found, FIELDS)
    kodi.home().setProperty("lm.sections.add", "1" if places.free(rows, shown) else "")
    return len(found)


def to_list(at=None):
    """at: the section that gets the focus, or the last one. Without it the row that adds one."""
    MENU["level"] = LIST
    count = write_list()
    go("sections", places.ADD if at is None or not count else places.SECTION + min(at, count - 1))


def choices():
    """The libraries of the page that is open."""
    return places.free(MENU["rows"], MENU["shown"]) if MENU["level"] == NEW else places.offered(MENU["rows"][MENU["place"]], MENU["shown"])


def write_section():
    say, rows, home = languages.said(TEXT, kodi.spoken()), MENU["rows"], kodi.home()
    here = () if MENU["level"] == NEW else rows[MENU["place"]]
    last = places.is_last(rows, MENU["shown"])
    stays = say["last" if last else "only"] if len(places.seen(here, MENU["shown"])) == 1 else ""
    found = []
    for library in choices():
        if library in here:
            found.append(line(names([library]), stays, on=True))
        else:
            stands = next((row for row in rows if library in row), ())
            found.append(line(names([library]), say["from"].format(name_of(stands)) if stands else ""))
    kodi.write_rows("section", found, FIELDS)
    home.setProperty("lm.section.title", say["section"].format(name_of(here)) if here else say["new"])
    home.setProperty("lm.section.delete", "1" if here and not last else "")
    return found


def to_page(level):
    """The focus begins on a library that is in the section: a second OK in haste brings no other one in."""
    MENU["level"] = level
    go("section", places.LIBRARY + next((at for at, row in enumerate(write_section()) if row["on"]), 0))


def menu(_=""):
    """What was changed a moment ago and is not stored yet, see done, stays as it is."""
    with ONE_AT_A_TIME:
        if MENU["rows"] == MENU["stored"]:
            MENU["rows"] = MENU["stored"] = places.read(xbmc.getInfoLabel)
        MENU["shown"] = [name for name in places.USUAL if xbmc.getCondVisibility(places.SHOWN[name])]
        to_list(0)


@on_level(LIST)
def move(at, step):
    """The skin has moved the focus by now."""
    MENU["rows"] = places.moved(MENU["rows"], MENU["shown"], places.listed(MENU["rows"], MENU["shown"])[at], step)
    write_list()


@on_level(LIST)
def open_section(at):
    MENU["place"] = places.listed(MENU["rows"], MENU["shown"])[at]
    to_page(SECTION)


@on_level(LIST)
def new_section():
    to_page(NEW)


@on_level(SECTION, NEW)
def press(at):
    library = choices()[at]
    if MENU["level"] == NEW:
        MENU["rows"] = places.added(MENU["rows"], library)
        to_list(len(places.USUAL))
    else:
        MENU["rows"] = places.pressed(MENU["rows"], MENU["shown"], MENU["place"], library)
        write_section()


def open_row():
    """The row of the list that the open section is."""
    return places.listed(MENU["rows"], MENU["shown"]).index(MENU["place"])


@on_level(SECTION)
def delete():
    at, rows = open_row(), places.deleted(MENU["rows"], MENU["shown"], MENU["place"])
    if rows != MENU["rows"]:
        MENU["rows"] = rows
        to_list(at)


@on_level(SECTION, NEW)
def back():
    to_list(None if MENU["level"] == NEW else open_row())


def done(_=""):
    """The side sheet closes, whatever it showed. Home takes other rows only as it is opened, and under a dialog Kodi opens no window. The rows it has look at the
    strings as well, so both wait until the sheet has faded out. Sections that are open again by then go on with the draft, and their end stores it."""
    with ONE_AT_A_TIME:
        MENU["level"] = ""
        if MENU["rows"] == MENU["stored"] and not MENU["home_is_old"]:
            return
    gone = kodi.sheet_gone()
    with ONE_AT_A_TIME:
        changed = MENU["rows"] != MENU["stored"]
        if MENU["level"] or not changed and not MENU["home_is_old"]:
            return
        if changed:
            *others, last = [f"Skin.SetString({places.setting(place)},{word})" for place, word in enumerate(places.words(MENU["rows"]), 1)]
            for string in others:
                xbmc.executebuiltin(string)
            kodi.run(last)
        MENU.update(stored=MENU["rows"], home_is_old=not gone)
        if gone and xbmc.getCondVisibility("Window.IsActive(home)"):
            kodi.home().setProperty("lm.home.anew", "1")  # the same page with other rows does not fade in
            kodi.call("GUI.ActivateWindow", {"window": "home"})


def first(_=""):
    """What a fresh install shows, laid down while another skin is there. Kodi writes the settings of a skin half a second after it has loaded it for the first time,
    so a profile without them has never had this one, and reads them as it loads the skin."""
    file = library_list.skin_settings()
    if not file.exists():
        settings = {**{places.setting(place): word for place, word in enumerate(places.FRESH, 1)}, **library_list.in_settings(library_list.held())}
        said = "".join(f'    <setting id="{name}" type="bool">true</setting>\n' if value is True else f'    <setting id="{name}" type="string">{escape(value)}</setting>\n'
                       for name, value in settings.items() if value)
        profile_files.replace_contents(file, f"<settings>\n{said}</settings>\n".encode())
