"""The next episode as the entry behind this one in Kodi's list of videos: Kodi goes on to it by itself after the last picture.

Every film that plays is an entry of that list, alone in it unless the user plays a playlist. The music has a list of its own.
Kodi looks for the next entry only when a film is over, so it may be put in late and taken out again until then.
Other clients change the list too, and the same episode may be theirs. So the entry put in here carries a mark, which stays with it wherever it moves.
"""
import threading

import xbmc

from . import kodi

VIDEOS = {"playlistid": 1}
WAITING = "lm.next.waiting"
MARK = "lexmedia.next"
lock = threading.RLock()


def waiting():
    """The id of the episode that was put in, as a text; it stays until that episode or another film has started."""
    return kodi.home().getProperty(WAITING)


def videos():
    """The id of each episode in the list as a text, None for any other entry, and where the film that plays stands."""
    items = kodi.call("Playlist.GetItems", VIDEOS).get("items", [])
    return ([str(item.get("id")) if item.get("type") == "episode" else None for item in items],
            kodi.call("Player.GetProperties", {"playerid": 1, "properties": ["position"]}).get("position", -1))


def entries():
    """The list itself, for the marks: Kodi tells them to nobody else."""
    return xbmc.PlayList(xbmc.PLAYLIST_VIDEO)


def places():
    """Where the entry put in here stands in the list, None when it is not there, where the film that plays stands, and how long the list is."""
    listed, playing = videos()
    place = next((at for at, ident in enumerate(listed) if ident == waiting() and entries()[at].getProperty(MARK)), None)
    return place, playing, len(listed)


def over():
    """Kodi has come to the end of the list and goes on to nothing."""
    return not xbmc.getInfoLabel("Playlist.Position(video)")


def alone():
    """Nothing stands in the list but a film and the episode put in behind it."""
    with lock:
        place, _, length = places()
    return place is not None and length == 2


def put_in(episode):
    """Once: whoever takes it out does not want it."""
    with lock:
        if waiting() == str(episode):
            return
        take_out()
        kodi.home().setProperty(WAITING, str(episode))
        listed, playing = videos()
        place = playing + 1 if 0 <= playing < len(listed) else len(listed)
        kodi.call("Playlist.Insert", {**VIDEOS, "position": place, "item": {"episodeid": int(episode)}})
        if videos()[0][place:place + 1] == [str(episode)]:
            entries()[place].setProperty(MARK, "1")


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


def bring(episode):
    """The place right behind the film that plays, where the episode stands now, whatever others have made of the list. One of theirs that stands there will do."""
    with lock:
        listed, playing = videos()
        there = listed[playing + 1:playing + 2] == [str(episode)]
        if not there or places()[0] != playing + 1:
            take_out()
        if there:
            return playing + 1
        put_in(episode)
        return places()[0]


def go(episode):
    with lock:
        place = bring(episode)
        if place is None:
            return
        if over():
            kodi.call("Player.Open", {"item": {**VIDEOS, "position": place}})
        else:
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
