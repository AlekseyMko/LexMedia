"""What every area needs to talk to Kodi."""
import json
import threading
import time
import uuid
from urllib.parse import quote

import xbmc
import xbmcgui
import xbmcvfs

from . import languages

HOME = 10000
NAMED, NAMED_AT_ONCE = set(), 100  # the labels that Kodi has in its list
ASKING = threading.Lock()
WAIT_STEPS, WAIT_STEP_MS = 80, 25
SHEET_LIST = 50
SHEET_FOCUS_TRIES = 40
SHEET_FIELDS = ("label", "detail", "choice", "value", "glyph", "chosen", "stamp")


def ask(method, params):
    """(result, error): the result of a call, and the message of Kodi's error answer or an empty text."""
    answer = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    error = answer.get("error", {}).get("message", "") if "error" in answer else ""
    if "error" in answer:
        xbmc.log(f"script.lexmedia: {method} failed: {error}", xbmc.LOGWARNING)
    return answer.get("result", {}), error


def call(method, params):
    return ask(method, params)[0]


def call_each(method, many, size=50):
    """The results of one method for many parameter sets, in their order; Kodi answers a batch of calls at once."""
    out = []
    for start in range(0, len(many), size):
        batch = [{"jsonrpc": "2.0", "id": number, "method": method, "params": params} for number, params in enumerate(many[start:start + size])]
        answers = json.loads(xbmc.executeJSONRPC(json.dumps(batch)))
        found = {answer.get("id"): answer.get("result", {}) for answer in answers} if isinstance(answers, list) else {}
        out += [found.get(number, {}) for number in range(len(batch))]
    return out


def ask_one_at_a_time():
    """Kodi 21 keeps every label it was ever asked for in one list (CGUIInfoManager::AddMultiInfo), which getInfoLabel makes longer without a lock. When its own thread
    adds the label of a window at that moment, or another call of the helper one of its own, Kodi crashes. So one call asks at a time, and a label that is new is
    named in a condition first, see name_labels. Kodi keeps the Python of a list for the next one, and with it what is done here."""
    if xbmc.getInfoLabel.__module__ == __name__:
        return
    label, condition = xbmc.getInfoLabel, xbmc.getCondVisibility

    def ask_label(name):
        if name.startswith("Skin.String("):
            return skin_string(name[len("Skin.String("):-1])
        if "(" in name or name in ("Container.Content", "Container.SortMethod") or name.startswith("ListItem."):  # no other label that the helper asks goes to the list
            return named_first([name])[name]
        with ASKING:
            return label(name)

    def ask_condition(text):
        with ASKING:
            return condition(text)

    ask_label.__wrapped__ = label
    xbmc.getInfoLabel, xbmc.getCondVisibility = ask_label, ask_condition


def name_labels(labels):
    """A condition holds up Kodi's own thread, which loads the windows, so what it names is added in peace, and is in the list from then on. Kodi reads conditions in
    small letters: a parameter with a capital would be another label. Of a string of the skin Kodi lists the number, and numbers them anew with each load of a skin."""
    new = [name for name in dict.fromkeys(labels) if name not in NAMED]
    for start in range(0, len(new), NAMED_AT_ONCE):
        some = new[start:start + NAMED_AT_ONCE]
        xbmc.getCondVisibility(" | ".join(some))
        NAMED.update(name for name in some if not name.startswith("Skin."))


def named_first(labels):
    """{label: its text}, asked of Kodi itself."""
    name_labels(labels)
    label, texts = getattr(xbmc.getInfoLabel, "__wrapped__", xbmc.getInfoLabel), {}
    for name in labels:
        with ASKING:
            texts[name] = label(name)
    return texts


def skin_strings(names):
    """{Skin.String(name): its text}. Kodi tells the settings of the skin in one answer, without a label and without a wait for its own thread, but only those it had
    when it loaded the skin, and some in small letters."""
    if not names:
        return {}
    said = {one["id"].lower(): one["value"] for one in call("Settings.GetSkinSettings", {}).get("settings", []) if one["type"] == "string"}
    return {**{f"Skin.String({name})": said[name.lower()] for name in names if name.lower() in said},
            **named_first([f"Skin.String({name})" for name in names if name.lower() not in said])}


def skin_string(name):
    """The text of one setting of the skin, some are asked every second, so not with the list of them all. Kodi tells one by its exact id, capitals counted, and saves
    some in small letters. A miss is no fault to log, so call_each and not call."""
    for said in call_each("Settings.GetSkinSettingValue", [{"setting": one} for one in dict.fromkeys((name, name.lower()))]):
        if isinstance(said.get("value"), str):
            return said["value"]
    label = f"Skin.String({name})"
    return named_first([label])[label]


def home():
    return xbmcgui.Window(HOME)


def wait_for(ready, steps=WAIT_STEPS):
    monitor = xbmc.Monitor()
    for _ in range(steps):
        if ready():
            return True
        if monitor.waitForAbort(WAIT_STEP_MS / 1000):
            return False
    return False


def run(command, steps=WAIT_STEPS):
    """Tells Kodi and waits until it is done, for executebuiltin(command, True) keeps Python's lock and Kodi hangs when it needs that meanwhile. Kodi does what
    is posted in turn, so the mark comes after the command, or while Kodi keeps drawing a dialog in the midst of it."""
    mark = f"lm.done.{uuid.uuid4().hex}"
    for each in (command, f"SetProperty({mark},1,home)"):
        xbmc.executebuiltin(each)
    done = wait_for(lambda: home().getProperty(mark), steps)
    home().clearProperty(mark)
    return done


def menu_walks(besides="true"):
    """Whether a key walks through the side menu in the look that opens a section by itself. What a page does for its first focus leaves it there. besides: what has
    to hold in the same moment."""
    return xbmc.getCondVisibility(f"{besides} + String.IsEqual(Skin.String(menu_look),itself) + String.IsEqual(Window(home).Property(lm.menu),open) + String.IsEmpty(Window(home).Property(lm.menu.left))")


def open_window(command):
    """ActivateWindow for a section. One that the side menu opens in the look "opens by itself" takes the place of the one before: nothing piles up on the way through
    the menu, and Back leads to Home, or to the library when the walk began on a page that had been opened there."""
    if home().getProperty("lm.menu.stays") and not xbmc.getCondVisibility("Window.IsActive(home)"):
        command = command.replace("ActivateWindow(", "ReplaceWindow(", 1)
    xbmc.executebuiltin(command)


def close_dialog(window, at_once=False):
    """One that fades out counts as closed already."""
    xbmc.executebuiltin(f"Dialog.Close({window}{',true' if at_once else ''})")
    wait_for(lambda: not xbmc.getCondVisibility(f"Window.IsActive({window})"))


def write_rows(name, rows, fields):
    """Rows as properties lm.<name>.<row>.<field> of Home, read by the <item> entries of a list; what is left of more rows before is cleared. Kodi may read a row in
    the middle of it, so a "stamp", whatever its place among the fields, is emptied first and written last."""
    place, marker, fields = home(), f"lm.{name}.written", sorted(fields, key="stamp".__eq__)
    for at in range(max(len(rows), int(place.getProperty(marker) or 0))):
        row = rows[at] if at < len(rows) else {}
        if "stamp" in fields:
            place.setProperty(f"lm.{name}.{at}.stamp", "")
        for field in fields:
            place.setProperty(f"lm.{name}.{at}.{field}", str(row.get(field) or ""))
    place.setProperty(marker, str(len(rows)))


def save_kodi():
    """Kodi saves its settings with those of the skin, not after a change over JSON-RPC. There is no setting of this name, so no skin gets one."""
    xbmc.executebuiltin("Skin.Reset(parent_items)")


def sheet_gone():
    """A row of a side sheet that does something elsewhere closes the sheet first. Until that has faded out Kodi gives every action to nobody and looks for
    a list in the sheet instead of the page."""
    return wait_for(lambda: not xbmc.getCondVisibility("Window.IsVisible(1142) | Window.IsVisible(1152)"))


def show_sheet(window, name, rows, place=None, last=False):
    """Opens a side sheet with these rows, or fills the open one anew, and gives the focus to a row: the given one, else the chosen one, the last of
    several with `last`. rows: dictionaries with label, detail, chosen and what the row does.

    Kodi reads the properties of such a list once a second while it is open, so the focus waits until the new rows are in.
    """
    home().setProperty("lm.sheet.settling", "1")
    try:
        stamp = str(time.time())
        write_rows(name, [{**row, "chosen": "true" if row.get("chosen") else "", "stamp": stamp} for row in rows], SHEET_FIELDS)
        if not xbmc.getCondVisibility(f"Window.IsActive({window})"):
            xbmc.executebuiltin(f"ActivateWindow({window})")
        wait_for(lambda: xbmc.getInfoLabel(f"Container({SHEET_LIST}).ListItemAbsolute(0).Property(stamp)") == stamp)
        if place is None:
            chosen = [number for number, row in enumerate(rows) if row.get("chosen")]
            place = (chosen[-1] if last else chosen[0]) if chosen else 0
        xbmc.executebuiltin(f"SetFocus({SHEET_LIST},{place},absolute)")
        for _ in range(SHEET_FOCUS_TRIES):
            xbmc.sleep(WAIT_STEP_MS)
            if not xbmc.getCondVisibility(f"Window.IsActive({window})") or xbmc.getCondVisibility(f"Control.HasFocus({SHEET_LIST})"):
                break
            xbmc.executebuiltin(f"SetFocus({SHEET_LIST},{place},absolute)")
    finally:
        home().clearProperty("lm.sheet.settling")


def ask_number(title, now):
    """What is typed on Kodi's number pad, "" after Back or Done without a digit. The pad starts empty and shows the number set now in grey, so nothing has to be deleted first."""
    home().setProperty("lm.number", now)
    try:
        return xbmcgui.Dialog().numeric(0, title)
    finally:
        home().clearProperty("lm.number")


def read(picture):
    address = picture if picture.startswith("image://") else f"image://{quote(picture, safe='')}/"
    with xbmcvfs.File(address) as file:
        return bytes(file.readBytes())


def spoken():
    return languages.code_of(xbmc.getLanguage(xbmc.ENGLISH_NAME))
