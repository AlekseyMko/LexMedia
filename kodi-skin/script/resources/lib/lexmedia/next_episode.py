"""The page after an episode that does not play on: what comes next, and nothing runs down.

Kodi takes the player away with the last picture and shows the window below in the same frame. So the page is written while the episode still plays,
and lm.next.ready lets the cover (window 1134, which takes no keys) stand over that window from that frame until the page has opened.
"""
import threading

import xbmc

from . import area_home, area_library, category_paths, kodi, languages, prompt, segments, titles, up_next, video_sleep, wrap
from .menu import texts as menu_texts
from .text import quoted

WINDOW, COVER, PLAY = 1133, 1134, 1201
WIDTH, INFO_STRETCH = 560, 1.045
LAST_SECONDS = "Skin.TimerIsRunning(lm_next_ahead)"
START_STEPS, OPEN_STEPS, SEEN_STEPS = 200, 4800, 40
ON_SCREEN = "Player.HasVideo + Window.IsActive(fullscreenvideo)"
# Kodi may take the runtime from the stream details
DETAILS = ["title", "season", "episode", "tvshowid", "showtitle", "plot", "art", "playcount", "runtime", "streamdetails", "file"]
lock = threading.RLock()
starting, leaving = threading.Lock(), threading.Lock()
led_to_page = threading.Event()  # the last film did, and ended() has not come for it yet
called_off, end_told, end_seen = threading.Event(), threading.Event(), threading.Event()  # the film that Play starts; film_over() and ended() have come for it


def get(name):
    return area_library.place(f"next.{name}")


def put(name, value):
    area_library.put(f"next.{name}", value)


def ending():
    """The file of the episode in its last seconds, else nothing."""
    return video_sleep.playing_file() if xbmc.getCondVisibility(LAST_SECONDS) else ""


def decide(_=""):
    """Whether this episode plays on or leads to the page, from how things stand now. Asked at the start of its last seconds, when a jump back ends them and after every switch that matters in them."""
    with lock:
        film = ending()
        prompt.arrange(near=bool(film))
        if not film:
            return
        after = follows()
        if after:
            write(after)
        put("ready", "1" if after else "")
        if ending() != film:  # it stopped or jumped back meanwhile, and nobody else would take the cover away
            put("ready", "")


def follows():
    """All the page says about the next episode, None when the page is not to come."""
    if area_library.flag("no_next_episode") or prompt.plays_on() or video_sleep.blocks_next():
        return None
    after = prompt.upcoming()
    return after and kodi.call("VideoLibrary.GetEpisodeDetails", {"episodeid": after["episodeid"], "properties": DETAILS}).get("episodedetails")


def info_line(after, face, language):
    """The show, the number of the episode and its length; a long name of the show is cut, so that the rest stays."""
    rest = [part for part in (titles.episode_code(after["season"], after["episode"], language), titles.length(after["runtime"], titles.texts(language))) if part]
    room = WIDTH - face.width(" · ".join(["", *rest]), 16, INFO_STRETCH)
    return " · ".join([*wrap.cut(face, after["showtitle"], 16, room, 1, INFO_STRETCH)[0], *rest])


def write(after):
    language, faces, art = kodi.spoken(), wrap.faces(), after["art"]
    secret = area_library.flag("hide_spoilers") and not after["playcount"]
    texts = {"title": (faces["Bold"], after["title"], 32, 1), "plot": (faces["Regular"], "" if secret else after["plot"], 14, area_library.STRETCH)}
    for name, (face, text, size, stretch) in texts.items():
        lines, _ = wrap.cut(face, text, size, WIDTH, 2, stretch)
        put(name, "[CR]".join(lines))
        put(f"{name}.count", len(lines))
    put("label", languages.said(segments.PAGE, language)["next"])
    put("info", info_line(after, faces["Regular"], language))
    put("still", "" if secret else art.get("thumb"))
    put("fanart", art.get("tvshow.fanart"))
    put("play", titles.texts(language)["play"])
    put("open", menu_texts(language)["series"])
    put("file", after["file"])
    put("show.ident", after["tvshowid"])
    put("show.name", after["showtitle"])
    put("season", after["season"])
    put("episode", str(after["episode"]))


def forget():
    """Nothing written before leads to the page any more, and no cover stands."""
    with lock:
        led_to_page.clear()
        put("ready", "")


def film_over(ran_out=""):
    """Kodi tells how the film ended: `ran_out` when it came to its end by itself. The page opens at once, before the skin's timers see the film gone."""
    if not ran_out:
        up_next.take_out()
    with lock:
        leads = ran_out and get("ready")
        if leads:
            led_to_page.set()
        else:
            forget()
    end_told.set()
    if not leads:
        return
    xbmc.executebuiltin(f"ActivateWindow({WINDOW})")
    area_library.wait_for(f"Window.IsActive({WINDOW})", kodi.WAIT_STEPS)
    put("ready", "")


def ended(_=""):
    """The skin sees the film gone, before or after Kodi tells its end. With the question of the page settled: the row to continue, then the page below.

    The page below would take the focus, so it stays as it is when the film led to the page, even to one that Kodi is slow to open or that has been left, and while the viewer is on the way out.
    Without word from Kodi there is no page, and a late word finds nothing ready.
    """
    kodi.wait_for(lambda: not get("ready"))
    with lock:
        page = led_to_page.is_set()
        led_to_page.clear()
        if not page:
            put("ready", "")
    below = not page and not leaving.locked() and not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})")
    end_seen.set()
    area_library.search_changed()
    area_home.refresh("marks")
    if below:
        area_library.after_film()


def play(_=""):
    area_library.once(start)


def start():
    """The page stays until the film is on the screen. Until that or a failure it is started once. For a film that somebody else starts, the skin's timer lm_next_gone takes the page away."""
    if not starting.acquire(blocking=False):
        return
    file = get("file")
    try:
        called_off.clear()
        end_told.clear()
        xbmc.executebuiltin(f"PlayMedia({quoted(file)},noresume)")
        kodi.wait_for(lambda: end_told.is_set() or xbmc.getCondVisibility("Player.HasMedia"), START_STEPS)
        if not xbmc.getCondVisibility("Player.HasMedia"):
            return
        kodi.wait_for(lambda: called_off.is_set() or xbmc.getCondVisibility(ON_SCREEN) or xbmc.getCondVisibility(f"!Player.HasMedia | !Window.IsActive({WINDOW})"), OPEN_STEPS)
        if called_off.is_set():
            stop(file)
        elif xbmc.getCondVisibility("Player.HasVideo"):
            if xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
                xbmc.executebuiltin(f"Dialog.Close({WINDOW},true)")
            led_to_page.clear()
    finally:
        starting.release()


def is_playing(file):
    """Kodi names the film, a stack or the part of it that plays, once it has opened it. Until then the film stands in the list of videos, where Kodi puts it first."""
    named = xbmc.getInfoLabel("Player.FilenameAndPath")
    if named:
        return named in (file, *category_paths.files_of(file))
    return [item.get("file") for item in kodi.call("Playlist.GetItems", {**up_next.VIDEOS, "properties": ["file"]}).get("items", [])] == [file]


def stop(file):
    """Another film is left alone.

    The page waits until Kodi has told the end of this film and the skin has seen it: film_over() would take the cover of the way out away, ended() the focus from whatever opens next.
    """
    if not is_playing(file):
        return
    pictured = xbmc.getCondVisibility("Player.HasVideo")
    end_seen.clear()
    end_told.clear()
    xbmc.executebuiltin("PlayerControl(Stop)")
    area_library.wait_for("!Player.HasMedia", START_STEPS)
    kodi.wait_for(lambda: end_told.is_set() and (end_seen.is_set() or not pictured), SEEN_STEPS)


def open_show(_=""):
    leave(lambda: area_library.open_page("tvshow", get("show.ident"), season=area_library.number(get("season")), episode=area_library.number(get("episode")), name=get("show.name")))


def open_home(_=""):
    """Kodi opens no window under a page like this one, so the page goes first."""
    def home():
        xbmc.executebuiltin("ActivateWindow(Home)")
        kodi.wait_for(lambda: xbmc.getCondVisibility("Window.IsActive(Home)"))
    leave(home)


def leave(onward):
    """The cover stands while the page goes and what comes after it opens. A film that Play is still starting is stopped first, however late it comes. The first of two ways out is taken."""
    if stays() or not leaving.acquire(blocking=False):
        return
    try:
        starts = starting.locked()
        if starts:
            called_off.set()
            kodi.wait_for(lambda: not starting.locked(), START_STEPS)
        put("ready", "1")
        area_library.wait_for(f"Window.IsActive({COVER}) | Player.HasVideo", kodi.WAIT_STEPS)
        # the film may have taken the page away in the moment it was called off
        if starts and xbmc.getCondVisibility("!Player.HasVideo") or not stays():
            xbmc.executebuiltin(f"Dialog.Close({WINDOW},true)")
            kodi.wait_for(lambda: not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"))
            onward()
    finally:
        put("ready", "")
        leaving.release()


def stays():
    """Nobody leaves a page that has gone, or one whose film has the screen: nothing opens over a film. Back works by focus, so Play gets it again."""
    if not xbmc.getCondVisibility(f"Window.IsActive({WINDOW})"):
        return True
    if xbmc.getCondVisibility(ON_SCREEN):
        xbmc.executebuiltin(f"SetFocus({PLAY})")
        return True
    return False
