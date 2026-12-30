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


MENU_RESTS_MS, MENU_HEARD_MS, MENU_TRIES, MENU_COMES, MENU_WAITS = 350, 100, 3, 8, 400
MENU_HOME, MENU_PLACES, MENU_MARK = 9001, 9020, 200
MENU_STEP, MENU_OPENS = None, threading.Lock()
OPENS_ITSELF = {"home": lambda: kodi.open_window("ActivateWindow(Home)"), "libraries": lambda: kodi.open_window("ActivateWindow(1140)"),
                "music": lambda: kodi.open_window(f"ActivateWindow(Music,{music.ALBUMS},return)"), "radio": area_music.radio, "live_tv": area_livetv.live_tv,
                "favourites": lambda: kodi.open_window("ActivateWindow(favouritesbrowser)")}


def menu_step(_=""):
    """The look "opens by itself" of the side menu: a key has led to another entry. Once the focus rests, the section of that entry opens behind the menu, and the focus stays, see
    LM_MenuGoesAlong. A later key takes over from this one."""
    global MENU_STEP
    MENU_STEP = object()
    open_where_it_rests(MENU_STEP)


def menu_came(_=""):
    """A window has come up with the focus in its menu. A key that had not reached the helper by then may have led on."""
    open_where_it_rests(MENU_STEP)
    list_has_come()


def menu_enter(at):
    """Right or OK on an entry that is not open yet: its section opens at once with the focus on the page, and no later key takes its place. It may just have opened by itself."""
    with MENU_OPENS:
        wait_out_a_list()
        kodi.home().setProperty("lm.menu.left", "1")
        if not is_open(int(at)):
            open_section(entry_at(int(at)))
        if menu_has_keys():
            xbmc.executebuiltin("SetFocus(5000)")
        kodi.home().clearProperty("lm.menu.left")
    list_has_come()


def menu_back(to_home=""):
    """Back while the window behind reads its list, or before that window had come."""
    wait_out_a_list()
    xbmc.executebuiltin("ActivateWindow(Home)" if to_home else "Action(Back)")


def open_where_it_rests(step):
    """Kodi refuses a window while the one before still reads its list, so this looks again whether the section is there. A key that came after Right or OK waits for
    that one: lm.menu.left is noted by the skin at once, and menu_enter takes it back when it is done."""
    xbmc.sleep(MENU_RESTS_MS)
    focus, before = focused(), None
    while step is MENU_STEP and focus != before:  # the helper hears of a key that much later than the focus moves
        xbmc.sleep(MENU_HEARD_MS)
        focus, before = focused(), focus
    kodi.wait_for(lambda: not kodi.home().getProperty("lm.menu.left"))
    for _ in range(MENU_TRIES):
        with MENU_OPENS:
            wait_out_a_list()
            kodi.home().clearProperty("lm.menu.left")
            if step is not MENU_STEP or not (kodi.menu_walks() and menu_has_keys()) or not note_agrees():
                return
            at = int(focused() or 0)
            if is_open(at) or not opens_itself(entry_at(at)):
                return
            kodi.home().setProperty("lm.menu.at", str(at))
            open_section(entry_at(at))


def note_agrees():
    """Kodi notes the entry with the focus a picture later, see LM_MenuItem. When Back has led to Home in that picture, the note says on Home that a key walks through the menu."""
    home = kodi.home()
    if kodi.wait_for(lambda: home.getProperty("lm.menu.at") in ("", focused())):
        return True
    for name in ("lm.menu", "lm.menu.at"):
        home.clearProperty(name)
    xbmc.executebuiltin("SetFocus(5000)")
    return False


def focused():
    return xbmc.getInfoLabel("System.CurrentControlID")


def menu_has_keys():
    return xbmc.getCondVisibility("ControlGroup(9000).HasFocus + !System.HasActiveModalDialog")


def wait_out_a_list():
    """While a window reads its list, a dialog has the keys."""
    if not kodi.wait_for(menu_has_keys, MENU_COMES) and xbmc.getCondVisibility("Window.IsVisible(busydialog)"):
        kodi.wait_for(lambda: not xbmc.getCondVisibility("Window.IsVisible(busydialog)"), MENU_WAITS)


def entry_at(control):
    return "home" if control == MENU_HOME else xbmc.getInfoLabel(f"Skin.String(entry_{control - MENU_PLACES})") if control > MENU_PLACES else ""


def is_open(control):
    return xbmc.getCondVisibility(f"Control.IsVisible({control + MENU_MARK})")


def opens_itself(entry):
    return entry in OPENS_ITSELF or entry in library.LIBRARIES


def open_section(entry):
    """What OK does on this entry when it is not the section on the screen. lm.library.anew: the list of the library page is still that of the library shown there last."""
    home = kodi.home()
    for name in ("lm.menu.last", "lm.from", "lm.before.bar"):
        home.clearProperty(name)
    if entry == "home":
        home.setProperty("lm.home.pick", "1")
    home.setProperty("lm.menu.stays", entry)
    if entry in home.getProperty("lm.pages.kept").split():
        area_library.page_restore(entry)
    elif home.getProperty(f"lm.left.{entry}"):
        area_music.restore(entry)
    elif entry in OPENS_ITSELF:
        OPENS_ITSELF[entry]()
    elif xbmc.getCondVisibility("Window.IsActive(1140)"):
        area_library.opened(entry)
    else:
        home.setProperty("lm.library.anew", "1")
        area_library.open_library(entry)
    for name in ("stays", "late"):
        kodi.run(f"ClearProperty(lm.menu.{name},home)", MENU_WAITS)


def list_has_come():
    kodi.wait_for(lambda: not xbmc.getCondVisibility("Container(50).IsUpdating"), MENU_WAITS)
    kodi.home().clearProperty("lm.library.anew")


PAGES = {}
COMMANDS = {"menu_step": menu_step, "menu_came": menu_came, "menu_enter": menu_enter, "menu_back": menu_back, "keys": keys.handle, "start": start, "ask_profile": ask_profile, "switch_profile": switch_profile, "files": files, "file_way": write_file_way, "key_offer": own_keys.ask, "letters": library_letters,
            "parent_items": parent_items.toggle, "parent_items_saved": parent_items.saved,
            "clock_menu": clock_menu.menu, "clock_hours": clock_menu.change_hours, "clock_unit": clock_menu.change_unit, "clock_zone": clock_menu.zone,
            "weather_settings": clock_menu.weather_settings, "weather_add": clock_menu.add_weather}
