"""The button that comes up by itself over a film: skip the intro or the credits, play the next episode.

It is a small dialog that takes the focus, so OK presses it and needs no script on the way of any other key: Left and Right still seek,
Up and Down open the panel, Back puts it away. Every key but OK ends the countdown. With the panel open the button stands above it.
The sheet of the panel hides the button, so its keys and the one that closes it end nothing.
A playlist and an episode on repeat go on by themselves, so they get no button for the next one.
"""
import os
import time

import xbmc

from . import area_settings, kodi, segments, video_sleep
from .text import quoted

WINDOW, SHEET = 1132, 1131
BESIDE_ICON = " " * 6
NAP_S, EARLY_S = (0.1, 1), 0.3
TICK_S, FOCUS_STEPS = 0.25, 40
EPISODE = ["season", "episode", "tvshowid", "title"]
FREE = "Window.IsActive(fullscreenvideo) + !System.HasActiveModalDialog"
KEY_IN_PANEL = "Window.IsActive(videoosd) + !System.IdleTime(1)"
ORDER_OF_ITS_OWN = "Integer.IsGreater(Playlist.Length(video),1) | Playlist.IsRepeat(video) | Playlist.IsRepeatOne(video)"


def get(name):
    return kodi.home().getProperty(f"lm.prompt{name}")


def put(name, value):
    if value:
        kodi.home().setProperty(f"lm.prompt{name}", value)
    else:
        kodi.home().clearProperty(f"lm.prompt{name}")


def number(name, usual):
    text = xbmc.getInfoLabel(f"Skin.String({name})")
    return int(text) if text.isdigit() else usual


def playing_file():
    return xbmc.getInfoLabel("Player.Filenameandpath")


def plays_on():
    return "2" in area_settings.read_kodi("videoplayer.autoplaynextitem").split(",")


def upcoming():
    """The next episode of the show that plays; None for a film and where Kodi goes on by itself: in a playlist and on repeat."""
    if xbmc.getCondVisibility(ORDER_OF_ITS_OWN):
        return None
    playing = kodi.call("Player.GetItem", {"playerid": 1, "properties": EPISODE}).get("item", {})
    if playing.get("type") != "episode" or playing.get("tvshowid", -1) < 1:
        return None
    episodes = kodi.call("VideoLibrary.GetEpisodes", {"tvshowid": playing["tvshowid"], "properties": [*EPISODE, "file"]}).get("episodes", [])
    return segments.following(episodes, playing["season"], playing["episode"])


def arrived(number_now):
    """Waits until the picture is in the chapter; False when the film has gone elsewhere meanwhile."""
    count = xbmc.getInfoLabel("Player.ChapterCount")
    if not (number_now.isdigit() and count.isdigit()):
        return True

    monitor, film = xbmc.Monitor(), playing_file()
    while kodi.home().getProperty("lm.chapter") == number_now and film and playing_file() == film:
        now, whole = times()
        ahead = segments.start_of(int(number_now), int(count), xbmc.getInfoLabel("Player.Chapters"), whole) - EARLY_S - now
        if ahead <= 0:
            return True
        if monitor.waitForAbort(min(max(ahead, NAP_S[0]), NAP_S[1])):
            return False
    return False


def times():
    """Where the picture is and how long the film is, in seconds."""
    state = kodi.call("Player.GetProperties", {"playerid": 1, "properties": ["time", "totaltime"]})
    return [seconds(state.get(name, {})) for name in ("time", "totaltime")]


def seconds(clock):
    return clock.get("hours", 0) * 3600 + clock.get("minutes", 0) * 60 + clock.get("seconds", 0) + clock.get("milliseconds", 0) / 1000


def in_place(number_now, kind):
    count = xbmc.getInfoLabel("Player.ChapterCount")
    if not (number_now.isdigit() and count.isdigit()):
        return True
    return segments.in_place(kind, int(number_now), int(count), xbmc.getInfoLabel("Player.Chapters"), times()[1])


def chapter(_=""):
    """The film has entered another chapter, as far as Kodi has read it: that is some seconds before the picture gets there."""
    number_now, name = xbmc.getInfoLabel("Player.Chapter"), xbmc.getInfoLabel("Player.ChapterName")
    kodi.home().setProperty("lm.chapter", number_now)
    kodi.home().setProperty("lm.chapter.path", playing_file())
    kind = segments.kind_of(name, xbmc.getInfoLabel("Skin.String(intro_pattern)"), xbmc.getInfoLabel("Skin.String(credits_pattern)"),
                            lambda found: in_place(number_now, found))
    if not kind:
        withdraw()
    if not arrived(number_now):
        return
    if number_now.isdigit():
        kodi.home().setProperty("lm.chapter.name", name or xbmc.getLocalizedString(25010).format(int(number_now)))
    if not kind:
        return
    if kind == "credits" and video_sleep.blocks_next():
        withdraw()
    elif kind == "credits" and segments.next_at_credits(mode("credits")) and (after := upcoming()):
        offer("next", after)
    elif mode(kind) != "off":
        offer(kind)
    else:
        withdraw()


def held_back():
    return not plays_on() or video_sleep.blocks_next()


def near_end(_="", at_once=False):
    """The last seconds of an episode without a chapter for its credits. One that does not play on is left alone: next_episode has its page."""
    if not held_back() and get("") != "next" and (after := upcoming()):
        offer("next", after, at_once)


def near_end_again():
    """What held the next episode back was switched off after the skin's timer had called near_end(), and the timer does not call twice."""
    left = video_sleep.remaining() or 0
    if xbmc.getCondVisibility("Skin.TimerIsRunning(lm_near_end)") and left <= max(1, countdown()):
        near_end(at_once=left <= segments.EARLY_S)


def countdown():
    return number("next_countdown", 5)


def mode(kind):
    return xbmc.getInfoLabel(f"Skin.String(skip_{kind})")


def open_window():
    put(".open", "1")
    xbmc.executebuiltin(f"ActivateWindow({WINDOW})")


def focus_in_panel():
    if xbmc.getCondVisibility("Window.IsActive(videoosd)") and kodi.wait_for(lambda: xbmc.getCondVisibility("Control.IsVisible(620)"), FOCUS_STEPS):
        xbmc.executebuiltin("SetFocus(620)")


def offer(kind, after=None, at_once=False):
    file = playing_file()
    if kind == "next" and (get(".cancelled") == file or video_sleep.blocks_next()):
        return
    token, monitor = os.urandom(8).hex(), xbmc.Monitor()
    left = segments.wait_of(kind, {name: mode(name) for name in ("intro", "credits")}, number("skip_delay", 5), countdown(), plays_on())
    if kind != "next" and not segments.counts_down(segments.skip_key(kind, kodi.home().getProperty("lm.chapter")), skipped()):
        left = None
    if left and kind == "next":
        left = 0 if at_once else segments.before_the_end(left, xbmc.getInfoLabel("Player.TimeRemaining(secs)"))
    text, shown = BESIDE_ICON + segments.text_of(kind, kodi.spoken(), after), 0
    put(".stop", "")
    put(".token", token)
    put(".file", after["file"] if after else "")
    put(".text", text if left is None else f"{text}  {left}")
    put("", kind)
    if left == 0:
        press()
        return
    under_sheet = xbmc.getCondVisibility(f"Window.IsActive({SHEET})")
    if not under_sheet:
        focus_in_panel()
        if xbmc.getCondVisibility(FREE):
            open_window()
    next_second = time.monotonic() + 1
    keys_from = next_second + (TICK_S if under_sheet else 0)
    while not monitor.waitForAbort(TICK_S) and get(".token") == token:
        if kind == "next" and video_sleep.blocks_next():
            withdraw()
            return
        now = time.monotonic()
        if xbmc.getCondVisibility(f"Window.IsActive({SHEET})"):
            under_sheet, keys_from = True, now + 1 + TICK_S
        elif under_sheet:
            under_sheet = False
            focus_in_panel()
        if left is not None and (get(".stop") or (now >= keys_from and xbmc.getCondVisibility(KEY_IN_PANEL))):
            left = None
            put(".text", text)
        if now < next_second:
            continue
        next_second += 1
        if get("") and not get(".open") and xbmc.getCondVisibility(FREE):
            open_window()
        if left is not None:
            if xbmc.getCondVisibility("Player.Paused"):
                continue
            left -= 1
            if left <= 0:
                press()
                return
            put(".text", f"{text}  {left}")
            continue
        shown += 1
        if shown == segments.SHOWN_S[kind]:
            close()
            if kind == "next":
                put("", "")
            return


def dismiss(_=""):
    """Back with the next episode on the panel: it is not offered again in this film."""
    kind, film = get(""), playing_file()
    withdraw()
    if kind == "next":
        put(".cancelled", film)


def refocus():
    if xbmc.getCondVisibility("Window.IsActive(videoosd) + Control.HasFocus(620)"):
        xbmc.executebuiltin("SetFocus(604)")


def close(at_once=False):
    """The dialog goes; with the panel the button still shows while the film is in that place. While it fades out Kodi gives every action to nobody."""
    put(".open", "")
    refocus()
    if xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        xbmc.executebuiltin(f"Dialog.Close({WINDOW}{',true' if at_once else ''})", True)


def withdraw(_="", at_once=False):
    refocus()
    for name in (".token", "", ".text", ".file", ".stop"):
        put(name, "")
    close(at_once)


def skipped():
    return set(filter(None, get(".skipped").split(",")))


def press(_=""):
    kind, file = get(""), get(".file")
    if kind in ("next", "credits") and video_sleep.blocks_next():
        withdraw()
        return
    if kind in ("intro", "credits"):
        put(".skipped", ",".join(skipped() | {segments.skip_key(kind, kodi.home().getProperty("lm.chapter"))}))
    withdraw(at_once=True)
    if kind == "next":
        xbmc.executebuiltin(f"PlayMedia({quoted(file)},noresume)")
    elif kind:
        xbmc.executebuiltin("Action(ChapterOrBigStepForward)")
