import threading

import xbmc
import xbmcgui
import xbmcvfs

from . import area_library, area_livetv, area_music, area_settings, clock_menu, file_way, keys, kodi, letters, own_keys, parent_items, wrap


QUESTION_LOOKS, QUESTION_LOOK_S = 40, 0.5
STOP_STEPS = 200
WAY_WIDTH, WAY_SIZE = 900, 28  # the room of the name in a header without buttons, less what Kodi adds when it rounds the letters to whole pixels
leaving, writing_way = threading.Lock(), threading.Lock()


def ask_profile(_=""):
    """The question at the start of Kodi. Its login window alone does not lead back into the profile that is loaded, unless it is the master's;
    System.LogOff does. But LogOff stops the PVR, as does a choice in the window, and Kodi 21.3 hangs for good when the PVR is still starting. So the
    question waits for the PVR, for the master too, and when that does not get ready only the master's window opens. Something that plays leaves the
    question out, and so does the channel Kodi can open at its start: it does that only after the PVR has said that it is ready."""
    if not xbmc.getCondVisibility("Skin.HasSetting(ask_profile) + !System.HasLoginScreen"):
        return
    monitor, master = xbmc.Monitor(), xbmcvfs.translatePath("special://profile/") == xbmcvfs.translatePath("special://masterprofile/")
    for _ in range(QUESTION_LOOKS):
        pvr = xbmc.getCondVisibility("System.HasPVRAddon")
        ready = not pvr or area_livetv.pvr_ready()
        if something_plays() or pvr and area_settings.read_kodi("lookandfeel.startupaction", hidden="0") != "0":
            return
        if ready:
            break
        if monitor.waitForAbort(QUESTION_LOOK_S):
            return
    if something_plays():
        return
    if master:
        xbmc.executebuiltin("ActivateWindow(loginscreen)")
    elif ready:
        switch_profile()


def something_plays():
    """The song that the helper brings back at the start does not count: it plays for a moment under this lock and is paused then."""
    with area_music.SESSION_LOCK:
        return xbmc.getCondVisibility("Player.HasVideo | Player.HasMedia + !Player.Paused")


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
            xbmc.executebuiltin("PlayerControl(Stop)")  # player.stop() keeps Python's lock until Kodi is done
            kodi.wait_for(stopped.is_set, STOP_STEPS)
        xbmc.executebuiltin("System.LogOff")
    finally:
        leaving.release()


def start(_=""):
    """The service starts with Kodi, and again after every profile that is loaded and every update of the helper."""
    area_settings.theme_at_start()
    area_music.resume_session()
    area_livetv.start()
    if xbmc.getCondVisibility(f"Window.IsActive({area_library.LIBRARY})"):
        area_library.fill_tab()
    area_music.know_tree_again()


def files(value=""):
    choice = xbmcgui.Dialog().select(xbmc.getLocalizedString(744), [xbmc.getLocalizedString(3), xbmc.getLocalizedString(2)])
    if choice not in (0, 1):
        return
    window, path, focus = (("Videos", "sources://video/", 50), ("Music", "sources://music/", 52))[choice]
    if window == "Music":
        xbmc.executebuiltin("SetProperty(lm.music.files,1,home)")
    if xbmc.getCondVisibility(f"Window.IsActive({window})"):
        kodi.run(f"Container.Update({path},replace)")
        kodi.wait_for(lambda: not xbmc.getCondVisibility("System.HasVisibleModalDialog"))  # one gets the focus while Kodi still reads the folder
        xbmc.executebuiltin(f"SetFocus({focus})")
    else:
        xbmc.executebuiltin(f"ActivateWindow({window},{path},return)")


def write_file_way(_=""):
    """The way to the folder of Files that is open, for its header. The folder it belongs to is written last, so the way never stands with another one,
    and the kind of files too, because a folder can be a source of both. A folder opened meanwhile is left to the next call."""
    home = kodi.home()
    with writing_way:
        path = xbmc.getInfoLabel("Container.FolderPath")
        media, word = ("video", 3) if xbmc.getCondVisibility("Window.IsActive(videos)") else ("music", 2)
        folders = file_way.names(path, kodi.call("Files.GetSources", {"media": media}).get("sources", []))
        said = [xbmc.getLocalizedString(744), xbmc.getLocalizedString(word), *folders]
        if xbmc.getInfoLabel("Container.FolderPath") == path:
            home.clearProperty("lm.files.path")
            home.setProperty("lm.files.way", file_way.fitted(said, wrap.faces()["Bold"], WAY_WIDTH, WAY_SIZE) if folders else "")
            home.setProperty("lm.files.media", media)
            home.setProperty("lm.files.path", path)
    xbmc.executebuiltin("Skin.TimerStop(lm_file_way)")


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
COMMANDS = {"keys": keys.handle, "start": start, "ask_profile": ask_profile, "switch_profile": switch_profile, "files": files, "file_way": write_file_way, "key_offer": own_keys.ask, "letters": library_letters,
            "parent_items": parent_items.toggle, "parent_items_saved": parent_items.saved,
            "clock_menu": clock_menu.menu, "clock_hours": clock_menu.change_hours, "clock_unit": clock_menu.change_unit, "clock_zone": clock_menu.zone,
            "weather_settings": clock_menu.weather_settings, "weather_add": clock_menu.add_weather}
