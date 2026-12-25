import threading

import xbmc
import xbmcgui
import xbmcvfs

from . import area_livetv, area_music, area_settings, keys, kodi, letters, library_folders, own_keys


QUESTION_LOOKS, QUESTION_LOOK_S = 40, 0.5
STOP_STEPS = 200
leaving = threading.Lock()


def ask_profile(_=""):
    """The question at the start of Kodi. Its login window alone does not lead back into the profile that is loaded, unless it is the master's;
    System.LogOff does. But LogOff stops the PVR, and Kodi 21.3 hangs for good when the PVR is still starting."""
    if not xbmc.getCondVisibility("Skin.HasSetting(ask_profile) + !System.HasLoginScreen"):
        return
    monitor, master = xbmc.Monitor(), xbmcvfs.translatePath("special://profile/") == xbmcvfs.translatePath("special://masterprofile/")
    for _ in range(0 if master else QUESTION_LOOKS):
        if not xbmc.getCondVisibility("System.HasPVRAddon") or area_livetv.pvr_ready():
            switch_profile()
            return
        if monitor.waitForAbort(QUESTION_LOOK_S):
            return
    xbmc.executebuiltin("ActivateWindow(loginscreen)")


def switch_profile(_=""):
    """System.LogOff stops the player and the PVR in one go. When a station or a channel plays, Kodi 21.3 is told of the stop only after the PVR has
    let go of its channels, and crashes over them (CPVRPlaybackState::UpdateLastWatched). So the player stops first, and the profile is left once
    Kodi is done with that. A second press meanwhile would find a player that has stopped already."""
    if not leaving.acquire(blocking=False):
        return
    stopped = threading.Event()

    class Player(xbmc.Player):
        def onPlayBackStopped(self):
            stopped.set()

        def onPlayBackEnded(self):
            stopped.set()

    try:
        player = Player()
        if player.isPlaying():
            player.stop()
            kodi.wait_for(stopped.is_set, STOP_STEPS)
        xbmc.executebuiltin("System.LogOff")
    finally:
        leaving.release()


def start(_=""):
    """The service starts with Kodi, and again after every profile that is loaded and every update of the helper."""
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


LETTERED = None  # the articles that the letters on Home leave out


def library_letters(_=""):
    """What stands under each letter beside the library, by the order Kodi has now: its setting, its language and the user's own articles."""
    global LETTERED
    without = ()
    if xbmc.getCondVisibility("System.GetBool(filelists.ignorethewhensorting)"):
        folder = kodi.call("Addons.GetAddonDetails", {"addonid": area_settings.read_kodi("locale.language"), "properties": ["path"]})["addon"]["path"]
        for path in (f"{folder}/addon.xml", "special://profile/advancedsettings.xml"):
            if xbmcvfs.exists(path):
                without += letters.articles(xbmcvfs.File(path).read())
    if without == LETTERED and kodi.home().getProperty("lm.letter.#"):
        return
    LETTERED = without
    for letter in letters.BAR:
        kodi.home().setProperty(f"lm.letter.{letter}", letters.address(letter, without))


PAGES = {}
COMMANDS = {"keys": keys.handle, "start": start, "ask_profile": ask_profile, "switch_profile": switch_profile, "files": files, "key_offer": own_keys.ask, "letters": library_letters}
