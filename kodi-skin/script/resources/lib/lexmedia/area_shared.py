import xbmc

from . import area_livetv, area_music, area_settings, keys, startup


def start(value=""):
    for builtin in startup.at_start(xbmc.getCondVisibility("Skin.HasSetting(ask_profile)")):
        xbmc.executebuiltin(builtin)
    area_settings.theme_at_start()
    area_music.resume_session()
    area_livetv.start()


PAGES = {}
COMMANDS = {"keys": keys.handle, "start": start}
