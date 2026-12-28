"""A file of an old disk or share can have a name that is not UTF-8. Kodi hands it to Python with lone surrogates in place of those bytes, and ends when a text with one
comes back to its windows, items or files. The same name as bytes is fine there. So every text goes through `raw` on its way, whoever sends it: one place forgotten
would end Kodi again. JSON-RPC and builtins take no bytes, they answer such a name with an error."""
import xbmcgui
import xbmcplugin
import xbmcvfs

from .text import raw

FILES = ("exists", "delete", "listdir", "File", "Stat")


def raw_values(values):
    return {name: raw(value) for name, value in values.items()}


def let_in():
    """Once for each Python: Kodi keeps the one of a list for the next list."""
    if xbmcgui.Window.__module__ == __name__:
        return

    class Window(xbmcgui.Window):
        def setProperty(self, name, value):
            super().setProperty(name, raw(value))

    class ListItem(xbmcgui.ListItem):
        def __new__(cls, label="", label2="", path=""):
            return super().__new__(cls, raw(label), raw(label2), raw(path))

        def __init__(self, *_, **__):
            super().__init__()

        def setProperty(self, name, value):
            super().setProperty(name, raw(value))

        def setProperties(self, values):
            super().setProperties(raw_values(values))

        def setArt(self, values):
            super().setArt(raw_values(values))

    def of_file(ask):
        return lambda path, *more: ask(raw(path), *more)

    def add(handle, items, count, give=xbmcplugin.addDirectoryItems):
        return give(handle, [(raw(path), item, folder) for path, item, folder in items], count)

    def name_list(handle, name, give=xbmcplugin.setPluginCategory):
        give(handle, raw(name))

    xbmcgui.Window, xbmcgui.ListItem = Window, ListItem
    xbmcplugin.addDirectoryItems, xbmcplugin.setPluginCategory = add, name_list
    for name in FILES:
        setattr(xbmcvfs, name, of_file(getattr(xbmcvfs, name)))
