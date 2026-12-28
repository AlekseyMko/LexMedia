"""A file of an old disk or share can have a name that is not UTF-8. Kodi hands it to Python with lone surrogates in place of those bytes, and ends when a text with one
comes back to its windows, items, dialogs or files. The same name as bytes is fine there. So they are all reached through here, whoever sends the name: one place
forgotten would end Kodi again. JSON-RPC and builtins take no bytes, they answer such a name with an error."""
import xbmcgui
import xbmcplugin
import xbmcvfs

from .text import raw, readable

FILES = ("exists", "delete", "listdir", "File", "Stat", "translatePath")
PATHS = ("defaultt", "setPath", "setFilenameAndPath")


def fit(value, how=raw):
    if isinstance(value, str):
        return how(value)
    if isinstance(value, dict):
        return {name: fit(one, how) for name, one in value.items()}
    return type(value)(fit(one, how) for one in value) if type(value) in (list, tuple) else value


class Shown:
    """A dialog, or the tags of an item: texts to read, but for the PATHS."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):
        act, how = getattr(self.inner, name), raw if name in PATHS else readable

        def call(*given, **named):
            return act(*fit(given, how), **{key: fit(value, raw if key in PATHS else how) for key, value in named.items()})
        return call


def let_in():
    """Once for each Python: Kodi keeps the one of a list for the next list."""
    if xbmcgui.Window.__module__ == __name__:
        return

    class Window(xbmcgui.Window):
        def setProperty(self, name, value):
            super().setProperty(name, raw(value))

    class ListItem(xbmcgui.ListItem):
        def __new__(cls, label="", label2="", path=""):
            return super().__new__(cls, readable(label), readable(label2), raw(path))

        def setProperty(self, name, value):
            super().setProperty(name, raw(value))

        def setProperties(self, values):
            super().setProperties(fit(values))

        def setArt(self, values):
            super().setArt(fit(values))

        def getMusicInfoTag(self):
            return Shown(super().getMusicInfoTag())

        def getVideoInfoTag(self):
            return Shown(super().getVideoInfoTag())

    def of_file(ask):
        return lambda path, *more: ask(raw(path), *more)

    def add(handle, items, count, give=xbmcplugin.addDirectoryItems):
        return give(handle, [(raw(path), item, folder) for path, item, folder in items], count)

    def name_list(handle, name, give=xbmcplugin.setPluginCategory):
        give(handle, readable(name))

    xbmcgui.Window, xbmcgui.ListItem = Window, ListItem
    xbmcgui.Dialog = lambda dialog=xbmcgui.Dialog: Shown(dialog())
    xbmcplugin.addDirectoryItems, xbmcplugin.setPluginCategory = add, name_list
    for name in FILES:
        setattr(xbmcvfs, name, of_file(getattr(xbmcvfs, name)))
