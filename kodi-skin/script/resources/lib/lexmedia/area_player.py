"""The side panel of the player."""
import time

import xbmc

from . import area_settings, kodi, music, next_episode, panel, playback, prompt, up_next, video_sleep
from .area_music import sleep_timer

RESTART_AFTER_S = 3

TIME_STEPS = 120
SLIDER_TRIES = 6
SLIDER_STEPS = 8
PANEL_WINDOW = prompt.SHEET
PANEL_LIST = 50
FIT_CYCLE = ("contain", "cover", "fill")
FIT_VIEW_MODES = {"contain": "normal", "cover": "zoom", "fill": "stretch16x9"}


def open_panel(kind):
    show(kind if kind in panel.KINDS else panel.KINDS[0])


def show(kind, place=None):
    kodi.home().setProperty("lm.panel", kind)
    rows = panel_rows(kind)
    if place is None:
        wanted = kodi.home().getProperty("lm.panel.row") or ("sleep:0" if kind == "sleep" and video_sleep.active() else "sleep:extend")
        place = next((number for number, one in enumerate(rows) if one["choice"] == wanted), None)
    kodi.home().clearProperty("lm.panel.row")
    kodi.show_sheet(PANEL_WINDOW, "panel", rows, place)


def sleep_left():
    until = kodi.home().getProperty("lm.sleep.until")
    if not (until and xbmc.getCondVisibility(f"System.HasAlarm({music.SLEEP_ALARM})")):
        return None
    return playback.left(float(until), time.time())


def previous(_=""):
    if int(xbmc.getInfoLabel("Player.Time(secs)") or 0) > RESTART_AFTER_S:
        kodi.call("Player.Seek", {"playerid": xbmc_player(), "value": {"percentage": 0}})
    else:
        xbmc.executebuiltin("PlayerControl(Previous)")


def toggle_setting(name):
    place = int(xbmc.getInfoLabel(f"Container({PANEL_LIST}).CurrentItem") or 1) - 1
    if name == "info":
        before = xbmc.getCondVisibility("Skin.HasSetting(playback_info)")
        xbmc.executebuiltin("Skin.ToggleSetting(playback_info)")
        kodi.wait_for(lambda: xbmc.getCondVisibility("Skin.HasSetting(playback_info)") != before)
    else:
        held_back = prompt.held_back()
        area_settings.toggle("auto_play_next_episode")
        if prompt.get("") == "next" and prompt.held_back():
            prompt.withdraw()
        next_episode.decide()
    show(kodi.home().getProperty("lm.panel"), place)
    if name != "info" and held_back:
        prompt.near_end_again()


def tempo():
    try:
        return float(xbmc.getInfoLabel("Player.PlaySpeed") or 1)
    except ValueError:
        return 1.0


def choose(choice):
    action = panel.command(choice)
    if action is None:
        return
    if action[0] == "page":
        show(action[1])
        return
    if action[0] == "toggle":
        toggle_setting(action[1])
        return
    sheet = kodi.home().getProperty("lm.panel")
    xbmc.executebuiltin(f"Dialog.Close({PANEL_WINDOW})")
    if action[0] == "rpc":
        kodi.call(action[1], {"playerid": xbmc_player(), **action[2]})
    elif action[0] == "window":
        xbmc.executebuiltin(f"ActivateWindow({action[1]})")
        if kodi.wait_for(lambda: xbmc.getCondVisibility(f"Window.IsActive({action[1]})")):
            kodi.home().setProperty("lm.panel.row", choice)
            kodi.home().setProperty("lm.panel.back", sheet)
    elif action[0] == "action":
        kodi.wait_for(lambda: not xbmc.getCondVisibility(f"Window.IsActive({PANEL_WINDOW})"))
        for _ in range(SLIDER_TRIES):
            xbmc.executebuiltin(action[1])
            if kodi.wait_for(lambda: xbmc.getCondVisibility("Window.IsActive(sliderdialog)"), SLIDER_STEPS):
                kodi.home().setProperty("lm.panel.row", choice)
                kodi.home().setProperty("lm.panel.back", sheet)
                break
    elif action[0] in ("sleep", "sleep_extend"):
        held_back = prompt.held_back()
        sleep_timer(action[1] if action[0] == "sleep" else (sleep_left() or 0) + panel.EXTEND_MINUTES)
        next_episode.decide()
        if held_back:
            prompt.near_end_again()
    elif action[0] == "sleep_video":
        with video_sleep.lock:
            sleep_timer(0)
            token = video_sleep.arm()
        if token:
            if prompt.get("") == "next":
                prompt.withdraw()
            next_episode.decide()
            video_sleep.watch(token)
    elif action[0] == "speed":
        steps = panel.tempo_steps(tempo(), action[1])
        for _ in range(abs(steps)):
            xbmc.executebuiltin(f"PlayerControl({'TempoUp' if steps > 0 else 'TempoDown'})")


def fit(_=""):
    place = kodi.home()
    current = place.getProperty("lm.fit")
    following = FIT_CYCLE[(FIT_CYCLE.index(current) + 1) % len(FIT_CYCLE)] if current in FIT_CYCLE else FIT_CYCLE[1]
    kodi.call("Player.SetViewMode", {"viewmode": FIT_VIEW_MODES[following]})
    place.setProperty("lm.fit", following)


def film_started(_=""):
    path = xbmc.getInfoLabel("Player.FilenameAndPath")
    up_next.started()
    prompt.follows.clear()
    prompt.put(".cancelled", "")
    prompt.put(".stopped", "")
    prompt.put(".skipped", "")
    mode = kodi.call("Player.GetViewMode", {}).get("viewmode")
    kept = [name for name, view in FIT_VIEW_MODES.items() if view == mode]
    if kept:
        kodi.home().setProperty("lm.fit", kept[0])
    else:
        kodi.home().clearProperty("lm.fit")
    restart = xbmc.getCondVisibility("Skin.HasSetting(shuffle_from_start)") and shuffled_video()
    rewind = int(xbmc.getInfoLabel("Skin.String(resume_rewind)") or 0)
    if not restart and rewind <= 0:
        return
    position = lambda: int(xbmc.getInfoLabel("Player.Time(secs)") or 0)
    kodi.wait_for(lambda: position() > 0, TIME_STEPS)
    seconds = position()
    if restart and seconds <= playback.FIRST_S:
        return
    target = 0 if restart else playback.rewound(seconds, rewind)
    if target is not None and path == xbmc.getInfoLabel("Player.FilenameAndPath"):
        kodi.call("Player.Seek", {"playerid": xbmc_player(), "value": {"time": {"hours": target // 3600, "minutes": target // 60 % 60, "seconds": target % 60, "milliseconds": 0}}})


def shuffled_video():
    player = xbmc_player()
    state = kodi.call("Player.GetProperties", {"playerid": player, "properties": ["playlistid", "position", "shuffled"]})
    position = state.get("position", -1)
    if state.get("playlistid") != 1 or not state.get("shuffled") or position < 0:
        return False
    current = kodi.call("Player.GetItem", {"playerid": player, "properties": ["file"]}).get("item", {}).get("file")
    queue = kodi.call("Playlist.GetItems", {"playlistid": 1, "properties": ["file"], "limits": {"start": position, "end": position + 1}})
    # Kodi also creates a one-item playlist for an ordinary PlayMedia call and may retain shuffle.
    if queue.get("limits", {}).get("total", 0) <= 1:
        return False
    queued = queue.get("items", [])
    return bool(current and queued and queued[0].get("file") == current)


def xbmc_player():
    for player in kodi.call("Player.GetActivePlayers", {}) or []:
        if player["type"] == "video":
            return player["playerid"]
    return 1


def language(code):
    return (xbmc.convertLanguage(code, xbmc.ENGLISH_NAME) or code) if code else ""


def panel_rows(kind):
    say = panel.texts(kodi.spoken())
    if kind == "settings":
        left = sleep_left()
        sleep_detail = say["sleep_video"] if video_sleep.active() else panel.left_text(left, kodi.spoken(), say) if left else ""
        stream = kodi.call("Player.GetProperties", {"playerid": xbmc_player(), "properties": ["currentaudiostream"]}).get("currentaudiostream", {})
        return panel.settings_rows(tempo(), say, xbmc.getCondVisibility("Player.TempoEnabled"),
                                   xbmc.getCondVisibility("Skin.HasSetting(playback_info)"),
                                   prompt.plays_on(),
                                   prompt.in_playlist(),
                                   sleep_detail, panel.sound_line(stream, say))
    if kind == "speed":
        return panel.speed_rows(tempo(), say)
    if kind == "sleep":
        left = sleep_left()
        running = kodi.home().getProperty("lm.sleep.minutes")
        return panel.sleep_rows(int(area_settings.skin_string("sleep_minutes") or 30), kodi.spoken(), left,
                                video_sleep.active(), int(running) if left and running.isdigit() else None)
    if kind == "queue":
        items = kodi.call("Playlist.GetItems", {"playlistid": 1, "properties": ["title", "showtitle", "season", "episode", "year"]}).get("items", [])
        return panel.queue_rows(items, int(xbmc.getInfoLabel("Playlist.Position(video)") or 1) - 1, say, kodi.spoken())
    state = kodi.call("Player.GetProperties", {"playerid": xbmc_player(), "properties": [
        "audiostreams", "currentaudiostream", "subtitles", "currentsubtitle", "subtitleenabled"]})
    if kind == "audio":
        return panel.audio_rows(state.get("audiostreams", []), state.get("currentaudiostream", {}).get("index"), language, say,
                                panel.delay_detail(xbmc.getInfoLabel("Player.AudioDelay"), kodi.spoken()))
    return panel.subtitle_rows(state.get("subtitles", []), state.get("currentsubtitle", {}).get("index"),
                               state.get("subtitleenabled", False), language, say,
                               panel.delay_detail(xbmc.getInfoLabel("Player.SubtitleDelay"), kodi.spoken()))


PAGES = {}
COMMANDS = {"film_started": film_started, "fit": fit, "previous": previous, "panel": open_panel, "choose": choose, "chapter": prompt.chapter, "near_end": prompt.near_end, "prompt": prompt.press, "prompt_away": prompt.film_gone, "prompt_dismiss": prompt.dismiss,
            "next_ahead": next_episode.decide, "film_over": next_episode.film_over, "ended": next_episode.ended, "next_play": next_episode.play, "next_show": next_episode.open_show, "next_home": next_episode.open_home}
