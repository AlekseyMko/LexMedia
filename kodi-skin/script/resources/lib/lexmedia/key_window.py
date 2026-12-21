"""The small window that waits for a key."""
import xbmcaddon
import xbmcgui

from . import kodi, shortcuts
from .translations import HELPER

TEXTS = HELPER["key_window"]["TEXTS"]
CANCEL = (9, 10, 92)
MODIFIER_KEYS = {0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7}


class Window(xbmcgui.WindowXMLDialog):
    def onInit(self):
        say = TEXTS.get(kodi.spoken(), TEXTS["en"])
        self.setProperty("title", say["title"])
        self.setProperty("note", say["note"])

    def onAction(self, action):
        if action.getId() in CANCEL:
            self.close()
            return
        code = action.getButtonCode()
        if code and code & 0xFF not in MODIFIER_KEYS and not shortcuts.refused(code):
            try:
                self.on_key(code)
            finally:
                self.close()


def ask(on_key):
    window = Window("script-lexmedia-key.xml", xbmcaddon.Addon("script.lexmedia").getAddonInfo("path"))
    window.on_key = on_key
    window.doModal()
