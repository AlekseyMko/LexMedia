import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


@pytest.fixture
def settings(monkeypatch, tmp_path):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        calls = []
        xbmc = Mock(executebuiltin=calls.append)
        xbmc.getCondVisibility.return_value = False
        xbmc.getInfoLabel.return_value = "chapters"
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings.own_keys, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcvfs", Mock(translatePath=lambda path: tmp_path / Path(path).name))
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        area_settings.kodi.home().getProperty.return_value = "video_player_navigation"
        yield area_settings, calls, tmp_path / "zz-lexmedia-choices.xml"


def test_arrow_choice_reloads_the_keymap_even_if_skin_still_reports_chapters(settings):
    area, calls, keymap = settings
    area.set_value("video_player_navigation", "VOLUME")
    assert calls == ["Skin.SetString(player_arrows,volume)", "Action(reloadkeymaps)"]
    assert "<up>VolumeUp</up><down>VolumeDown</down>" in keymap.read_text()


@pytest.mark.parametrize("cancel", [False, True])
def test_rebind_reloads_before_close_unless_cancelled(settings, monkeypatch, cancel):
    area, calls, keymap = settings
    window = area.key_window.Window()
    action = Mock()
    action.getId.return_value = 92 if cancel else 0
    action.getButtonCode.return_value = 0xF04D
    window.doModal = lambda: window.onAction(action)
    window.close = lambda: calls.append("close")
    monkeypatch.setattr(area.key_window, "Window", Mock(return_value=window))
    area.rebind("mute_toggle")
    if cancel:
        assert calls == ["close"]
        assert not keymap.exists()
    else:
        assert calls[-2:] == ["Action(reloadkeymaps)", "close"]
        assert '<key id="61517">Mute</key>' in keymap.read_text()
