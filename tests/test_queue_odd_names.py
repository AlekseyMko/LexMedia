"""The queue is kept for the next start without the addresses that can hold a password. A file name on a share is none, whatever is in it."""
import pytest

from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401
from test_kodi_skin_music_resume import playing  # noqa: F401
from test_listening_bar import heard, restart, shown, stop  # noqa: F401

SECRET = "https://nas/song.mp3?token=secret"
JAZZ = "/fixtures/Music/Jazz/"


@pytest.mark.parametrize("name", ["Part #1.mp3", "Who?.mp3", "One|Two.mp3", "a@b.mp3", "50%23.mp3", "[Live].mp3"])
@pytest.mark.parametrize("root", ["/music/", "smb://nas/music/", "nfs://nas/music/", "sftp://nas/music/"])
def test_a_file_name_on_a_disk_or_a_share_is_kept(heard, root, name):  # noqa: F811
    area, player = heard
    assert area.music.session_safe(root + name)
    player.files[3] = root + name
    area.keep()
    assert saved(area) == (player.files, 12, 73)


@pytest.mark.parametrize("address", [
    SECRET, "https://nas/song.mp3#secret", "https://nas/song.mp3|Authorization=secret", "http://nas/song.mp3%3Ftoken=secret", "dav://nas/song.mp3?token=secret",
    "plugin://plugin.audio.sample/?token=secret", "smb://user:secret@nas/song.mp3", "smb://user%3Asecret%40nas/song.mp3", "nfs://user:secret@nas/song.mp3",
    "stack://https%3A%2F%2Fuser%3Asecret%40nas/song.mp3"])
@pytest.mark.parametrize("place", [0, 11, 13, 119])
def test_an_address_that_can_hold_a_password_is_left_out_alone(heard, address, place):  # noqa: F811
    area, player = heard
    player.files[place] = address
    area.keep()
    assert saved(area) == (player.files[:place] + player.files[place + 1:], 11 if place < 12 else 12, 73)
    assert "secret" not in area.session_file().read_text() + area.last_file().read_text()
    assert shown(player)["title"] == "Night Train"


@pytest.mark.parametrize("left_out", [(0,), (5, 6, 7), (0, 11, 13)])
def test_the_song_waits_at_its_own_place(heard, monkeypatch, left_out):  # noqa: F811
    """Until the next start all songs are in Kodi's queue, after it only those that were kept."""
    area, player = heard
    song = player.files[12]
    for place in left_out:
        player.files[place] = SECRET
    stop(area, player)
    assert player.getProperty("lm.queue.at") == "12"
    restart(area, player, monkeypatch)
    at = int(player.getProperty("lm.queue.at"))
    assert player.files[at] == song and SECRET not in player.files
    assert shown(player)["time"] == "1:13"


def test_the_numbers_of_the_library_stay_with_their_songs(heard, monkeypatch):  # noqa: F811
    area, player = heard
    player.files[3] = SECRET
    call = area.kodi.call

    def numbered(method, params):
        found = call(method, params)
        if method == "Playlist.GetItems":
            start = params.get("limits", {}).get("start", 0)
            return {"items": [{**item, "id": 1000 + start + at} for at, item in enumerate(found["items"])]}
        return found

    monkeypatch.setattr(area.kodi, "call", numbered)
    area.keep()
    kept = area.read_session()
    assert dict(zip(kept.files, kept.numbers)) == {file: 1000 + at for at, file in enumerate(player.files) if file != SECRET}


@pytest.mark.parametrize("place, following", [(12, 13), (119, 118)])
def test_the_next_song_is_kept_while_one_plays_that_is_not(heard, place, following):  # noqa: F811
    """After the last one comes none, so the one before it."""
    area, player = heard
    player.at, player.files[place] = place, SECRET
    area.keep()
    files, at, seconds = saved(area)
    assert files == player.files[:place] + player.files[place + 1:]
    assert (files[at], seconds) == (f"{JAZZ}{following:03}.flac", 0)
    assert "secret" not in area.session_file().read_text() + area.last_file().read_text()


def test_a_queue_of_nothing_else_is_forgotten(heard):  # noqa: F811
    area, player = heard
    player.files[:], player.at = [SECRET, SECRET], 0
    area.keep()
    assert not area.session_file().exists() and not area.last_file().exists() and not player.getProperty("lm.last")


def test_a_kept_queue_of_an_older_version_loses_only_such_addresses(heard, monkeypatch):  # noqa: F811
    area, player = heard
    stop(area, player)
    files = [f"{JAZZ}{n:03}.flac" for n in range(20)]
    area.session_file().write_text(area.playback.session(area.playback.Kept([SECRET, *files], 13, 73)))
    restart(area, player, monkeypatch)
    assert player.files == files and player.getProperty("lm.queue.at") == "12"
    assert "secret" not in area.session_file().read_text()
