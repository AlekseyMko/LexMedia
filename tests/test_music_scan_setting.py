import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


@pytest.mark.parametrize("enabled, roots, confirm", [
    (False, (), False), (False, ("/Music", "/Other"), False),
    (False, ("/Music", "/Other"), True), (True, ("/Music",), False),
])
def test_local_music_folder_choice(monkeypatch, enabled, roots, confirm):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_music, area_settings
        dialog = Mock()
        dialog.yesno.return_value = confirm
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_music, "configured_local_music_roots", lambda: roots)
        monkeypatch.setattr(area_music, "local_music_scan_enabled", lambda: enabled)
        grant, revoke = Mock(), Mock()
        monkeypatch.setattr(area_music, "enable_local_music_scan", grant)
        monkeypatch.setattr(area_music, "disable_local_music_scan", revoke)
        area_settings.COMMANDS["local_music_scan"]()
        if enabled:
            revoke.assert_called_once_with()
            dialog.yesno.assert_not_called()
        elif roots:
            assert all(root in dialog.yesno.call_args.args[1] for root in roots)
        else:
            dialog.ok.assert_called_once()
        if confirm:
            grant.assert_called_once_with(roots)
        else:
            grant.assert_not_called()


@pytest.mark.parametrize("enabled, remains_enabled", [(False, False), (False, True), (True, True), (True, False)])
def test_local_music_folder_io_failure_shows_error_and_reads_back_actual_access(monkeypatch, enabled, remains_enabled):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_music, area_settings

        dialog, home, xbmc = Mock(), Mock(), Mock()
        xbmc.getLocalizedString.return_value = "Error writing changes"
        dialog.yesno.return_value = True
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_settings.kodi, "home", lambda: home)
        monkeypatch.setattr(area_music, "configured_local_music_roots", lambda: ("/Music",))
        monkeypatch.setattr(area_music, "local_music_scan_enabled", Mock(side_effect=[enabled, remains_enabled]))
        monkeypatch.setattr(area_music, "enable_local_music_scan", Mock(side_effect=OSError("read-only")))
        monkeypatch.setattr(area_music, "disable_local_music_scan", Mock(side_effect=OSError("read-only")))

        area_settings.local_music_scan()

        dialog.ok.assert_called_once_with("LexMedia", "Error writing changes")
        xbmc.getLocalizedString.assert_called_once_with(329)
        home.setProperty.assert_called_once_with("lm.local_music_scan", "1" if remains_enabled else "")


def test_local_music_folder_access_check_failure_does_not_show_enabled(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_music, area_settings

        dialog, home, xbmc = Mock(), Mock(), Mock()
        xbmc.getLocalizedString.return_value = "Error writing changes"
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_settings.kodi, "home", lambda: home)
        monkeypatch.setattr(area_music, "local_music_scan_enabled", Mock(side_effect=OSError("read-only")))

        area_settings.local_music_scan()

        dialog.ok.assert_called_once_with("LexMedia", "Error writing changes")
        home.setProperty.assert_called_once_with("lm.local_music_scan", "")
