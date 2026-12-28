"""The menu of the clock and the weather in the header. What it changes are Kodi's own settings, so there is no copy of them and nothing to give back to another
skin; only the two switches are settings of the skin, which changes them itself. The weather add-on in use is never changed here: Kodi 21.3 locks up and ends when
that setting changes on another thread than its own while the pill is drawn."""
from threading import Lock

import xbmc

from . import area_settings, kodi

LANGUAGE, COUNTRY, ZONE = "locale.language", "locale.timezonecountry", "locale.timezone"
HOURS, FORMAT, UNIT, WEATHER = "locale.use24hourclock", "locale.timeformat", "locale.temperatureunit", "weather.addon"
REGIONAL, SHORT_12_HOURS, WITH_AM_AND_PM = "regional", "h:mm:ss", 12382
ADDON_SETTINGS = "Window.IsActive(addonsettings)"
DEGREES_CELSIUS, WEATHER_CATEGORY = 20029, 8
LOOK_S = 1
CHANGING = Lock()


def tell(**said):
    for name, value in said.items():
        kodi.home().setProperty(f"lm.clock.{name}", value)


def shown_hours():
    """What the clock shows now, also while Kodi follows the region or a format of its own."""
    return "24" if "%H" in xbmc.getRegion("time") else "12"


def weather_addons():
    """The ids of those that are installed and enabled."""
    return [one["addonid"] for one in kodi.call("Addons.GetAddons", {"type": "xbmc.python.weather", "enabled": True, "properties": ["name"]}).get("addons", [])]


def has_settings():
    """Kodi enables its button for the settings of the weather add-on in use only when it has some."""
    return any(one["id"] == "weather.addonsettings" and one["enabled"] for one in area_settings.kodi_page("services", "weather"))


def menu(_=""):
    addons = weather_addons()
    used = area_settings.read_kodi(WEATHER) in addons  # Kodi can keep the name of one that is no longer there
    tell(hours=shown_hours(), zone=area_settings.read_kodi(ZONE), weather="1" if used else "", city="1" if used and has_settings() else "", addons="1" if addons else "")
    if not xbmc.getCondVisibility("Window.IsActive(1142)") and kodi.sheet_gone():  # the menu of Home leads here too; it is closing by now and no longer active
        kodi.home().setProperty("lm.sheet", "clock")
        xbmc.executebuiltin("ActivateWindow(1142)")


def change_hours(_=""):
    with CHANGING:  # two quick presses are two changes
        before = area_settings.read_kodi(FORMAT)
        area_settings.write_kodi(HOURS, "12hours" if shown_hours() == "24" else "24hours")
        fit_format(before)
        kodi.save_kodi()
        tell(hours=shown_hours())


def fit_format(before):
    """Kodi has just made a format for the new clock out of the one in use, without AM and PM. What followed the region does so again. Where the region has no AM and
    PM the clock gets the format with them that Kodi itself offers. One that the viewer has picked keeps its digits."""
    with_am_and_pm = xbmc.getLocalizedString(WITH_AM_AND_PM).format
    if before in (REGIONAL, with_am_and_pm(SHORT_12_HOURS)):
        area_settings.write_kodi(FORMAT, REGIONAL)
    if shown_hours() == "12" and "%p" not in xbmc.getRegion("time"):
        now = area_settings.read_kodi(FORMAT)
        area_settings.write_kodi(FORMAT, with_am_and_pm(SHORT_12_HOURS if now == REGIONAL else now))


def change_unit(_=""):
    with CHANGING:
        area_settings.write_kodi(UNIT, "f" if xbmc.getRegion("tempunit") == xbmc.getLocalizedString(DEGREES_CELSIUS) else "c")
        kodi.save_kodi()


def leave_info_page():
    """Kodi opens no window while its information about a video, a dialog with this menu in its header, is there."""
    if xbmc.getCondVisibility("Window.IsActive(movieinformation)"):
        xbmc.executebuiltin("Dialog.Close(movieinformation,true)")


def zone(_=""):
    """Kodi disables a row without anything to choose, and there are no zones before a country is chosen. The level Basic has neither row."""
    if not kodi.sheet_gone():
        return
    leave_info_page()
    to_choose = [one["id"] for one in area_settings.kodi_page("interface", "regional") if one.get("options")]
    area_settings.open_regional(next((row for row in (ZONE, COUNTRY) if row in to_choose), LANGUAGE))


def weather_settings(_=""):
    """Kodi asks the add-on anew only after settings that it has opened itself. To wait inside the call that opens them would keep Python's lock, which the add-on needs."""
    kodi.sheet_gone()
    xbmc.executebuiltin(f"Addon.OpenSettings({area_settings.read_kodi(WEATHER)})")
    if not kodi.wait_for(lambda: xbmc.getCondVisibility(ADDON_SETTINGS)):
        return
    monitor = xbmc.Monitor()
    while xbmc.getCondVisibility(ADDON_SETTINGS):
        if monitor.waitForAbort(LOOK_S):
            return
    xbmc.executebuiltin("Weather.Refresh")


def add_weather(_=""):
    """Only while no weather add-on is installed: Kodi's Addon.Default.Set, which the skin calls otherwise, opens nothing then."""
    if kodi.sheet_gone():
        leave_info_page()
        area_settings.open_kodi_page("ServiceSettings", WEATHER_CATEGORY, WEATHER)
