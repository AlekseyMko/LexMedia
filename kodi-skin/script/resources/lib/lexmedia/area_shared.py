import xbmc
import xbmcgui

from . import area_livetv, area_music, area_settings, keys, kodi, library_folders, own_keys, startup


def start(kodi_started=""):
    """The service starts with Kodi, and again after every profile that is loaded and every update of the helper."""
    for builtin in startup.at_start(kodi_started and xbmc.getCondVisibility("Skin.HasSetting(ask_profile) + !System.HasLoginScreen")):
        xbmc.executebuiltin(builtin)
    area_settings.theme_at_start()
    library_folders.publish(kodi.home().setProperty)
    area_music.resume_session()
    area_livetv.start()


def files(value=""):
    choice = xbmcgui.Dialog().select(xbmc.getLocalizedString(744), [xbmc.getLocalizedString(3), xbmc.getLocalizedString(2)])
    if choice not in (0, 1):
        return
    window, path, focus = (("Videos", "sources://video/", 50), ("Music", "sources://music/", 52))[choice]
    if window == "Music":
        xbmc.executebuiltin("SetProperty(lm.music.files,1,home)")
    if xbmc.getCondVisibility(f"Window.IsActive({window})"):
        xbmc.executebuiltin(f"Container.Update({path},replace)", True)
        xbmc.executebuiltin(f"SetFocus({focus})")
    else:
        xbmc.executebuiltin(f"ActivateWindow({window},{path},return)")


PAGES = {}
COMMANDS = {"keys": keys.handle, "start": start, "files": files, "key_offer": own_keys.ask}
