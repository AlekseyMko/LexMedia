import builtins
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))


@pytest.fixture
def area(monkeypatch, tmp_path):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_library as module
        vfs = Mock()
        vfs.exists.return_value = True
        vfs.delete.return_value = True
        vfs.File = MagicMock()
        (tmp_path / "playlists/video").mkdir(parents=True)
        (tmp_path / "playlists/music").mkdir()
        vfs.translatePath.side_effect = lambda value: str(tmp_path / value[len("special://profile/"):])
        gui = Mock()
        gui.Dialog().yesno.return_value = True
        rpc = Mock(return_value="OK")
        monkeypatch.setattr(module, "xbmcvfs", vfs)
        monkeypatch.setattr(module, "xbmcgui", gui)
        monkeypatch.setattr(module, "xbmc", Mock(getLocalizedString=lambda number: str(number)))
        monkeypatch.setattr(module.kodi, "call", rpc)
        monkeypatch.setattr(module.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(module, "playlist_notice", Mock())
        monkeypatch.setattr(module, "stack", lambda: [])
        monkeypatch.setattr(module, "page_is_open", lambda: False)
        monkeypatch.setattr(module.area_home, "refresh", Mock())
        yield module


@pytest.mark.parametrize("setting", [{"value": False}, {}, {"value": "true"}])
def test_file_delete_requires_explicit_true_setting(area, setting):
    area.kodi.call.side_effect = lambda method, _: setting if method == "Settings.GetSettingValue" else "OK"
    area.delete_item("movie", 12, {"file": "/synthetic/movie.mp4", "title": "Synthetic"}, area.menu.texts("en"))
    area.xbmcvfs.delete.assert_not_called()
    area.xbmcgui.Dialog().yesno.assert_not_called()
    assert not any(args[0].startswith("VideoLibrary.Remove") for args, _ in area.kodi.call.call_args_list)


@pytest.mark.parametrize("path", ["/synthetic/movie.mp4", r"C:\Synthetic\movie.mp4"])
def test_file_delete_cancel_keeps_file(area, path):
    area.kodi.call.side_effect = lambda method, _: {"Settings.GetSettingValue": {"value": True}, "VideoLibrary.GetEpisodes": {"episodes": [{"episodeid": 12, "file": path}]}}.get(method, "OK")
    area.xbmcgui.Dialog().yesno.return_value = False
    area.delete_item("episode", 12, {"file": path}, area.menu.texts("en"))
    assert "movie.mp4" in area.xbmcgui.Dialog().yesno.call_args.args[1]
    area.xbmcvfs.delete.assert_not_called()


@pytest.mark.parametrize("permission", [True, False])
def test_file_delete_rechecks_after_confirmation(area, permission):
    settings = iter([True, permission])
    path = r"C:\Synthetic\movie.mp4"
    area.kodi.call.side_effect = lambda method, _: {"value": next(settings)} if method == "Settings.GetSettingValue" else {"files": [{"file": path}]} if method == "Files.GetDirectory" else "OK"
    area.delete_item("movie", 12, {"file": path}, area.menu.texts("en"))
    if permission:
        area.xbmcvfs.delete.assert_called_once_with(path)
        area.kodi.call.assert_any_call("VideoLibrary.RemoveMovie", {"movieid": 12})
    else:
        area.xbmcvfs.delete.assert_not_called()


def test_file_delete_menu_entry_hidden_without_permission(area):
    assert "delete" not in area.menu.entries({}, "movie", allow_delete=False)
    assert "delete" in area.menu.entries({}, "movie", allow_delete=True)


@pytest.mark.parametrize("enabled", [False, True])
def test_movie_context_menu_respects_setting(area, monkeypatch, enabled):
    area.kodi.call.return_value = {"value": enabled}
    area.xbmc.getInfoLabel.return_value = ""
    area.xbmcgui.Dialog().contextmenu.return_value = -1
    monkeypatch.setattr(area, "details", lambda *_: {"title": "Synthetic", "file": "/synthetic/movie.mp4"})
    monkeypatch.setattr(area, "put", Mock())
    area.menu_command("", "movie", "12")
    labels = area.xbmcgui.Dialog().contextmenu.call_args.args[0]
    assert (area.menu.texts("en")["delete"] in labels) is enabled


def test_playlist_delete_failure_preserves_page(area):
    area.xbmcvfs.delete.return_value = False
    assert not area.playlist_delete_file(area.PLAYLIST_FOLDER + "synthetic.m3u", "Synthetic")
    assert call("Synthetic", area.playlist_text("deleted")) not in area.playlist_notice.call_args_list


def test_playlist_failed_write_preserves_old_playlist_and_selection(area, monkeypatch, tmp_path):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    target = tmp_path / "playlists/video/synthetic.m3u"
    target.write_text("#EXTM3U\n/synthetic/a.mp4\n/synthetic/b.mp4\n")
    original = target.read_bytes()
    sink = area.xbmcvfs.File.return_value.__enter__.return_value
    sink.write.return_value = False
    monkeypatch.setattr(area, "place", {"pl.file": path, "pl.name": "Synthetic", "pl.edit": "1"}.get)
    monkeypatch.setattr(area, "playlist_lines", lambda *_: ["/synthetic/a.mp4", "/synthetic/b.mp4"])
    monkeypatch.setattr(area, "playlist_read_rows", Mock(return_value=("stamp", 2)))
    monkeypatch.setattr(area, "playlist_wait_rows", Mock())
    monkeypatch.setattr(area, "playlist_row_focus", Mock())
    area.playlist_remove("1")
    sink.write.assert_called_once()
    assert target.read_bytes() == original
    area.playlist_read_rows.assert_not_called()
    area.playlist_row_focus.assert_not_called()
    assert call("Synthetic", area.playlist_text("removed")) not in area.playlist_notice.call_args_list
    area.playlist_notice.assert_called_once_with("Synthetic", "329")


@pytest.mark.parametrize("write_ok, complete, replace_ok", [(False, False, True), (True, False, True), (True, True, False), (True, True, True)])
def test_playlist_replaces_only_a_complete_write(area, monkeypatch, tmp_path, write_ok, complete, replace_ok):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    target = tmp_path / "playlists/video/synthetic.m3u"
    original = b"#EXTM3U\n/synthetic/a.mp4\n"
    target.write_bytes(original)

    @contextmanager
    def open_stage(filename, mode):
        assert Path(filename) != target
        with open(filename, "wb") as stream:
            def write(data):
                stream.write(data if complete else data[:4])
                return write_ok
            yield SimpleNamespace(write=write)

    area.xbmcvfs.File.side_effect = open_stage
    if not replace_ok:
        monkeypatch.setattr(Path, "replace", Mock(side_effect=PermissionError("Synthetic blocked rename")))
    result = area.playlist_store(path, ["/synthetic/b.mp4"])
    assert result is (write_ok and complete and replace_ok)
    assert target.read_bytes() == (b"#EXTM3U\n/synthetic/b.mp4\n" if result else original)
    assert list(target.parent.iterdir()) == [target]


def test_playlist_cards_use_kodi_directory_api_without_direct_reads(area):
    folder = area.PLAYLIST_MUSIC_FOLDER

    def query(method, params):
        assert method == "Files.GetDirectory"
        if params["directory"] == folder:
            assert params["media"] == "files"
            return {"files": [{"file": folder + "Synthetic.m3u"}, {"file": folder + "Smart.xsp/"}]}
        assert params["directory"] == folder + "Synthetic.m3u" and params["media"] == "music"
        return {"files": [{"file": "/synthetic/a.flac", "filetype": "file"}]}

    area.kodi.call.side_effect = query
    rows = area.playlist_cards("music")
    assert [(row["name"], row["count"]) for row in rows] == [("Smart", "0"), ("Synthetic", "1")]
    area.xbmcvfs.File.assert_not_called()
    area.xbmcvfs.listdir.assert_not_called()


@pytest.mark.parametrize("consent", [False, True])
def test_playlist_edit_requires_confirmation_for_exact_path(area, monkeypatch, tmp_path, consent):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    target = tmp_path / "playlists/video/synthetic.m3u"
    target.write_text("#EXTM3U\n/synthetic/a.mp4\n")
    properties = {"pl.file": path, "pl.edit": "", "pl.name": "Synthetic"}
    monkeypatch.setattr(area, "place", properties.get)
    monkeypatch.setattr(area, "put", properties.__setitem__)
    monkeypatch.setattr(area, "wait_for", lambda *_: True)
    def load_rows():
        properties.update({"pl.count": "1", "pl.0.file": "/synthetic/a.mp4"})
        return "stamp", 1
    monkeypatch.setattr(area, "playlist_read_rows", load_rows)
    area.xbmcgui.Dialog().yesno.return_value = consent
    area.playlist_edit()
    assert area.xbmcgui.Dialog().yesno.call_args.args[1] == str(target)
    assert bool(properties["pl.edit"]) is consent
    if consent:
        area.xbmc.executebuiltin.assert_called_once_with("SetFocus(1305)")
        area.playlist_notice.assert_called_once_with("Synthetic", "Playlist changed. Check the refreshed list.")
    else:
        area.xbmc.executebuiltin.assert_not_called()
        assert area.playlist_lines() == []
        area.xbmcvfs.File.assert_not_called()


def test_extended_playlist_keeps_metadata_attached_when_tracks_move(area):
    original = "#EXTM3U\n#EXTINF:12,First title\n/synthetic/a.mp4\n#EXTINF:34,Second title\n/synthetic/b.mp4\n"
    entries = area.playlists.editable_entries(original)
    reordered = area.playlists.text(area.playlists.moved(entries, 0, 1))
    assert reordered == "#EXTM3U\n#EXTINF:34,Second title\n/synthetic/b.mp4\n#EXTINF:12,First title\n/synthetic/a.mp4\n"
    assert area.playlists.text(area.playlists.removed(entries, 0)) == "#EXTM3U\n#EXTINF:34,Second title\n/synthetic/b.mp4\n"
    assert area.playlists.text([*entries, "/synthetic/c.mp4"]) == original + "/synthetic/c.mp4\n"


@pytest.mark.parametrize("data", [b"#EXTM3U\n#EXTVLCOPT:audio-track=1\n/synthetic/a.mp4\n", b"#EXTM3U\n#EXTINF:12,Orphan\n", b"#EXTM3U\n\xff\n"])
def test_unsupported_playlist_is_not_overwritten(area, tmp_path, data):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    target = tmp_path / "playlists/video/synthetic.m3u"
    target.write_bytes(data)
    assert not area.playlist_store(path, ["/synthetic/replacement.mp4"])
    area.xbmcvfs.File.assert_not_called()
    assert target.read_bytes() == data


def test_playlist_symlink_cannot_be_edited_or_deleted(area, tmp_path):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"outside original")
    link = tmp_path / "playlists/video/synthetic.m3u"
    link.symlink_to(outside)
    assert not area.playlist_store(path, ["/synthetic/replacement.mp4"])
    assert not area.playlist_delete_file(path, "Synthetic")
    area.xbmcvfs.File.assert_not_called()
    area.xbmcvfs.delete.assert_not_called()
    assert link.is_symlink() and outside.read_bytes() == b"outside original"


def test_playlist_directory_symlink_cannot_redirect_access(area, tmp_path):
    folder = tmp_path / "playlists/video"
    outside = tmp_path / "outside"
    outside.mkdir()
    data = b"#EXTM3U\n/synthetic/a.mp4\n"
    (outside / "synthetic.m3u").write_bytes(data)
    folder.rmdir()
    folder.symlink_to(outside, target_is_directory=True)
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    assert area.playlist_entries(path) is None
    assert not area.playlist_store(path, ["/synthetic/replacement.mp4"])
    assert not area.playlist_delete_file(path, "Synthetic")
    area.xbmcvfs.File.assert_not_called()
    area.xbmcvfs.delete.assert_not_called()
    assert (outside / "synthetic.m3u").read_bytes() == data


@pytest.mark.parametrize("metadata, supported", [(b"#EXTINF:12,First title\n", True), (b"#EXTVLCOPT:audio-track=1\n", False)])
def test_add_to_existing_playlist_preserves_or_rejects_metadata(area, monkeypatch, tmp_path, metadata, supported):
    target = tmp_path / "playlists/video/synthetic.m3u"
    original = b"#EXTM3U\n" + metadata + b"/synthetic/a.mp4\n"
    target.write_bytes(original)
    monkeypatch.setattr(area, "ADDING", {"item": {"title": "Synthetic"}, "kind": "movie", "id": 12, "target": "playlist"})
    monkeypatch.setattr(area, "place", {"pick.0.file": "synthetic.m3u"}.get)
    monkeypatch.setattr(area, "files_of", lambda *_: ["/synthetic/b.mp4"])

    @contextmanager
    def open_stage(filename, mode):
        assert Path(filename) != target
        with open(filename, "wb") as stream:
            yield SimpleNamespace(write=lambda data: stream.write(data) == len(data))

    area.xbmcvfs.File.side_effect = open_stage
    area.pick("0")
    assert area.xbmcgui.Dialog().yesno.call_args.args[1] == str(target)
    assert target.read_bytes() == (original + b"/synthetic/b.mp4\n" if supported else original)
    if not supported:
        area.xbmcvfs.File.assert_not_called()
        area.playlist_notice.assert_called_once_with("Synthetic", "40005")


def test_unparseable_playlist_stays_out_of_edit_mode(area, monkeypatch, tmp_path):
    target = tmp_path / "playlists/video/synthetic.m3u"
    target.write_text("#EXTM3U\n#EXTINF:12,Orphan\n")
    properties = {"pl.file": area.PLAYLIST_FOLDER + "synthetic.m3u", "pl.name": "Synthetic", "pl.edit": ""}
    monkeypatch.setattr(area, "place", properties.get)
    monkeypatch.setattr(area, "put", properties.__setitem__)
    area.playlist_edit()
    assert not properties["pl.edit"]
    area.xbmc.executebuiltin.assert_not_called()
    area.playlist_notice.assert_called_once_with("Synthetic", "40005")


def test_playlist_store_keeps_updates_made_after_the_editor_read_it(area, tmp_path):
    path = area.PLAYLIST_FOLDER + "synthetic.m3u"
    target = tmp_path / "playlists/video/synthetic.m3u"
    original = b"#EXTM3U\n/synthetic/a.mp4\n/synthetic/new.mp4\n"
    target.write_bytes(original)
    assert not area.playlist_store(path, [], ["/synthetic/a.mp4"])
    area.xbmcvfs.File.assert_not_called()
    assert target.read_bytes() == original


@pytest.mark.parametrize("replacement", [
    "#EXTM3U\n#EXTINF:34,Second\n/synthetic/b.mp4\n#EXTINF:12,First\n/synthetic/a.mp4\n",
    "#EXTM3U\n#EXTINF:12,Changed title\n/synthetic/a.mp4\n#EXTINF:34,Second\n/synthetic/b.mp4\n",
])
def test_stale_playlist_selection_reloads_without_editing(area, monkeypatch, tmp_path, replacement):
    target = tmp_path / "playlists/video/synthetic.m3u"
    target.write_text("#EXTM3U\n#EXTINF:12,First\n/synthetic/a.mp4\n#EXTINF:34,Second\n/synthetic/b.mp4\n")
    properties = {"pl.file": area.PLAYLIST_FOLDER + "synthetic.m3u", "pl.name": "Synthetic", "pl.edit": "", "pl.count": "2"}
    monkeypatch.setattr(area, "place", lambda key: properties.get(key, ""))
    monkeypatch.setattr(area, "put", properties.__setitem__)
    monkeypatch.setattr(area, "wait_for", lambda *_: True)
    def load_rows():
        entries = area.playlists.editable_entries(target.read_text())
        properties["pl.count"] = str(len(entries))
        for at, entry in enumerate(entries):
            properties[f"pl.{at}.file"] = entry.rsplit("\n", 1)[-1]
        return "stamp", len(entries)
    monkeypatch.setattr(area, "playlist_read_rows", Mock(side_effect=load_rows))
    monkeypatch.setattr(area, "playlist_wait_rows", Mock(return_value=True))
    monkeypatch.setattr(area, "playlist_row_focus", Mock())
    monkeypatch.setattr(area, "playlist_store", Mock(return_value=True))
    area.playlist_edit()
    area.playlist_notice.reset_mock()
    target.write_text(replacement)
    area.playlist_remove("1")
    assert target.read_text() == replacement
    area.playlist_store.assert_not_called()
    area.playlist_notice.assert_called_once_with("Synthetic", "Playlist changed. Check the refreshed list.")
    area.playlist_row_focus.assert_called_once()
    area.playlist_remove("1")
    area.playlist_store.assert_called_once()
    expected = area.playlists.editable_entries(replacement)
    assert area.playlist_store.call_args.args[1:] == (expected[1:], expected)


def test_missing_pillow_does_not_break_backdrop_bake(tmp_path, monkeypatch):
    from lexmedia import backdrops, libraries
    original_import = builtins.__import__

    def no_pillow(name, *args, **kwargs):
        if name == "PIL":
            raise ModuleNotFoundError("Synthetic missing Pillow")
        return original_import(name, *args, **kwargs)

    def query(method, params):
        if method == "VideoLibrary.GetMovies" and params == {"properties": ["art"]}:
            return {"movies": [{"movieid": 1, "art": {"fanart": "image://synthetic/"}}]}
        return {}

    monkeypatch.setattr(builtins, "__import__", no_pillow)
    read = Mock()
    assert backdrops.bake(backdrops.wanted(query, libraries.sound({}), {}), tmp_path, read, lambda: False) == (0, 1, [])
    read.assert_not_called()
    assert not list(tmp_path.glob("*.png"))
