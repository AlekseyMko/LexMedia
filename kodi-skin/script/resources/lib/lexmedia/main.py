"""Finds the area that answers: PAGES are lists (plugin://script.lexmedia/<page>?...), COMMANDS are RunScript(script.lexmedia,<command>,...)."""
from urllib.parse import parse_qsl, urlsplit

import xbmc
import xbmcplugin

from . import area_edit, area_home, area_library, area_livetv, area_music, area_player, area_settings, area_shared, same_list

AREAS = (area_home, area_player, area_library, area_edit, area_music, area_livetv, area_settings, area_shared)


def found(attribute, name):
    return next((getattr(area, attribute)[name] for area in AREAS if name in getattr(area, attribute)), None)


def directory(address, handle, query):
    place, name, options = address + query, urlsplit(address).path.strip("/"), dict(parse_qsl(query.lstrip("?")))
    held = same_list.again(place)
    items = made(place, name, options) if held is None else held
    if items is None:
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return
    if title := options.get("title") or options.get("name"):
        xbmcplugin.setPluginCategory(handle, title)
    xbmcplugin.addDirectoryItems(handle, items, len(items))
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    if held is not None:
        xbmc.executebuiltin("Container.Refresh")  # in case the second load does not come; Kodi drops this during one


def made(place, name, options):
    page = found("PAGES", name)
    if name not in area_music.PAGES:
        return page(options) if page else []
    same_list.load_begins()
    items = page(options)
    if same_list.read_too_soon() and items:
        items = []
        xbmc.executebuiltin("NotifyAll(script.lexmedia,music_load_anew)")
    same_list.note("" if items is None else place, items)
    return items


def run(arguments):
    name, *values = arguments or [""]
    command = found("COMMANDS", name)
    if command is None:
        xbmc.log("script.lexmedia: unknown command", xbmc.LOGWARNING)
        return
    command(*(values or [""]))
