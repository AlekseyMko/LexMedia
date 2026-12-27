import json
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import Row, music_area


def configured(area, monkeypatch, selections, labels=None):
    monkeypatch.setattr(area, "library_folders", SimpleNamespace(selected=lambda name: selections.get(name, ())), raising=False)
    monkeypatch.setattr(area, "label", lambda name: (labels or {}).get(name, ""))


def test_music_and_radio_use_selected_folders(music_area, monkeypatch):
    area, _ = music_area
    selections = {
        "music": ("/music/chosen/", "smb://nas/music/"),
        "radio": ("/recordings/fm/", "smb://nas/radio/"),
    }
    configured(area, monkeypatch, selections, {"Skin.String(music_root)": "/legacy/music", "Skin.String(station_songs)": "/legacy/radio"})
    assert area.music_roots() == selections["music"]
    assert area.station_roots() == selections["radio"]


def test_default_music_and_radio_preserve_kodi_sources_and_radio_subfolders(music_area, monkeypatch):
    area, _ = music_area
    configured(area, monkeypatch, {})

    def call(method, params):
        assert method == "Files.GetSources" and params == {"media": "music"}
        return {"sources": [{"file": "/music-one"}, {"file": "smb://nas/music/"}]}

    monkeypatch.setattr(area.kodi, "call", call)
    assert area.music_roots() == ("/music-one/", "smb://nas/music/")
    assert area.station_roots() == ("/music-one/Radio/", "smb://nas/music/Radio/")


def test_refresh_scans_each_selected_music_folder(music_area, monkeypatch):
    area, _ = music_area
    roots = ("/music/chosen/", "smb://nas/music/")
    path = area.tag_music.address("artists")
    configured(area, monkeypatch, {"music": roots}, {"Container.FolderPath": path})
    scans, builtins = [], []
    scanning = [False]

    def call(method, params):
        assert method == "AudioLibrary.Scan"
        assert not scanning[0]
        scans.append(params)
        scanning[0] = True
        return "OK"

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: scanning[0] if condition == "Library.IsScanningMusic" else condition == "Window.IsActive(music)")
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: builtins.append(command))
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: False))
    area.refresh()
    assert scans == [{"directory": roots[0], "showdialogs": False}]
    scanning[0] = False
    assert area.music_scanned()
    assert scans == [{"directory": root, "showdialogs": False} for root in roots]
    assert builtins == []
    scanning[0] = False
    assert not area.music_scanned() and builtins == ["Container.Refresh"]


def test_refresh_does_not_scan_newly_selected_roots_during_an_existing_scan(music_area, monkeypatch):
    area, _ = music_area
    selections = {"music": ("/first/", "/second/")}
    path = area.tag_music.address("artists")
    configured(area, monkeypatch, selections, {"Container.FolderPath": path})
    calls = []
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)) or "OK")
    area.refresh()
    selections["music"] = ("/first/", "/new/")
    area.music_scanned()
    assert calls == [("AudioLibrary.Scan", {"directory": "/first/", "showdialogs": False})]


SOURCES = ("/music/", "/audiobooks/")


def library(area, monkeypatch, selections, songs):
    """Kodi with two music sources and a library that also holds a media server's songs."""
    configured(area, monkeypatch, selections)

    def call(method, params):
        if method == "Files.GetSources":
            return {"sources": [{"file": source} for source in SOURCES]}
        if method == "AudioLibrary.GetSongs":
            start, end = params["limits"]["start"], min(params["limits"]["end"], len(songs))
            return {"songs": songs[start:end], "limits": {"start": start, "end": end, "total": len(songs)}}
        return {"albums": []}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "own_pictures", lambda songids: {})
    monkeypatch.setattr(area.xbmcgui, "ListItem", Row, raising=False)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda face, text, *rest: ([text], 0), raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back", "tracks": ""})
    monkeypatch.setattr(area.music, "counted", lambda number, words, key: str(number))


def mixed_songs(count):
    """Every third song an audiobook, every third a song of a media server."""
    places = ("/music/{:04}.mp3", "/audiobooks/{:04}.mp3", "http://server/Audio/{:04}")
    return [{"songid": n + 1, "file": places[n % 3].format(n), "title": f"Song {n:04}", "artistid": [n + 1], "artist": [f"Artist {n:04}"]} for n in range(count)]


def every_page(area, build, options):
    """The rows of all pages as "Load more" opens them, and the size of each page."""
    rows, sizes, number, key = [], [], 1, area.tag_music.list_key(options)
    area.label = lambda name: area.tag_music.address(**options) if name == "Container.FolderPath" else ""
    while True:
        area.tell(music_pages=json.dumps({key: number}))
        shown = build(options)
        songs = [row for row in shown if "more" not in row[1].properties]
        rows += songs
        sizes.append(len(songs))
        assert (shown[0][1].label == "Back") == (number > 1)
        if shown[-1][1].label != "Load more":
            return rows, sizes
        number += 1


def test_pages_stay_full_and_complete_when_a_source_is_left_out(music_area, monkeypatch):
    area, _ = music_area
    songs = mixed_songs(30)
    library(area, monkeypatch, {"music": ("/music/",)}, songs)
    monkeypatch.setattr(area.tag_music, "PAGE", 8)
    kept = [song for song in songs if not song["file"].startswith("/audiobooks/")]
    rows, sizes = every_page(area, area.tagged_tracks, {"group": "tracks"})
    assert [row[1].label for row in rows] == [song["title"] for song in kept]
    assert rows[0][1].properties["total"] == "20"
    assert sizes == [8, 8, 4]
    rows, sizes = every_page(area, area.tagged_grid, {"group": "artists"})
    assert [row[1].label for row in rows] == [song["artist"][0] for song in kept]
    assert sizes == [8, 8, 4]


def test_new_albums_on_home_ask_only_for_the_pictures_they_show(music_area, monkeypatch):
    area, _ = music_area
    songs = [{"songid": n, "file": f"/music/{n:02}.mp3", "albumid": n // 2, "album": f"Album {n // 2:02}", "dateadded": f"2026-01-{n // 2 + 1:02}"} for n in range(2, 22)]
    asked, pictures = [], []

    def call(method, params):
        if method == "AudioLibrary.GetSongs" and params["properties"] == ["thumbnail"]:
            pictures.append(params["filter"])
            return {"songs": [{"songid": 18, "thumbnail": ""}, {"songid": 19, "thumbnail": "own19.jpg"}]}
        if method == "AudioLibrary.GetSongs":
            asked.append(params["properties"])
            return {"songs": songs}
        if method == "AudioLibrary.GetAlbums":
            return {} if params["properties"] == ["artist"] else {"albums": [{"albumid": n, "displayartist": f"Band {n}", "thumbnail": f"album{n}.jpg"} for n in range(1, 11) if n != 9]}
        return {"sources": [{"file": "/music/"}]}

    configured(area, monkeypatch, {})
    monkeypatch.setattr(area.kodi, "call", call)
    cards = area.newest(3)
    assert [(card["label"], card["subtitle"], card["thumb"]) for card in cards] == [
        ("Album 10", "Band 10", "album10.jpg"), ("Album 09", "", "own19.jpg"), ("Album 08", "Band 8", "album8.jpg")]
    assert cards[0]["path"] == area.tag_music.address("tracks", albums=10, title="Album 10")
    assert "thumbnail" not in asked[0] and pictures == [{"albumid": 9}]


def test_selecting_the_source_again_brings_its_songs_back(music_area, monkeypatch):
    area, _ = music_area
    songs, selections = mixed_songs(6), {"music": ("/music/",)}
    library(area, monkeypatch, selections, songs)
    assert len(area.tagged_songs({"group": "tracks"})) == 4
    selections["music"] = SOURCES
    assert len(area.tagged_songs({"group": "tracks"})) == 6
    selections.clear()
    assert len(area.tagged_songs({"group": "tracks"})) == 6


@pytest.mark.parametrize("group", ["artists", "albums", "genres"])
def test_a_large_library_without_artwork_needs_few_calls(music_area, monkeypatch, group):
    area, _ = music_area
    own_pictures, calls = area.own_pictures, []
    library(area, monkeypatch, {}, [
        {"songid": n, "file": f"/music/{n:05}.mp3", "title": f"Song {n}", "artist": [f"Artist {n % 1500}"], "artistid": [n % 1500 + 1], "albumid": n % 2000 + 1,
         "album": f"Album {n % 2000}", "genre": [f"Genre {n % 40}"], "genreid": [n % 40 + 1], "thumbnail": ""} for n in range(1, 20001)])
    monkeypatch.setattr(area, "own_pictures", own_pictures)

    def call_each(method, many, size=50):
        calls.extend([method] * -(-len(many) // size))
        return [{"songdetails": {"thumbnail": ""}} for _ in many]

    monkeypatch.setattr(area.kodi, "call", lambda method, params, answer=area.kodi.call: calls.append(method) or answer(method, params))
    monkeypatch.setattr(area.kodi, "call_each", call_each, raising=False)
    cards = [row for row in area.tagged_grid({"group": group}) if "more" not in row[1].properties]
    assert len(cards) == {"genres": 40}.get(group, area.tag_music.PAGE) and {card.art["thumb"] for _, card, _ in cards} == {""}
    assert ("AudioLibrary.GetSongDetails" in calls) == (group != "albums") and len(calls) < 40


@pytest.fixture
def picture_calls(music_area, monkeypatch):
    """The covers, how many songs were asked singly each time, and how many blocks of the library were read."""
    area, _ = music_area

    def run(groups, own, blocks=(), size=0):
        asked, read = [], []

        def song_blocks(call, properties):
            for block in blocks:
                read.append(block)
                yield {"songs": [{"songid": songid, "thumbnail": picture} for songid, picture in block.items()]}

        monkeypatch.setattr(area, "own_pictures", lambda songids: asked.append(len(songids)) or {songid: own.get(songid, "") for songid in songids})
        monkeypatch.setattr(area.tag_music, "song_blocks", song_blocks)
        monkeypatch.setattr(area.tag_music, "library_size", lambda call: size)
        return area.covers(groups), asked, len(read)

    return run


def songs_without_pictures(count, first=1):
    return [{"songid": number, "thumbnail": ""} for number in range(first, first + count)]


def test_a_few_other_songs_are_asked_at_once_for_a_picture(picture_calls):
    groups = [songs_without_pictures(12), songs_without_pictures(9, first=8)]
    assert picture_calls(groups, {11: "own11.jpg", 12: "own12.jpg"}, size=1400) == (["own11.jpg", "own11.jpg"], [2, 2, 14], 0)


@pytest.mark.parametrize("size, asked, read", [(150000, [1, 1, 598], 0), (59800, [1, 1, 598], 0), (59799, [1, 1], 2), (600, [1, 1], 2), (None, [1, 1], 2)])
def test_one_genre_without_artwork_does_not_read_a_library_of_many_more_songs(picture_calls, size, asked, read):
    """598 songs are left after the first two rounds, up to a hundredth of the library is asked singly."""
    assert picture_calls([songs_without_pictures(600)], {}, [{}] * 2, size) == ([""], asked, read)


def test_an_album_picture_further_down_is_taken_without_asking(picture_calls):
    groups = [[*songs_without_pictures(5000), {"songid": 9000, "thumbnail": "album.jpg"}]]
    assert picture_calls(groups, {}) == (["album.jpg"], [], 0)


def test_many_songs_without_pictures_are_read_from_the_library_once(picture_calls):
    groups = [songs_without_pictures(4000), songs_without_pictures(4000, first=5001)]
    blocks = [{}, {3000: "own3000.jpg", 2999: "own2999.jpg"}, {6000: "own6000.jpg"}, {7000: "own7000.jpg"}]
    assert picture_calls(groups, {}, blocks) == (["own2999.jpg", "own6000.jpg"], [2, 2], 3)
    assert picture_calls(groups, {}, [{}] * 4) == (["", ""], [2, 2], 4)


@pytest.mark.parametrize("chosen, roots", [("", ("/music/", "/audiobooks/")), ("/legacy/", ("/legacy/",))])
def test_the_music_folders_and_what_is_left_out_take_one_question(music_area, monkeypatch, chosen, roots):
    area, _ = music_area
    configured(area, monkeypatch, {}, {"Skin.String(music_root)": chosen})
    asked = []
    monkeypatch.setattr(area.kodi, "call", lambda method, params: asked.append(method) or {"sources": [{"file": source} for source in SOURCES]})
    assert area.music_scope() == (roots, SOURCES if chosen else ()) and asked == ["Files.GetSources"]


@pytest.mark.parametrize("how", ["", "shuffled", "all"])
def test_play_and_shuffle_take_the_whole_list(music_area, monkeypatch, how):
    area, _ = music_area
    songs = mixed_songs(1700)
    library(area, monkeypatch, {"music": ("/music/",)}, songs)
    path, count = area.tag_music.address("tracks"), area.tag_music.PAGE + 1
    shown = {"Container.FolderPath": path, "Container(51).NumItems": str(count), f"Container(51).ListItemAbsolute({count - 1}).Property(more)": "true"}
    monkeypatch.setattr(area, "label", lambda name: shown.get(name, ""))
    monkeypatch.setattr(area, "say", lambda: {"music": "Music"})
    queued = []
    monkeypatch.setattr(area, "queue_up", lambda files, **asked: queued.append((files, asked["song_ids"], asked["shuffled"])))
    area.play_all() if how == "all" else area.play(how)
    kept = [song for song in songs if not song["file"].startswith("/audiobooks/")]
    (files, numbers, shuffled), = queued
    assert len(kept) > 2 * area.tag_music.PAGE
    assert sorted(numbers) == [song["songid"] for song in kept] and sorted(files) == sorted(song["file"] for song in kept)
    assert shuffled == bool(how)
