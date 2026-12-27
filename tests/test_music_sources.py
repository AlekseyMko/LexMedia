import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import music, tag_music
from test_kodi_skin_queue_edits import music_area


def test_folders_page_expands_only_configured_local_roots_via_kodi(music_area, monkeypatch):
    area, _ = music_area
    roots = ("/first/", "/second/", "/unreadable/", "smb://nas/music/")
    monkeypatch.setattr(area, "music_roots", lambda: roots)
    monkeypatch.setattr(area, "say", lambda: music.texts("en"))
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
        if method == "AudioLibrary.GetSongs":
            return {}
        assert method == "Files.GetDirectory"
        assert params["media"] == "music"
        calls.append(params["directory"])
        return entries[params["directory"]]

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "album_card", lambda tile, *_: tile)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    tiles = area.albums_page({})
    assert calls == list(roots[:3])
    by_path = {tile["path"]: tile for tile in tiles}
    assert set(by_path) == {"/first/", "/first/Album/", "/first/Disc/", "/second/Album B/", "/unreadable/", "smb://nas/music/"}
    assert by_path["/first/Album/"]["cover"] == "image://cover/"
    assert by_path["/first/Disc/"]["cover"] == "image://disc/"
    assert not by_path["/first/"]["subtitle"]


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
    _, folder, _ = area.album_card(tile, "", 1, None)
    assert folder.properties["lm_folder"] == "1"
    _, tagged, _ = area.album_card({**tile, "tag_path": "plugin://script.lexmedia/tagtracks"}, "", 1, None)
    assert "lm_folder" not in tagged.properties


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
    assert tag_music.scoped_songs(songs, roots) == [songs[0], songs[2], songs[1], songs[4], songs[3]]


def test_indexed_songs_leave_out_sources_not_selected_and_keep_songs_from_elsewhere():
    songs = [{"file": file} for file in ("/audiobooks/1.mp3", "/music/song.mp3", "http://server/Audio/1", "smb://nas/podcasts/1.mp3")]
    assert tag_music.scoped_songs(songs, ("/music/",), ("/audiobooks/", "smb://nas/podcasts/")) == songs[1:3]


def test_network_source_opens_native_files_page(music_area):
    area, _ = music_area
    assert area.native_root_tiles(("smb://nas/music/",)) == [
        {"label": "music", "path": "smb://nas/music/", "cover": "", "subtitle": "", "changed": ""}
    ]


@pytest.mark.parametrize("order, wanted", [
    ("name,asc", ["Autumn", "Brook", "Cedar", "music", "nas"]), ("name,desc", ["nas", "music", "Cedar", "Brook", "Autumn"]),
    ("date,asc", ["nas", "Cedar", "Autumn", "Brook", "music"]), ("date,desc", ["music", "Autumn", "Brook", "Cedar", "nas"])])
def test_folders_are_sorted_by_name_or_by_the_date_kodi_gives(music_area, monkeypatch, order, wanted):
    """A folder has the date of its last change, the loose tracks of a source that of the newest one. Folders of one date stay in the order of their names."""
    area, _ = music_area
    dates = {"Brook/": "2026-03-01 10:00:00", "Cedar/": "2025-12-31 23:59:59", "Autumn/": "2026-03-01 10:00:00", "1.mp3": "2024-01-01 00:00:00", "2.mp3": "2026-04-01 00:00:00", "cover.jpg": "2026-05-01 00:00:00"}

    def call(method, params):
        if method == "AudioLibrary.GetSongs":
            return {}
        assert method == "Files.GetDirectory" and params["directory"] == "/music/"
        found = [{"file": f"/music/{name}", "filetype": "directory" if name.endswith("/") else "file", "lastmodified": date} for name, date in dates.items()]
        return {"files": [{field: value for field, value in entry.items() if field in ("file", "filetype", *params["properties"])} for entry in found]}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "say", lambda: music.texts("en"))
    monkeypatch.setattr(area, "warn_unreachable", lambda: None)
    monkeypatch.setattr(area, "music_roots", lambda: ("/music/", "smb://server/nas/"))
    monkeypatch.setattr(area, "label", lambda name: "")
    monkeypatch.setattr(area, "wrap", type("Faces", (), {"faces": staticmethod(lambda: {"Regular": None})}))
    monkeypatch.setattr(area, "album_card", lambda tile, *_: tile["label"])
    assert area.albums_page({"sort": order}) == wanted


def test_network_source_titles_hide_credentials_and_query():
    assert music.path_title("smb://user:password@nas/") == "nas"
    assert music.path_title("https://user:password@nas/albums/collection?token=secret") == "collection"


@pytest.mark.parametrize("name", ["Album #1", "Who?", "One|Two", "#", "50%23", "a@b?c#d|e"])
@pytest.mark.parametrize("root", ["/music/", "smb://nas/Music/", "SMB://nas/", "nfs://nas/Music/", "sftp://user:password@nas:22/Music/"])
def test_a_folder_on_a_disk_or_a_share_has_its_whole_name(root, name):
    assert music.path_title(f"{root}{name}/") == music.path_title(root + name) == name


@pytest.mark.parametrize("address", ["https://nas/Album?token=secret", "http://nas/Album#secret", "https://nas/Album|Authorization=secret", "dav://nas/Album/?token=secret"])
def test_an_address_that_can_hold_a_password_shows_only_its_name(address):
    assert music.path_title(address) == "Album"


def test_a_share_without_a_folder_has_the_name_of_its_server():
    assert music.path_title("smb://user:password@nas") == music.path_title("nfs://nas/") == "nas"
    assert music.path_title("smb://") == "smb"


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
    player.files[:] = ["https://nas/song.mp3?token=secret"] * len(player.files)
    area.keep()
    assert not area.session_file().exists()


def test_legacy_sensitive_session_is_not_restored(music_area, monkeypatch):
    area, _ = music_area
    area.session_file().write_text(area.playback.session(area.playback.Kept(["smb://user:password@nas/song.mp3"], 0, 0)))
    played = []
    monkeypatch.setattr(area, "park", lambda *args: played.append(args))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: name == "Skin.HasSetting(resume_music)")
    monkeypatch.setattr(area.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGINFO", 1, raising=False)
    area.resume_session()
    assert played == []
    assert not area.session_file().exists()
