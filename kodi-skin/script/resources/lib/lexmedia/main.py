"""Finds the area that answers: PAGES are lists (plugin://script.lexmedia/<page>?...), COMMANDS are RunScript(script.lexmedia,<command>,...)."""
from urllib.parse import parse_qsl, urlsplit

import xbmc
import xbmcplugin

from . import area_edit, area_home, area_library, area_livetv, area_music, area_player, area_settings, area_shared, same_list

AREAS = (area_home, area_player, area_library, area_edit, area_music, area_livetv, area_settings, area_shared)


def found(attribute, name):
    return next((getattr(area, attribute)[name] for area in AREAS if name in getattr(area, attribute)), None)


def directory(address, handle, query):
    held = same_list.again(address + query)
    if held:
        give(handle, *held)
        xbmc.executebuiltin("Container.Refresh")  # Kodi drops it while it loads the list for the second time
        return
    name, options = urlsplit(address).path.strip("/"), dict(parse_qsl(query.lstrip("?")))
    page = found("PAGES", name)
    items = page(options) if page else []
    if items is None:
        same_list.note("")
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return
    title = options.get("title") or options.get("name") or ""
    give(handle, title, items)
    if name in area_music.PAGES:
        same_list.note(address + query, title, items)


def give(handle, title, items):
    if title:
        xbmcplugin.setPluginCategory(handle, title)
    xbmcplugin.addDirectoryItems(handle, items, len(items))
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def run(arguments):
    name, *values = arguments or [""]
    command = found("COMMANDS", name)
    if command is None:
        xbmc.log("script.lexmedia: unknown command", xbmc.LOGWARNING)
        return
    command(*(values or [""]))
