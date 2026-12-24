import importlib
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest

from lexmedia import continue_watching, library, playlists
from test_kodi_skin_queue_edits import music_area


@pytest.fixture
def area(monkeypatch):
    for name in ("xbmc", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    module = importlib.import_module("lexmedia.area_library")
    monkeypatch.setattr(module.library_folders, "load", lambda: {})
    return module


def test_cartoon_classification_uses_only_the_tag():
    assert library.movie_library({"file": "/media/Cartoons/untagged.mkv"}) == "movies"
    assert library.movie_library({"file": "smb://nas/share/film.mkv", "tag": ["CARTOONS", "Favourite"]}) == "cartoons"
    item = {"movieid": 12, "title": "Film", "file": "/films/film.mkv", "tag": ["Cartoons"]}
    assert continue_watching.library_of(continue_watching.entry("movie", item)) == "cartoons"


def test_cartoon_partition_and_other_filters_are_combined():
    for name, operator in (("movies", "isnot"), ("cartoons", "is")):
        method, params, key = library.question(name, ["file"], {"year": ["2020"]})
        assert method == "VideoLibrary.GetMovies" and key == "movies"
        assert params["filter"] == {"and": [{"field": "tag", "operator": operator, "value": "Cartoons"},
                                             {"field": "year", "operator": "is", "value": ["2020"]}]}


def test_sources_are_discovered_and_restricted_to_indexed_library_media(area, monkeypatch):
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "Files.GetSources":
            return {"sources": [{"label": "NAS", "file": "smb://nas/share/"},
                                {"label": "USB", "file": "D:\\Videos\\"},
                                {"label": "Other", "file": "smb://nas/share2/"}]}
        if method == "VideoLibrary.GetMovies":
            return {"movies": [] if params["filter"]["operator"] == "is" else [{"file": "smb://nas/share/film.mkv"}]}
        if method == "VideoLibrary.GetEpisodes":
            return {"episodes": [{"file": "D:\\Videos\\Show\\S01E01.mkv", "tvshowid": 1, "showtitle": "Show", "season": 1, "episode": 1}]}

    monkeypatch.setattr(area.kodi, "call", call)
    assert [entry["label"] for entry in area.video_sources(area.folder_index(area.source_paths("movies")))] == ["NAS"]
    assert not area.video_sources(area.folder_index(area.source_paths("cartoons")))
    assert [entry["label"] for entry in area.video_sources(area.folder_index(area.source_paths("shows")))] == ["USB"]
    assert ("VideoLibrary.GetEpisodes", {"properties": ["file", "tvshowid", "showtitle", "season", "episode"]}) in calls
    assert area.scoped_folder([{"file": "smb://nas/share/film.mkv"}, {"file": "smb://nas/share/cartoon.mkv"}],
                              area.folder_index({"smb://nas/share/film.mkv"})) == [{"file": "smb://nas/share/film.mkv"}]


def test_folders_use_cached_library_paths_until_reloaded(area, monkeypatch):
    states, reads, drawn = {}, [], []
    selected = ["shows"]
    monkeypatch.setattr(area, "TREES", states)
    monkeypatch.setattr(area, "current_library", lambda: selected[0])
    monkeypatch.setattr(area, "place", lambda name: "other")
    monkeypatch.setattr(area, "source_paths", lambda name: reads.append(name) or set())
    monkeypatch.setattr(area, "video_sources", lambda paths: [])
    monkeypatch.setattr(area, "write_tree", drawn.append)
    area.show_tree("keep")
    shows_index = states["shows"]["indexed"]
    selected[0] = "movies"
    area.show_tree("keep")
    selected[0] = "shows"
    area.show_tree("keep")
    assert reads == ["shows", "movies"] and drawn == ["shows", "movies", "shows"]
    assert states["shows"]["indexed"] is shows_index
    area.show_tree()
    assert reads == ["shows", "movies", "shows"]
    monkeypatch.setattr(area, "TREE_REVISION", area.TREE_REVISION)
    monkeypatch.setattr(area, "search_changed", lambda: None)
    area.invalidate_trees()
    assert reads == ["shows", "movies", "shows"]
    area.show_tree("keep")
    assert reads == ["shows", "movies", "shows", "shows"]


def test_multipath_and_stacked_native_video_paths(area):
    root = "multipath://smb%3a%2f%2fnas%2fshare%2f/D%3a%5cVideos%5c/"
    stacked = "stack://smb://nas/share/Part1.mkv , smb://nas/share/Part2.mkv"
    assert area.source_contains(root, "d:\\videos\\Film.mkv")
    assert area.source_contains(root, stacked)
    assert area.source_contains(stacked, stacked)
    assert not area.source_contains(root, "smb://nas/share2/Film.mkv")
    folders = [{"file": root}, {"file": stacked}, {"file": "smb://nas/share2/"}]
    index = area.folder_index({stacked, "d:\\videos\\Film.mkv"})
    assert area.scoped_folder(folders, index) == folders[:2]


def test_folder_filter_uses_the_precomputed_ancestors(area, monkeypatch):
    paths = {f"/media/series/Show{n}/episode.mkv" for n in range(5000)}
    index = area.folder_index(paths)
    normalized = area.normalized_path
    lookups = []
    monkeypatch.setattr(area, "normalized_path", lambda path: lookups.append(path) or normalized(path))
    entries = [{"file": f"/media/series/Show{n}/"} for n in range(4900, 5010)]
    assert area.scoped_folder(entries, index) == entries[:100]
    assert lookups == [entry["file"] for entry in entries]


def test_stock_named_playlists_are_available():
    listed = playlists.listed(["movies.xsp", "cartoons.xsp", "other.m3u", "notes.txt"])
    assert [row["file"] for row in listed] == ["cartoons.xsp", "movies.xsp", "other.m3u"]


def test_video_library_events_invalidate_without_rebuilding(music_area, monkeypatch):
    area, player = music_area
    package = area.__package__
    invalidated = []
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    video_area = sys.modules[f"{package}.area_library"]
    monkeypatch.setattr(video_area, "invalidate_trees", lambda items=True: invalidated.append(items), raising=False)
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    module = importlib.import_module(f"{package}.listener")
    monkeypatch.setattr(module, "art_enabled", lambda: False)
    listener = module.Listener()
    monkeypatch.setattr(listener, "start", lambda arguments: None)
    calls = player.calls.copy()
    listener.onScanFinished("video")
    listener.onCleanFinished("video")
    listener.onNotification("xbmc", "VideoLibrary.OnUpdate", "{}")
    listener.onNotification("xbmc", "VideoLibrary.OnRemove", "{}")
    assert invalidated == [True, True, False, True]
    assert player.calls == calls
    listener.onCleanFinished("music")
    assert len(invalidated) == 4


def test_built_movie_home_paths_use_distinct_tag_filters(skin_built):
    from xml.etree import ElementTree as ET
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()
    for name, operator in (("movies", "isnot"), ("cartoons", "is")):
        path = root.findtext(f"variable[@name='LM_MoviePath_{name}']/value")
        assert path.startswith("videodb://movies/titles/?xsp=")
        scope = root.find(f"variable[@name='LM_Scope_{name}']/value[last()]").text
        assert f"$VAR[LM_Scope_{name}]" in path
        rule = json.loads(path.split("xsp=")[1].replace(f"$VAR[LM_Scope_{name}]", scope))["rules"]["and"][0]
        assert rule == {"field": "tag", "operator": operator, "value": ["Cartoons"]}
