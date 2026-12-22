"""The page after an episode that does not play on: what comes next, and nothing runs down.

Kodi takes the player away with the last picture and shows the window below in the same frame. So the page is written while the episode still plays,
and lm.next.ready lets the cover (window 1134, which takes no keys) stand over that window from that frame until the page has opened.
"""
import xbmc

from . import area_library, kodi, prompt, segments, titles, video_sleep, wrap
from .menu import texts as menu_texts
from .text import quoted

WINDOW, COVER = area_library.NEXT_EPISODE, 1134
WIDTH = 560


def get(name):
    return area_library.place(f"next.{name}")


def put(name, value):
    area_library.put(f"next.{name}", value)


def ahead(_=""):
    """The last seconds of an episode: the page is written, unless something else follows or its end is to stay as it is."""
    film = video_sleep.playing_file()
    if area_library.flag("no_next_episode") or prompt.plays_on() or video_sleep.blocks_next():
        return
    after = prompt.upcoming()
    if after is None:
        return
    seen = kodi.call("Player.GetItem", {"playerid": 1, "properties": prompt.EPISODE}).get("item", {})
    after = kodi.call("VideoLibrary.GetEpisodeDetails", {"episodeid": after["episodeid"], "properties": area_library.EPISODE_PAGE}).get("episodedetails")
    if not after:
        return
    write(seen, after)
    put("ready", "1")
    if not film or video_sleep.playing_file() != film:  # it stopped meanwhile, and nobody else would take the cover away
        put("ready", "")


def write(seen, after):
    language, faces, art = kodi.spoken(), wrap.faces(), after["art"]
    say, words = titles.texts(language), segments.PAGE[language]
    code = titles.episode_code(after["season"], after["episode"], language)
    texts = {"show": (faces["Bold"], after["showtitle"], 32, 1), "title": (faces["Bold"], f"{code} · {after['title']}", 22, 1),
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
    put("episode", after["episode"])


def wait_for_window(number):
    kodi.wait_for(lambda: xbmc.getCondVisibility(f"Window.IsActive({number})"))


def film_over(ended=""):
    """The player has stopped; `ended` when the film ran to its end by itself."""
    if ended and get("ready"):
        xbmc.executebuiltin(f"ActivateWindow({WINDOW})")
        wait_for_window(WINDOW)
    put("ready", "")


def play(_=""):
    """The page stays until the film is on the screen; the skin's timer lm_next_gone takes it away then."""
    xbmc.executebuiltin(f"PlayMedia({quoted(get('file'))},noresume)")


def open_show(_=""):
    """The cover stands while the page goes and the show's page is read."""
    put("ready", "1")
    try:
        wait_for_window(COVER)
        xbmc.executebuiltin(f"Dialog.Close({WINDOW},true)", True)
        area_library.open_episode(get("show.ident"), get("season"), get("episode"))
    finally:
        put("ready", "")
