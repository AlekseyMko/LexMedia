"""The button that comes up by itself over a film: skip the intro or the credits, play the next episode.

It is a small dialog that takes the focus, so OK presses it and needs no script on the way of any other key: Left and Right still seek,
Up and Down open the panel, Back puts it away. Every key but OK ends the countdown. With the panel open the button stands above it.
The sheet of the panel hides the button, so its keys and the one that closes it end nothing.
A playlist and an episode on repeat go on by themselves, so they get no button for the next one.
At the end of an episode the button only shows how long the film still runs: the next one waits in Kodi's list, see up_next.
"""
import os
import threading
import time

import xbmc

from . import area_settings, kodi, library, library_list, segments, up_next, video_sleep

WINDOW, SHEET = 1132, 1131
BESIDE_ICON = " " * 6
NAP_S, EARLY_S = (0.1, 1), 0.3
TICK_S, FOCUS_STEPS = 0.25, 40
EPISODE = ["season", "episode", "tvshowid", "title", "file"]
FREE = "Window.IsActive(fullscreenvideo) + !System.HasActiveModalDialog"
KEY_IN_PANEL = "Window.IsActive(videoosd) + !System.IdleTime(1)"
REPEATS = "Playlist.IsRepeat(video) | Playlist.IsRepeatOne(video)"
OFFERED_AGAIN_S = 60  # with more than this to go the skin's timer lm_near_end is ready to call again
NEW_FILM_STEPS = 40
ALL_READ_S = 15  # Kodi reads some nine seconds ahead
GOES_ON_ITSELF_S = 2  # Kodi told to play another entry while it closes the file closes that one too, and nothing plays
GOES_ON_STEPS = 200
lock = threading.RLock()  # each call of the skin has a thread of its own: a button is put up or taken away as a whole
follows = {}  # the file that plays: its next episode. A long show is read once for each film; the start of a film empties it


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


def in_playlist():
    """A list the user plays, not a film with the next episode waiting behind it."""
    return xbmc.getCondVisibility("Integer.IsGreater(Playlist.Length(video),1)") and not (up_next.waiting() and up_next.alone())


def left_out(playing, after):
    """Whether the page of the show has the one that plays and not the one after it. One that was started from elsewhere, from Kodi's own window or a remote app, goes on."""
    cut = library.cut(kodi.call, *library_list.now())
    return library.on_page(playing, cut) and not library.on_page(after, cut)


def upcoming():
    """The next episode of the show that plays; None for a film and where Kodi goes on by itself: in a playlist and on repeat.
    None too when the page of the show leaves that episode out: a later one is not the next."""
    if in_playlist() or xbmc.getCondVisibility(REPEATS):
        return None
    film = playing_file()
    if film in follows:
        return follows[film]
    playing = kodi.call("Player.GetItem", {"playerid": 1, "properties": EPISODE}).get("item", {})
    if playing.get("type") != "episode" or playing.get("tvshowid", -1) < 1:
        return None
    episodes = kodi.call("VideoLibrary.GetEpisodes", {"tvshowid": playing["tvshowid"], "properties": EPISODE}).get("episodes", [])
    after = segments.following(episodes, playing["season"], playing["episode"], playing.get("file", ""))
    if not after or left_out(playing, after):
        return None
    follows[film] = after
    return after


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


def between_chapters():
    """Kodi counts 0 where the file names no chapter, in the first moment of every film, and in its last seconds, when it has read all of the file."""
    return xbmc.getInfoLabel("Player.ChapterCount").strip("0") and not xbmc.getInfoLabel("Player.Chapter").strip("0")


def chapter(_=""):
    """The film has entered another chapter, as far as Kodi has read it: that is some seconds before the picture gets there."""
    if kodi.home().getProperty("lm.chapter.path") == playing_file():
        if between_chapters() and (video_sleep.remaining() or 0) <= ALL_READ_S:
            return
    elif not kodi.wait_for(lambda: kodi.home().getProperty(video_sleep.RUNS) == playing_file(), NEW_FILM_STEPS):
        return  # Kodi still tells the chapter and the time of the film before; the skin asks again
    else:
        kodi.wait_for(lambda: not between_chapters(), NEW_FILM_STEPS)
    number_now, name = xbmc.getInfoLabel("Player.Chapter"), xbmc.getInfoLabel("Player.ChapterName")
    kodi.home().setProperty("lm.chapter", number_now)
    kodi.home().setProperty("lm.chapter.path", playing_file())
    kind = segments.kind_of(name, xbmc.getInfoLabel("Skin.String(intro_pattern)"), xbmc.getInfoLabel("Skin.String(credits_pattern)"),
                            lambda found: in_place(number_now, found))
    if not kind:  # OK on a button that skips would skip from the chapter that is read, on the next episode it does what it says
        withdraw(when=lambda: get("") != "next" or get(".film") != playing_file())
    if not arrived(number_now):
        return
    kodi.home().setProperty("lm.chapter.name", segments.chapter_title(name, number_now, xbmc.getLocalizedString(25010)))
    if get("") == "next" and get(".at_end") and get(".film") == playing_file():
        return
    if not kind:
        withdraw()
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


def arrange(near):
    """Puts the next episode behind the one that plays or takes it out, from how things stand now. near: the film is in its last seconds.

    Before them it stays only for a countdown that runs already, one that was set longer or one at the credits."""
    after = upcoming() if near and not held_back() and not declined() else None
    with up_next.lock:
        if after and not declined():  # a key may have come while the show was read
            up_next.put_in(after["episodeid"])
        elif near or held_back() or not get(".counts"):
            up_next.take_out()


def declined():
    return playing_file() in (get(".cancelled"), get(".stopped"))


def near_end(_=""):
    """The seconds of the countdown before the end. An episode that does not play on is left alone: next_episode has its page. Without a delay there is no button."""
    if countdown() and not held_back() and not get(".counts") and (after := upcoming()):
        put(".stopped", "")
        offer("next", after, at_end=True)


def near_end_again():
    """What held the next episode back was switched off after the skin's timer had called near_end(), and the timer does not call twice."""
    if xbmc.getCondVisibility("Skin.TimerIsRunning(lm_near_end)") and (video_sleep.remaining() or 0) <= countdown():
        near_end()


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


def offer(kind, after=None, at_end=False):
    """at_end: the countdown is that of the film, and nothing has to be pressed when it is over."""
    file = playing_file()
    if kind == "next" and (get(".cancelled") == file or video_sleep.blocks_next()):
        return
    token, monitor, counted = os.urandom(8).hex(), xbmc.Monitor(), countdown()  # every key that could lead to its setting ends the count
    left = segments.left_of_film(counted, video_sleep.remaining()) if at_end else segments.wait_of(kind, {name: mode(name) for name in ("intro", "credits")}, number("skip_delay", 5), counted, plays_on())
    if kind != "next" and not segments.counts_down(segments.skip_key(kind, kodi.home().getProperty("lm.chapter")), skipped()):
        left = None
    text, shown = BESIDE_ICON + segments.text_of(kind, kodi.spoken(), after), 0
    with lock:
        put(".stop", "")
        put(".token", token)
        put(".film", file)
        put(".episode", str(after["episodeid"]) if after else "")
        put(".counts", "" if left is None else "1")
        put(".at_end", "1" if at_end else "")
        put(".text", text if left is None else f"{text}  {left}")
        put("", kind)
    if left == 0:
        press()
        return
    if kind == "next" and left:
        up_next.put_in(after["episodeid"])
    under_sheet = xbmc.getCondVisibility(f"Window.IsActive({SHEET})")
    if not under_sheet:
        focus_in_panel()
        if xbmc.getCondVisibility(FREE):
            open_window()
    next_second = time.monotonic() + 1
    keys_from = next_second + (TICK_S if under_sheet else 0)
    while not monitor.waitForAbort(TICK_S) and get(".token") == token:
        remaining = video_sleep.remaining()  # before the look at the file: it may be the next one a moment later
        same = playing_file() == file
        jumped_back = at_end and same and (remaining or 0) > OFFERED_AGAIN_S
        if kind == "next" and (jumped_back or not same or video_sleep.blocks_next()):
            withdraw(at_once=True, when=lambda: get(".token") == token)
            if jumped_back:
                up_next.take_out()
            return
        now = time.monotonic()
        if xbmc.getCondVisibility(f"Window.IsActive({SHEET})"):
            under_sheet, keys_from = True, now + 1 + TICK_S
        elif under_sheet:
            under_sheet = False
            focus_in_panel()
        if left is not None and (get(".stop") or (now >= keys_from and xbmc.getCondVisibility(KEY_IN_PANEL))):
            left = None
            put(".counts", "")
            put(".text", text)
            if kind == "next":
                put(".stopped", file)
                up_next.take_out()
        if at_end and left is not None:
            left = segments.left_of_film(counted, remaining)
            put(".text", f"{text}  {left}")
        if now < next_second:
            continue
        next_second += 1
        if get("") and not get(".open") and xbmc.getCondVisibility(FREE):
            open_window()
        if left is not None:
            if at_end or xbmc.getCondVisibility("Player.Paused"):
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
        up_next.take_out()


def refocus():
    if xbmc.getCondVisibility("Window.IsActive(videoosd) + Control.HasFocus(620)"):
        xbmc.executebuiltin("SetFocus(604)")


def close(at_once=False):
    """The dialog goes; with the panel the button still shows while the film is in that place. While it fades out Kodi gives every action to nobody."""
    put(".open", "")
    refocus()
    if xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        kodi.close_dialog(WINDOW, at_once)


def film_gone(_=""):
    """The button goes with its film. The next one may have brought a button of its own already."""
    withdraw(when=lambda: get(".film") != playing_file())


def withdraw(_="", at_once=False, when=lambda: True):
    """when: asked in the same breath, so that no new button is taken for the old one."""
    with lock:
        if not when():
            return
        refocus()
        if get("") == "next" and get(".film") != playing_file() and xbmc.getCondVisibility(f"Window.IsActive(videoosd) + !Window.IsActive({SHEET})"):
            kodi.close_dialog("videoosd", at_once=True)  # the skin draws it no more, until the kind of the button is forgotten
        for name in ("", ".token", ".film", ".text", ".episode", ".counts", ".at_end", ".stop"):
            put(name, "")
        close(at_once)


def skipped():
    return set(filter(None, get(".skipped").split(",")))


def press(_=""):
    kind, episode = get(""), get(".episode")
    if kind in ("next", "credits") and video_sleep.blocks_next():
        withdraw()
        return
    if kind in ("intro", "credits"):
        put(".skipped", ",".join(skipped() | {segments.skip_key(kind, kodi.home().getProperty("lm.chapter"))}))
    withdraw(at_once=True)
    if kind == "next":
        now, whole = times()
        if whole and whole - now < GOES_ON_ITSELF_S and not video_sleep.paused():
            kodi.home().clearProperty("lm.next.ready")  # no page after this end
            film = playing_file()
            up_next.bring(episode)
            kodi.wait_for(lambda: up_next.over() or playing_file() not in ("", film), GOES_ON_STEPS)
            if up_next.over() and up_next.waiting() == episode:  # the list had ended for Kodi before the episode was there
                up_next.go(episode)
        else:
            up_next.go(episode)
    elif kind:
        xbmc.executebuiltin("Action(ChapterOrBigStepForward)")
