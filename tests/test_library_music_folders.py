from types import SimpleNamespace

from test_kodi_skin_queue_edits import music_area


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


def test_music_folder_selection_cannot_widen_existing_local_scan_consent(music_area, monkeypatch, tmp_path):
    area, _ = music_area
    original, added = tmp_path / "original", tmp_path / "added"
    original.mkdir()
    added.mkdir()
    selections = {"music": (str(original) + "/",)}
    configured(area, monkeypatch, selections)
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {"sources": []})
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False), raising=False)
    assert area.configured_local_music_roots() == (str(original),)
    assert area.enable_local_music_scan(area.configured_local_music_roots())
    access = area.local_music_access()
    assert access.allowed(str(original))
    selections["music"] += (str(added) + "/",)
    assert not access.verify()
    assert not area.local_music_scan_enabled()
    assert not area.local_music_access().allowed(str(added))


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
