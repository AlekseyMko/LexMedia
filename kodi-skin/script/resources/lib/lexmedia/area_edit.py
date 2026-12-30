"""The metadata editor window (1144): Kodi's values of one item, edited in Kodi's own keyboard and date entry, written back on Save."""
import json
import threading
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from . import area_home, area_library, artwork, edit, kodi, menu, tags
from .profile_files import replace_contents

WINDOW = 1144
SHEET = 1142
ROWS = 1400
NOT_SAVED_TEXT = 726  # Kodi's "Changes not saved. Continue without saving?"
SECTION_FIRST = {"basic": 1420, "tags": 1430, "artwork": 1440}
BUTTON_IDS = (1420, 1421, 1422, 1423, 1424, 1425, 1426, 1427, 1430, 1431, 1432, 1433, 1434, 1435, 1436, 1440, 1441, 1442)
TAG_ROWS = 60
RECENT_FILE = "special://profile/addon_data/script.lexmedia/recent_tags.json"
TAGS = {"mode": "", "field": "", "kind": "", "id": 0, "tags": [], "original": [], "suggestions": [], "saving": False}
KIND_METHOD = {"movie": "GetMovieDetails", "episode": "GetEpisodeDetails", "tvshow": "GetTVShowDetails", "season": "GetSeasonDetails"}
LEFT_WAIT_STEPS = 80
FOCUS_STEPS = 10
BAR, BAR_BUTTONS, LYRICS = 8100, range(8000, 8009), 8007
ART = {"field": "", "type": "", "urls": []}
EDIT = {"kind": "", "id": 0, "original": {}, "values": {}, "buttons": {}, "art": {}, "written": False}
LOCK, TAGS_LOCK, TAGS_DRAWN = threading.Lock(), threading.Lock(), threading.Lock()


def put(name, value):
    if value:
        kodi.home().setProperty(f"lm.ed.{name}", str(value))
    else:
        kodi.home().clearProperty(f"lm.ed.{name}")


def say():
    return edit.texts(kodi.spoken())


def write_tile(button, field):
    shown = edit.shown(EDIT["values"][field])
    put(f"{button}.value", shown or say()["notSet"])
    put(f"{button}.muted", "" if shown else "1")


def write_art_tile(button, field):
    put(f"{button}.thumb", EDIT["art"].get(artwork.art_type(field, EDIT["kind"]), ""))
    put(f"{button}.shape", artwork.shape(field, EDIT["kind"]))
    put(f"{button}.value", "")
    put(f"{button}.muted", "")


def write_tiles():
    text = say()
    layout = {}
    for _, fields in edit.sections(EDIT["kind"]):
        for number, field in enumerate(fields):
            layout[field] = (number == 0, number == len(fields) - 1)
    for button in BUTTON_IDS:
        field = EDIT["buttons"].get(button)
        put(f"{button}.label", text[edit.LABELS[field]] if field else "")
        put(f"{button}.first", "1" if field and layout[field][0] else "")
        put(f"{button}.last", "1" if field and layout[field][1] else "")
        put(f"{button}.thumb", "")
        put(f"{button}.shape", "")
        if field in artwork.NAMES:
            write_art_tile(button, field)
        elif field:
            write_tile(button, field)
        else:
            put(f"{button}.value", "")
            put(f"{button}.muted", "")


def dirty():
    return edit.save_call(EDIT["kind"], EDIT["id"], EDIT["original"], EDIT["values"]) is not None


def open_editor(kind, ident):
    item = kodi.call(f"VideoLibrary.{KIND_METHOD[kind]}", {f"{kind}id": ident, "properties": edit.properties(kind)}).get(f"{kind}details", {})
    put("saving", "")
    put("dirty", "")
    EDIT.update(kind=kind, id=ident, written=False, original={}, values={}, buttons={}, art={})
    if item:
        put("failed", "")
        EDIT["original"] = edit.values(item, kind)
        EDIT["values"] = dict(EDIT["original"])
        EDIT["art"] = item.get("art", {})
        for name, ids in edit.sections(kind):
            EDIT["buttons"].update({SECTION_FIRST[name] + number: field for number, field in enumerate(ids)})
    else:
        put("failed", "1")
    write_tiles()
    xbmc.executebuiltin(f"ActivateWindow({WINDOW})")
    if not item:
        area_library.playlist_notice("", say()["metadataUpdateFailed"])


def ask_value(field, label, value):
    if edit.FIELDS[field][1] == "date":
        return edit.stored_date(xbmcgui.Dialog().numeric(1, label, edit.dialog_date(value)))
    keyboard = xbmc.Keyboard(value, label)
    keyboard.doModal()
    return keyboard.getText() if keyboard.isConfirmed() else None


def edit_field(button):
    field = EDIT["buttons"].get(area_library.number(button))
    if not field or kodi.home().getProperty("lm.ed.saving") or not LOCK.acquire(blocking=False):
        return
    try:
        if field in artwork.NAMES:
            open_art(field)
            return
        if edit.FIELDS[field][1] == "tags":
            open_tags("editor", EDIT["kind"], EDIT["id"], field, EDIT["values"][field], area_library.number(button))
            return
        answer = ask_value(field, say()[edit.LABELS[field]], EDIT["values"][field])
        if answer is not None:
            EDIT["values"][field] = answer
            write_tile(area_library.number(button), field)
            put("dirty", "1" if dirty() else "")
    finally:
        LOCK.release()


def edit_save(_=""):
    call = edit.save_call(EDIT["kind"], EDIT["id"], EDIT["original"], EDIT["values"])
    text = say()
    if call is None or kodi.home().getProperty("lm.ed.saving"):
        return
    put("saving", "1")
    result, error = kodi.ask(*call)
    put("saving", "")
    title = EDIT["values"].get("title", "")
    if result == "OK" and not error:
        for field, now in EDIT["values"].items():
            if edit.FIELDS[field][1] == "tags":
                record_recent(field, [one for one in now if one not in EDIT["original"].get(field, [])])
        EDIT["original"] = dict(EDIT["values"])
        EDIT["written"] = True
        put("dirty", "")
        area_library.playlist_notice(title, text["metadataUpdated"])
        xbmc.executebuiltin("Action(Back)")
    else:
        area_library.playlist_notice(title, text["metadataUpdateFailed"])


def focused():
    return area_library.number(xbmc.getInfoLabel("System.CurrentControlID"))


def still_leads(control):
    """The music may have ended or gone on to a song without lyrics while the question was open. Kodi leaves the focus on a control whose group has gone."""
    group = BAR if control in BAR_BUTTONS else control + 100
    lyrics = " + !String.IsEmpty(MusicPlayer.Lyrics)" if control == LYRICS else ""
    return (kodi.wait_for(lambda: focused() == control, FOCUS_STEPS)
            and xbmc.getCondVisibility(f"Control.IsVisible({control}) + Control.IsVisible({group}){lyrics}"))


def edit_leave(where=""):
    """Back, Home or an entry of the side menu or a button of the bar, which is clicked again if it can be, out of the editor. Changes that are not saved
    go only after a yes. A row of the side sheet is always clicked again: the sheet lies under the question and nothing takes the row away, but the pointer may
    have moved to another one."""
    if kodi.home().getProperty("lm.ed.saving") or not LOCK.acquire(blocking=False):
        return
    try:
        pressed = focused()
        if dirty():
            if not xbmcgui.Dialog().yesno(say()["screenTitle"], xbmc.getLocalizedString(NOT_SAVED_TEXT)):
                xbmc.executebuiltin(f"SetFocus({pressed if where == 'sheet' else ROWS})")
                return
            EDIT["values"] = dict(EDIT["original"])
            write_tiles()
        put("dirty", "")
        if where == "home":
            xbmc.executebuiltin("ActivateWindow(Home)")
        elif where == "sheet":
            xbmc.executebuiltin(f"SetFocus({pressed})")
            xbmc.executebuiltin("Action(Select)")
        else:
            xbmc.executebuiltin("Action(Select)" if where == "select" and still_leads(pressed) else "Action(Back)")
    finally:
        LOCK.release()


def edit_closed(_=""):
    if not EDIT["written"]:
        return
    EDIT["written"] = False
    kodi.wait_for(lambda: not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"), LEFT_WAIT_STEPS)
    if area_library.stack():
        kodi.wait_for(lambda: xbmc.getCondVisibility(f"Window.IsActive({area_library.PAGE})"), LEFT_WAIT_STEPS)
    if area_library.page_is_open():
        area_library.changed(titles=True)
    else:
        xbmc.executebuiltin("Container.Refresh")
        area_home.refresh("list")


def load_recent():
    try:
        return json.loads(Path(xbmcvfs.translatePath(RECENT_FILE)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_recent(field, added):
    store = tags.recent(load_recent(), field, added)
    replace_contents(Path(xbmcvfs.translatePath(RECENT_FILE)), json.dumps(store, ensure_ascii=False).encode())


def tag_title(field):
    if field == "label":
        return menu.texts(kodi.spoken())["quicktag"]
    return say()[edit.LABELS[field]]


def render_tags():
    with TAGS_DRAWN:
        kodi.write_rows("tagchip", [{"label": one, "chosen": "1" if tags.known(TAGS["tags"], one) else ""} for one in TAGS["suggestions"]], ("label", "chosen"))
        kodi.write_rows("tagrow", [{"label": one} for one in TAGS["tags"][:TAG_ROWS]], ("label",))


def change_tags(change, name):
    """Kodi takes a new property only between two pictures, so the drawing lasts. The list has changed before it: Save may be pressed meanwhile."""
    with TAGS_LOCK:
        changed = change(TAGS["tags"], name)
        if changed is None or TAGS["saving"]:
            return
        TAGS["tags"] = changed
    render_tags()


def open_tags(mode, kind, ident, field, current, button=0):
    library = []
    if field in ("genre", "label") and kind in ("movie", "tvshow"):
        library = tags.library_names(kind, field, kodi.call(*tags.library_call(kind, field)))
    suggestions = tags.merged(load_recent().get(field, []), library, current)[:tags.SUGGESTIONS]
    with TAGS_LOCK:
        TAGS.update(mode=mode, kind=kind, id=ident, field=field, button=button, tags=list(current), original=list(current), suggestions=suggestions, saving=False)
    kodi.home().setProperty("lm.tags.title", tag_title(field))
    kodi.home().clearProperty("lm.tags.saving")
    render_tags()
    area_library.put("sheet", "tags")
    if not xbmc.getCondVisibility(f"Window.IsActive({SHEET})"):
        xbmc.executebuiltin(f"ActivateWindow({SHEET})")


def quick_tag(kind, ident):
    item = kodi.call(f"VideoLibrary.{KIND_METHOD[kind]}", {f"{kind}id": ident, "properties": ["tag"]}).get(f"{kind}details", {})
    if not item:
        area_library.playlist_notice("", say()["metadataUpdateFailed"])
        return
    open_tags("quick", kind, ident, "label", tags.clean(item.get("tag", [])))


def tag_add(_=""):
    if not TAGS["mode"] or TAGS["saving"] or not LOCK.acquire(blocking=False):
        return
    try:
        keyboard = xbmc.Keyboard("", say()["addTag"])
        keyboard.doModal()
    finally:
        LOCK.release()
    xbmc.executebuiltin("SetFocus(851)")
    if keyboard.isConfirmed():
        change_tags(tags.added, keyboard.getText())


def tag_chip(name):
    """The name on the chip, not its place: for up to a second after the sheet has opened Kodi may still draw the names of the one before."""
    if name in TAGS["suggestions"]:
        change_tags(tags.toggled, name)


def tag_remove(name):
    change_tags(tags.removed, name)


def tags_cancel(_=""):
    TAGS["mode"] = ""


def tags_save(_=""):
    mode = TAGS["mode"]
    if not mode or kodi.home().getProperty("lm.tags.saving"):
        return
    if mode == "editor":
        EDIT["values"][TAGS["field"]] = list(TAGS["tags"])
        write_tile(TAGS["button"], TAGS["field"])
        put("dirty", "1" if dirty() else "")
        tags_cancel()
        xbmc.executebuiltin(f"Dialog.Close({SHEET})")
        return
    if tags.same(TAGS["tags"], TAGS["original"]):
        tags_cancel()
        xbmc.executebuiltin(f"Dialog.Close({SHEET})")
        return
    text = say()
    with TAGS_LOCK:
        TAGS["saving"] = True
    kodi.home().setProperty("lm.tags.saving", "1")
    result, error = kodi.ask(*tags.quick_call(TAGS["kind"], TAGS["id"], TAGS["tags"]))
    kodi.home().clearProperty("lm.tags.saving")
    done = result == "OK" and not error
    if done:
        area_library.title_told({"type": TAGS["kind"], "id": TAGS["id"]})
        record_recent("label", [one for one in TAGS["tags"] if one not in TAGS["original"]])
    area_library.playlist_notice("", text["metadataUpdated" if done else "metadataUpdateFailed"])
    if not done:
        TAGS["saving"] = False
        return
    tags_cancel()
    xbmc.executebuiltin(f"Dialog.Close({SHEET})")
    kodi.wait_for(lambda: not xbmc.getCondVisibility(f"Window.IsActive({SHEET})"), LEFT_WAIT_STEPS)
    area_library.changed(titles=True)


def write_art_rows(rows):
    for at in range(artwork.TILES):
        row = rows[at] if at < len(rows) else {}
        area_library.put(f"art.{at}.thumb", row.get("thumb"))
        area_library.put(f"art.{at}.selected", row.get("selected"))
    area_library.put("art.count", len(rows))


def open_art(field):
    kind, ident = EDIT["kind"], EDIT["id"]
    kind_of_art = artwork.art_type(field, kind)
    found = kodi.call("VideoLibrary.GetAvailableArt", {"item": {f"{kind}id": ident}, "arttype": kind_of_art}).get("availableart", [])
    rows = artwork.tiles(found, EDIT["art"].get(kind_of_art, ""))
    ART.update(field=field, type=kind_of_art, urls=[row["url"] for row in rows])
    write_art_rows(rows)
    area_library.put("art.grid", artwork.shape(field, kind))
    area_library.put("art.title", say()["select" + field.capitalize()])
    area_library.put("art.applying", "")
    area_library.put("sheet", "art")
    if not xbmc.getCondVisibility(f"Window.IsActive({SHEET})"):
        xbmc.executebuiltin(f"ActivateWindow({SHEET})")


def apply_art(url):
    call = artwork.set_call(EDIT["kind"], EDIT["id"], ART["type"], url)
    if call is None or not ART["field"] or kodi.home().getProperty("lm.art.applying"):
        return
    text = say()
    area_library.put("art.applying", "1")
    result, error = kodi.ask(*call)
    area_library.put("art.applying", "")
    title = EDIT["values"].get("title", "")
    if result != "OK" or error:
        area_library.playlist_notice(title, text["artworkUpdateFailed"])
        return
    area_library.playlist_notice(title, text["artworkUpdated"])
    EDIT["written"] = True
    ART["field"] = ""
    xbmc.executebuiltin(f"Dialog.Close({SHEET})")
    kind = EDIT["kind"]
    item = kodi.call(f"VideoLibrary.{KIND_METHOD[kind]}", {f"{kind}id": EDIT["id"], "properties": ["art"]}).get(f"{kind}details", {})
    EDIT["art"] = item.get("art", EDIT["art"])
    for button, field in EDIT["buttons"].items():
        if field in artwork.NAMES:
            write_art_tile(button, field)


def art_pick(at):
    at = area_library.number(at)
    if at < len(ART["urls"]):
        apply_art(ART["urls"][at])


def art_url(_=""):
    if not ART["field"] or kodi.home().getProperty("lm.art.applying") or not LOCK.acquire(blocking=False):
        return
    try:
        keyboard = xbmc.Keyboard("", say()["fromUrl"])
        keyboard.doModal()
        answer = keyboard.getText() if keyboard.isConfirmed() else ""
    finally:
        LOCK.release()
    apply_art(answer)


PAGES = {}
COMMANDS = {"edit_field": edit_field, "edit_save": edit_save, "edit_leave": edit_leave, "edit_closed": edit_closed, "tag_add": tag_add, "tag_chip": tag_chip,
            "tag_remove": tag_remove, "tags_cancel": tags_cancel, "tags_save": tags_save, "art_pick": art_pick, "art_url": art_url}
