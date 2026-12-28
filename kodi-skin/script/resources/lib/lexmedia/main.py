"""Finds the area that answers: PAGES are lists (plugin://script.lexmedia/<page>?...), COMMANDS are RunScript(script.lexmedia,<command>,...)."""
from urllib.parse import parse_qsl, urlsplit

import xbmc
import xbmcplugin

from . import area_edit, area_home, area_library, area_livetv, area_music, area_player, area_settings, area_shared, profile_marks, same_list

AREAS = (area_home, area_player, area_library, area_edit, area_music, area_livetv, area_settings, area_shared)


def found(attribute, name):
    return next((getattr(area, attribute)[name] for area in AREAS if name in getattr(area, attribute)), None)


def directory(address, handle, query):
    place, name, options = address + query, urlsplit(address).path.strip("/"), dict(parse_qsl(query.lstrip("?"), errors="surrogateescape"))
    items = same_list.again(place)
    if items is None:
        profile_marks.forget_another()
        items = listed(place, name, options)
    if items is None:
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return
    if title := options.get("title") or options.get("name"):
        xbmcplugin.setPluginCategory(handle, title)
    xbmcplugin.addDirectoryItems(handle, items, len(items))
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    if name in area_music.PAGES and same_list.asks_for_more():
        xbmc.executebuiltin(same_list.LOAD_ANEW)


def listed(place, name, options):
    page = found("PAGES", name)
    if name not in area_music.PAGES:
        return page(options) if page else []
    if name == "turn":
        same_list.note("", [])
        return page(options)
    return same_list.made(place, lambda: page(options))


def run(arguments):
    name, *values = arguments or [""]
    command = found("COMMANDS", name)
    if command is None:
        xbmc.log("script.lexmedia: unknown command", xbmc.LOGWARNING)
        return
    command(*(values or [""]))
