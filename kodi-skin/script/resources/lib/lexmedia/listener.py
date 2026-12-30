"""The one interpreter of the skin: it sleeps until the skin calls, each call runs in a thread of its own.

A script of its own for every call would bring Kodi 21.3 on Python 3.14 down: interpreters that start and end together crash it.
"""
import json
import threading
import time
import traceback

import xbmc

from . import area_library, area_music, artcache, calls, kodi, library_folders, main, own_keys, profile_marks, video_scan, video_sleep

SKIN = "skin.lexmedia"
STOP_WITHIN_S = 4
HEARS_EVERY_S = 0.015
LISTENING = "lm.listening"
KODI_STARTED = "lm.kodi.started"
# Each means the list of the libraries, the form or the menu as the one before has left it. None may wait for the viewer.
IN_TURN = ("library_shown", "library_move", "in_menu", "menu_move", "out_of_menu", "library_form", "library_open", "library_set", "library_tick",
           "sections_move", "sections_open", "sections_new", "sections_press", "sections_delete", "sections_back")


def guarded(arguments, before=None):
    """before: the call that has to be through first."""
    if before:
        before.join()
    try:
        main.run(arguments)
    except Exception:  # one broken call must not end the others
        xbmc.log(f"script.lexmedia: a call failed: {arguments[0]}\n{traceback.format_exc()}", xbmc.LOGERROR)


class Listener(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.running = []
        self.last_in_turn = None
        self.art = artcache.Schedule()
        self.worker = None

    def onScanStarted(self, library):
        if library == "video":
            video_scan.begun()
        if library == "music":
            area_music.scan_begun()

    def onScanFinished(self, library):
        if library == "video":
            area_library.invalidate_trees()
            self.start(["videos_scanned", video_scan.ended()])
            if art_enabled():
                self.art.request(time.monotonic())
        if library == "music":
            area_music.scan_ended()
            if xbmc.getSkinDir() != SKIN:
                area_music.forget_scans()
        if xbmc.getSkinDir() != SKIN:
            return
        if library == "video":
            self.start(["refresh", "scanned"])
        if library == "music":
            self.start(["music_scanned"])

    def onCleanStarted(self, library):
        if library == "music":
            area_music.clean_begun()

    def onCleanFinished(self, library):
        if library == "music":
            if kodi.home().getProperty(area_music.NEXT_SCAN):  # Kodi scans nothing during a clean, so the next chosen folder has waited
                self.onScanFinished(library)
            else:
                area_music.scan_ended()
        if library == "video":
            area_library.invalidate_trees()
            if not video_scan.KODI["busy"]:  # else it belongs to a scan, whose end comes next
                self.start(["videos_scanned"])
            if xbmc.getSkinDir() == SKIN:
                self.start(["refresh", "scanned"])

    def onNotification(self, sender, method, data):
        if method == "VideoLibrary.OnUpdate":
            area_library.title_told(json.loads(data))
        if method in ("VideoLibrary.OnUpdate", "VideoLibrary.OnRemove"):
            area_library.invalidate_trees(items=method == "VideoLibrary.OnRemove")
        if method in ("Playlist.OnAdd", "Playlist.OnRemove", "Playlist.OnClear") and json.loads(data).get("playlistid") == area_music.QUEUE:
            if method == "Playlist.OnAdd":
                area_music.queue_grew()
            elif method == "Playlist.OnRemove":
                area_music.queue_changed(area_music.CHANGED)
            else:
                area_music.queue_cleared()
        if sender == area_music.MARK:
            if method == "Other.loaded":
                area_music.queue_loaded()
            else:
                area_music.mark_heard(json.loads(data))
        if xbmc.getSkinDir() == SKIN and method in ("Player.OnAVStart", "Player.OnSeek", "Player.OnPause"):
            self.start(["music_keep"])
        if method == "Player.OnAVStart":
            video_sleep.film_runs()
        if xbmc.getSkinDir() == SKIN and method == "Player.OnStop":
            ran_out = json.loads(data).get("end")
            self.start(["film_over", "1" if ran_out else ""])
            if kodi.home().getProperty("lm.queue.at"):
                self.start(["music_wait"])
            if kodi.home().getProperty("lm.queue.tail"):
                kodi.home().clearProperty("lm.queue.tail")
                if ran_out:
                    self.start(["music_park"])
        arguments = calls.arguments(sender, method)
        if arguments is not None:
            self.start(arguments)

    def warm_art(self):
        xbmc.log("script.lexmedia: checking artwork cache", xbmc.LOGINFO)

        def stopped():
            return self.abortRequested() or not art_enabled()

        def wait(seconds):
            return self.waitForAbort(seconds) or not art_enabled()

        try:
            result = artcache.cache(kodi.call, stopped, lambda: artcache.defer(wait, art_busy))
        except RuntimeError:
            xbmc.log("script.lexmedia: artwork library query failed", xbmc.LOGWARNING)
            return
        if result is None:
            xbmc.log("script.lexmedia: artwork cache needs Kodi's local HTTP image service", xbmc.LOGWARNING)
        else:
            xbmc.log(f"script.lexmedia: artwork loaded {result[0]}, failed {result[1]}", xbmc.LOGINFO)

    def start(self, arguments):
        self.running = [thread for thread in self.running if thread.is_alive()]
        if arguments[0] in IN_TURN:
            thread = self.last_in_turn = threading.Thread(target=guarded, args=(arguments, self.last_in_turn))
        else:
            thread = threading.Thread(target=guarded, args=(arguments,))
        self.running.append(thread)
        thread.start()


def art_busy():
    return xbmc.getCondVisibility("Player.HasMedia | Library.IsScanningVideo | !System.IdleTime(30)")


def art_enabled():
    return xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility("Skin.HasSetting(cache_art)")


def serve(stopped=lambda: False):
    """stopped: Kodi told the script to stop before the listener was there to hear it."""
    keys = own_keys.Keys()
    try:
        attend(keys, stopped)
    finally:
        keys.leave()


def attend(keys, stopped):
    from . import area_settings, next_episode, parent_items

    kodi.ask_one_at_a_time()
    profile_marks.forget_another()
    next_episode.forget()
    video_scan.keep([])
    video_sleep.film_runs()
    listener = Listener()
    area_music.scan_of_before()
    if stopped():
        return
    if xbmc.getSkinDir() != SKIN:
        guarded(["sections_first"])
    library_folders.publish(kodi.home().setProperty)
    area_settings.ask_after_queue("libraries")  # after a change of the profile Kodi has yet to load the skin with the settings of the new one
    if not kodi.home().getProperty("lm.filters.loaded"):  # a library that is open already asked for them while nobody listened
        guarded(["filters_back"])
    kodi.home().setProperty(LISTENING, "1")
    started_before = kodi.home().getProperty(KODI_STARTED)
    kodi.home().setProperty(KODI_STARTED, "1")
    if xbmc.getSkinDir() == SKIN:  # another skin may have a list of its own under the same number
        if not started_before:
            listener.start(["ask_profile"])
        listener.start(["refresh"])
        listener.start(["start"])
    keys.settle()
    parent_entry = parent_items.Keeper()
    away, returning = False, True
    check, words = 0, None
    while not listener.waitForAbort(HEARS_EVERY_S):  # Kodi hands the calls over only between two waits, which are 100 ms long by themselves
        now = time.monotonic()
        if now < check:
            continue
        check = now + 1
        keys.settle()
        skin = xbmc.getSkinDir()
        parent_entry.settle(skin)
        if skin != SKIN:
            if not away:
                area_settings.expect_theme_reset()
            away = returning = True
        else:
            if away:
                next_episode.forget()
                area_settings.ask_after_queue("libraries")  # until its load is through Kodi answers with the settings of the skin before
            away = False
            area_library.stamp_tiles()
            before, words = words, area_music.WAITING["words"]
            if before == words and area_music.changed_by_others():
                listener.start(["queue_told"])
            if returning and not area_settings.skin_in_question():
                returning = area_settings.theme_pending().exists()
                if returning:
                    area_settings.ask_after_queue("restore_theme")
            if not returning and keys.to_ask():
                listener.start(["key_offer"])
        if listener.art.due is None:
            continue
        enabled = art_enabled()
        if enabled and art_busy():
            continue
        if listener.worker and listener.worker.is_alive():
            continue
        if listener.art.ready(now, enabled):
            listener.worker = threading.Thread(target=listener.warm_art)
            listener.worker.start()
    kodi.home().clearProperty(LISTENING)
    area_music.end_filling()
    keys.leave()
    if listener.worker:
        listener.worker.join(STOP_WITHIN_S)
    for thread in listener.running:
        thread.join(STOP_WITHIN_S / max(1, len(listener.running)))
