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

        flags, strings = set(), {}

        def skin(action, *_):
            name, _, value = action.partition("(")[2][:-1].partition(",")
            if action.startswith("Skin.SetBool("):
                flags.add(name)
            elif action.startswith("Skin.SetString("):
                strings[name] = value
            elif action.startswith("Skin.Reset("):
                flags.discard(name)
                strings.pop(name, None)

        builtin = Mock(side_effect=skin)
        xbmc = Mock()
        xbmc.getCondVisibility.side_effect = lambda condition: condition[16:-1] in flags
        xbmc.getInfoLabel.side_effect = lambda label: strings.get(label[12:-1], "")
        xbmc.executebuiltin = builtin
        dialog = Mock()
        profile, master = tmp_path / "profile", tmp_path / "master"
        filesystem = Mock()
        filesystem.translatePath.side_effect = lambda value: value.replace("special://profile", str(profile)).replace("special://masterprofile", str(master))
        monkeypatch.setattr(area_settings, "xbmc", xbmc)
        monkeypatch.setattr(area_settings.own_keys, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcvfs", filesystem)
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        ask = Mock(side_effect=lambda on_key: on_key(ask.code))
        ask.code = 0xF04D
        monkeypatch.setattr(area_settings.key_window, "ask", ask)
        yield area_settings, flags, builtin, dialog, profile, master


def keyfile(profile):
    return profile / "keymaps/zz-lexmedia-choices.xml"


def statefile(profile):
    return profile / "addon_data/script.lexmedia/keys.json"


def test_a_choice_is_saved_at_once_and_leaves_the_files_of_others_alone(settings):
    area, flags, builtin, dialog, profile, master = settings
    others = (profile / "keymaps/custom.xml", master / "keymaps/custom.xml")
    for path in others:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<keymap/>")
    area.choose_arrows("volume")
    assert "<up>VolumeUp</up>" in keyfile(profile).read_text()
    assert area.skin_string("player_arrows") == "volume"
    assert not dialog.yesno.called and not dialog.ok.called
    assert [path.read_text() for path in others] == ["<keymap/>"] * 2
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
    area.choose_arrows("chapters")
    other = profile / "keymaps/lexmedia.xml"
    other.write_text("<keymap/>")
    area.keys_reset()
    assert not keyfile(profile).exists() and not statefile(profile).exists() and not flags and area.skin_string("player_arrows") == ""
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
    area.key_window.ask.code = 0xF04E
    area.rebind("play_pause")
    assert attempts == [statefile(profile)]
    assert keyfile(profile).read_bytes() == original
    assert json.loads(statefile(profile).read_text()) == {"mute_toggle": 0xF04D}
    assert dialog.ok.called


def test_settings_rows_delegate_toggles_before_making_changes():
    from builder.areas import settings as builder

    entries = builder.entries()
    switches = {row["id"]: row for row in builder.page_rows("player_buttons")} | {"click_video_toggles_playback": entries["click_video_toggles_playback"]}
    for row, switch in (("ok_menu", "ok_menu"), ("click_video_toggles_playback", "click_pauses")):
        assert switches[row]["click"] == f"LexMedia(keys_changed,{switch})"
        assert "then" not in switches[row]
    arrows = entries["video_player_navigation"]
    assert arrows["keymap"] is True and "then" not in arrows and "click" not in arrows


SWITCH_ERA_MUTE = '<?xml version="1.0" encoding="UTF-8"?>\n<keymap>\n<FullscreenVideo><keyboard>{}<key id="61517">Mute</key></keyboard></FullscreenVideo>\n</keymap>\n'
SWITCH_ERA_VOLUME = '<?xml version="1.0" encoding="UTF-8"?>\n<keymap>\n<FullscreenVideo><keyboard><up>VolumeUp</up><down>VolumeDown</down></keyboard></FullscreenVideo>\n</keymap>\n'


def switch_era_profile(profile, written):
    statefile(profile).parent.mkdir(parents=True)
    statefile(profile).write_text(json.dumps({"mute_toggle": 0xF04D}))
    keyfile(profile).parent.mkdir(parents=True)
    keyfile(profile).write_text(written)


@pytest.mark.parametrize("arrows", ["<up>VolumeUp</up><down>VolumeDown</down>", ""])
def test_file_written_by_the_up_and_down_switch_is_rewritten_under_the_arrows_choice(settings, arrows):
    area, flags, _, dialog, profile, _ = settings
    switch_era_profile(profile, SWITCH_ERA_MUTE.format(arrows))
    area.keys_changed("ok_menu")
    text = keyfile(profile).read_text()
    assert "<return>OSD</return>" in text and '<key id="61517">Mute</key>' in text and "Volume" not in text
    assert flags == {"ok_menu"} and not dialog.ok.called


def test_switch_era_file_for_other_keys_stays_foreign(settings):
    area, flags, _, dialog, profile, _ = settings
    switch_era_profile(profile, SWITCH_ERA_VOLUME)
    area.keys_changed("ok_menu")
    assert keyfile(profile).read_text() == SWITCH_ERA_VOLUME
    assert not flags and dialog.ok.called


WITHOUT_REMOTE = '<?xml version="1.0" encoding="UTF-8"?>\n<keymap>\n<FullscreenVideo><keyboard><return>OSD</return><enter>OSD</enter><up>VolumeUp</up><down>VolumeDown</down></keyboard></FullscreenVideo>\n</keymap>\n'


def test_the_choices_hold_for_a_remote_over_hdmi_too(settings):
    area, _, _, _, profile, _ = settings
    area.keys_changed("ok_menu")
    area.choose_arrows("chapters")
    assert "<remote><select>OSD</select><up>ChapterOrBigStepForward</up><down>ChapterOrBigStepBack</down></remote>" in keyfile(profile).read_text()


def test_a_file_from_before_the_remotes_gets_them_at_the_start(settings):
    area, flags, builtin, dialog, profile, _ = settings
    area.keys_changed("ok_menu")
    area.choose_arrows("volume")
    now = keyfile(profile).read_text()
    keyfile(profile).write_text(WITHOUT_REMOTE)
    builtin.reset_mock()
    area.renew_keys()
    area.renew_keys()
    assert keyfile(profile).read_text() == now
    assert [call.args[0] for call in builtin.call_args_list] == ["Action(reloadkeymaps)"]


@pytest.mark.parametrize("text", [None, "<keymap/>"])
def test_the_start_leaves_a_missing_or_changed_file_alone_and_says_nothing(settings, text):
    area, _, builtin, dialog, profile, _ = settings
    area.keys_changed("ok_menu")
    keyfile(profile).unlink()
    if text:
        keyfile(profile).write_text(text)
    builtin.reset_mock()
    area.renew_keys()
    assert (keyfile(profile).read_text() if text else keyfile(profile).exists()) == (text or False)
    assert not dialog.ok.called and not builtin.called


def test_a_file_from_before_the_remotes_is_still_ours(settings):
    area, flags, _, dialog, profile, _ = settings
    area.keys_changed("ok_menu")
    area.choose_arrows("volume")
    keyfile(profile).write_text(WITHOUT_REMOTE)
    area.keys_changed("ok_menu")
    assert not flags and not dialog.ok.called and "<remote><up>VolumeUp</up><down>VolumeDown</down></remote>" in keyfile(profile).read_text()


def test_choices_that_cannot_be_read_do_not_stop_the_start(settings, monkeypatch):
    area, _, builtin, dialog, _, _ = settings
    area.keys_changed("ok_menu")
    monkeypatch.setattr(area, "file_contents", Mock(side_effect=PermissionError))
    area.renew_keys()
    assert not dialog.ok.called
