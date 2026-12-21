import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import music, tag_music
from test_kodi_skin_queue_edits import music_area


def test_configured_root_takes_priority_over_discovery():
    sources = [{"file": "/music-one"}, {"file": "smb://nas/music/"}, {"file": "/music-one/"}]
    assert music.source_roots("/chosen", sources) == ("/chosen/",)
    assert music.source_roots("", sources) == ("/music-one/", "smb://nas/music/")
    assert music.source_roots("", []) == ()


def test_multiple_sources_offer_loose_tracks_and_album_folders(tmp_path):
    a, b = tmp_path / "source-a", tmp_path / "source-b"
    for file in (a / "song.mp3", a / "Album A" / "track.mp3", b / "Album B" / "second.mp3"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    roots = (str(a), str(b))
    tiles = music.root_tiles(music.texts("en"), root=roots)
    assert {tile["path"] for tile in tiles} == {f"{a}/", f"{a}/Album A/", f"{b}/Album B/"}
    assert music.inside(str(b / "Album B"), roots)
    assert not music.inside(str(tmp_path / "elsewhere"), roots)
    assert len(music.own_songs(roots)) == 3


def test_station_without_music_sources_has_its_own_page():
    assert music.roots_of("") == ()
    assert music.songs_folder("Example", {}) == ""
    assert music.station_page("Example", {}) == music.STATION + "?name=Example"
    assert music.roots_of("", ("/music-a/", "/music-b/")) == ("/music-a/Radio/", "/music-b/Radio/")


def test_indexed_songs_support_multiple_local_and_network_sources_and_keep_songs_from_elsewhere():
    files = ["/music-a/song.mp3", "/music-b/song.mp3", "/music-b/Radio/station.mp3",
             "smb://nas/music/song.mp3", "/outside/song.mp3"]
    songs = [{"file": file} for file in files]
    roots = ("/music-a/", "/music-b/", "smb://nas/music/")
    assert tag_music.scoped_songs(songs, roots) == [songs[0], songs[1], songs[4], songs[3]]


def test_network_source_opens_native_files_page():
    assert music.root_tiles(music.texts("en"), root=("smb://nas/music/",)) == [
        {"label": "music", "path": "smb://nas/music/", "cover": "", "subtitle": "", "added": 0}
    ]


def test_network_source_titles_hide_credentials_and_query():
    root = "smb://user:password@nas/"
    assert music.root_tiles(music.texts("en"), root=(root,))[0]["label"] == "nas"
    assert music.path_title("https://user:password@nas/albums/collection?token=secret") == "collection"


def test_same_named_tracks_from_distinct_sources_are_retained(tmp_path):
    a, b = tmp_path / "source-a", tmp_path / "source-b"
    a.mkdir()
    b.mkdir()
    for folder in (a, b):
        (folder / "song.mp3").touch()
    assert music.own_songs((str(a), str(b), str(a))) == [str(a / "song.mp3"), str(b / "song.mp3")]


def test_session_safety_for_network_and_local_paths():
    assert music.session_safe("/music/Who? Me.mp3")
    assert music.session_safe("smb://nas/music/song.mp3")
    assert not music.session_safe("https://nas/song.mp3|Authorization=secret")
    assert not music.session_safe("https://user:password@nas/song.mp3")
    assert not music.session_safe("https://nas/song.mp3?signature=secret")
    assert not music.session_safe("stack://https%3A%2F%2Fuser%3Apassword%40nas/song.mp3")


def test_session_rejects_sensitive_queue_and_clears_previous_session(music_area):
    area, player = music_area
    assert area.session_file().exists()
    player.files[0] = "https://nas/song.mp3?token=secret"
    area.keep()
    assert not area.session_file().exists()


def test_legacy_sensitive_session_is_not_restored(music_area, monkeypatch):
    area, _ = music_area
    area.session_file().write_text(area.playback.session(["smb://user:password@nas/song.mp3"], 0, 0))
    played = []
    monkeypatch.setattr(area, "park", lambda *args: played.append(args))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: name == "Skin.HasSetting(resume_music)")
    monkeypatch.setattr(area.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGINFO", 1, raising=False)
    area.resume_session()
    assert played == []
    assert not area.session_file().exists()
