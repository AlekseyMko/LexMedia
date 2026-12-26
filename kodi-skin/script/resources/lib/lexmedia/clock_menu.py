"""The menu of the clock and the weather in the header. What it changes are Kodi's own settings, so there is no copy of them and nothing to give back to another
skin; only the two switches are settings of the skin, which changes them itself."""
from threading import Lock

import xbmc
import xbmcgui

from . import area_settings, kodi

HOURS, ZONE, UNIT, WEATHER = "locale.use24hourclock", "locale.timezone", "locale.temperatureunit", "weather.addon"
KIND = "xbmc.python.weather"
REPOSITORIES = f"addons://all/{KIND}"
BROWSER, ADDON_SETTINGS = "Window.IsActive(addonbrowser)", "Window.IsActive(addonsettings)"
DEGREES_CELSIUS, ADD_WEATHER = 20029, "$LOCALIZE[31197]"
LOOK_S = 1
CHANGING, WATCHING = Lock(), Lock()


def tell(**said):
    for name, value in said.items():
        kodi.home().setProperty(f"lm.clock.{name}", value)


def shown_hours():
    """What the clock shows now, also while Kodi follows the region or a format of its own."""
    return "24" if "%H" in xbmc.getRegion("time") else "12"


def weather_addons():
    """Those that are installed and enabled."""
    return kodi.call("Addons.GetAddons", {"type": KIND, "enabled": True, "properties": ["name"]}).get("addons", [])


def in_use(addons):
    """Kodi can keep the name of an add-on that is no longer there."""
    return area_settings.read_kodi(WEATHER) in [one["addonid"] for one in addons]


def has_settings():
    """Kodi enables its button for the settings of the weather add-on in use only when it has some."""
    found = kodi.call("Settings.GetSettings", {"level": "basic", "filter": {"section": "services", "category": "weather"}}).get("settings", [])
    return any(one["id"] == "weather.addonsettings" and one["enabled"] for one in found)


def menu(_=""):
    used = in_use(weather_addons())
    tell(hours=shown_hours(), zone=area_settings.read_kodi(ZONE), weather="1" if used else "", city="1" if used and has_settings() else "")
    kodi.home().setProperty("lm.sheet", "clock")
    xbmc.executebuiltin("ActivateWindow(1142)")


def change(setting, value):
    area_settings.write_kodi(setting, value)
    area_settings.save_kodi()


def change_hours(_=""):
    with CHANGING:  # two quick presses are two changes
        change(HOURS, "12hours" if shown_hours() == "24" else "24hours")
        tell(hours=shown_hours())


def change_unit(_=""):
    with CHANGING:
        change(UNIT, "f" if xbmc.getRegion("tempunit") == xbmc.getLocalizedString(DEGREES_CELSIUS) else "c")


def zone(_=""):
    if area_settings.sheet_gone():
        area_settings.open_regional(ZONE)


def weather_settings(_=""):
    """Kodi asks the add-on anew only after settings that it has opened itself. To wait inside the call that opens them would keep Python's lock, which the add-on needs."""
    area_settings.sheet_gone()
    xbmc.executebuiltin(f"Addon.OpenSettings({area_settings.read_kodi(WEATHER)})")
    if not kodi.wait_for(lambda: xbmc.getCondVisibility(ADDON_SETTINGS)):
        return
    monitor = xbmc.Monitor()
    while xbmc.getCondVisibility(ADDON_SETTINGS):
        if monitor.waitForAbort(LOOK_S):
            return
    xbmc.executebuiltin("Weather.Refresh")


def take(addon):
    change(WEATHER, addon)
    area_settings.switched("no_weather", False)


def add_weather(_=""):
    area_settings.sheet_gone()
    found = weather_addons()
    if not found:
        browse()
        return
    at = 0 if len(found) == 1 else xbmcgui.Dialog().select(xbmc.getInfoLabel(ADD_WEATHER), [one["name"] for one in found])
    if at < 0:
        return
    take(found[at]["addonid"])
    if has_settings():
        weather_settings()


def browse():
    open_there = "Container.Update({})" if xbmc.getCondVisibility(BROWSER) else "ActivateWindow(AddonBrowser,{},return)"
    xbmc.executebuiltin(open_there.format(REPOSITORIES))
    if WATCHING.acquire(blocking=False):
        try:
            take_the_first()
        finally:
            WATCHING.release()


def take_the_first():
    """Kodi does not say that an add-on has been installed. As long as its browser is open the first weather add-on that comes is taken, unless the viewer has
    chosen one meanwhile."""
    kodi.wait_for(lambda: xbmc.getCondVisibility(BROWSER))
    monitor = xbmc.Monitor()
    while xbmc.getCondVisibility(BROWSER) and not monitor.waitForAbort(LOOK_S):
        found = weather_addons()
        if found:
            if not in_use(found):
                take(found[0]["addonid"])
            return
