"""The button that comes up by itself over a film: skip the intro or the credits, play the next episode.

It is a small dialog that takes the focus, so OK presses it and needs no script on the way of any other key: Left and Right still seek,
Up and Down open the panel, Back puts it away. Every key but OK ends the countdown. With the panel open the button stands above it.
An episode with a next one that does not play on waits paused on its last frame with the panel and the button.
"""
import os
import time

import xbmc

from . import area_settings, kodi, segments, video_sleep
from .text import quoted

WINDOW = 1132
BESIDE_ICON = " " * 6
AHEAD_STEPS, EARLY_S = 1200, 0.3
TICK_S, FOCUS_STEPS = 0.25, 40
LAST_S = 1
EPISODE = ["season", "episode", "tvshowid", "title"]
FREE = "Window.IsActive(fullscreenvideo) + !System.HasActiveModalDialog"
KEY_IN_PANEL = "Window.IsActive(videoosd) + !System.IdleTime(1)"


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


def remaining():
    text = xbmc.getInfoLabel("Player.TimeRemaining(secs)")
    return int(text) if text.isdigit() else None


def playing_file():
    return xbmc.getInfoLabel("Player.Filenameandpath")


def queued():
    """The next entry of Kodi's video playlist, when the film plays from one."""
    state = kodi.call("Player.GetProperties", {"playerid": 1, "properties": ["playlistid", "position"]})
    place, playlist = state.get("position", -1), state.get("playlistid", -1)
    if place < 0 or playlist < 0:
        return None
    items = kodi.call("Playlist.GetItems", {"playlistid": playlist, "properties": [*EPISODE, "file"], "limits": {"start": place + 1, "end": place + 2}}).get("items", [])
    if not items:
        return None
    return {**items[0], "title": items[0].get("title") or items[0].get("label", ""), "playlist": True}


def upcoming():
    """The next entry of the playlist, else the next episode of the show that plays; None for a film and for a list that has an order of its own."""
    if after := queued():
        return after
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

    def there():
        state = kodi.call("Player.GetProperties", {"playerid": 1, "properties": ["time", "totaltime"]})
        now, whole = (seconds(state.get(name, {})) for name in ("time", "totaltime"))
        return now + EARLY_S >= segments.start_of(int(number_now), int(count), xbmc.getInfoLabel("Player.Chapters"), whole)
    kodi.wait_for(lambda: kodi.home().getProperty("lm.chapter") != number_now or there(), AHEAD_STEPS)
    return kodi.home().getProperty("lm.chapter") == number_now and there()


def seconds(clock):
    return clock.get("hours", 0) * 3600 + clock.get("minutes", 0) * 60 + clock.get("seconds", 0)


def chapter(_=""):
    """The film has entered another chapter, as far as Kodi has read it: that is some seconds before the picture gets there."""
    number_now = xbmc.getInfoLabel("Player.Chapter")
    kodi.home().setProperty("lm.chapter", number_now)
    kind = segments.kind_of(xbmc.getInfoLabel("Player.ChapterName"), xbmc.getInfoLabel("Skin.String(intro_pattern)"), xbmc.getInfoLabel("Skin.String(credits_pattern)"))
    if kind and not arrived(number_now):
        return
    if kind == "credits" and video_sleep.blocks_next():
        withdraw()
    elif kind == "credits" and segments.next_at_credits(mode("credits")) and (after := upcoming()):
        offer("next", after)
    elif kind and mode(kind) != "off":
        offer(kind)
    else:
        withdraw()


def near_end(_=""):
    """The last seconds of an episode without a chapter for its credits."""
    if not video_sleep.blocks_next() and get("") != "next" and (after := upcoming()):
        offer("next", after)


def mode(kind):
    return xbmc.getInfoLabel(f"Skin.String(skip_{kind})")


def open_window():
    put(".open", "1")
    xbmc.executebuiltin(f"ActivateWindow({WINDOW})")


def focus_in_panel():
    if kodi.wait_for(lambda: xbmc.getCondVisibility("Control.IsVisible(620)"), FOCUS_STEPS):
        xbmc.executebuiltin("SetFocus(620)")


def offer(kind, after=None):
    file = playing_file()
    if kind == "next" and (get(".cancelled") == file or video_sleep.blocks_next()):
        return
    token, monitor = os.urandom(8).hex(), xbmc.Monitor()
    plays_on = "2" in area_settings.read_kodi("videoplayer.autoplaynextitem").split(",")
    left = segments.wait_of(kind, {name: mode(name) for name in ("intro", "credits")}, number("skip_delay", 5), number("next_countdown", 5), plays_on)
    if kind != "next" and not segments.counts_down(segments.skip_key(kind, kodi.home().getProperty("lm.chapter")), skipped()):
        left = None
    if left and kind == "next":
        left = segments.before_the_end(left, xbmc.getInfoLabel("Player.TimeRemaining(secs)"))
    text, shown = BESIDE_ICON + segments.text_of(kind, kodi.spoken(), after), 0
    put(".stop", "")
    put(".end", "")
    put(".token", token)
    put(".file", after["file"] if after and not after.get("playlist") else "")
    put(".playlist", "1" if after and after.get("playlist") else "")
    put(".plain", text)
    put(".text", text if left is None else f"{text}  {left}")
    put("", kind)
    if left == 0:
        press()
        return
    if xbmc.getCondVisibility("Window.IsActive(videoosd)"):
        focus_in_panel()
    elif xbmc.getCondVisibility(FREE):
        open_window()
    next_second = time.monotonic() + 1
    while not monitor.waitForAbort(TICK_S) and get(".token") == token:
        if kind == "next" and video_sleep.blocks_next():
            withdraw()
            return
        if kind == "next" and left is None and (last := remaining()) is not None and last <= LAST_S:
            finish(text, get(".file"), get(".playlist"))
            return
        if time.monotonic() < next_second:
            continue
        next_second += 1
        if left is not None and (get(".stop") or xbmc.getCondVisibility(KEY_IN_PANEL)):
            left = None
            put(".text", text)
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
            if kind != "next":
                close()
                return
            close()
            put("", "")


def finish(text, file, playlist):
    """The last second of an episode that does not play on: paused on the last frame, the panel open, the button plain with the focus."""
    if video_sleep.blocks_next():
        return
    kodi.call("Player.PlayPause", {"playerid": 1, "play": False})
    put(".token", os.urandom(8).hex())
    put(".text", text)
    put(".file", file)
    put(".playlist", playlist)
    put(".end", "1")
    put("", "next")
    close()
    if not xbmc.getCondVisibility("Window.IsActive(videoosd)"):
        xbmc.executebuiltin("ActivateWindow(videoosd)")
    focus_in_panel()


def dismiss(_=""):
    """Back with Up Next on the panel: no countdown for the rest of the film, it waits for the end as the plain button does."""
    kind, text, file, playlist, film = get(""), get(".plain"), get(".file"), get(".playlist"), playing_file()
    withdraw()
    if kind != "next":
        return
    put(".cancelled", film)
    monitor = xbmc.Monitor()
    while not monitor.waitForAbort(TICK_S) and xbmc.getCondVisibility("Player.HasVideo") and playing_file() == film:
        if (last := remaining()) is not None and last <= LAST_S:
            finish(text, file, playlist)
            return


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
    for name in (".token", "", ".text", ".plain", ".file", ".playlist", ".stop", ".end"):
        put(name, "")
    close(at_once)


def skipped():
    return set(filter(None, get(".skipped").split(",")))


def press(_=""):
    kind, file, playlist = get(""), get(".file"), get(".playlist")
    if kind in ("next", "credits") and video_sleep.blocks_next():
        withdraw()
        return
    if kind in ("intro", "credits"):
        put(".skipped", ",".join(skipped() | {segments.skip_key(kind, kodi.home().getProperty("lm.chapter"))}))
    withdraw(at_once=True)
    if kind == "next" and playlist:
        xbmc.executebuiltin("PlayerControl(Next)")
    elif kind == "next" and file:
        xbmc.executebuiltin(f"PlayMedia({quoted(file)},noresume)")
    elif kind:
        xbmc.executebuiltin("Action(ChapterOrBigStepForward)")
