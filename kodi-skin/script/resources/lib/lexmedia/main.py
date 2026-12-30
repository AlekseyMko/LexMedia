"""Finds the area that answers: PAGES are lists (plugin://script.lexmedia/<page>?...), COMMANDS are RunScript(script.lexmedia,<command>,...)."""
import sys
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
        items = listed(place, name, options)
    if items is None:
        return end(handle, [], succeeded=False)
    if title := options.get("title") or options.get("name"):
        xbmcplugin.setPluginCategory(handle, title)
    try:
        end(handle, items, cacheToDisc=False)
    finally:
        if name in area_music.PAGES and same_list.asks_for_more():
            xbmc.executebuiltin(same_list.LOAD_ANEW)


def end(handle, items, **how):
    """After Back Kodi takes no more rows. Told of the end nevertheless, Kodi 21 stops the script at the moment when that ends by itself, with a Python that is gone by
    then (CPythonInvoker::stop), and crashes. It waits for a script that says nothing, and has nothing left to stop when that is over. Only an exit ends the thread of a
    script whose Python Kodi keeps for the next list; after a return Kodi would wait 30 seconds and stop it then. A Back between the two calls below can still meet the crash."""
    if not xbmcplugin.addDirectoryItems(handle, items, len(items)):
        sys.exit()
    xbmcplugin.endOfDirectory(handle, **how)


def listed(place, name, options):
    page = found("PAGES", name)
    if page is None:
        return []
    if name == "turn":
        same_list.note("", [])
        return page(options)

    def make():
        profile_marks.wait_for_service()
        return page(options)

    return same_list.made(place, make) if name in area_music.PAGES else make()


def run(arguments):
    name, *values = arguments or [""]
    command = found("COMMANDS", name)
    if command is None:
        xbmc.log("script.lexmedia: unknown command", xbmc.LOGWARNING)
        return
    command(*(values or [""]))
