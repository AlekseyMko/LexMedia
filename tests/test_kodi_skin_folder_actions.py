import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fake_kodi_library import libraries_are


def test_the_view_of_the_titles_is_in_the_sheet_of_the_grouping(monkeypatch):
    skin = Path(__file__).resolve().parents[1] / "kodi-skin"
    monkeypatch.syspath_prepend(str(skin))
    from builder import assemble, template

    sheet = skin / "src/areas/library/windows/Custom_1142_LexMediaSheet.xml"
    window = ET.fromstring(template.fill(sheet.read_text(), assemble.names()))
    group = window.find(".//control[@id='740']")
    rows = {row.findtext("param[@name='id']"): row for row in group.findall("include")}
    assert list(rows) == ["741", "745", "746", "7490", "743", "744"], "the folders are a tab"
    assert rows["7490"].findtext("param[@name='visible']") is None
    for key, action in (("743", "LexMedia(library_view,grid)"), ("744", "LexMedia(library_view,list)")):
        assert rows[key].findtext("param[@name='visible']") is None
        assert rows[key].findtext("param[@name='click']") == action


@pytest.mark.parametrize("library", ["movies", "shows", "cartoons", ""])
def test_view_choice_changes_only_the_current_library(monkeypatch, library):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_library as area

        monkeypatch.setattr(area, "skin_string", lambda name: library)
        settings = {}
        monkeypatch.setattr(area, "skin_set", settings.__setitem__)
        for mode in ("list", "grid"):
            area.COMMANDS["library_view"](mode)
            assert settings == {f"view_{library or 'movies'}": mode}


@pytest.mark.parametrize("shuffle", [True, False])
def test_folder_action_uses_the_pressed_row_and_rejects_files(monkeypatch, shuffle):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_library as area

        rows = [{"folder": n != 9, "path": f"/videos/{n}/", "stamp": f"w.{n}"} for n in range(12)]
        libraries_are(monkeypatch, area)
        monkeypatch.setattr(area, "current_library", lambda: "shows")
        monkeypatch.setitem(area.WRITINGS, "tree", [(0, "shows", rows)])
        monkeypatch.setattr(area, "tree_state", lambda name: {"media_paths": {"/videos/8/episode.mkv", "/videos/80/other.mkv"}})
        monkeypatch.setattr(area.kodi, "call", lambda method, params: {})
        start = Mock()
        monkeypatch.setattr(area, "start_playlist", start)
        for row in (9, 12, 8):
            area.COMMANDS["tree_play"]("shuffle" if shuffle else "play", f"w.{row}")
        start.assert_called_once_with(["/videos/8/episode.mkv"], False, shuffled=shuffle)
