"""Context-sensitive keyboard and remote actions."""
import re

import xbmc
import xbmcvfs

from . import kodi
from .translations import HELPER

NOTHING_PLAYING = HELPER["keys"]["NOTHING_PLAYING"]
MUSIC_PLAYER_ID = 0
STOP_WAIT_STEPS = 60
STOP_WAIT_STEP_MS = 50
VIDEO_WINDOW_FILE = "MyVideoNav.xml"
RADIO_WINDOW_FILE = "MyPVRChannels.xml"
VIEWS = re.compile(r"<views>\s*([\d,\s]+)</views>")
COVERED = ("System.HasActiveModalDialog | Window.IsActive(videoosd) | Window.IsActive(musicosd)"
           " | Window.IsActive(fullscreenvideo) | Window.IsActive(visualisation)")


def now_playing_target(radio, music, music_queue_length, video):
    if radio:
        return "radiochannels"
    if music and music_queue_length > 0:
        return "musicplaylist"
    if video:
        return "video"
    return None


def view_ids(window_xml):
    found = VIEWS.search(window_xml)
    if not found:
        return set()
    return {int(part) for part in found.group(1).split(",") if part.strip().isdigit()}


# A row of an add-on that is no folder and cannot be played runs the add-on, which only Select does.
OPENS = "ListItem.IsFolder | [String.StartsWith(Container.FolderPath,plugin://) + !String.IsEqual(ListItem.Property(IsPlayable),true)]"


def select_action(content, opens, focused_control, views):
    if content == "episodes" and not opens and focused_control in views:
        return "Play"
    return "Select"


def stop_before(action, player_has_media):
    # With a player already open, Action(Play) in a list resumes that player instead of starting the item.
    return action == "Play" and player_has_media


def radio_select_action(item_is_playing, focused_control, views):
    if item_is_playing and focused_control in views:
        return None
    return "Select"


def as_int(text):
    try:
        return int(text)
    except ValueError:
        return 0


def skin_views(window_file):
    try:
        with xbmcvfs.File(f"special://skin/xml/{window_file}") as file:
            return view_ids(file.read())
    except OSError:
        return set()


def focused_control():
    return as_int(xbmc.getInfoLabel("System.CurrentControlId"))


def show_now_playing():
    target = now_playing_target(
        radio=xbmc.getCondVisibility("PVR.IsPlayingRadio"),
        music=xbmc.getCondVisibility("Player.HasAudio"),
        music_queue_length=as_int(xbmc.getInfoLabel("Playlist.Length(music)")),
        video=xbmc.getCondVisibility("Player.HasVideo"))
    if target is None:
        kodi.call("GUI.ShowNotification", {"title": NOTHING_PLAYING[kodi.spoken()], "message": " ", "displaytime": 3000})
        return
    if target == "video":
        # A close sent first reaches the full-screen player after it opens and leaves full screen again.
        kodi.call("GUI.SetFullscreen", {"fullscreen": True})
        return
    if xbmc.getCondVisibility(COVERED):
        kodi.call("Input.ExecuteAction", {"action": "close"})
        kodi.call("GUI.SetFullscreen", {"fullscreen": False})
    kodi.call("GUI.ActivateWindow", {"window": target})


def select(views):
    action = select_action(xbmc.getInfoLabel("Container.Content"), xbmc.getCondVisibility(OPENS), focused_control(), views)
    if stop_before(action, xbmc.getCondVisibility("Player.HasMedia")):
        xbmc.executebuiltin("PlayerControl(Stop)")
        for _ in range(STOP_WAIT_STEPS):
            if not xbmc.getCondVisibility("Player.HasMedia"):
                break
            xbmc.sleep(STOP_WAIT_STEP_MS)
    xbmc.executebuiltin(f"Action({action})")


def radio_select(views):
    action = radio_select_action(xbmc.getCondVisibility("ListItem.IsPlaying"), focused_control(), views)
    if action:
        xbmc.executebuiltin(f"Action({action})")


def toggle_shuffle():
    # Player.SetShuffle works with no media playing, while PlayerControl(Random) does not.
    kodi.call("Player.SetShuffle", {"playerid": MUSIC_PLAYER_ID, "shuffle": "toggle"})


def handle(command):
    if command == "now_playing":
        show_now_playing()
    elif command == "select":
        select(skin_views(VIDEO_WINDOW_FILE))
    elif command == "radio_select":
        radio_select(skin_views(RADIO_WINDOW_FILE))
    elif command == "shuffle":
        toggle_shuffle()
    else:
        xbmc.log("script.lexmedia: unknown key command", xbmc.LOGWARNING)
