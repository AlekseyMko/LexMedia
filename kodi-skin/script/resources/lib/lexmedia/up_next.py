"""The next episode as the entry behind this one in Kodi's list of videos: Kodi goes on to it by itself after the last picture.

Every film that plays is an entry of that list, alone in it unless the user plays a playlist. The music has a list of its own.
Kodi looks for the next entry only when a film is over, so it may be put in late and taken out again until then.
"""
import threading

from . import kodi

VIDEOS = {"playlistid": 1}
WAITING = "lm.next.waiting"
lock = threading.RLock()


def waiting():
    """The id of the episode that was put in, as a text; it stays until that episode or another film has started."""
    return kodi.home().getProperty(WAITING)


def places():
    """Where it stands in the list, None when it is not there, where the film that plays stands, and how long the list is."""
    items = kodi.call("Playlist.GetItems", VIDEOS).get("items", [])
    place = next((at for at, item in enumerate(items) if item.get("type") == "episode" and str(item.get("id")) == waiting()), None)
    return place, kodi.call("Player.GetProperties", {"playerid": 1, "properties": ["position"]}).get("position", -1), len(items)


def put_in(episode):
    with lock:
        if waiting() != str(episode):
            take_out()
            kodi.home().setProperty(WAITING, str(episode))
            kodi.call("Playlist.Add", {**VIDEOS, "item": {"episodeid": int(episode)}})


def take_out():
    """Not once it plays: then started() tidies up."""
    with lock:
        if not waiting():
            return
        place, playing, _ = places()
        if place == playing:
            return
        if place is not None:
            kodi.call("Playlist.Remove", {**VIDEOS, "position": place})
        kodi.home().clearProperty(WAITING)


def go(episode):
    with lock:
        put_in(episode)
        place, _, _ = places()
        if place is not None:
            kodi.call("Player.GoTo", {"playerid": 1, "to": place})


def started():
    """A film has started. When it is the one that waited, the one before it leaves the list, and it stands alone again like any film.

    A list that is not the two films put together here belongs to the user."""
    with lock:
        if not waiting():
            return
        place, playing, length = places()
        ours = (place, length) == (1, 2)
        if ours and playing == 0:  # the skin tells the start of the same film again
            return
        if ours and playing == 1:
            kodi.call("Playlist.Remove", {**VIDEOS, "position": 0})
        kodi.home().clearProperty(WAITING)
