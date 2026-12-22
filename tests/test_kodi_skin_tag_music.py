import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import music, tag_music


def make_song(path, title, albumid=1, genreid=2, number=1, disc=1, **values):
    return {"file": path, "title": title, "artistid": [3, 4], "artist": ["One", "Two"], "albumid": albumid,
            "album": f"Album {albumid}", "genreid": [genreid], "genre": [f"Genre {genreid}"], "track": number, "disc": disc, **values}


def test_native_music_groups_leave_out_hidden_and_duplicate_songs_but_keep_recordings_and_songs_from_elsewhere():
    songs = [make_song("/fixtures/Music/Albums/a.mp3", "A"), make_song("/fixtures/Music/Albums/a.mp3", "A"),
             make_song("/fixtures/Music/Radio/recording.mp3", "Radio", albumid=9), make_song("/fixtures/Music/.hidden/file.mp3", "Hidden"),
             make_song("/fixtures/Music2/outside.mp3", "Outside"), make_song("/fixtures/Music/Albums/b.mp3", "B", albumid=2, genreid=5),
             make_song("http://server:8096/Audio/1234/stream.flac", "Server", albumid=3)]
    visible = tag_music.scoped_songs(songs, "/fixtures/Music/")
    assert [song["title"] for song in visible] == ["A", "B", "Radio", "Outside", "Server"]
    assert [(key, name, len(group)) for key, name, group in tag_music.entries(visible, "artists")] == [(3, "One", 5), (4, "Two", 5)]
    assert [key for key, _, _ in tag_music.entries(visible, "albums")] == [1, 2, 3, 9]
    assert [key for key, _, _ in tag_music.entries(visible, "genres")] == [2, 5]
    assert tag_music.selected(visible, {"artists": "3", "genres": "2", "albums": "1"}) == [visible[0], visible[3]]


def test_only_dots_below_a_music_folder_hide_a_song():
    roots = ("/home/.media/Music/", "/other/", "/other/.live/", "smb://nas/music/")
    assert not tag_music.hidden("/home/.media/Music/a.mp3", roots)
    assert tag_music.hidden("/home/.media/Music/Album/.trash/a.mp3", roots)
    assert tag_music.hidden("/other/.trash/a.mp3", roots)
    assert not tag_music.hidden("/other/.live/a.mp3", roots)
    assert tag_music.hidden("smb://nas/music/.trash/a.mp3", roots)
    assert not tag_music.hidden("http://server/.cache/a.mp3", roots)


def test_identically_tagged_tracks_in_distinct_files_remain_distinct():
    songs = [make_song("/fixtures/Music/Album/a.mp3", "A"), make_song("/fixtures/Music/Collection/a.mp3", "A")]
    assert tag_music.scoped_songs(songs, "/fixtures/Music/") == songs


def test_tag_routes_preserve_filters_and_titles_and_read_cd_order():
    address = tag_music.address("tracks", artists=3, albums=1, title="Rock & Roll")
    assert address.startswith(tag_music.SONGS)
    assert tag_music.options(address) == {"group": "tracks", "artists": "3", "albums": "1", "title": "Rock & Roll"}
    songs = [make_song("/fixtures/Music/2/a.mp3", "A", disc=2), make_song("/fixtures/Music/1/b.mp3", "B", number=2), make_song("/fixtures/Music/1/c.mp3", "C")]
    assert [song["title"] for song in tag_music.sorted_tracks(songs, "name,asc", album=True)] == ["C", "B", "A"]
    assert [song["title"] for song in tag_music.sorted_tracks(songs, "name,asc")] == ["A", "B", "C"]


def test_only_the_needed_slow_native_relationship_fields_are_requested():
    assert "artistid" in tag_music.fields({"group": "artists"})
    assert "artistid" not in tag_music.fields({"group": "tracks"})
    assert "genreid" not in tag_music.fields({"group": "artists"})
    assert "genreid" in tag_music.fields({"group": "tracks", "genres": "2"})


def test_grouping_sheet_marks_active_group_and_keeps_playlists_separate():
    groups = [("folders", "Папки"), ("artists", "Исполнители"), ("tracks", "Треки")]
    _, rows = music.sheet("tab", music.texts("ru"), tab="artists", groups=groups)
    assert [row["choice"] for row in rows] == ["tab:folders", "tab:artists", "tab:tracks", "tab:playlists"]
    assert [row["label"] for row in rows if row["chosen"]] == ["Исполнители"]


def test_songs_take_album_artist_from_their_album_and_keep_their_own_picture():
    assert "albumartist" not in tag_music.fields({"group": "artists", "genres": "2"})
    albums = {1: {"albumid": 1, "artist": ["Band"], "thumbnail": "cover.jpg"}}
    songs = tag_music.with_albums([make_song("/a.mp3", "A"), make_song("/c.mp3", "C", thumbnail="own.jpg"), make_song("/b.mp3", "B", albumid=9)], albums)
    assert [(song["albumartist"], song["thumbnail"]) for song in songs] == [(["Band"], "cover.jpg"), (["Band"], "own.jpg"), ([], "")]


def test_albums_without_linked_artists_keep_their_picture_and_shown_artist():
    albums = tag_music.album_index([{"albumid": 1, "thumbnail": "a.jpg", "displayartist": "A / B"}, {"albumid": 2, "thumbnail": "b.jpg", "displayartist": "Solo"},
                                    {"albumid": 3, "thumbnail": "", "displayartist": ""}], [{"albumid": 1, "artist": ["A", "B"]}])
    assert {number: (album["artist"], album["thumbnail"]) for number, album in albums.items()} == {1: (["A", "B"], "a.jpg"), 2: (["Solo"], "b.jpg"), 3: ([], "")}


def test_pages_keep_the_order_and_end_with_the_last_one():
    rows = list(range(1201))
    assert tag_music.paged(rows, 1) == (rows[:500], 1, True)
    assert tag_music.paged(rows, 3) == (rows[1000:], 3, False)
    assert tag_music.paged(rows, 7) == (rows[1000:], 3, False)
    assert tag_music.paged([], 2) == ([], 1, False)


def test_lists_are_told_apart_by_their_filters():
    artists, albums = {"group": "artists"}, {"group": "albums", "artists": "6", "title": "One"}
    songs = {"group": "tracks", "artists": "6", "albums": "7", "title": "Album"}
    assert tag_music.opened_from(albums, artists) and tag_music.opened_from(songs, albums) and tag_music.opened_from(songs, artists)
    assert not tag_music.opened_from(artists, albums) and not tag_music.opened_from({"group": "genres"}, artists)
    assert not tag_music.opened_from({}, artists) and not tag_music.opened_from({"group": "albums", "artists": "8"}, albums)
    assert tag_music.list_key(albums) == tag_music.list_key(dict(reversed(albums.items()))) != tag_music.list_key(artists)


def test_a_page_asks_only_for_the_pictures_it_needs():
    asked = []
    own = {1: "", 2: "own2.jpg", 3: "", 4: "", 5: "own5.jpg"}

    def pictures(songids):
        asked.append(songids)
        return {songid: own[songid] for songid in songids}

    groups = [[{"songid": 1, "thumbnail": "album1.jpg"}], [{"songid": 3, "thumbnail": ""}, {"songid": 2, "thumbnail": ""}],
              [{"songid": 4, "thumbnail": ""}, {"songid": 5, "thumbnail": ""}], [{"songid": 3, "thumbnail": ""}]]
    assert tag_music.covers(groups, pictures, None, None) == ["album1.jpg", "own2.jpg", "own5.jpg", ""]
    assert asked == [[1, 3, 4, 3], [2, 5]]


def picture_calls(groups, own, blocks=(), size=0):
    """The covers, how many songs were asked singly each time, and how many blocks of the library were read."""
    asked, read = [], []

    def library():
        for block in blocks:
            read.append(block)
            yield block

    found = tag_music.covers(groups, lambda songids: asked.append(len(songids)) or {songid: own.get(songid, "") for songid in songids}, library, lambda: size)
    return found, asked, len(read)


def songs_without_pictures(count, first=1):
    return [{"songid": number, "thumbnail": ""} for number in range(first, first + count)]


def test_a_few_other_songs_are_asked_at_once_for_a_picture():
    groups = [songs_without_pictures(12), songs_without_pictures(9, first=8)]
    assert picture_calls(groups, {11: "own11.jpg", 12: "own12.jpg"}, size=1000) == (["own11.jpg", "own11.jpg"], [2, 2, 14], 0)


@pytest.mark.parametrize("size, asked, read", [(150000, [1, 1, 598], 0), (5980, [1, 1, 598], 0), (5979, [1, 1], 2), (600, [1, 1], 2)])
def test_one_genre_without_artwork_does_not_read_a_library_of_many_more_songs(size, asked, read):
    """598 songs are left after the first two rounds, up to a tenth of the library is asked singly."""
    assert picture_calls([songs_without_pictures(600)], {}, [{}] * 2, size) == ([""], asked, read)


def test_an_album_picture_further_down_is_taken_without_asking():
    groups = [[*songs_without_pictures(5000), {"songid": 9000, "thumbnail": "album.jpg"}]]
    assert picture_calls(groups, {}) == (["album.jpg"], [1, 1], 0)


def test_many_songs_without_pictures_are_read_from_the_library_once():
    groups = [songs_without_pictures(4000), songs_without_pictures(4000, first=5001)]
    blocks = [{}, {3000: "own3000.jpg", 2999: "own2999.jpg"}, {6000: "own6000.jpg"}, {7000: "own7000.jpg"}]
    assert picture_calls(groups, {}, blocks) == (["own2999.jpg", "own6000.jpg"], [2, 2], 3)
    assert picture_calls(groups, {}, [{}] * 4) == (["", ""], [2, 2], 4)


def test_many_calls_go_to_kodi_in_batches(monkeypatch):
    import importlib
    import json
    from types import ModuleType, SimpleNamespace
    sent = []

    def execute(text):
        batch = json.loads(text)
        sent.append(len(batch))
        return json.dumps([{"id": call["id"], "result": {"songdetails": {"thumbnail": f"{call['params']['songid']}.jpg"}}} for call in reversed(batch)])

    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(executeJSONRPC=execute))
    for name in ("xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    monkeypatch.delitem(sys.modules, "lexmedia.kodi", raising=False)
    kodi = importlib.import_module("lexmedia.kodi")
    found = kodi.call_each("AudioLibrary.GetSongDetails", [{"songid": n} for n in range(120)])
    assert sent == [50, 50, 20]
    assert [answer["songdetails"]["thumbnail"] for answer in found] == [f"{n}.jpg" for n in range(120)]
    monkeypatch.delitem(sys.modules, "lexmedia.kodi")


def test_timers_spell_out_their_conditions():
    """Kodi reads timers without the skin's expressions, so $EXP[...] there is a parse error and the condition never holds."""
    timers = Path(__file__).resolve().parents[1].glob("kodi-skin/src/areas/*/timers.xml")
    assert [timer.parent.name for timer in timers if "$EXP[" in timer.read_text(encoding="utf-8")] == []
