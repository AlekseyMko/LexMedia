from types import SimpleNamespace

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


def test_refresh_scans_each_selected_music_folder_before_refreshing_tagged_page(music_area, monkeypatch):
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
    area.refresh()
    assert scans == [{"directory": roots[0], "showdialogs": False}]
    scanning[0] = False
    area.music_scanned()
    assert scans == [{"directory": root, "showdialogs": False} for root in roots]
    assert builtins == []
    scanning[0] = False
    area.music_scanned()
    assert builtins == ["Container.Refresh"]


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
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "tracks": ""})
    monkeypatch.setattr(area.music, "counted", lambda number, words, key: str(number))


def mixed_songs(count):
    """Every third song an audiobook, every third a song of a media server."""
    places = ("/music/{:04}.mp3", "/audiobooks/{:04}.mp3", "http://server/Audio/{:04}")
    return [{"songid": n + 1, "file": places[n % 3].format(n), "title": f"Song {n:04}", "artistid": [n + 1], "artist": [f"Artist {n:04}"]} for n in range(count)]


def every_page(area, build, options):
    """The rows of all pages as "Load more" opens them, and the size of each page."""
    rows, sizes = [], []
    while True:
        shown = build(options)
        more = shown[-1][1].properties.get("more")
        shown, following = (shown[:-1], shown[-1][0]) if more else (shown, "")
        rows += shown
        sizes.append(len(shown))
        if not more:
            return rows, sizes
        options = area.tag_music.options(following)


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


def test_selecting_the_source_again_brings_its_songs_back(music_area, monkeypatch):
    area, _ = music_area
    songs, selections = mixed_songs(6), {"music": ("/music/",)}
    library(area, monkeypatch, selections, songs)
    assert len(area.tagged_songs({"group": "tracks"})) == 4
    selections["music"] = SOURCES
    assert len(area.tagged_songs({"group": "tracks"})) == 6
    selections.clear()
    assert len(area.tagged_songs({"group": "tracks"})) == 6
