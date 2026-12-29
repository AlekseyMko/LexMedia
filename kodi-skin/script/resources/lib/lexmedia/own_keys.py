"""The keys. Kodi reads them only from folders of its own, so the helper lays one file there, and only while LexMedia is the skin and the helper runs:
OK in Music and Videos goes through the helper and would be dead without it. The file holds the keys of LexMedia, if the viewer wants them, what they have
chosen in the settings, and always what the skin needs: a long press does not end a film, a swipe turns the pages of a long text, and Escape is Back in the side
sheet."""
import hashlib
import json
import threading
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from . import kodi, shortcuts, translations
from .profile_files import file_contents, replace_contents

SKIN = "skin.lexmedia"
SHIPPED = Path(__file__).with_name("keymap.xml")
NAME = "00-lexmedia.xml"  # Kodi reads the files by name and the last one wins, so the viewer's own files win
COPIED = "lexmedia.xml"  # up to 0.2.0 the viewer copied the keys by hand
CHOSEN = "zz-lexmedia-choices.xml"  # up to 0.2.0 what the viewer had chosen was a file of its own
BOUND = "special://profile/addon_data/script.lexmedia/keys.json"
ARROWS = "player_arrows"
SWITCHES = ("click_pauses", "ok_menu", "ok_pause")
RELEASED = {"09f7b3b8f3054b67d69e19d369ef33b5d98a76d0eac602d0da24d5bd82ae7315",  # 0.1.0
            "598771a952de6d87b70fdcb45ed79ce73e122fadc18d84e16cf88bae758efc0a",  # 0.2.0
            "949b6f4a3766b8fffa692ed6214609bd13593414778ffa6b3beb3e91fa95bbb7",  # the nightlies after 0.2.0
            "3b04e03bc1baa7de67305390685c3bb92ea091a180d03feb0e6714a9ccd749ba"}  # those with the settings in two levels


OLD_SKIN_S = 10
asking, unheard, LOCK = threading.Event(), threading.Event(), threading.RLock()  # unheard: Kodi has not read the last change yet


def known(path):
    text = file_contents(path)
    if text is None:
        return False
    text = text.replace(b"\r\n", b"\n")
    return text == file_contents(SHIPPED) or hashlib.sha256(text).hexdigest() in RELEASED


def reload():
    """Whether Kodi was told to read the keys again. It drops every action while a dialog closes."""
    for _ in range(30):
        if not xbmc.getCondVisibility("System.HasVisibleModalDialog + !System.HasActiveModalDialog"):
            xbmc.executebuiltin("Action(reloadkeymaps)")
            return True
        xbmc.sleep(50)
    return False


def path_of(address):
    return Path(xbmcvfs.translatePath(address))


def has(name):
    return xbmc.getCondVisibility(f"Skin.HasSetting({name})")


def choices():
    """What the settings hold. Neither ok_menu nor ok_pause, or no word for the arrows: the usual, of LexMedia or of Kodi."""
    return {"own_keys": has("own_keys"), ARROWS: xbmc.getInfoLabel(f"Skin.String({ARROWS})"), **{name: has(name) for name in SWITCHES}}


def bound_keys():
    try:
        found = json.loads(path_of(BOUND).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {name: code for name, code in found.items() if name in shortcuts.ACTIONS and isinstance(code, int)} if isinstance(found, dict) else {}


def opens_menu(chosen):
    """Whether OK opens the menu, as with the keys of Kodi, or pauses."""
    return chosen["ok_menu"] or not (chosen["own_keys"] or chosen["ok_pause"])


def text_for(chosen, bound):
    ok = "menu" if chosen["ok_menu"] else "pause" if chosen["ok_pause"] else ""
    return shortcuts.keymap(file_contents(SHIPPED) if chosen["own_keys"] else None, ok, chosen[ARROWS], chosen["click_pauses"], bound)


def write(text):
    file = path_of("special://masterprofile/keymaps/") / NAME  # Kodi reads this folder for every profile, and first
    if file_contents(file) != text:
        replace_contents(file, text)
        unheard.set()


def tell():
    """What Kodi does not take now it hears at the next look."""
    if unheard.is_set() and reload():
        unheard.clear()


def change(bound=None, **chosen):
    """Saves what the viewer has chosen and lays the keys at once: Kodi drops the call to read them once the dialog of the choice closes."""
    with LOCK:
        now, before = choices(), bound_keys()
        after, bound = {**now, **chosen}, before if bound is None else bound
        try:
            save_bound(bound, before)
            try:
                write(text_for(after, bound))
            except OSError:
                save_bound(before, bound)
                raise
        except OSError:
            return False
        for name in sorted(name for name in after if after[name] != now[name]):
            if name == ARROWS:
                xbmc.executebuiltin(f"Skin.SetString({name},{after[name]})")
            else:
                xbmc.executebuiltin(f"Skin.SetBool({name})" if after[name] else f"Skin.Reset({name})")
        tell()
        kodi.wait_for(lambda: choices() == after)  # the next change, and the look of the service, start from them
        return True


def save_bound(bound, before):
    if bound != before:
        replace_contents(path_of(BOUND), json.dumps(bound).encode("utf-8") if bound else None)


def answer(yes):
    if yes:
        xbmc.executebuiltin("Skin.SetBool(own_keys)")
    xbmc.executebuiltin("Skin.SetBool(own_keys_asked)")


def skin_window():
    """Kodi makes a window of the skin's own anew when it loads the skin again, and a mark on it is gone."""
    return xbmcgui.Window(11132)


def question(say, ok_chosen, arrows_chosen):
    """What the keys do, but for the buttons that the viewer has set: the answer does not change those."""
    intro = [say["intro"], *([say["kept"]] if ok_chosen or arrows_chosen else [])]
    lines = [f"[B]{say['heading']}[/B]", *([] if ok_chosen else [say["ok"]]), *([] if arrows_chosen else [say["arrows"]]), say["hold_ok"], say["hold_back"]]
    return "\n\n".join([" ".join(intro), "\n".join(lines), say["outro"]])


def ask(_=""):
    texts, chosen = translations.HELPER["key_offer"]["TEXT"], choices()
    say = texts.get(kodi.spoken(), texts["en"])
    text = question(say, chosen["ok_menu"] or chosen["ok_pause"], bool(chosen[ARROWS]))
    monitor = xbmc.Monitor()  # it hears only what comes after it is there
    try:
        try:
            skin_window().setProperty("lm.asking", "1")
        except RuntimeError:  # the skin of before has no such window: an update brings the helper first, and the question waits for the new skin
            monitor.waitForAbort(OLD_SKIN_S)
            return
        yes = xbmcgui.Dialog().yesno(say["title"], text, nolabel="Kodi", yeslabel="LexMedia", defaultbutton=xbmcgui.DLG_YESNO_YES_BTN)
        # Kodi closes the question with a no when it ends or loads the skin again, as after an update. That is no answer.
        if not monitor.waitForAbort(1) and skin_window().getProperty("lm.asking"):
            answer(yes)
    finally:
        asking.clear()


class Keys:
    def __init__(self):
        self.folders = list(dict.fromkeys(path_of(f"special://{profile}/keymaps/") for profile in ("profile", "masterprofile")))  # one and the same for most
        self.copies = [folder / COPIED for folder in self.folders]
        self.laid = ()  # nothing is known yet
        self.failed = False

    def to_ask(self):
        """Whether the viewer is to be asked now: once, on the home screen. Who has turned the keys on or copied them by hand has said yes."""
        if asking.is_set() or xbmc.getSkinDir() != SKIN or xbmc.getCondVisibility("Skin.HasSetting(own_keys_asked)"):
            return False
        if xbmc.getCondVisibility("Skin.HasSetting(own_keys)") or any(copy.exists() for copy in self.copies):
            answer(True)
        elif xbmc.getCondVisibility("Window.IsActive(home) + !System.HasActiveModalDialog + !Player.HasMedia + System.IdleTime(3)"):  # a second OK on the question about the skin is no answer
            asking.set()
        return asking.is_set()

    def settle(self):
        """Kodi has no word for a change of the skin, so the service asks again and again."""
        if not LOCK.acquire(blocking=False):  # a choice is being saved
            return
        try:
            wanted = (choices(), bound_keys()) if xbmc.getSkinDir() == SKIN else None
            if wanted != self.laid and xbmc.getCondVisibility("Window.IsActive(yesnodialog)"):  # the viewer may still take the skin back
                return
            self.lay(wanted)
        finally:
            LOCK.release()

    def leave(self):
        with LOCK:
            self.laid = ()  # a choice may have been saved since
            self.lay(None)

    def lay(self, wanted):
        """What does not succeed is tried again at the next look."""
        if wanted != self.laid:
            try:
                write(text_for(*wanted) if wanted else None)
                if wanted:
                    self.tidy(*wanted)
                self.laid, self.failed = wanted, False
            except OSError as problem:
                if not self.failed:
                    xbmc.log(f"script.lexmedia: the keys could not be written: {type(problem).__name__}", xbmc.LOGWARNING)
                self.failed = True
        tell()

    def tidy(self, chosen, bound):
        """The files of older versions go. One that the viewer has changed stays, and wins."""
        old = [copy for copy in self.copies if chosen["own_keys"] and known(copy)]
        for folder in self.folders:  # Kodi reads that of the master profile for every profile
            file = folder / CHOSEN
            found = shortcuts.written_before((file_contents(file) or b"").decode("utf-8", "replace"))
            mine = folder == self.folders[0]
            if found is None or mine and found[1] != {code: shortcuts.ACTIONS[name] for name, code in bound.items()}:
                continue
            old.append(file)
            if mine and found[0] and not chosen[ARROWS]:  # 0.1.0 had a switch for the volume, which the settings no longer know
                xbmc.executebuiltin(f"Skin.SetString({ARROWS},{found[0]})")
        for file in old:
            file.unlink()
            unheard.set()
