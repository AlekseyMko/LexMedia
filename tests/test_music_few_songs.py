"""Playing a few files and the menu of a folder ask Kodi for their songs, not for the whole library."""
import os
import random

import pytest

from test_home_latest_albums import Song, day, every_song, home, track
from test_kodi_skin_queue_edits import music_area
from test_library_music_folders import SOURCES


@pytest.fixture
def played(home, monkeypatch):
    def put(songs, **more):
        kodi = home(songs, **more)
        monkeypatch.setattr(kodi.area.xbmc, "getCondVisibility", lambda condition: condition == "Library.HasContent(music)")
        return kodi

    return put


def songs_of(albums, per=10):
    return [track(number + 1, number // per + 1, day(number % 200)) for number in range(albums * per)]


def from_everything(songs, files):
    numbers = {os.path.normpath(song["file"]): song["songid"] for song in songs}
    return [{"songid": numbers[os.path.normpath(file)]} if os.path.normpath(file) in numbers else {"file": file} for file in files]


def menu_of(area, monkeypatch, folder):
    monkeypatch.setattr(area, "native_music_files", lambda _: [])  # what the disk has beside the library is asked last
    area.kodi.home().setProperty("lm.menu.kind", "folder")
    area.kodi.home().setProperty("lm.menu.file", folder)
    return area.menu_songs()


def test_the_songs_of_an_album_folder_are_found_without_the_rest(played, monkeypatch):
    songs = songs_of(300)
    kodi = played(songs)
    monkeypatch.setattr(Song, "most", 0)
    files = [song["file"] for song in songs[500:510]] + ["/music/051/not in the library.mp3", "/elsewhere/a.mp3"]
    assert kodi.area.queue_items(files) == [{"songid": number} for number in range(501, 511)] + [{"file": file} for file in files[-2:]]
    assert Song.most <= 10


def test_files_of_many_folders_are_found_in_parts(played, monkeypatch):
    songs = songs_of(300)
    kodi = played(songs)
    monkeypatch.setattr(kodi.area.tag_music, "BLOCK", 100)
    monkeypatch.setattr(Song, "most", 0)
    files = [song["file"] for song in reversed(songs)]
    assert kodi.area.queue_items(files) == [{"songid": number} for number in range(3000, 0, -1)]
    assert Song.most <= 200


def test_no_library_or_no_files_ask_nothing(played, monkeypatch):
    kodi = played(songs_of(1))
    assert kodi.area.queue_items([]) == []
    monkeypatch.setattr(kodi.area.xbmc, "getCondVisibility", lambda condition: False)
    assert kodi.area.queue_items(["/music/001/00001.mp3"]) == [{"file": "/music/001/00001.mp3"}]
    assert kodi.asked == []


@pytest.mark.parametrize("seed", range(60))
def test_the_numbers_are_those_of_the_whole_library(played, monkeypatch, seed):
    """Doubled slashes, addresses with a question, letters in another case, signs Kodi reads as wildcards and one file with several songs."""
    chance = random.Random(seed)
    folders = ["/music/One/", "/music/one/", "/music/100%/", "/music/a_b/", "/music/axb/", "/music/Ünder/", "smb://nas/music/x/", "http://server/Audio/7/", "/music/O'Neil [1]/"]
    names = ["a.mp3", "A.mp3", "b c.flac", "stream?path=/x/y&n=1", "image.flac"]
    songs = [track(number, number, day(1), chance.choice(folders) + chance.choice(names)) for number in range(1, 60)]
    kodi = played(songs)
    monkeypatch.setattr(kodi.area.tag_music, "BLOCK", chance.choice((3, 5000)))
    monkeypatch.setattr(kodi.area, "FEW_FOLDERS", chance.choice((2, 20)))
    files = [chance.choice(folders) + chance.choice(["", "", "", "/"]) + chance.choice(names) for _ in range(chance.choice((1, 3, 30)))]
    assert kodi.area.queue_items(files) == from_everything(songs, files)


def test_the_menu_of_a_folder_reads_only_that_folder_and_its_albums(played, monkeypatch):
    kodi = played(songs_of(300))
    monkeypatch.setattr(Song, "most", 0)
    found = menu_of(kodi.area, monkeypatch, "/music/051/")
    assert [song["songid"] for song in found] == list(range(501, 511))
    assert Song.most <= 10
    assert all("filter" in params for method, params in kodi.asked if method.startswith("AudioLibrary."))


@pytest.mark.parametrize("folder", ["/music/", "/music/One/", "/music/one/", "/music/One/.hidden/", "/music/100%/", "http://server/Audio/", "/audiobooks/", "/none/"])
@pytest.mark.parametrize("selections", [{}, {"music": ("/music/",)}, {"music": SOURCES}])
def test_the_menu_of_a_folder_gives_the_songs_of_the_whole_library(played, monkeypatch, folder, selections):
    folders = ("/music/One/", "/music/one/", "/music/One/.hidden/", "/music/One/CD 2/", "/music/100%/", "/music/1000/", "http://server/Audio/", "/audiobooks/x/")
    songs = [track(n + 1, n % 11 + 1, day(n), f"{folders[n % 8]}{n:03}.mp3", ("", "Same", None)[n % 11 % 3], ("Band", "Band", "")[n % 3]) for n in range(130)]
    kodi = played(songs, selections=selections, unlinked={2, 5})
    area = kodi.area
    wanted = [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")}
              for song in every_song(area, {"group": "tracks"}) if (relative := area.tag_music.source_relative(song["file"], folder))
              and not any(part.startswith(".") for part in relative)]
    assert menu_of(area, monkeypatch, folder) == wanted
    assert folder == "/none/" or wanted or (folder, selections) == ("/audiobooks/", {"music": ("/music/",)}) or "hidden" in folder
