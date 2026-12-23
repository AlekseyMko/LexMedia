"""LexMedia's keys. Kodi reads keys only from folders of its own, so the helper lays them there, and only while LexMedia is the skin and the
helper runs: OK in Music and Videos goes through the helper and would be dead without it."""
import hashlib
from pathlib import Path

import xbmc
import xbmcvfs

from .profile_files import file_contents, replace_contents

SKIN = "skin.lexmedia"
SHIPPED = Path(__file__).with_name("keymap.xml")
NAME = "00-lexmedia.xml"  # Kodi reads the files by name and the last one wins, so the viewer's own files win
COPIED = "lexmedia.xml"  # up to 0.2.0 the viewer copied the keys by hand
RELEASED = {"09f7b3b8f3054b67d69e19d369ef33b5d98a76d0eac602d0da24d5bd82ae7315",  # 0.1.0
            "598771a952de6d87b70fdcb45ed79ce73e122fadc18d84e16cf88bae758efc0a",  # 0.2.0
            "949b6f4a3766b8fffa692ed6214609bd13593414778ffa6b3beb3e91fa95bbb7",  # the nightlies after 0.2.0
            "3b04e03bc1baa7de67305390685c3bb92ea091a180d03feb0e6714a9ccd749ba"}  # those with the settings in two levels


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


class Keys:
    def __init__(self):
        mine, everyones = (Path(xbmcvfs.translatePath(f"special://{profile}/keymaps/")) for profile in ("profile", "masterprofile"))
        self.file = everyones / NAME  # Kodi reads this folder for every profile, and first
        self.copies = [mine / COPIED, everyones / COPIED]
        self.laid = None
        self.unheard = self.failed = False

    def settle(self):
        """Kodi has no word for a change of the skin, so the service asks again and again."""
        wanted = xbmc.getSkinDir() == SKIN and not xbmc.getCondVisibility("Skin.HasSetting(no_own_keys)")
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
