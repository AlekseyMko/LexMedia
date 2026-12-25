"""The row of new albums on Home: the same albums in the same order as in the whole library, without holding the whole library."""
import random
import re
import weakref

import pytest

from test_kodi_skin_queue_edits import music_area
from test_library_music_folders import SOURCES, configured

COUNT = 20


class Song(dict):
    """A song as Kodi answers it, counted while anything still holds it."""
    alive = weakref.WeakSet()
    most = 0

    __hash__ = object.__hash__

    def __init__(self, *args):
        super().__init__(*args)
        Song.alive.add(self)
        Song.most = max(Song.most, len(Song.alive))


def like(pattern, text):
    """SQLite's LIKE: % and _ stand for other letters, a-z are the same as A-Z."""
    parts = [{"%": ".*", "_": "."}.get(letter, re.escape(letter)) for letter in pattern]
    return re.fullmatch("".join(parts), text, re.ASCII | re.IGNORECASE | re.DOTALL) is not None


def folder(song):
    """Kodi cuts an address at its last slash, even one in the options. The add-on of a media server may cut before them, here every other song."""
    file = song["file"].partition("?")[0] if "://" in song["file"] and song["songid"] % 2 else song["file"]
    return file.rpartition("/")[0] + "/"


def matches(rule, song):
    """Kodi's rules for songs. Empty texts in a list are left out."""
    if "or" in rule:
        return any(matches(part, song) for part in rule["or"])
    if "albumid" in rule:
        return song["albumid"] == rule["albumid"]
    text = {"path": folder(song), "album": song["album"]}[rule["field"]]
    values = [rule["value"]] if isinstance(rule["value"], str) else [value for value in rule["value"] if value] or [""]
    return any(like(value + {"is": "", "startswith": "%"}[rule["operator"]], text) for value in values)


class Library:
    """Kodi 21.3 with these songs: sorted and cut before it answers, only the fields asked for, no song without an artist when its artist is
    asked, and no album without a linked artist when the albums' artists are asked."""

    def __init__(self, songs, unlinked=()):
        self.songs, self.unlinked, self.asked = songs, unlinked, []

    def call(self, method, params):
        self.asked.append((method, params))
        if method == "Files.GetSources":
            return {"sources": [{"file": source} for source in SOURCES]}
        return {"AudioLibrary.GetSongs": self.song_page, "AudioLibrary.GetAlbums": self.album_list}[method](params)

    def song_page(self, params):
        found = sorted(self.songs, key=lambda song: song["songid"])
        if "filter" in params:
            found = [song for song in found if matches(params["filter"], song)]
        if "sort" in params:
            assert params["sort"] == {"method": "dateadded", "order": "descending"}
            found.sort(key=lambda song: (song["dateadded"], song["songid"]), reverse=True)
        limits = params.get("limits", {"start": 0, "end": len(found)})
        start, end = limits["start"], min(limits["end"], len(found))
        kept = {"songid", *params["properties"]}
        return {"songs": [Song({name: value for name, value in song.items() if name in kept}) for song in found[start:end]
                          if song["artist"] or "artist" not in kept], "limits": {"start": start, "end": end, "total": len(found)}}

    def album_list(self, params):
        names = {song["albumid"]: song["album"] for song in self.songs if "filter" not in params or matches(params["filter"], song)}
        if params["properties"] == ["artist"]:
            return {"albums": [{"albumid": number, "artist": [f"Linked {number}"]} for number in names if number not in self.unlinked]}
        return {"albums": [{"albumid": number, "displayartist": f"Shown {number}", "thumbnail": f"album{number}.jpg" if number % 3 else ""} for number in names]}

    def songs_answered(self):
        """How many songs Kodi was asked for at most, by question about the whole library."""
        return [params["limits"]["end"] - params["limits"]["start"] for method, params in self.asked
                if method == "AudioLibrary.GetSongs" and "limits" in params and "albumid" not in params.get("filter", {})]


def track(number, album, date, file="", name=None, artist="Band"):
    return {"songid": number, "albumid": album, "album": f"Album {album:03}" if name is None else name, "dateadded": date, "artist": [artist] if artist else [],
            "file": file or f"/music/{album:03}/{number:05}.mp3", "title": f"Song {number}", "thumbnail": f"song{number}.jpg" if number % 2 else ""}


def day(number):
    return f"2026-{number // 28 + 1:02}-{number % 28 + 1:02} 10:00:00"


@pytest.fixture
def home(music_area, monkeypatch):
    area, _ = music_area

    def put(songs, selections=None, **more):
        kodi = Library(songs, **more)
        configured(area, monkeypatch, selections or {})
        monkeypatch.setattr(area.kodi, "call", kodi.call)
        monkeypatch.setattr(area, "own_pictures", lambda songids: {songid: f"song{songid}.jpg" for songid in songids if songid % 2})
        kodi.area = area
        return kodi

    return put


def names(cards):
    return [card["label"] for card in cards]


def every_song(area, options, **more):
    """The songs of a list, worked out from all songs and all albums of the library."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(area, "FEW_ALBUMS", -1)
        return area.tagged_songs(options, **more)


def expected(area, count):
    """The cards worked out from every song of the library, the first one of each file."""
    first = {}
    for song in every_song(area, {"group": "albums"}, pictures=False):
        first.setdefault(song["file"], song)
    entries = area.tag_music.entries(list(first.values()), "albums")
    entries.sort(key=lambda row: max(song["dateadded"] for song in row[2]), reverse=True)
    shown = entries[:count]
    pictures = area.album_pictures({key: tracks[0]["thumbnail"] for key, _, tracks in shown})
    return [{"label": name, "subtitle": ", ".join(tracks[0]["albumartist"]), "thumb": pictures[key], "dbid": key, "path": area.tag_music.address("tracks", albums=key, title=name)}
            for key, name, tracks in shown]


def test_a_large_library_is_asked_only_for_its_newest_songs(home):
    kodi = home([track(n, n // 10, day(n // 10)) for n in range(3000)])
    cards = kodi.area.newest(COUNT)
    assert names(cards) == [f"Album {n:03}" for n in range(299, 279, -1)]
    assert kodi.songs_answered() == [kodi.area.NEWEST_SONGS]
    albums = [params for method, params in kodi.asked if method == "AudioLibrary.GetAlbums"]
    assert albums and all(len(params["filter"]["or"]) == COUNT for params in albums)


def test_all_songs_of_one_date_are_read_in_parts_and_not_kept(home, monkeypatch):
    kodi = home([track(n, n // 10 + 1, day(1)) for n in range(6000)])
    monkeypatch.setattr(kodi.area.tag_music, "BLOCK", 500)
    monkeypatch.setattr(kodi.area, "NEWEST_SONGS", 100)
    monkeypatch.setattr(Song, "most", 0)
    assert names(kodi.area.newest(COUNT)) == [f"Album {n:03}" for n in range(1, COUNT + 1)]
    assert Song.most <= 1100


def test_newest_songs_of_a_source_left_out_do_not_empty_the_row(home, monkeypatch):
    songs = [track(n, n // 10, day(n // 10)) for n in range(1000)]
    songs += [track(n, n // 10, day(200), f"/audiobooks/{n}.mp3") for n in range(1000, 1600)]
    kodi = home(songs, {"music": ("/music/",)})
    monkeypatch.setattr(kodi.area, "NEWEST_SONGS", 300)
    assert names(kodi.area.newest(3)) == ["Album 099", "Album 098", "Album 097"]


def test_an_album_partly_left_out_has_the_date_of_its_songs_inside(home, monkeypatch):
    songs = [track(1, 1, day(1)), track(2, 1, day(9), "/audiobooks/new.mp3"), track(3, 2, day(5)), track(4, 3, day(3)), track(5, 4, day(2))]
    kodi = home(songs, {"music": ("/music/",)})
    for size in (1, 2, 3, 4, 5, 100):
        monkeypatch.setattr(kodi.area, "NEWEST_SONGS", size)
        assert names(kodi.area.newest(3)) == ["Album 002", "Album 003", "Album 004"]
        assert names(kodi.area.newest(COUNT)) == ["Album 002", "Album 003", "Album 004", "Album 001"]


def test_hidden_folders_and_songs_without_an_artist_give_no_album(home):
    songs = [track(1, 1, day(1)), track(2, 2, day(9), "/music/.trash/a.mp3"), track(3, 3, day(8), artist=""), track(4, 4, day(7), name="")]
    assert names(home(songs).area.newest(COUNT)) == ["Album 001"]


def test_albums_of_the_same_moment_are_in_the_order_of_their_names(home, monkeypatch):
    songs = [track(n, n, day(5), name=name) for n, name in enumerate(("delta", "Bravo", "alpha", "Charlie", "bravo"), 1)] + [track(9, 9, day(4), name="A")]
    kodi = home(songs)
    for size in (1, 2, 5, 6, 100):
        monkeypatch.setattr(kodi.area, "NEWEST_SONGS", size)
        assert names(kodi.area.newest(3)) == ["alpha", "Bravo", "bravo"]


def test_a_file_listed_under_several_albums_gives_the_first_of_them(home, monkeypatch):
    songs = [track(n, n, day(9), f"/music/image{n % 2}.flac") for n in range(1, 7)] + [track(n, n, day(1)) for n in (50, 51)]
    kodi = home(songs)
    for size in (1, 4, 6, 7, 100):
        monkeypatch.setattr(kodi.area, "NEWEST_SONGS", size)
        assert names(kodi.area.newest(3)) == ["Album 001", "Album 002", "Album 050"]


def test_a_failed_question_gives_no_row(home, monkeypatch):
    kodi = home([track(1, 1, day(1))])
    monkeypatch.setattr(kodi.area.kodi, "call", lambda method, params: {})
    assert kodi.area.newest(COUNT) == []


def test_an_empty_library_has_no_row(home):
    assert home([]).area.newest(COUNT) == []


@pytest.mark.parametrize("seed", range(150))
def test_the_row_is_the_one_of_the_whole_library(home, monkeypatch, seed):
    """Mixed libraries: few or many dates, sources left out, hidden folders, a media server, albums in several places, the same names twice,
    no name and no artist."""
    chance = random.Random(seed)
    dates, albums = chance.choice((1, 3, 40, 300)), chance.choice((3, 15, 60))
    places = ("/music/{}/{}.mp3", "/music/{}/.hidden/{}.mp3", "/audiobooks/{}/{}.mp3", "http://server/{}/{}", "/audiobooks/kept/{}/{}.mp3")
    home_of = {album: chance.sample(places, chance.choice((1, 1, 2, 3))) for album in range(1, albums + 1)}
    called = {album: chance.choice((f"Album {album}", f"album {album % 5}", "Same", "")) for album in home_of}
    songs = []
    for number in range(1, chance.choice((5, 80, 400))):
        album = chance.randint(1, albums)
        songs.append(track(number, album, day(chance.randrange(dates)), chance.choice(home_of[album]).format(chance.randrange(9), number), called[album],
                           chance.choice(("Band", "Band", "Band", ""))))
    selections = chance.choice(({}, {"music": ("/music/",)}, {"music": SOURCES}, {"music": ("/music/", "/audiobooks/kept/")}))
    kodi = home(songs, selections, unlinked={album for album in home_of if album % 4 == 0})
    monkeypatch.setattr(kodi.area, "NEWEST_SONGS", chance.choice((1, 7, 50, 1000)))
    monkeypatch.setattr(kodi.area.tag_music, "BLOCK", chance.choice((3, 50, 5000)))
    for count in (1, 5, COUNT):
        assert kodi.area.newest(count) == expected(kodi.area, count)


@pytest.mark.parametrize("seed", range(50))
def test_files_listed_under_several_albums_do_not_change_the_albums(home, monkeypatch, seed):
    """The pictures may differ: a file belongs to its first album, which can be just outside the row."""
    chance = random.Random(seed)
    songs = []
    for number in range(1, 200):
        album = chance.randint(1, 40)
        shared = chance.choice(songs) if songs and chance.random() < .4 else {}
        songs.append(track(number, album, shared.get("dateadded") or day(chance.randrange(30)), shared.get("file", "")))
    kodi = home(songs)
    monkeypatch.setattr(kodi.area, "NEWEST_SONGS", chance.choice((1, 20, 60, 1000)))
    for count in (1, 5, COUNT):
        cards, wanted = kodi.area.newest(count), expected(kodi.area, count)
        assert [{**card, "thumb": ""} for card in cards] == [{**card, "thumb": ""} for card in wanted]
