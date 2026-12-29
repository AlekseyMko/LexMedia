"""The own libraries on the page Manage libraries: the form that makes one and changes its tags or folders, its name, its end. The first tick of the form makes the
library, and every other one is stored at once. What can be done with a library is in `libraries`."""
from threading import Lock

import xbmc
import xbmcgui

from . import area_library, category_paths, kodi, languages, libraries, library_folders, library_list, music
from .area_library import place, put

TAGGED = {"movies": "movie", "shows": "tvshow"}  # the kinds as Kodi's tags name them
NAME, DELETE, CANCEL, FOLDER = 31986, 117, 222, "video"
EMPTY = {"slot": "", "kind": "movies", "by": "", "page": 1}
FORM = {**EMPTY, "opened": 0, "shown": (), "rows": [], "asks": ()}  # shown: which list its rows belong to; asks: the list that the folder picker was opened from
ONE_AT_A_TIME, ASKING = Lock(), Lock()  # two quick presses are two changes, but one question


def asks(command):
    """A second OK in haste does not ask again once the first question is answered."""
    def run(*given):
        if ASKING.acquire(blocking=False):
            try:
                command(*given)
            finally:
                ASKING.release()
    return run


def texts():
    return languages.said(library_list.TEXT, kodi.spoken())


def tags_of(kind):
    """All that Kodi has for films or for shows, in its order of names."""
    found = kodi.call("VideoLibrary.GetTags", {"type": TAGGED[kind], "sort": {"method": "label"}}).get("tags", [])
    return [one["label"] for one in found if one["label"].strip()]


def folder_rows(kind, values, state, folders):
    """The folders of Kodi's sources and those of the library. One that a built-in library was made of says so: it leaves that one."""
    say, rows = texts(), []
    for path, name in library_folders.named(kodi.call("Files.GetSources", {"media": FOLDER}).get("sources", []), values).items():
        holder = next((other for other in libraries.KINDS if libraries.KINDS[other] == kind and any(category_paths.contains(root, path) for root in folders.get(other, []))), "")
        rows.append({"name": name, "value": path, "detail": say["taken"].format(library_list.called(holder, state)) if holder else ""})
    return [*rows, {"name": say["other"]}]


def write(turn=0):
    """The form as it stands now."""
    state, folders = library_list.now()
    one = state["own"].get(FORM["slot"], {**FORM, "values": []})
    kind, values, found = one["kind"], one["values"], []
    if one["by"] != "folders":
        found = [{"name": tag, "value": tag} for tag in dict.fromkeys([*tags_of(kind), *values])]
    by = one["by"] or ("tags" if found else "folders")
    rows = found if by == "tags" else folder_rows(kind, values, state, folders)
    FORM["shown"] = (FORM["opened"], kind, by)
    put("form.kind", kind)
    put("form.by", by)
    put("form.slot", FORM["slot"])
    put("form.nothing", "" if rows else texts()[f"no_tags_{kind}"])
    area_library.write_page("tick", FORM["shown"], FORM, rows, lambda row: {"name": row["name"], "detail": row.get("detail", ""), "shape": shape(row)}, turn)
    show_ticks(values)


def shape(row):
    """How the skin draws a row that begins or ends the list, or that opens the picker of Kodi and has no box to tick."""
    first, last = row["at"] == 0, row["at"] == len(FORM["rows"]) - 1
    return "other" if "value" not in row else "only" if first and last else "first" if first else "last" if last else ""


def show_ticks(values):
    """The skin looks for the stamp of a row here in every picture, but at the row itself only once a second."""
    put("ticks", " ".join(row["stamp"] for row in area_library.drawn_rows("tick", FORM["shown"]) if row.get("value") in values))
    put("ticks.last", "1" if len(values) == 1 else "")


def begin(slot=""):
    """An empty form, or that of an own library."""
    with ONE_AT_A_TIME:
        FORM.update(EMPTY, slot=slot, opened=FORM["opened"] + 1)
        write()


def open_form(slot=""):
    """The skin has given the focus to what waits here, and takes the mark away when the viewer leaves meanwhile. The form of a library begins at its first tick, a new
    one at the kind of titles. An empty one stands there already, unless the pointer came from a form or the helper has started since."""
    if slot or not FORM["rows"] or not EMPTY.items() <= FORM.items():
        begin(slot)
    if not place("form.opening"):
        return
    put("settings.2", "library_form")
    if slot:
        values, rows = held(), FORM["rows"]
        way = f"{libraries.TICKS},{next((row['at'] for row in rows if row.get('value') in values), 0)},absolute"
        kodi.wait_for(lambda: xbmc.getInfoLabel(f"Container({libraries.TICKS}).ListItemAbsolute(0).Property(stamp)") == rows[0]["stamp"])
    else:
        way = str(libraries.FORM)
        kodi.wait_for(lambda: xbmc.getCondVisibility(f"Control.IsEnabled({way})"))
    if place("form.opening"):
        xbmc.executebuiltin(f"SetFocus({way})")


def choose(what, value):
    """The kind of titles or where they come from. Without a word of the viewer a kind begins with its tags, when Kodi has any."""
    with ONE_AT_A_TIME:
        FORM.update({what: value}, page=1)
        write()


def store(values):
    """The first ones make the library."""
    made, slot = FORM["slot"], FORM["slot"] or libraries.free_slot(library_list.now()[0])
    if not slot:
        return
    show_ticks(values)
    if not made:
        FORM["slot"] = slot
        library_list.change(libraries.add, *FORM["shown"][1:], values[0])
        put("form.slot", slot)
        put("settings.opener", libraries.ROW + libraries.in_order(library_list.now()[0]).index(slot))
    if made or len(values) > 1:
        library_list.change(libraries.set_values, slot, values=values)


def held():
    return library_list.now()[0]["own"].get(FORM["slot"], {}).get("values", [])


def goes_in():
    """A click of the pointer straight from the list brings the form to the left, as on the rows above it."""
    if xbmc.getCondVisibility(f"Control.HasFocus({libraries.TICKS})"):
        for name, value in (("at", "2"), ("way", "2"), ("row", str(libraries.TICKS))):
            put(f"settings.{name}", value)


def tick(stamp):
    with ONE_AT_A_TIME:
        row = area_library.pressed_row("tick", FORM["shown"], stamp)
        if row:
            goes_in()
        if row and row.get("turn"):
            turn(row["turn"])
        elif row and "value" in row:
            values = held()
            after = [one for one in values if one != row["value"]] if row["value"] in values else [*values, row["value"]]
            if after:
                store(after)
        elif row:
            FORM["asks"] = FORM["shown"]
            xbmc.executebuiltin("NotifyAll(script.lexmedia,library_folder)")  # the ticks behind this one do not wait for the viewer


def turn(page):
    before = FORM["page"]
    write(page)
    area_library.focus_after_step(libraries.TICKS, FORM["rows"], page > before)
    put("turning", "")


@asks
def another_folder(_=""):
    """The picker takes a moment to open, and another form may stand there by then."""
    folder = xbmcgui.Dialog().browse(0, texts()["other"], FOLDER)
    with ONE_AT_A_TIME:
        if folder and music.session_safe(folder) and FORM["asks"] == FORM["shown"]:
            store(list(dict.fromkeys([*held(), *category_paths.roots([folder])])))
            write()


@asks
def rename(slot):
    """An empty name brings back the one that the tags or folders give."""
    shown = libraries.name_of(slot, library_list.now()[0])
    keyboard = xbmc.Keyboard(shown, xbmc.getLocalizedString(NAME))
    keyboard.doModal()
    if keyboard.isConfirmed() and keyboard.getText() != shown:
        library_list.change(libraries.rename, slot, name=keyboard.getText())


@asks
def delete(slot):
    """The focus goes before the page of the library does."""
    state, _ = library_list.now()
    say, places = texts(), libraries.in_order(state)
    told = say["deleted"].format(libraries.name_of(slot, state), library_list.called(state["own"][slot]["kind"], state))
    if not xbmcgui.Dialog().yesno(say["delete"], told, nolabel=xbmc.getLocalizedString(CANCEL), yeslabel=xbmc.getLocalizedString(DELETE)):
        return
    kodi.wait_for(lambda: not xbmc.getCondVisibility("System.HasVisibleModalDialog"))
    put("settings.way", "1")
    kodi.run(f"SetFocus({libraries.ROW + min(places.index(slot), len(places) - 2)})")
    library_list.change(libraries.delete, slot)
    area_library.forget(slot)
