"""Live TV (beta): where the side menu's Live TV leads, the sheet of its pages and the start on Live TV without TV channels."""
import xbmc
import xbmcvfs

from . import area_music, kodi, startup

TV_GROUPS = "pvr://channels/tv/"
PVR_CLIENTS = "kodi.pvrclient"
INSTALLED_PVR, REPOSITORY_PVR = f"addons://user/{PVR_CLIENTS}", f"addons://default_binary_addons_source/{PVR_CLIENTS}"
HINT = 1170  # the page that says what Live TV needs
START_STEPS, START_STEP_S = 60, 0.5  # how long the start waits for the PVR to be ready
SETTLE_STEPS = 4  # the TV channels may follow a moment after the PVR reports it is ready
PAGES_OF = {False: (("TVChannels", 19019, "SetListAll"), ("TVGuide", 19069, "SetSchedule")),
            True: (("RadioChannels", 19019, "SetListAll"), ("RadioGuide", 19069, "SetSchedule"))}


def label(name):
    return xbmc.getInfoLabel(name)


def has_tv():
    return xbmc.getCondVisibility("PVR.HasTVChannels")


def live_tv(value=""):
    """The TV channels, on the group Favourites when the skin asks for it; the page that says what Live TV needs when there are none.
    value "replace": the page of the missing channels gives way to them."""
    if has_tv():
        wanted = xbmc.getCondVisibility("Skin.HasSetting(radio_favourites)")
        groups = startup.channel_groups(TV_GROUPS, xbmcvfs.listdir(TV_GROUPS)[0]) if wanted else []
        builtin = startup.channels_window("TVChannels", groups, wanted)
    else:
        builtin = f"ActivateWindow({HINT})"
    if value == "replace":
        builtin = builtin.replace("ActivateWindow(", "ReplaceWindow(", 1).replace(",return)", ")")
    xbmc.executebuiltin(builtin)


def live_tv_addons(value=""):
    """Kodi's PVR add-ons: the installed ones when there are some, which on Linux come with the system and wait to be enabled; else those of Kodi's repository."""
    installed = kodi.call("Addons.GetAddons", {"type": PVR_CLIENTS, "installed": True}).get("addons", [])
    where = INSTALLED_PVR if installed else REPOSITORY_PVR
    xbmc.executebuiltin(f"ActivateWindow(AddonBrowser,{where},return)")


def live_tv_sheet(value=""):
    """The sheet of the chip of the page: Channels and Guide, of the TV or, in the radio's guide, of the radio. A page replaces the other, so Back leaves Live TV."""
    radio = xbmc.getCondVisibility("Window.IsActive(radioguide)")
    guide = xbmc.getCondVisibility("Window.IsActive(tvguide) | Window.IsActive(radioguide)")
    rows = [{"label": xbmc.getLocalizedString(text), "icon": icon, "choice": f"run:ReplaceWindow({window})", "chosen": (window.endswith("Guide")) == guide}
            for window, text, icon in PAGES_OF[radio]]
    home = kodi.home()
    home.setProperty("lm.sheet", "live_tv")
    home.setProperty("lm.sheet.title", label("$LOCALIZE[31411]" if radio else "$LOCALIZE[31942]"))
    kodi.show_sheet(area_music.SHEET, "sheet", rows)


def start(value=""):
    """Kodi opens the startup window itself. Started on the TV channels with none once the PVR is ready, Home opens in their place.
    Without any PVR add-on Kodi refuses the window, says so and opens Home by itself."""
    startup_window = kodi.call("Settings.GetSettingValue", {"setting": "lookandfeel.startupwindow"}).get("value")
    if startup_window != startup.TV_CHANNELS:
        return
    monitor = xbmc.Monitor()
    ready = False
    for _ in range(START_STEPS):
        if has_tv() or not xbmc.getCondVisibility("Window.IsActive(tvchannels)"):
            return
        ready = bool(kodi.call("PVR.GetProperties", {"properties": ["available"]}).get("available"))
        if ready:
            break
        if monitor.waitForAbort(START_STEP_S):
            return
    for _ in range(SETTLE_STEPS if ready else 0):
        if has_tv() or monitor.waitForAbort(START_STEP_S):
            return
    if startup.leave_empty_start(startup_window, has_tv(), xbmc.getCondVisibility("Window.IsActive(tvchannels)")):
        xbmc.executebuiltin("ReplaceWindow(Home)")


PAGES = {}
COMMANDS = {"live_tv": live_tv, "live_tv_addons": live_tv_addons, "live_tv_sheet": live_tv_sheet}
