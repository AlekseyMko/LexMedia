import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fake_kodi_library import settings_of_the_skin


@pytest.fixture
def settings(monkeypatch, tmp_path):
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        calls = []
        xbmc = Mock(executebuiltin=lambda command, wait=False: calls.append(command))
        xbmc.getCondVisibility.return_value = False
        xbmc.getInfoLabel.return_value = "chapters"
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings.own_keys, "xbmc", xbmc)
        monkeypatch.setattr(area_settings.own_keys, "xbmcvfs", Mock(translatePath=lambda path: tmp_path / path.split("://")[1]))
        area_settings.kodi.xbmc.executeJSONRPC.side_effect = lambda text: settings_of_the_skin({})
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        area_settings.kodi.home().getProperty.return_value = "video_player_navigation"
        yield area_settings, calls, tmp_path / "masterprofile/keymaps/00-lexmedia.xml"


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
        assert calls[-1] == "close" and "Action(reloadkeymaps)" in calls
        assert '<key id="61517">Mute</key>' in keymap.read_text()
