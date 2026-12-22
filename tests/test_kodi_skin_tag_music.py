import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import music, tag_music


def make_song(path, title, albumid=1, genreid=2, number=1, disc=1, **values):
    return {"file": path, "title": title, "artistid": [3, 4], "artist": ["One", "Two"], "albumid": albumid,
            "album": f"Album {albumid}", "genreid": [genreid], "genre": [f"Genre {genreid}"], "track": number, "disc": disc, **values}


def test_native_music_groups_do_not_include_recordings_hidden_external_or_duplicate_songs():
    songs = [make_song("/fixtures/Music/Albums/a.mp3", "A"), make_song("/fixtures/Music/Albums/a.mp3", "A"),
             make_song("/fixtures/Music/Radio/recording.mp3", "Radio", albumid=9), make_song("/fixtures/Music/.hidden/file.mp3", "Hidden"),
             make_song("/fixtures/Music2/outside.mp3", "Outside"), make_song("/fixtures/Music/Albums/b.mp3", "B", albumid=2, genreid=5)]
    visible = tag_music.scoped_songs(songs, "/fixtures/Music/")
    assert [song["title"] for song in visible] == ["A", "B"]
    assert [(key, name, len(group)) for key, name, group in tag_music.entries(visible, "artists")] == [(3, "One", 2), (4, "Two", 2)]
    assert [key for key, _, _ in tag_music.entries(visible, "albums")] == [1, 2]
    assert [key for key, _, _ in tag_music.entries(visible, "genres")] == [2, 5]
    assert tag_music.selected(visible, {"artists": "3", "genres": "2", "albums": "1"}) == [visible[0]]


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
