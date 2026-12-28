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
    held, page, of_music = same_list.again(place), found("PAGES", name), name in area_music.PAGES
    in_scan = held is None and of_music and scans_music()
    items = held if held is not None else page(options) if page else []
    if items is None:
        same_list.note("")
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return
    scan_over = in_scan and not scans_music()
    if scan_over:  # Kodi loads the list twice for that, within this load
        items = []
    if title := options.get("title") or options.get("name"):
        xbmcplugin.setPluginCategory(handle, title)
    xbmcplugin.addDirectoryItems(handle, items, len(items))
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    if scan_over:
        xbmc.sleep(50)
    if held is not None or scan_over:
        xbmc.executebuiltin("Container.Refresh")  # after the rows of before in case the second load does not come; Kodi drops this during one
    elif of_music:
        same_list.note(place, items)


def scans_music():
    return xbmc.getCondVisibility("Library.IsScanningMusic")


def run(arguments):
    name, *values = arguments or [""]
    command = found("COMMANDS", name)
    if command is None:
        xbmc.log("script.lexmedia: unknown command", xbmc.LOGWARNING)
        return
    command(*(values or [""]))
