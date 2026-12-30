"""The own libraries on the page Manage libraries: the form that makes one and changes its genres, tags or folders, its name, its end. The first tick of the form makes
the library, and every other one is stored at once. What can be done with a library is in `libraries`."""
from collections import Counter
from string import ascii_lowercase, ascii_uppercase
from threading import Lock

import xbmc
import xbmcgui

from . import area_library, category_paths, kodi, languages, libraries, library, library_folders, library_list, music
from .area_library import place, put
from .text import natural

NAME, DELETE, CANCEL, FOLDER = 31986, 117, 222, "video"
EMPTY = {"slot": "", "kind": "movies", "by": "", "page": 1}
# shown: which list its rows belong to; waits: whether that is not counted yet; asks: the list that the folder picker was opened from; of: what COUNTS holds for it is of
# this state of Kodi's library.
FORM = {**EMPTY, "opened": 0, "shown": (), "rows": [], "waits": False, "asks": (), "of": ()}
COUNTS = {}  # {(kind, by): {genre or tag: how many titles have it}, see `counted`}, None while Kodi is asked
OPENINGS = [0]
SMALL = str.maketrans(ascii_uppercase, ascii_lowercase)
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


def count_anew():
    """The page has opened. A form that stands there keeps its numbers."""
    OPENINGS[0] += 1


def alike(name):
    """Kodi looks genres and tags up by any case of Latin letters, and only of those, while every title may spell them in its own way."""
    return name.translate(SMALL)


def counted(kind, by):
    """{genre or tag, as most titles spell it: how many have it}, the most first. None after an error of Kodi."""
    field, (method, key) = libraries.FIELDS[by], library.METHODS[kind]
    answer, error = kodi.ask(method, {"properties": [field]})
    if error:
        return None
    spelled, numbers, names = Counter(), Counter(), {}
    for title in answer.get(key, []):
        held = [name for name in title.get(field, []) if name.strip()]
        spelled.update(held)
        numbers.update({alike(name) for name in held})
    for name, _ in spelled.most_common():
        names.setdefault(alike(name), name)
    return {names[one]: numbers[one] for one in sorted(names, key=lambda one: (-numbers[one], natural(names[one])))}


def answered(kind, by, of, numbers):
    """Whether the form that stands there has waited for them. Those from before a change of the library are dropped, and without any the next look asks again."""
    with ONE_AT_A_TIME:
        if of != FORM["of"]:
            return False
        if numbers is None:
            COUNTS.pop((kind, by), None)
            return False
        COUNTS[kind, by] = numbers
        missed = FORM["shown"][1:] == (kind, by)
        if missed:
            write()
        return missed


def count(kind, by):
    """The titles of a large library take Kodi half a second on a weak box, so no press waits for this one."""
    of, numbers = FORM["of"], None
    try:
        numbers = counted(kind, by)
    finally:
        missed = answered(kind, by, of, numbers)
    if missed and FORM["slot"]:
        enter()


def counted_rows(numbers, values):
    """What Kodi has and, at the end, what only the library has. A row stands for what the library calls it."""
    held = {alike(value): value for value in values}
    return [*({"name": name, "value": held.pop(alike(name), name), "count": number} for name, number in numbers.items()), *({"name": value, "value": value} for value in held.values())]


def among(path, roots):
    return any(category_paths.contains(root, path) for root in roots)


def folder_rows(kind, values, state, folders):
    """The folders of Kodi's sources and those of the library. One that the built-in library was made of says so: it leaves that one."""
    say, rows = texts(), []
    for path, name in library_folders.named(kodi.call("Files.GetSources", {"media": FOLDER}).get("sources", []), values).items():
        taken = among(path, folders.get(kind, []))
        rows.append({"name": name, "value": path, "detail": say["taken"].format(library_list.called(kind, state)) if taken else ""})
    return [*rows, {"name": say["other"]}]


def write(turn=0):
    """The form as it stands now. A new one begins with the first way that Kodi has something for, that of a library at the page of its first tick. The rows come later when
    they are not counted yet, see `count`."""
    state, folders = library_list.now()
    one = state["own"].get(FORM["slot"], {**FORM, "values": []})
    kind, values = one["kind"], one["values"]
    by = one["by"] or next((by for by in libraries.FIELDS if COUNTS.get((kind, by)) != {}), "folders")
    waits = by in libraries.FIELDS and COUNTS.get((kind, by)) is None
    if waits and (kind, by) not in COUNTS:
        COUNTS[kind, by] = None
        xbmc.executebuiltin(f"NotifyAll(script.lexmedia,library_count|{kind}|{by})")
    rows = [] if waits else folder_rows(kind, values, state, folders) if by == "folders" else counted_rows(COUNTS[kind, by], values)
    shown = (FORM["opened"], kind, by)
    if shown != FORM["shown"] or FORM["waits"]:
        to_top()
        FORM["page"] = 1 + next((at for at, row in enumerate(rows) if row.get("value") in values), 0) // area_library.TREE
    FORM.update(shown=shown, waits=waits)
    put("form.kind", kind)
    put("form.by", "" if waits and not one["by"] else by)
    put("form.slot", FORM["slot"])
    put("form.nothing", "" if waits or rows else texts()[f"no_{by}_{kind}"])
    area_library.write_page("tick", FORM["shown"], FORM, rows, lambda row: {**row, "shape": shape(row)}, turn)
    show_ticks(values)


def to_top():
    """Kodi keeps the place of a list that gets other rows. It moves on from the first row to the last one, so this comes before the rows change."""
    at = xbmc.getInfoLabel(f"Container({libraries.TICKS}).CurrentItem")
    if at.isdigit() and int(at) > 1:
        kodi.run(f"Control.Move({libraries.TICKS},{1 - int(at)})")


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
        of = (area_library.TREE_REVISION, OPENINGS[0])
        if of != FORM["of"]:
            COUNTS.clear()
        FORM.update(EMPTY, slot=slot, opened=FORM["opened"] + 1, of=of)
        write()


def open_form(slot=""):
    """The skin has given the focus to what waits here. An empty form stands there already, unless the pointer came from a form or the helper has started since. That of
    a library gets the focus only with its ticks."""
    if slot or not FORM["rows"] or not EMPTY.items() <= FORM.items():
        begin(slot)
    if not slot or not FORM["waits"]:
        enter()


def enter():
    """The form of a library begins at its first tick, a new one at the kind of titles. Whoever has left meanwhile stays out: every key and click says another way, and so
    does the end of the settings, while a pointer that only moves says none."""
    if place("settings.way") != libraries.TO_FORM:
        return
    put("settings.2", "library_form")
    if FORM["slot"]:
        values, rows = held(), FORM["rows"]
        way = f"{libraries.TICKS},{next((row['at'] for row in rows if row.get('value') in values), 0)},absolute"
        kodi.wait_for(lambda: xbmc.getInfoLabel(f"Container({libraries.TICKS}).ListItemAbsolute(0).Property(stamp)") == rows[0]["stamp"])
    else:
        way = str(libraries.FORM)
        kodi.wait_for(lambda: xbmc.getCondVisibility(f"Control.IsEnabled({way})"))
    if place("settings.way") == libraries.TO_FORM:
        put("settings.way", "2")
        xbmc.executebuiltin(f"SetFocus({way})")


def choose(what, value):
    """The kind of titles or where they come from."""
    with ONE_AT_A_TIME:
        FORM.update({what: value}, page=1)
        write()


def store(values):
    """The first ones make the library."""
    if FORM["slot"]:
        show_ticks(values)
        library_list.change(libraries.set_values, FORM["slot"], values=values)
    elif slot := libraries.free_slot(library_list.now()[0]):
        show_ticks(values)
        FORM["slot"] = slot
        library_list.change(libraries.add, *FORM["shown"][1:], values)
        put("form.slot", slot)
        put("settings.opener", libraries.ROW + libraries.in_order(library_list.now()[0]).index(slot))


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
    """An empty name brings back the one that the genres, tags or folders give."""
    shown = libraries.name_of(slot, library_list.now()[0])
    keyboard = xbmc.Keyboard(shown, xbmc.getLocalizedString(NAME))
    keyboard.doModal()
    if keyboard.isConfirmed() and keyboard.getText() != shown:
        library_list.change(libraries.rename, slot, name=keyboard.getText())


@asks
def delete(slot):
    """The focus goes before the page of the library does."""
    state, folders = library_list.now()
    say, places, one = texts(), libraries.in_order(state), state["own"][slot]
    chosen = folders.get(one["kind"], [])
    partly = chosen and not (one["by"] == "folders" and all(among(path, chosen) for path in one["values"]))
    told = say["deleted_partly" if partly else "deleted"].format(libraries.name_of(slot, state), library_list.called(one["kind"], state))
    if not xbmcgui.Dialog().yesno(say["delete"], told, nolabel=xbmc.getLocalizedString(CANCEL), yeslabel=xbmc.getLocalizedString(DELETE)):
        return
    kodi.wait_for(lambda: not xbmc.getCondVisibility("System.HasVisibleModalDialog"))
    put("settings.way", "1")
    kodi.run(f"SetFocus({libraries.ROW + min(places.index(slot), len(places) - 2)})")
    library_list.change(libraries.delete, slot)
    area_library.forget(slot)
