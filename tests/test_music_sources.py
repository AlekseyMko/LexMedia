import sys
from pathlib import Path
from types import SimpleNamespace

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import music, tag_music
from test_kodi_skin_queue_edits import music_area


def test_direct_discovery_defaults_to_native_source_without_scanning(tmp_path, monkeypatch):
    (tmp_path / "Album").mkdir()
    (tmp_path / "Album" / "song.mp3").touch()
    def forbidden(*args, **kwargs):
        raise AssertionError("Unapproved scan")
    monkeypatch.setattr(music.os, "scandir", forbidden)
    monkeypatch.setattr(music.os, "walk", forbidden)
    assert music.root_tiles(music.texts("en"), root=str(tmp_path))[0]["path"] == str(tmp_path) + "/"
    assert music.contents(str(tmp_path)) == ([], [])
    assert music.own_songs(str(tmp_path)) == []


def test_folders_page_expands_only_configured_local_roots_via_kodi(music_area, monkeypatch):
    area, _ = music_area
    roots = ("/first/", "/second/", "/unreadable/", "smb://nas/music/")
    monkeypatch.setattr(area, "music_roots", lambda: roots)
    monkeypatch.setattr(area, "say", lambda: music.texts("en"))
    albums = SimpleNamespace(access=area.music.NO_ACCESS, save=lambda: None)
    calls = []
    entries = {
        "/first/": {"files": [
            {"file": "/first/Album/", "filetype": "directory", "art": {"thumb": "image://cover/"}},
            {"file": "/first/Disc/", "filetype": "directory", "thumbnail": "image://disc/"},
            {"file": "/first/track.flac", "filetype": "file"},
            {"file": "/first/Album/Nested/", "filetype": "directory"},
            {"file": "/first/../outside/", "filetype": "directory"},
            {"file": "/outside/", "filetype": "directory"},
            {"file": "plugin://other/", "filetype": "directory"},
        ]},
        "/second/": {"files": [{"file": "/second/Album B/", "filetype": "directory"}]},
        "/unreadable/": {},
    }

    def call(method, params):
        assert method == "Files.GetDirectory"
        assert params["media"] == "music"
        calls.append(params["directory"])
        return entries[params["directory"]]

    def forbid(*args, **kwargs):
        raise AssertionError("Direct filesystem discovery without consent")

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.music.os, "scandir", forbid)
    monkeypatch.setattr(area, "Albums", lambda: albums)
    monkeypatch.setattr(area, "album_card", lambda tile, *_: tile)
    monkeypatch.setattr(area, "drop_replaced_textures", lambda *_: None)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    tiles = area.albums_page({})
    assert calls == list(roots[:3])
    by_path = {tile["path"]: tile for tile in tiles}
    assert set(by_path) == {"/first/", "/first/Album/", "/first/Disc/", "/second/Album B/", "/unreadable/", "smb://nas/music/"}
    assert by_path["/first/Album/"]["cover"] == "image://cover/"
    assert by_path["/first/Disc/"]["cover"] == "image://disc/"
    assert not by_path["/first/"]["subtitle"]
    calls.clear()
    assert {tile["path"] for tile in area.albums_tiles("", albums)} == set(roots)
    assert area.albums_page({"path": "/outside/"}) == []
    assert not calls


def test_folders_card_marks_folder_but_not_tagged_group(music_area, monkeypatch):
    area, _ = music_area
    class Item:
        def __init__(self, *args, **kwargs):
            self.properties = {}

        def setArt(self, art):
            pass

        def setProperty(self, name, value):
            self.properties[name] = value

    monkeypatch.setattr(area.xbmcgui, "ListItem", Item, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda *args: (["Album"],), raising=False)
    tile = {"label": "Album", "subtitle": "", "cover": "", "path": "/music/Album/"}
    _, folder, _ = area.album_card(tile, "", "", 1, None)
    assert folder.properties["lm_folder"] == "1"
    _, tagged, _ = area.album_card({**tile, "tag_path": "plugin://script.lexmedia/tagtracks"},"", "", 1, None)
    assert "lm_folder" not in tagged.properties


def test_discovery_cannot_follow_links_or_ignore_cancellation(tmp_path):
    root = tmp_path / "music"
    root.mkdir()
    outside = tmp_path / "external"
    outside.mkdir()
    (outside / "secret.mp3").touch()
    (root / "real.mp3").touch()
    (root / "link").symlink_to(outside, target_is_directory=True)
    (root / "leak.mp3").symlink_to(outside / "secret.mp3")
    (root / "cover.jpg").symlink_to(outside / "secret.mp3")
    (root / "loop").symlink_to(root, target_is_directory=True)
    enabled = [True]
    access = music.LocalAccess(music.local_roots((str(root),)), lambda: enabled[0])
    assert music.contents(str(root), access) == (["real.mp3"], [])
    assert music.own_songs(str(root), access) == [str(root / "real.mp3")]
    assert music.cover(str(root), access=access) == ""
    assert music.contents(str(root / "link"), access) == ([], [])
    (outside / "child").mkdir()
    (root / "alias").symlink_to(outside / "child", target_is_directory=True)
    assert not access.allowed(str(root / "alias" / ".." / "secret.mp3"))
    enabled[0] = False
    assert music.folder_songs(str(root), access) == []


def test_source_change_revokes_permission_until_explicit_consent(music_area, monkeypatch, tmp_path):
    area, _ = music_area
    previous, added = tmp_path / "previous", tmp_path / "added"
    previous.mkdir()
    added.mkdir()
    (previous / "song.mp3").touch()
    (added / "other.mp3").touch()
    configured = [(str(previous),)]
    monkeypatch.setattr(area, "music_roots", lambda: configured[0])
    aborted = [False]
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: aborted[0]), raising=False)
    assert not area.local_music_scan_enabled()
    assert not area.local_music_access().allowed(str(previous))
    roots = area.configured_local_music_roots()
    assert area.enable_local_music_scan(roots)
    access = area.local_music_access()
    assert access.allowed(str(previous))
    assert not access.allowed(str(added))
    assert area.music.folder_songs(str(previous), access) == [str(previous / "song.mp3")]
    configured[0] = (str(previous), str(added))
    assert not access.verify()
    assert not access.allowed(str(previous))
    assert not area.enable_local_music_scan(roots)
    configured[0] = (str(previous),)
    assert not area.local_music_scan_enabled()
    assert area.enable_local_music_scan(area.configured_local_music_roots())
    assert not access.active()
    fresh = area.local_music_access()
    aborted[0] = True
    assert not fresh.allowed(str(previous))
    aborted[0] = False
    area.disable_local_music_scan()
    assert not fresh.active()


def test_scan_checks_revocation_without_source_rpc_per_file(music_area, monkeypatch, tmp_path):
    area, _ = music_area
    root = tmp_path / "many"
    root.mkdir()
    for number in range(100):
        (root / f"{number}.mp3").touch()
    checked = []
    monkeypatch.setattr(area, "music_roots", lambda: checked.append(True) or (str(root),))
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False), raising=False)
    assert area.enable_local_music_scan(area.configured_local_music_roots())
    checked.clear()
    access = area.local_music_access()
    assert len(area.music.folder_songs(str(root), access)) == 100
    assert len(checked) <= 3
    area.disable_local_music_scan()
    assert not access.allowed(str(root))


def test_station_native_fallback_honors_multiple_roots_and_explicit_override():
    roots = ("smb://first/music/Radio/", "smb://second/music/Radio/")
    available = {"smb://second/music/Radio/Station/", "/recordings/Other/"}
    assert music.station_page("Station", {}, roots, native=available.__contains__) == "smb://second/music/Radio/Station/"
    assert music.station_page("Station", {"Station": "/recordings/Other"}, roots, native=available.__contains__) == "/recordings/Other/"
    assert music.station_page("../Other", {}, roots, native=lambda path: True).startswith(music.STATION)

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
    access = music.LocalAccess(roots, lambda: True)
    tiles = music.root_tiles(music.texts("en"), root=roots, access=access)
    assert {tile["path"] for tile in tiles} == {f"{a}/", f"{a}/Album A/", f"{b}/Album B/"}
    assert access.allowed(str(b / "Album B"))
    assert not access.allowed(str(tmp_path / "elsewhere"))
    assert len(music.own_songs(roots, access)) == 3


def test_station_without_music_sources_has_its_own_page():
    assert music.roots_of("") == ()
    assert music.songs_folder("Example", {}) == ""
    assert music.station_page("Example", {}) == music.STATION + "?name=Example"
    assert music.roots_of("", ("/music-a/", "/music-b/")) == ("/music-a/Radio/", "/music-b/Radio/")


def test_indexed_songs_support_multiple_local_and_network_sources():
    files = ["/music-a/song.mp3", "/music-b/song.mp3", "/music-b/Radio/station.mp3",
             "smb://nas/music/song.mp3", "/outside/song.mp3"]
    songs = [{"file": file} for file in files]
    roots = ("/music-a/", "/music-b/", "smb://nas/music/")
    assert tag_music.scoped_songs(songs, roots) == [songs[0], songs[1], songs[3]]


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
    roots = (str(a), str(b), str(a))
    assert music.own_songs(roots, music.LocalAccess(roots, lambda: True)) == [str(a / "song.mp3"), str(b / "song.mp3")]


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
