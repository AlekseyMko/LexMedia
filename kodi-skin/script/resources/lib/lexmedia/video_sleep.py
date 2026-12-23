import threading

import xbmc

from . import kodi


RUNS = "lm.film.runs"  # the file whose first pictures have come
LAST_S = 1
TICK_S = 0.1
lock = threading.RLock()
armed = None
held = ""


def film_runs():
    """From now on Kodi tells the chapters and the time of this file. Its name comes earlier."""
    kodi.home().setProperty(RUNS, playing_file())


def playing_file():
    return xbmc.getInfoLabel("Player.FilenameAndPath") if xbmc.getCondVisibility("Player.HasVideo") else ""


def remaining():
    value = xbmc.getInfoLabel("Player.TimeRemaining(secs)")
    return int(value) if value.isdigit() else None


def paused():
    return xbmc.getCondVisibility("Player.Paused")


def pause():
    kodi.call("Player.PlayPause", {"playerid": 1, "play": False})


def cancel():
    global armed, held
    with lock:
        armed = None
        held = ""


def arm():
    global armed, held
    with lock:
        held = ""
        file = playing_file()
        armed = (object(), file) if file else None
        return armed


def active():
    with lock:
        return bool(armed and armed[1] == playing_file())


def blocks_next():
    with lock:
        if not armed and not held:
            return False
        file = playing_file()
        return bool((armed and armed[1] == file) or (held and held == file and (remaining() or 0) <= LAST_S))


def check(token):
    global armed, held
    with lock:
        if token is None or token != armed:
            return False
        if token[1] != playing_file():
            armed = None
            return False
        left = remaining()
        if left is not None and left <= LAST_S and not paused():
            # Kodi auto-advances its own video playlists at EOF; retain the final frame and queue by pausing just before EOF.
            pause()
            held = token[1]
            armed = None
            return False
        return True


def watch(token):
    monitor = xbmc.Monitor()
    while check(token) and not monitor.waitForAbort(TICK_S):
        pass
