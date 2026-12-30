import threading

import xbmc
import xbmcgui
import xbmcvfs

from . import area_library, area_livetv, area_music, area_settings, clock_menu, file_way, keys, kodi, letters, library, music, own_keys, parent_items, wrap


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


MENU_RESTS_MS, MENU_HEARD_MS, MENU_TRIES, MENU_COMES, MENU_WAITS = 350, 100, 3, 60, 400
MENU_HOME, MENU_PLACES, MENU_MARK = 9001, 9020, 200
MENU_STEP, MENU_OPENS = None, threading.Lock()
OPENS_ITSELF = {"home": lambda: xbmc.executebuiltin("ActivateWindow(Home)"), "libraries": lambda: xbmc.executebuiltin("ActivateWindow(1140)"),
                "music": lambda: xbmc.executebuiltin(f"ActivateWindow(Music,{music.ALBUMS},return)"), "radio": area_music.radio, "live_tv": area_livetv.live_tv,
                "favourites": lambda: xbmc.executebuiltin("ActivateWindow(favouritesbrowser)")}


def menu_step(came=""):
    """The look "opens by itself" of the side menu: a key has led to another entry, or a window has come up with the focus in its menu. Once the focus rests, the
    section of that entry opens behind the menu, and the focus stays, see LM_MenuGoesAlong. A later key takes over from this one. Kodi refuses a window while the
    one before still reads its list, so this looks again whether the section is there."""
    latest = later_key(came)
    xbmc.sleep(MENU_RESTS_MS)
    focus, before = focused(), None
    while latest() and focus != before:  # the helper hears of a key that much later than the focus moves
        xbmc.sleep(MENU_HEARD_MS)
        focus, before = focused(), focus
    for _ in range(MENU_TRIES):
        if not latest():
            return
        with MENU_OPENS:
            entry = entry_with_focus()
            if not entry or not latest():
                return
            kodi.home().setProperty("lm.menu.stays", "1")
            open_section(entry)
            kodi.run("ClearProperty(lm.menu.stays,home)", MENU_WAITS)


def menu_enter(entry):
    """Right or OK on an entry that is not open yet: its section opens at once, and the focus goes into the page, as with OK. When it has opened by itself in the same
    moment, the key goes on into the page."""
    latest = later_key()
    with MENU_OPENS:
        found = entry_with_focus(MENU_COMES)
        if latest() and found == entry:
            open_section(entry)
        elif latest() and menu_has_keys():
            xbmc.executebuiltin("Action(Right)")


def later_key(came=""):
    """A function that says whether no other key has come since. A window that comes is none."""
    global MENU_STEP
    if not came:
        MENU_STEP = object()
    step = MENU_STEP
    return lambda: step is MENU_STEP


def focused():
    return xbmc.getInfoLabel("System.CurrentControlID")


def menu_has_keys():
    return kodi.in_menu() and not xbmc.getCondVisibility("System.HasActiveModalDialog")


def entry_with_focus(steps=8):
    """The entry of the side menu with the focus when it opens by itself and is not on the screen, else nothing. While a window reads its list, a dialog has the keys.
    steps: how long it is waited for a window that is only coming up."""
    if not kodi.wait_for(menu_has_keys, steps) and xbmc.getCondVisibility("Window.IsVisible(busydialog)"):
        kodi.wait_for(menu_has_keys, MENU_WAITS)
    if not menu_has_keys():
        return ""
    at = int(focused() or 0)
    entry = "home" if at == MENU_HOME else xbmc.getInfoLabel(f"Skin.String(entry_{at - MENU_PLACES})") if at > MENU_PLACES else ""
    return entry if (entry in OPENS_ITSELF or entry in library.LIBRARIES) and not xbmc.getCondVisibility(f"Control.IsVisible({at + MENU_MARK})") else ""


def open_section(entry):
    """What OK does on this entry when it is not the section on the screen."""
    home = kodi.home()
    for name in ("lm.menu.last", "lm.from", "lm.before.bar"):
        home.clearProperty(name)
    if entry == "home":
        home.setProperty("lm.home.pick", "1")
    if entry in home.getProperty("lm.pages.kept").split():
        area_library.page_restore(entry)
    elif home.getProperty(f"lm.left.{entry}"):
        area_music.restore(entry)
    elif entry in OPENS_ITSELF:
        OPENS_ITSELF[entry]()
    elif xbmc.getCondVisibility("Window.IsActive(1140)"):
        area_library.opened(entry)
    else:
        area_library.open_library(entry)


PAGES = {}
COMMANDS = {"menu_step": menu_step, "menu_enter": menu_enter, "keys": keys.handle, "start": start, "ask_profile": ask_profile, "switch_profile": switch_profile, "files": files, "file_way": write_file_way, "key_offer": own_keys.ask, "letters": library_letters,
            "parent_items": parent_items.toggle, "parent_items_saved": parent_items.saved,
            "clock_menu": clock_menu.menu, "clock_hours": clock_menu.change_hours, "clock_unit": clock_menu.change_unit, "clock_zone": clock_menu.zone,
            "weather_settings": clock_menu.weather_settings, "weather_add": clock_menu.add_weather}
