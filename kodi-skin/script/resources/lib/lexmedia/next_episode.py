"""The page after an episode that does not play on: what comes next, and nothing runs down.

Kodi takes the player away with the last picture and shows the window below in the same frame. So the page is written while the episode still plays,
and lm.next.ready lets the cover (window 1134, which takes no keys) stand over that window from that frame until the page has opened.
"""
import threading

import xbmc

from . import area_home, area_library, kodi, languages, prompt, segments, titles, video_sleep, wrap
from .menu import texts as menu_texts
from .text import quoted

WINDOW, COVER, PLAY = 1133, 1134, 1201
WIDTH = 560
LAST_SECONDS = "Skin.TimerIsRunning(lm_next_ahead)"
START_STEPS, OPEN_STEPS = 200, 4800
# Kodi may take the runtime from the stream details
DETAILS = ["title", "season", "episode", "tvshowid", "showtitle", "plot", "art", "playcount", "runtime", "streamdetails", "file"]
lock = threading.RLock()
starting = threading.Lock()
led_to_page = threading.Event()  # the last film did, and ended() has not come for it yet


def get(name):
    return area_library.place(f"next.{name}")


def put(name, value):
    area_library.put(f"next.{name}", value)


def ending():
    """The file of the episode in its last seconds, else nothing."""
    return video_sleep.playing_file() if xbmc.getCondVisibility(LAST_SECONDS) else ""


def decide(_=""):
    """Whether this episode leads to the page, from how things stand now. Asked at the start of its last seconds and after every switch that matters in them."""
    with lock:
        film = ending()
        if not film:
            return
        seen, after = follows()
        if after:
            write(seen, after)
        put("ready", "1" if after else "")
        if ending() != film:  # it stopped or jumped back meanwhile, and nobody else would take the cover away
            put("ready", "")


def follows():
    """(the episode that plays, all the page says about the next one), the second None when the page is not to come."""
    if area_library.flag("no_next_episode") or prompt.plays_on() or video_sleep.blocks_next():
        return {}, None
    seen, after = prompt.upcoming()
    if after is None:
        return seen, None
    return seen, kodi.call("VideoLibrary.GetEpisodeDetails", {"episodeid": after["episodeid"], "properties": DETAILS}).get("episodedetails")


def write(seen, after):
    language, faces, art = kodi.spoken(), wrap.faces(), after["art"]
    say, words = titles.texts(language), languages.said(segments.PAGE, language)
    secret = area_library.flag("hide_spoilers") and not after["playcount"]
    texts = {"show": (faces["Bold"], after["showtitle"], 32, 1), "title": (faces["Bold"], segments.text_of("next", language, after), 22, 1),
             "plot": (faces["Regular"], "" if secret else after["plot"], 14, area_library.STRETCH)}
    for name, (face, text, size, stretch) in texts.items():
        lines, _ = wrap.cut(face, text, size, WIDTH, 2, stretch)
        put(name, "[CR]".join(lines))
        put(f"{name}.count", len(lines))
    put("seen", words["watched"].format(titles.episode_code(seen["season"], seen["episode"], language)))
    put("label", words["next"])
    put("length", titles.length(after["runtime"], say))
    put("still", art.get("tvshow.fanart" if secret else "thumb"))
    put("fanart", art.get("tvshow.fanart"))
    put("play", say["play"])
    put("open", menu_texts(language)["series"])
    put("file", after["file"])
    put("show.ident", after["tvshowid"])
    put("season", after["season"])
    put("episode", str(after["episode"]))


def forget():
    """Nothing written before leads to the page any more, and no cover stands."""
    with lock:
        led_to_page.clear()
        put("ready", "")


def film_over(ran_out=""):
    """Kodi tells how the film ended: `ran_out` when it came to its end by itself. The page opens at once, before the skin's timers see the film gone."""
    with lock:
        if not (ran_out and get("ready")):
            forget()
            return
        led_to_page.set()
    xbmc.executebuiltin(f"ActivateWindow({WINDOW})")
    area_library.wait_for(f"Window.IsActive({WINDOW})", kodi.WAIT_STEPS)
    put("ready", "")


def ended(_=""):
    """The skin sees the film gone, before or after Kodi tells its end. With the question of the page settled: the row to continue, then the page below.

    The page below would take the focus, so it stays as it is when the film led to the page, even to one that Kodi is slow to open or that has been left.
    Without word from Kodi there is no page, and a late word finds nothing ready.
    """
    kodi.wait_for(lambda: not get("ready"))
    with lock:
        page = led_to_page.is_set()
        led_to_page.clear()
        if not page:
            put("ready", "")
    area_home.refresh("list")
    if not page and not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        area_library.after_film()


def play(_=""):
    area_library.once(start)


def start():
    """The page stays until the film is on the screen; the skin's timer lm_next_gone takes it away then. Until that or a failure it is started once."""
    if not starting.acquire(blocking=False):
        return
    try:
        xbmc.executebuiltin(f"PlayMedia({quoted(get('file'))},noresume)")
        if area_library.wait_for("Player.HasMedia", START_STEPS):
            area_library.wait_for(f"!Player.HasMedia | !Window.IsActive({WINDOW})", OPEN_STEPS)
        if xbmc.getCondVisibility("Player.HasVideo"):
            led_to_page.clear()
    finally:
        starting.release()


def open_show(_=""):
    leave(lambda: area_library.open_page("tvshow", get("show.ident"), season=area_library.number(get("season")), episode=area_library.number(get("episode"))))


def open_home(_=""):
    """Kodi opens no window under a page like this one, so the page goes first."""
    leave(lambda: xbmc.executebuiltin("ActivateWindow(Home)", True))


def leave(onward):
    """The cover stands while the page goes and what comes after it opens."""
    if stays():
        return
    put("ready", "1")
    try:
        area_library.wait_for(f"Window.IsActive({COVER}) | Player.HasVideo", kodi.WAIT_STEPS)
        if not stays():
            xbmc.executebuiltin(f"Dialog.Close({WINDOW},true)", True)
            onward()
    finally:
        put("ready", "")


def stays():
    """Nobody leaves a page that has gone, or one whose film is there: no cover stands over a film. Back works by focus, so Play gets it again."""
    if not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        return True
    if xbmc.getCondVisibility("Player.HasVideo"):
        xbmc.executebuiltin(f"SetFocus({PLAY})")
        return True
    return False
