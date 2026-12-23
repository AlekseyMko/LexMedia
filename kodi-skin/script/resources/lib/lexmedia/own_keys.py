"""LexMedia's keys. Kodi reads keys only from folders of its own, so the helper lays them there, and only while LexMedia is the skin and the
helper runs: OK in Music and Videos goes through the helper and would be dead without it."""
import hashlib
import threading
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from . import kodi, translations
from .profile_files import file_contents, replace_contents

SKIN = "skin.lexmedia"
SHIPPED = Path(__file__).with_name("keymap.xml")
NAME = "00-lexmedia.xml"  # Kodi reads the files by name and the last one wins, so the viewer's own files win
COPIED = "lexmedia.xml"  # up to 0.2.0 the viewer copied the keys by hand
RELEASED = {"09f7b3b8f3054b67d69e19d369ef33b5d98a76d0eac602d0da24d5bd82ae7315",  # 0.1.0
            "598771a952de6d87b70fdcb45ed79ce73e122fadc18d84e16cf88bae758efc0a",  # 0.2.0
            "949b6f4a3766b8fffa692ed6214609bd13593414778ffa6b3beb3e91fa95bbb7",  # the nightlies after 0.2.0
            "3b04e03bc1baa7de67305390685c3bb92ea091a180d03feb0e6714a9ccd749ba"}  # those with the settings in two levels


asking = threading.Event()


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


def answer(yes):
    if yes:
        xbmc.executebuiltin("Skin.SetBool(own_keys)")
    xbmc.executebuiltin("Skin.SetBool(own_keys_asked)")


def skin_window():
    """Kodi makes a window of the skin's own anew when it loads the skin again, and a mark on it is gone."""
    return xbmcgui.Window(11132)


def ask(_=""):
    texts = translations.HELPER["key_offer"]["TEXT"]
    say = texts.get(kodi.spoken(), texts["en"])
    monitor = xbmc.Monitor()  # it hears only what comes after it is there
    try:
        skin_window().setProperty("lm.asking", "1")
        yes = xbmcgui.Dialog().yesno(say["title"], say["text"], nolabel=say["no"], yeslabel=say["yes"], defaultbutton=xbmcgui.DLG_YESNO_YES_BTN)
        # Kodi closes the question with a no when it ends or loads the skin again, as after an update. That is no answer.
        if not monitor.waitForAbort(1) and skin_window().getProperty("lm.asking"):
            answer(yes)
    finally:
        asking.clear()


class Keys:
    def __init__(self):
        mine, everyones = (Path(xbmcvfs.translatePath(f"special://{profile}/keymaps/")) for profile in ("profile", "masterprofile"))
        self.file = everyones / NAME  # Kodi reads this folder for every profile, and first
        self.copies = [mine / COPIED, everyones / COPIED]
        self.laid = None
        self.unheard = self.failed = False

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
        wanted = xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility("Skin.HasSetting(own_keys)")
        if wanted is not self.laid and xbmc.getCondVisibility("Window.IsActive(yesnodialog)"):  # the viewer may still take the skin back
            return
        self.lay(wanted)

    def leave(self):
        self.lay(False)

    def lay(self, wanted):
        """What does not succeed is tried again at the next look."""
        if wanted is not self.laid:
            try:
                self.write(file_contents(SHIPPED) if wanted else None)
                self.laid, self.failed = wanted, False
            except OSError as problem:
                if not self.failed:
                    xbmc.log(f"script.lexmedia: the keys could not be written: {type(problem).__name__}", xbmc.LOGWARNING)
                self.failed = True
        if self.unheard:
            self.unheard = not reload()

    def write(self, text):
        if file_contents(self.file) != text:
            replace_contents(self.file, text)
            self.unheard = True
        for copy in self.copies if text else ():
            if known(copy):
                copy.unlink()
                self.unheard = True
