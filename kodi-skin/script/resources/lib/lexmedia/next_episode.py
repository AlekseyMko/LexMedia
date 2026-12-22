"""The page after an episode that does not play on: what comes next, and nothing runs down.

Kodi takes the player away with the last picture and shows the window below in the same frame. So the page is written while the episode still plays,
and lm.next.ready lets the cover (window 1134, which takes no keys) stand over that window from that frame until the page has opened.
"""
import threading

import xbmc

from . import area_home, area_library, kodi, languages, prompt, segments, titles, video_sleep, wrap
from .menu import texts as menu_texts
from .text import quoted

WINDOW, COVER = 1133, 1134
WIDTH = 560
LAST_SECONDS = "Skin.TimerIsRunning(lm_next_ahead)"
WRITTEN, RAN_OUT = "1", "ended"
# Kodi may take the runtime from the stream details
DETAILS = ["title", "season", "episode", "tvshowid", "showtitle", "plot", "art", "runtime", "streamdetails", "file"]
lock = threading.RLock()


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
        put("ready", WRITTEN if after else "")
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
    texts = {"show": (faces["Bold"], after["showtitle"], 32, 1), "title": (faces["Bold"], segments.text_of("next", language, after), 22, 1),
             "plot": (faces["Regular"], after["plot"], 14, area_library.STRETCH)}
    for name, (face, text, size, stretch) in texts.items():
        lines, _ = wrap.cut(face, text, size, WIDTH, 2, stretch)
        put(name, "[CR]".join(lines))
        put(f"{name}.count", len(lines))
    put("seen", words["watched"].format(titles.episode_code(seen["season"], seen["episode"], language)))
    put("label", words["next"])
    put("length", titles.length(after["runtime"], say))
    put("still", art.get("thumb"))
    put("fanart", art.get("tvshow.fanart"))
    put("play", say["play"])
    put("open", menu_texts(language)["series"])
    put("file", after["file"])
    put("show.ident", after["tvshowid"])
    put("season", after["season"])
    put("episode", str(after["episode"]))


def film_over(ran_out=""):
    """Kodi tells how the film ended, before or after the skin sees it gone: `ran_out` when it came to its end by itself."""
    with lock:
        put("ready", RAN_OUT if ran_out and get("ready") else "")


def comes():
    """Whether the film that has gone leads to the page. Without word from Kodi it does not, and a late word finds nothing ready."""
    kodi.wait_for(lambda: get("ready") != WRITTEN)
    with lock:
        if get("ready") == RAN_OUT:
            return True
        put("ready", "")
        return False


def ended(_=""):
    """A film has gone: first the page of the next episode, then the row to continue, then the page below.

    The page below would take the focus, so it stays as it is under a page that was asked for, even one Kodi is slow to open.
    """
    page = comes()
    if page:
        xbmc.executebuiltin(f"ActivateWindow({WINDOW})")
        area_library.wait_for(f"Window.IsActive({WINDOW})", kodi.WAIT_STEPS)
        put("ready", "")
    area_home.refresh("list")
    if not page and not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        area_library.after_film()


def play(_=""):
    """The page stays until the film is on the screen; the skin's timer lm_next_gone takes it away then."""
    xbmc.executebuiltin(f"PlayMedia({quoted(get('file'))},noresume)")


def open_show(_=""):
    """The cover stands while the page goes and the show's page is read."""
    put("ready", WRITTEN)
    try:
        area_library.wait_for(f"Window.IsActive({COVER})", kodi.WAIT_STEPS)
        xbmc.executebuiltin(f"Dialog.Close({WINDOW},true)", True)
        area_library.open_page("tvshow", get("show.ident"), season=area_library.number(get("season")), episode=area_library.number(get("episode")))
    finally:
        put("ready", "")
