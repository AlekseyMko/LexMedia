import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from drawn_tree import on_screen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))


@pytest.fixture
def area(monkeypatch):
    for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules["xbmcgui"].WindowXMLDialog = object
    area = importlib.import_module("lexmedia.area_library")
    monkeypatch.setattr(area.library_folders, "load", lambda: {})
    monkeypatch.setattr(area, "put", lambda *args: None)
    monkeypatch.setattr(area.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(area, "nothing_to_play", lambda: None)
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False), raising=False)
    return area


@pytest.fixture
def rpc(area, monkeypatch):
    calls = []

    def call(method, params):
        calls.append((method, params))
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    return calls


def files_added(calls):
    return [item["file"] for method, params in calls if method == "Playlist.Add" for item in params["item"]]


def opened(calls):
    return next(params for method, params in calls if method == "Player.Open")


@pytest.mark.parametrize("from_start", [False, True])
def test_show_shuffle_uses_the_filtered_shows_before_sampling_episodes(area, monkeypatch, from_start):
    monkeypatch.setattr(area, "current_library", lambda: "shows")
    monkeypatch.setattr(area, "chosen_filters", lambda name: {"genre": ["Comedy"], "year": ["2023"]})
    monkeypatch.setattr(area, "flag", lambda name: from_start)
    episodes = [
        {"file": f"/fixtures/Video/TV Shows/{show}/S01E{number:03d}.mkv", "tvshowid": show}
        for show in (1, 2, 3) for number in range(110)
    ]
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "VideoLibrary.GetTVShows":
            assert params["filter"] == {"and": [
                {"field": "genre", "operator": "is", "value": ["Comedy"]},
                {"field": "year", "operator": "is", "value": ["2023"]},
            ]}
            return {"tvshows": [{"tvshowid": 2}, {"tvshowid": 3}]}
        if method == "VideoLibrary.GetEpisodes":
            items = episodes[:params["limits"]["end"]] if "limits" in params else episodes
            return {"episodes": items}
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    area.shuffle("library")
    assert len(files_added(calls)) == 200
    assert all("/1/" not in path for path in files_added(calls))
    assert len(set(files_added(calls))) == 200
    assert opened(calls)["options"]["shuffled"] is True


def test_single_matching_show_only_requests_its_episodes(area, monkeypatch):
    monkeypatch.setattr(area, "current_library", lambda: "shows")
    monkeypatch.setattr(area, "chosen_filters", lambda name: {"genre": ["Comedy"]})
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "VideoLibrary.GetTVShows":
            return {"tvshows": [{"tvshowid": 42}]}
        if method == "VideoLibrary.GetEpisodes":
            assert params["tvshowid"] == 42
            assert params["limits"] == {"end": 200}
            return {"episodes": [{"file": "pilot.mkv"}]}
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    area.shuffle("library")
    assert files_added(calls) == ["pilot.mkv"]


def test_show_shuffle_uses_configured_folders_without_panel_filters(area, monkeypatch):
    monkeypatch.setattr(area, "current_library", lambda: "shows")
    monkeypatch.setattr(area, "chosen_filters", lambda name: {})
    monkeypatch.setattr(area.library_folders, "load", lambda: {"shows": ["/selected"]})
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "VideoLibrary.GetTVShows":
            assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
            return {"tvshows": [{"tvshowid": 42}]}
        if method == "VideoLibrary.GetEpisodes":
            assert params["tvshowid"] == 42
            assert "limits" not in params
            return {"episodes": [{"file": "/selected/pilot.mkv", "tvshowid": 42}, {"file": "/other/leak.mkv", "tvshowid": 42}]}
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    area.shuffle("library")
    assert files_added(calls) == ["/selected/pilot.mkv"]


def test_show_and_season_actions_stay_inside_selected_episode_paths(area, monkeypatch):
    monkeypatch.setattr(area.library_folders, "load", lambda: {"shows": ["/selected"]})
    episodes = [{"file": "/selected/pilot.mkv", "season": 1, "episode": 1},
                {"file": "/other/leak.mkv", "season": 1, "episode": 2}]
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {"episodes": episodes})
    monkeypatch.setattr(area, "stack", lambda: [{"kind": "tvshow", "id": 42}])
    assert area.show_files(42) == ["/selected/pilot.mkv"]
    assert area.season_files({"tvshowid": 42, "season": 1}, 7) == ["/selected/pilot.mkv"]
    assert [item["file"] for item in area.page_files()] == ["/selected/pilot.mkv"]


def test_no_matching_shows_does_not_play_any_unfiltered_episode(area, monkeypatch):
    monkeypatch.setattr(area, "current_library", lambda: "shows")
    monkeypatch.setattr(area, "chosen_filters", lambda name: {"genre": ["Comedy"]})
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "VideoLibrary.GetTVShows":
            return {"tvshows": []}
        if method == "VideoLibrary.GetEpisodes":
            return {"episodes": [{"file": "/fixtures/Video/TV Shows/Drama/S01E01.mkv", "tvshowid": 1}]}
        return {}

    monkeypatch.setattr(area.kodi, "call", call)
    area.shuffle("library")
    assert not files_added(calls)
    assert not any(method == "Player.Open" for method, _ in calls)


@pytest.mark.parametrize("entry", ["detail", "tvshow", "season", "set", "playlist", "folder"])
def test_video_shuffle_activates_kodis_shuffle_mode_on_every_entry_point(area, rpc, monkeypatch, entry):
    files = [f"/fixtures/Video/{number}.mkv" for number in range(12)]
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: "1", raising=False)
    monkeypatch.setattr(area, "flag", lambda name: False)
    monkeypatch.setattr(area, "show_files", lambda *args: files.copy())
    monkeypatch.setattr(area, "season_files", lambda *args: files.copy())
    monkeypatch.setattr(area, "page_files", lambda: [{"file": file} for file in files])
    monkeypatch.setattr(area, "set_details", lambda ident: {"movies": [{"file": file} for file in files]})
    if entry == "detail":
        area.shuffle("page")
    elif entry == "playlist":
        area.start_playlist(files, False, shuffled=True)
    elif entry == "folder":
        monkeypatch.setattr(area, "current_library", lambda: "movies")
        on_screen(area, monkeypatch, [{"folder": True, "name": "Video", "path": "/fixtures/Video/", "item": {}}], {"Container(55).CurrentItem": "1"})
        monkeypatch.setattr(area, "tree_state", lambda name: {"media_paths": set(files) | {"/other/movie.mkv"}})
        monkeypatch.setattr(area.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=lambda _: 1), raising=False)
        area.tree_menu()
    else:
        area.act("shuffle", {}, entry, 42)
    assert opened(rpc)["options"]["shuffled"] is True
    assert sorted(files_added(rpc)) == sorted(files)


@pytest.mark.parametrize("enabled,shuffled,active,matching,size,target", [
    (True, True, True, True, 12, 0),
    (True, True, True, True, 12, None),
    (False, True, True, True, 12, 580),
    (True, False, True, True, 12, 580),
    (True, True, False, True, 12, 580),
    (True, True, True, False, 12, 580),
    (True, True, True, True, 1, 580),
])
def test_restart_only_the_active_shuffled_video_before_rewind(area, monkeypatch, enabled, shuffled, active, matching, size, target):
    player = importlib.import_module("lexmedia.area_player")
    current = "/fixtures/Video/TV Shows/Favorites/S01E07.mkv"
    monkeypatch.setattr(player.prompt, "put", lambda *args: None)
    monkeypatch.setattr(player.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: "", setProperty=lambda *args: None, clearProperty=lambda *args: None))
    paths = iter([current, "/other.mkv" if target is None else current])
    monkeypatch.setattr(player.kodi, "wait_for", lambda ready, steps: ready())
    monkeypatch.setattr(player.xbmc, "getInfoLabel", lambda label: {
        "Skin.String(resume_rewind)": "20",
        "Player.Time(secs)": "600",
    }.get(label, "") if label != "Player.FilenameAndPath" else next(paths), raising=False)
    monkeypatch.setattr(player.xbmc, "getCondVisibility", lambda label: enabled and label == "Skin.HasSetting(shuffle_from_start)", raising=False)
    calls = []

    def call(method, params):
        calls.append((method, params))
        if method == "Player.GetActivePlayers":
            return [{"playerid": 1, "type": "video"}]
        if method == "Player.GetProperties":
            return {"playlistid": 1, "position": min(6, size - 1) if active else -1, "shuffled": shuffled}
        if method == "Player.GetItem":
            return {"item": {"file": current}}
        if method == "Playlist.GetItems":
            return {"items": [{"file": current if matching else "/other.mkv"}], "limits": {"total": size}}
        return {}

    monkeypatch.setattr(player.kodi, "call", call)
    player.film_started()
    if target is None:
        assert not any(method == "Player.Seek" for method, params in calls)
        return
    seek = next(params["value"] for method, params in calls if method == "Player.Seek")
    time = seek["time"]
    assert time["hours"] * 3600 + time["minutes"] * 60 + time["seconds"] == target


def test_closing_a_kodi_dialog_from_player_settings_reopens_the_list_on_its_row(area, monkeypatch):
    player = importlib.import_module("lexmedia.area_player")
    properties = {"lm.panel": "settings"}
    home = SimpleNamespace(getProperty=lambda name: properties.get(name, ""), setProperty=properties.__setitem__,
                           clearProperty=lambda name: properties.pop(name, None))
    monkeypatch.setattr(player.kodi, "home", lambda: home)
    monkeypatch.setattr(player.kodi, "wait_for", lambda ready, steps=None: ready())
    monkeypatch.setattr(player.xbmc, "executebuiltin", lambda *args: None, raising=False)
    monkeypatch.setattr(player.xbmc, "getCondVisibility", lambda label: label == "Window.IsActive(osdaudiosettings)", raising=False)
    rows = player.panel.settings_rows(1.0, player.panel.texts("en"))
    monkeypatch.setattr(player, "panel_rows", lambda kind: rows)
    shown = []
    monkeypatch.setattr(player.kodi, "show_sheet", lambda window, name, given, place=None: shown.append(place))

    player.choose("window:osdaudiosettings")
    assert properties["lm.panel.row"] == "window:osdaudiosettings"
    assert properties["lm.panel.back"] == "settings"

    player.show(properties.pop("lm.panel.back"))
    assert shown == [[row["choice"] for row in rows].index("window:osdaudiosettings")]
