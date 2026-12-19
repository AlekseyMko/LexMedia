import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest


LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(LIB))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        flags = set()
        builtin = Mock(side_effect=lambda action, *_: flags.add(action[13:-1]) if action.startswith("Skin.SetBool(") else flags.discard(action[11:-1]) if action.startswith("Skin.Reset(") else None)
        xbmc = Mock()
        xbmc.getCondVisibility.side_effect = lambda condition: condition[16:-1] in flags
        xbmc.executebuiltin = builtin
        dialog = Mock()
        dialog.yesno.return_value = True
        profile, master = tmp_path / "profile", tmp_path / "master"
        filesystem = Mock()
        filesystem.translatePath.side_effect = lambda value: value.replace("special://profile", str(profile)).replace("special://masterprofile", str(master))
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcvfs", filesystem)
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_settings.key_window, "ask", Mock(return_value=0xF04D))
        yield area_settings, flags, builtin, dialog, profile, master


def keyfile(profile):
    return profile / "keymaps/zz-lexmedia-choices.xml"


def statefile(profile):
    return profile / "addon_data/script.lexmedia/keys.json"


def test_declined_toggle_keeps_original_state_and_does_not_access_keymaps(settings):
    area, flags, builtin, dialog, profile, _ = settings
    dialog.yesno.return_value = False
    area.keys_changed("no_player_arrows")
    assert not keyfile(profile).exists() and not statefile(profile).exists()
    assert not flags and not builtin.called
    assert not any("keymaps" in call.args[0] for call in area.xbmcvfs.translatePath.call_args_list)


def test_other_keymaps_are_preserved_and_require_confirmation(settings):
    area, flags, builtin, dialog, profile, master = settings
    for path in (profile / "keymaps/custom.xml", master / "keymaps/custom.xml"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<keymap/>")
    dialog.yesno.side_effect = [True, False, True, True]
    area.keys_changed("no_player_arrows")
    assert not keyfile(profile).exists() and not flags
    area.keys_changed("no_player_arrows")
    assert "<up>VolumeUp</up>" in keyfile(profile).read_text()
    assert flags == {"no_player_arrows"}
    assert dialog.yesno.call_count == 4
    for path in (profile / "keymaps/custom.xml", master / "keymaps/custom.xml"):
        assert path.read_text() == "<keymap/>"
    assert builtin.call_args_list[-1].args[0] == "Action(reloadkeymaps)"


def test_rebinding_duplicate_keeps_original_mapping(settings):
    area, _, _, dialog, profile, _ = settings
    area.rebind("mute_toggle")
    xml = keyfile(profile).read_text()
    area.rebind("play_pause")
    assert keyfile(profile).read_text() == xml
    assert json.loads(statefile(profile).read_text()) == {"mute_toggle": 0xF04D}
    assert dialog.ok.called


def test_reset_removes_owned_file_but_leaves_other_maps(settings):
    area, flags, _, dialog, profile, _ = settings
    area.rebind("mute_toggle")
    area.keys_changed("click_pauses")
    other = profile / "keymaps/lexmedia.xml"
    other.write_text("<keymap/>")
    dialog.yesno.return_value = False
    area.keys_reset()
    assert keyfile(profile).exists() and statefile(profile).exists() and flags
    dialog.yesno.return_value = True
    area.keys_reset()
    assert not keyfile(profile).exists() and not statefile(profile).exists() and not flags
    assert other.read_text() == "<keymap/>"


def test_modified_file_is_never_overwritten_or_removed(settings):
    area, flags, _, dialog, profile, _ = settings
    area.rebind("mute_toggle")
    foreign = "<keymap><global><keyboard><m>Mute</m></keyboard></global></keymap>"
    keyfile(profile).write_text(foreign)
    area.keys_changed("click_pauses")
    area.keys_reset()
    assert keyfile(profile).read_text() == foreign
    assert json.loads(statefile(profile).read_text()) == {"mute_toggle": 0xF04D}
    assert not flags and dialog.ok.called


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_last_override_removes_generated_file_instead_of_writing_an_empty_map(settings, newline):
    area, flags, _, _, profile, _ = settings
    area.keys_changed("click_pauses")
    assert keyfile(profile).is_file() and flags == {"click_pauses"}
    keyfile(profile).write_bytes(keyfile(profile).read_bytes().replace(b"\n", newline))
    area.keys_changed("click_pauses")
    assert not keyfile(profile).exists() and not flags


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_legacy_empty_keymap_can_be_replaced_and_removed(settings, newline):
    area, flags, _, _, profile, _ = settings
    keyfile(profile).parent.mkdir(parents=True)
    keyfile(profile).write_bytes(b"<keymap/>" + newline)
    area.keys_changed("click_pauses")
    assert "<leftclick>PlayPause</leftclick>" in keyfile(profile).read_text()
    area.keys_reset()
    assert not keyfile(profile).exists() and not flags


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_failed_settings_write_rolls_back_keymap(settings, monkeypatch, newline):
    area, _, _, dialog, profile, _ = settings
    area.rebind("mute_toggle")
    original = keyfile(profile).read_bytes().replace(b"\n", newline)
    keyfile(profile).write_bytes(original)
    replace = area.replace_contents
    attempts = []

    def failed(path, contents):
        if path == statefile(profile):
            attempts.append(path)
            raise OSError("read-only")
        replace(path, contents)

    monkeypatch.setattr(area, "replace_contents", failed)
    area.key_window.ask.return_value = 0xF04E
    area.rebind("play_pause")
    assert attempts == [statefile(profile)]
    assert keyfile(profile).read_bytes() == original
    assert json.loads(statefile(profile).read_text()) == {"mute_toggle": 0xF04D}
    assert dialog.ok.called


def test_settings_rows_delegate_toggles_before_making_changes():
    from builder.areas import settings as builder

    entries = builder.entries()
    for row, flag in (("video_player_navigation", "no_player_arrows"), ("click_video_toggles_playback", "click_pauses")):
        assert entries[row]["click"] == f"LexMedia(keys_changed,{flag})"
        assert "then" not in entries[row]
