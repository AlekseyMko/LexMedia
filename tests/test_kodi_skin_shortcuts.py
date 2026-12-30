import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fake_kodi_library import settings_of_the_skin
from test_kodi_skin_calls import split_by_kodi


LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
RELOAD = "Action(reloadkeymaps)"


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(LIB))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        flags, strings = {"own_keys"}, {}

        def skin(action, *_):
            name, _, value = action.partition("(")[2][:-1].partition(",")
            if action.startswith("Skin.SetBool("):
                flags.add(name)
            elif action.startswith("Skin.SetString("):
                strings[name] = split_by_kodi(action)[1]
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
        shipped = tmp_path / "keymap.xml"
        shipped.write_text("<keymap><FullscreenVideo><keyboard><return>PlayPause</return><up>OSD</up><down>OSD</down></keyboard></FullscreenVideo></keymap>")
        monkeypatch.setattr(area_settings.own_keys, "SHIPPED", shipped)
        xbmc.executeJSONRPC.side_effect = lambda text: settings_of_the_skin(strings)
        for module in (area_settings, area_settings.own_keys):
            monkeypatch.setattr(module, "xbmc", xbmc)
            monkeypatch.setattr(module, "xbmcvfs", filesystem)
        for module in (area_settings.library_list, area_settings.kodi):
            monkeypatch.setattr(module, "xbmc", xbmc)
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=Mock(return_value=dialog)))
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        ask = Mock(side_effect=lambda on_key: on_key(ask.code))
        ask.code = 0xF04D
        monkeypatch.setattr(area_settings.key_window, "ask", ask)
        yield area_settings, flags, builtin, dialog, profile, master


def keyfile(master):
    return master / "keymaps/00-lexmedia.xml"


def statefile(profile):
    return profile / "addon_data/script.lexmedia/keys.json"


def does(master, device="keyboard"):
    if not keyfile(master).exists():
        return {}
    return {key.get("id", key.tag): key.text for key in ET.parse(keyfile(master)).getroot().iterfind(f"FullscreenVideo/{device}/*")}


OURS = {"return": "PlayPause", "up": "OSD", "down": "OSD"}
VOLUME = {"up": "VolumeUp", "down": "VolumeDown"}


def test_a_choice_is_saved_at_once_and_leaves_the_files_of_others_alone(settings):
    area, flags, builtin, dialog, profile, master = settings
    others = (profile / "keymaps/custom.xml", master / "keymaps/custom.xml")
    for path in others:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<keymap/>")
    area.set_value("video_player_navigation", "VOLUME")
    assert does(master) == {**OURS, **VOLUME}
    assert area.skin_string("player_arrows") == "volume"
    assert not dialog.yesno.called and not dialog.ok.called
    assert [path.read_text() for path in others] == ["<keymap/>"] * 2
    assert builtin.call_args_list[-1].args[0] == RELOAD


@pytest.mark.parametrize("own, first, second", [(True, "ok_menu", "ok_pause"), (False, "ok_pause", "ok_menu")])
def test_the_switch_of_ok_turns_what_ok_does_now_whoever_the_keys_belong_to(settings, own, first, second):
    area, flags, _, _, _, master = settings
    if not own:
        flags.discard("own_keys")
    action = {"ok_menu": "OSD", "ok_pause": "PlayPause"}
    area.keys_changed("ok_menu")
    assert flags - {"own_keys"} == {first} and does(master)["return"] == action[first]
    area.keys_changed("ok_menu")
    assert flags - {"own_keys"} == {second} and does(master)["return"] == action[second]


def test_the_menu_chosen_for_up_and_down_holds_with_the_keys_of_kodi(settings):
    area, flags, _, _, _, master = settings
    flags.clear()
    area.set_value("video_player_navigation", "MENU")
    assert does(master) == {"up": "OSD", "down": "OSD"} and area.skin_string("player_arrows") == "menu"


def test_rebinding_duplicate_keeps_original_mapping(settings):
    area, _, _, dialog, profile, master = settings
    area.rebind("mute_toggle")
    before = keyfile(master).read_bytes()
    area.rebind("play_pause")
    assert keyfile(master).read_bytes() == before and does(master)["61517"] == "Mute"
    assert json.loads(statefile(profile).read_text()) == {"mute_toggle": 0xF04D}
    assert dialog.ok.called


@pytest.mark.parametrize("own", [True, False])
def test_reset_leaves_the_usual_keys_and_other_maps(settings, own):
    area, flags, _, dialog, profile, master = settings
    if not own:
        flags.discard("own_keys")
    area.rebind("mute_toggle")
    area.keys_changed("click_pauses")
    area.keys_changed("ok_menu")
    area.set_value("video_player_navigation", "CHAPTERS")
    other = profile / "keymaps/other.xml"
    other.parent.mkdir(parents=True)
    other.write_text("<keymap/>")
    area.keys_reset()
    assert does(master) == (OURS if own else {}) and does(master, "mouse") == {}
    assert own or does(master, "touch") == {"longpress": "noop"}
    assert not statefile(profile).exists() and flags == ({"own_keys"} if own else set()) and area.skin_string("player_arrows") == ""
    assert other.read_text() == "<keymap/>"


def test_the_names_of_the_keys_are_asked_for_in_one_question(settings):
    """Eleven actions in 24 languages, and Kodi may be loading a window, see kodi.skin_strings."""
    area, _, builtin, *_ = settings
    labels, questions = area.xbmc.getInfoLabel, area.xbmc.executeJSONRPC
    tails = ["", *(f"_{area.languages.slug(code)}" for code in area.languages.CODES[1:])]
    names, every = {f"key_mute_toggle{tail}" for tail in tails}, [f"key_{action}{tail}" for action in area.shortcuts.ACTIONS for tail in tails]
    questions.side_effect = lambda text: settings_of_the_skin({name: labels.side_effect(f"Skin.String({name})") for name in every})
    for change, command in ((lambda: area.rebind("mute_toggle"), "Skin.SetString"), (area.keys_reset, "Skin.Reset"), (area.keys_reset, None)):
        for asked in (labels, questions, builtin):
            asked.reset_mock()
        change()
        told = [call.args[0] for call in builtin.call_args_list if "(key_" in call.args[0]]
        assert {split_by_kodi(one)[0] for one in told} == (names if command else set()) and all(one.startswith(f"{command}(") for one in told)
        assert questions.call_count == 1 and not [call for call in labels.call_args_list if "(key_" in call.args[0]]


@pytest.mark.parametrize("broken", ["keymap", "state"])
def test_a_key_that_cannot_be_saved_changes_nothing_and_says_so(settings, monkeypatch, broken):
    area, _, _, dialog, profile, master = settings
    area.rebind("mute_toggle")
    before = keyfile(master).read_bytes()
    replace = area.own_keys.replace_contents
    target = keyfile(master) if broken == "keymap" else statefile(profile)

    def failed(path, contents):
        if path == target:
            raise OSError("read-only")
        replace(path, contents)

    monkeypatch.setattr(area.own_keys, "replace_contents", failed)
    area.key_window.ask.code = 0xF04E
    area.rebind("play_pause")
    assert keyfile(master).read_bytes() == before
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
