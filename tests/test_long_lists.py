"""Lists longer than a page: nothing is lost on the way, and Play and Shuffle take all of it."""
from types import SimpleNamespace

import pytest

LONG = 1203
PLAYLIST = "special://profile/playlists/video/long.m3u"


def film(number):
    return {"file": f"/films/{number}.mkv", "title": f"Film {number}", "type": "movie", "id": number, "filetype": "file"}


@pytest.fixture
def playlist(area, monkeypatch):
    """The page of a playlist with `area.long` items, as Kodi reads it from its file."""
    module, props = area.module, area.props
    area.long, area.started = LONG, []
    home = SimpleNamespace(getProperty=lambda name: props.get(name[3:], ""), setProperty=lambda name, value: props.__setitem__(name[3:], value))
    monkeypatch.setattr(module.kodi, "home", lambda: home)
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"files": [film(number) for number in range(area.long)]} if params["directory"] == PLAYLIST else {})
    monkeypatch.setattr(module, "once", lambda act: act())
    monkeypatch.setattr(module, "start_playlist", lambda files, music, at=0, shuffled=False: area.started.append((files, at, shuffled)))
    monkeypatch.setattr(module, "PLAYLIST_FILES", ("", []))
    props["pl.file"] = PLAYLIST
    return area


@pytest.mark.parametrize("length", [1, 500, LONG])
def test_play_and_shuffle_take_the_whole_playlist(playlist, length):
    playlist.long = length
    playlist.module.playlist_read_rows()
    whole = [film(number)["file"] for number in range(length)]
    playlist.module.COMMANDS["playlist_play"]()
    playlist.module.COMMANDS["playlist_shuffle"]()
    assert playlist.started == [(whole, 0, False), (whole, 0, True)]


def test_a_playlist_that_was_open_when_the_helper_started_anew_plays_too(playlist):
    playlist.module.COMMANDS["playlist_play"]("3")
    assert playlist.started == [([film(number)["file"] for number in range(LONG)], 3, False)]
