"""LexMedia's keys lie in Kodi's folder only while LexMedia is the skin and its helper runs."""
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
OLD = b"<keymap>released</keymap>\n"
SHIPPED = b"""<keymap>
<home><keyboard><menu>LexMedia</menu></keyboard></home>
<FullscreenVideo><keyboard><escape>Stop</escape><return>PlayPause</return><return mod="longpress">Hold</return><enter>PlayPause</enter><up>OSD</up><down>OSD</down></keyboard>
<remote><back>Stop</back><select>PlayPause</select><up>OSD</up><down>OSD</down></remote></FullscreenVideo>
</keymap>
"""
RELOAD = "Action(reloadkeymaps)"
KODIS = b"".join([b"<keymap>", *(b"<%s><touch><longpress>noop</longpress></touch></%s>" % (window, window) for window in (b"FullscreenVideo", b"VideoOSD")),
                  b'<window1142><touch><swipe direction="up">NotifyAll(script.lexmedia,turn_page|Down)</swipe>',
                  b'<swipe direction="down">NotifyAll(script.lexmedia,turn_page|Up)</swipe></touch><keyboard><escape>Back</escape></keyboard></window1142></keymap>'])


@pytest.fixture
def kodi(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    kodi = Mock(skin="skin.lexmedia", kept={"own_keys", "own_keys_asked"}, asking=False, closing=0, resting=True, calls=[], profile=tmp_path / "profile/keymaps", master=tmp_path / "master/keymaps")

    def told(command, wait=False):
        """Kodi drops every action while a dialog closes."""
        setting = re.fullmatch(r"Skin.(SetBool|SetString|Reset)\((\w+),?(.*)\)", command)
        if setting:
            how, name, value = setting.groups()
            (kodi.kept.discard if how == "Reset" else kodi.kept.add)(name)
            kodi.strings[name] = value
        elif not kodi.closing:
            kodi.calls.append(command)

    def passes(_):
        kodi.closing = max(0, kodi.closing - 1)
    kodi.dialog, kodi.leaves, kodi.language, kodi.strings = Mock(), False, "English", {}
    kodi.marks = {}

    def window(number):
        """A window of the skin's own. Kodi makes it anew when it loads the skin again."""
        return Mock(setProperty=kodi.marks.__setitem__, getProperty=lambda name: kodi.marks.get(name, ""))
    monkeypatch.setitem(sys.modules, "xbmcgui", Mock(Dialog=lambda: kodi.dialog, Window=window, DLG_YESNO_YES_BTN=11))
    # a monitor that is made after the question does not hear that Kodi ends
    xbmc = Mock(Monitor=lambda: Mock(waitForAbort=lambda _, there=kodi.dialog.yesno.called: kodi.leaves and not there), getLanguage=lambda _: kodi.language, ENGLISH_NAME=2, executebuiltin=told, getSkinDir=lambda: kodi.skin, sleep=passes,
                getInfoLabel=lambda asked: kodi.strings.get(asked[len("Skin.String("):-1], ""), getCondVisibility=lambda asked: asked[len("Skin.HasSetting("):-1] in kodi.kept if asked.startswith("Skin.HasSetting(") else {
        "Window.IsActive(home) + !System.HasActiveModalDialog + !Player.HasMedia + System.IdleTime(3)": kodi.resting, "Window.IsActive(yesnodialog)": kodi.asking,
        "System.HasVisibleModalDialog + !System.HasActiveModalDialog": kodi.closing > 0}[asked])
    monkeypatch.setitem(sys.modules, "xbmc", xbmc)
    folders = {"special://profile/keymaps/": kodi.profile, "special://masterprofile/keymaps/": kodi.master, "special://profile/addon_data/script.lexmedia/keys.json": tmp_path / "keys.json"}
    monkeypatch.setitem(sys.modules, "xbmcvfs", Mock(translatePath=lambda path: str(folders[path])))
    from lexmedia import own_keys
    shipped = tmp_path / "keymap.xml"
    shipped.write_bytes(SHIPPED)
    monkeypatch.setattr(own_keys, "SHIPPED", shipped)
    monkeypatch.setattr(own_keys, "RELEASED", {hashlib.sha256(OLD).hexdigest()})
    kodi.new, kodi.ask = own_keys.Keys, own_keys.ask
    kodi.file = kodi.master / own_keys.NAME
    kodi.copied, kodi.chosen, kodi.bound = kodi.profile / own_keys.COPIED, kodi.profile / own_keys.CHOSEN, tmp_path / "keys.json"
    return kodi


def found(path):
    return path.read_bytes() if path.exists() else None


def test_the_keys_are_there_right_after_the_start_and_kodi_reads_them_once(kodi):
    keys = kodi.new()
    keys.settle()
    keys.settle()
    assert found(kodi.file) == SHIPPED
    assert kodi.calls == [RELOAD]


def test_kodi_reads_the_keys_before_all_files_of_the_viewer_whatever_the_profile(kodi):
    """Kodi reads the folder of the master profile first, for every profile."""
    kodi.new().settle()
    assert found(kodi.file) == SHIPPED and not kodi.profile.exists()


def test_an_older_file_is_brought_up_to_date(kodi):
    kodi.master.mkdir(parents=True)
    kodi.file.write_bytes(b"<keymap>older</keymap>")
    kodi.new().settle()
    assert found(kodi.file) == SHIPPED


@pytest.mark.parametrize("change, left", [({"skin": "skin.estuary"}, None), ({"kept": {"own_keys_asked"}}, KODIS)])
def test_another_skin_or_the_switch_takes_them_away_and_they_come_back(kodi, change, left):
    keys = kodi.new()
    keys.settle()
    before = {name: getattr(kodi, name) for name in change}
    kodi.configure_mock(**change)
    keys.settle()
    assert found(kodi.file) == left
    kodi.configure_mock(**before)
    keys.settle()
    assert found(kodi.file) == SHIPPED
    assert kodi.calls == [RELOAD] * 3


def test_the_end_of_the_helper_takes_them_away(kodi):
    keys = kodi.new()
    keys.settle()
    keys.leave()
    assert found(kodi.file) is None
    assert kodi.calls == [RELOAD] * 2


def test_what_a_crash_has_left_under_another_skin_goes_at_the_next_start(kodi):
    kodi.new().settle()
    kodi.skin = "skin.estuary"
    kodi.new().settle()
    assert found(kodi.file) is None
    assert kodi.calls == [RELOAD] * 2


def test_nothing_is_touched_where_nothing_is_to_do(kodi):
    kodi.skin = "skin.estuary"
    keys = kodi.new()
    keys.settle()
    keys.leave()
    assert not kodi.profile.exists() and not kodi.master.exists()
    assert kodi.calls == []


def test_the_keys_wait_until_the_viewer_has_kept_the_skin(kodi):
    kodi.asking = True
    keys = kodi.new()
    keys.settle()
    assert found(kodi.file) is None
    kodi.asking = False
    keys.settle()
    assert found(kodi.file) == SHIPPED


def test_kodi_hears_of_the_keys_though_the_question_about_the_skin_is_still_closing(kodi):
    kodi.closing = 3
    kodi.new().settle()
    assert kodi.calls == [RELOAD]


def test_a_dialog_that_is_long_in_closing_does_not_hold_the_helper_and_kodi_hears_of_the_keys_later(kodi):
    kodi.closing = 10 ** 9
    keys = kodi.new()
    keys.settle()
    assert found(kodi.file) == SHIPPED
    kodi.closing = 0
    keys.settle()
    keys.settle()
    assert kodi.calls == [RELOAD]


def test_keys_that_could_not_be_taken_away_go_at_the_next_look(kodi, monkeypatch):
    keys = kodi.new()
    keys.settle()
    replace, module = sys.modules["lexmedia.own_keys"].replace_contents, sys.modules["lexmedia.own_keys"]
    monkeypatch.setattr(module, "replace_contents", Mock(side_effect=PermissionError))
    kodi.skin = "skin.estuary"
    keys.settle()
    assert found(kodi.file) == SHIPPED
    monkeypatch.setattr(module, "replace_contents", replace)
    keys.leave()
    assert found(kodi.file) is None
    assert kodi.calls == [RELOAD] * 2


def test_a_copy_that_cannot_be_removed_does_not_keep_the_new_keys_away(kodi, monkeypatch):
    kodi.copied.parent.mkdir(parents=True)
    kodi.copied.write_bytes(OLD)
    unlink = Path.unlink

    def locked(path, **how):
        if path == kodi.copied:
            raise PermissionError
        unlink(path, **how)

    monkeypatch.setattr(Path, "unlink", locked)
    kodi.new().settle()
    assert found(kodi.file) == SHIPPED
    assert kodi.calls == [RELOAD]


def test_the_copy_stays_when_the_new_keys_cannot_be_written(kodi, monkeypatch):
    kodi.copied.parent.mkdir(parents=True)
    kodi.copied.write_bytes(OLD)
    monkeypatch.setattr(sys.modules["lexmedia.own_keys"], "replace_contents", Mock(side_effect=OSError))
    kodi.new().settle()
    assert found(kodi.copied) == OLD


def test_a_folder_that_stays_closed_is_told_once(kodi, monkeypatch):
    module = sys.modules["lexmedia.own_keys"]
    monkeypatch.setattr(module, "replace_contents", Mock(side_effect=PermissionError))
    keys = kodi.new()
    keys.settle()
    keys.settle()
    assert module.xbmc.log.call_count == 1


@pytest.mark.parametrize("folder", ["profile", "master"])
@pytest.mark.parametrize("contents, kept", [(OLD, False), (OLD.replace(b"\n", b"\r\n"), False), (SHIPPED, False), (b"<keymap>changed by hand</keymap>", True)])
def test_a_copied_file_goes_only_when_it_is_known(kodi, folder, contents, kept):
    copied = getattr(kodi, folder) / kodi.copied.name
    copied.parent.mkdir(parents=True)
    copied.write_bytes(contents)
    kodi.new().settle()
    assert found(copied) == (contents if kept else None)


def test_the_files_of_the_viewer_are_read_after_ours(kodi):
    names = [kodi.file.name, "gen.xml", "keyboard.xml", kodi.copied.name]
    assert sorted(names, key=str.lower) == names


def test_a_folder_that_cannot_be_written_does_not_stop_the_helper(kodi):
    kodi.master.parent.mkdir(parents=True)
    kodi.master.write_text("not a folder")
    kodi.new().settle()
    assert kodi.calls == []


def test_the_helper_carries_the_keys_and_knows_every_released_file(skin_built):
    lib = skin_built.parent / "script.lexmedia/resources/lib/lexmedia"
    assert (lib / "keymap.xml").read_text() == (skin_built.parent / "lexmedia.xml").read_text()
    assert len(set(re.findall(r'"([0-9a-f]{64})"', (lib / "own_keys.py").read_text()))) == 4


def test_kodis_own_keys_stay_until_the_viewer_has_said_yes(kodi):
    kodi.kept = set()
    kodi.new().settle()
    assert found(kodi.file) == KODIS and kodi.calls == [RELOAD]


def test_the_question_comes_once_when_the_viewer_rests_on_the_home_screen(kodi):
    kodi.kept, kodi.resting = set(), False
    keys = kodi.new()
    assert not keys.to_ask()
    kodi.resting = True
    assert keys.to_ask()
    assert not keys.to_ask()  # the window is still opening


@pytest.mark.parametrize("change", [{"skin": "skin.estuary"}, {"kept": {"own_keys_asked"}}, {"kept": {"own_keys"}}])
def test_nobody_is_asked_in_another_skin_after_an_answer_or_with_the_keys_on(kodi, change):
    kodi.configure_mock(**{"kept": set(), **change})
    assert not kodi.new().to_ask()


@pytest.mark.parametrize("answer, kept", [(True, {"own_keys", "own_keys_asked"}), (False, {"own_keys_asked"})])
def test_the_answer_holds_and_back_is_a_no(kodi, answer, kept):
    kodi.kept = set()
    kodi.dialog.yesno.return_value = answer
    kodi.ask()
    assert kodi.kept == kept
    assert not kodi.new().to_ask()
    kodi.new().settle()
    assert found(kodi.file) == (SHIPPED if answer else KODIS)


def test_kodi_that_ends_with_the_question_open_asks_again_at_the_next_start(kodi):
    kodi.kept, kodi.leaves = set(), True
    kodi.dialog.yesno.return_value = False
    kodi.ask()
    assert kodi.kept == set() and kodi.new().to_ask()


def test_a_skin_that_kodi_loads_anew_closes_the_question_without_an_answer(kodi):
    """An update of the skin does that, and Kodi says no for the viewer."""
    kodi.kept = set()

    def closed(*_, **__):
        kodi.marks.clear()
        return False
    kodi.dialog.yesno.side_effect = closed
    keys = kodi.new()
    assert keys.to_ask()
    kodi.ask()
    assert kodi.kept == set() and keys.to_ask()


def test_a_skin_of_before_that_has_no_place_for_the_question_is_left_in_peace(kodi, monkeypatch):
    """An update brings the helper first. The question waits until Kodi has loaded the new skin too."""
    kodi.kept = set()
    keys, window, kodi.waited = kodi.new(), sys.modules["xbmcgui"].Window, []
    monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: Mock(waitForAbort=lambda seconds: kodi.waited.append(seconds)))
    monkeypatch.setattr(sys.modules["xbmcgui"], "Window", Mock(side_effect=RuntimeError("Window id does not exist")))
    assert keys.to_ask()
    kodi.ask()
    kodi.dialog.yesno.assert_not_called()
    assert kodi.kept == set() and kodi.waited == [10]
    monkeypatch.setattr(sys.modules["xbmcgui"], "Window", window)
    assert keys.to_ask()
    kodi.ask()
    kodi.dialog.yesno.assert_called_once()


def test_who_has_turned_the_keys_on_and_off_is_not_asked(kodi):
    kodi.kept = {"own_keys"}
    keys = kodi.new()
    assert not keys.to_ask()
    kodi.kept.discard("own_keys")
    assert not keys.to_ask()


@pytest.mark.parametrize("folder", ["profile", "master"])
@pytest.mark.parametrize("contents", [OLD, b"<keymap>changed by hand</keymap>"])
def test_who_has_copied_the_keys_before_keeps_them_without_a_question(kodi, folder, contents):
    kodi.kept = set()
    copied = getattr(kodi, folder) / kodi.copied.name
    copied.parent.mkdir(parents=True)
    copied.write_bytes(contents)
    keys = kodi.new()
    assert not keys.to_ask()
    keys.settle()
    assert found(kodi.file) == SHIPPED
    assert kodi.kept == {"own_keys", "own_keys_asked"}


def test_a_copy_made_after_a_no_does_not_turn_the_switch(kodi):
    kodi.kept = {"own_keys_asked"}
    kodi.copied.parent.mkdir(parents=True)
    kodi.copied.write_bytes(OLD)
    keys = kodi.new()
    keys.settle()
    assert not keys.to_ask() and found(kodi.file) == KODIS and found(kodi.copied) == OLD


def offers():
    return json.loads((ROOT / "kodi-skin/script/resources/i18n/helper.json").read_text())["key_offer"]["TEXT"]


def captions():
    from builder.areas import settings
    hub = {row["id"]: row for row in settings.page_rows("hub")}
    return [settings.own("settings_title"), hub["video_player_controls"].get("heading") or hub["video_player_controls"]["sectionTitle"], hub["player_buttons"]["title"]]


def test_the_question_says_where_the_switch_is_in_the_words_of_the_settings():
    names = captions()
    offered = offers()
    assert offered.keys() == names[0].keys()
    assert [(language, name[language]) for language in offered for name in names if name[language] not in offered[language]["outro"]] == []


def test_the_question_fits_its_window(kodi):
    from builder.assemble import widths
    from lexmedia import own_keys, wrap
    faces = {name: wrap.Face(table) for name, table in widths().items()}
    wide, long = [], []
    for language, said in offers().items():
        wide += [(language, said["title"])] if faces["Bold"].width(said["title"], 24) > 432 else []
        rows = max(len(wrap.lines(faces["Regular"], own_keys.question(said, *chosen), 16, 432, 1.045)) for chosen in ((False, False), (True, False), (False, True), (True, True)))
        long += [(language, rows)] if rows * 24 > 440 else []
    assert wide == [] and long == []


def test_the_question_is_in_the_language_of_kodi(kodi):
    kodi.language = "German"
    kodi.ask()
    said = offers()["de"]
    assert kodi.dialog.yesno.call_args.args[0] == said["title"] and kodi.dialog.yesno.call_args.args[1].startswith(said["intro"])
    assert kodi.dialog.yesno.call_args.kwargs == {"nolabel": "Kodi", "yeslabel": "LexMedia", "defaultbutton": 11}


@pytest.mark.parametrize("kept, strings, promised", [
    (set(), {}, ["ok", "arrows", "hold_ok", "hold_back"]),
    (set(), {"player_arrows": "volume"}, ["ok", "hold_ok", "hold_back"]),
    ({"ok_menu"}, {}, ["arrows", "hold_ok", "hold_back"]),
    ({"ok_pause"}, {"player_arrows": "chapters"}, ["hold_ok", "hold_back"]),
    ({"click_pauses"}, {}, ["ok", "arrows", "hold_ok", "hold_back"])])
def test_the_question_promises_nothing_that_the_viewer_has_chosen_otherwise(kodi, kept, strings, promised):
    kodi.kept, kodi.strings = kept, strings
    kodi.ask()
    said, text = offers()["en"], kodi.dialog.yesno.call_args.args[1]
    assert [name for name in ("ok", "arrows", "hold_ok", "hold_back") if said[name] in text] == promised
    assert (said["kept"] in text) == (len(promised) < 4) and text.endswith(said["outro"])
    assert f"\n\n[B]{said['heading']}[/B]\n" in text


def test_the_question_can_be_called(kodi, monkeypatch):
    for name in ("xbmcaddon", "xbmcplugin"):
        monkeypatch.setitem(sys.modules, name, Mock())
    from lexmedia import area_shared
    assert area_shared.COMMANDS["key_offer"] is kodi.ask


CHOSE_VOLUME = b"""<?xml version="1.0" encoding="UTF-8"?>
<keymap>
<FullscreenVideo><keyboard><up>VolumeUp</up><down>VolumeDown</down></keyboard></FullscreenVideo>
</keymap>
"""  # as 0.2.0 wrote it


def does(kodi, device="keyboard"):
    """What the keys do during a video, {} without a file."""
    if not kodi.file.exists():
        return {}
    return {key.tag + key.get("mod", "") + key.get("id", ""): key.text for key in ET.parse(kodi.file).getroot().iterfind(f"FullscreenVideo/{device}/*")}


OURS = {"escape": "Stop", "return": "PlayPause", "returnlongpress": "Hold", "enter": "PlayPause", "up": "OSD", "down": "OSD"}
VOLUME = {"up": "VolumeUp", "down": "VolumeDown"}


def chose_volume(kodi):
    kodi.strings["player_arrows"] = "volume"
    kodi.chosen.parent.mkdir(parents=True, exist_ok=True)
    kodi.chosen.write_bytes(CHOSE_VOLUME)


@pytest.mark.parametrize("copied, chosen, answer, keys", [
    (True, False, None, OURS), (True, True, None, {**OURS, **VOLUME}),
    (False, True, True, {**OURS, **VOLUME}), (False, True, False, VOLUME),
    (False, False, True, OURS), (False, False, False, {})])
def test_all_keys_end_in_one_file_and_what_the_viewer_chose_before_stays(kodi, copied, chosen, answer, keys):
    kodi.kept = set()
    if chosen:
        chose_volume(kodi)
    if copied:
        kodi.copied.parent.mkdir(parents=True, exist_ok=True)
        kodi.copied.write_bytes(OLD)
    service = kodi.new()
    service.settle()
    if not copied:
        assert does(kodi) == (VOLUME if chosen else {}), "until the answer Kodi's keys stay, with what was chosen before"
    assert service.to_ask() == (answer is not None)
    if answer is not None:
        kodi.dialog.yesno.return_value = answer
        kodi.ask()
    service.settle()
    assert does(kodi) == keys
    assert not kodi.copied.exists() and not kodi.chosen.exists()


def old_file(*parts):
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<keymap>\n<FullscreenVideo>{"".join(parts)}</FullscreenVideo>\n</keymap>\n'.encode()


MUTE, CLICK = '<key id="61517">Mute</key>', "<mouse><leftclick>PlayPause</leftclick></mouse>"
OLD_OK, OLD_CHAPTERS = "<return>OSD</return><enter>OSD</enter>", "<up>ChapterOrBigStepForward</up><down>ChapterOrBigStepBack</down>"


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
@pytest.mark.parametrize("written, kept, strings", [
    (b"<keymap/>\n", set(), {}), (old_file(CLICK), {"click_pauses"}, {}), (old_file("<keyboard>", MUTE, "</keyboard>"), set(), {}),
    (old_file("<keyboard>", OLD_OK, "</keyboard>"), {"ok_menu"}, {}), (old_file("<keyboard>", OLD_OK, "</keyboard><remote><select>OSD</select></remote>"), {"ok_menu"}, {}),
    (old_file("<keyboard>", OLD_OK, OLD_CHAPTERS, MUTE, "</keyboard><remote><select>OSD</select>", OLD_CHAPTERS, "</remote>", CLICK), {"ok_menu", "click_pauses"}, {"player_arrows": "chapters"})])
def test_every_file_of_choices_that_lexmedia_wrote_goes(kodi, newline, written, kept, strings):
    kodi.kept, kodi.strings = kept | {"own_keys_asked"}, strings
    if MUTE.encode() in written:
        kodi.bound.write_text('{"mute_toggle": 61517}')
    kodi.chosen.parent.mkdir(parents=True)
    kodi.chosen.write_bytes(written.replace(b"\n", newline))
    kodi.new().settle()
    assert not kodi.chosen.exists()


@pytest.mark.parametrize("by_hand", [
    old_file("<keyboard><up>Mute</up><down>VolumeDown</down></keyboard>"), old_file("<keyboard>", MUTE, "</keyboard>"),  # a key that the settings do not know
    old_file("<keyboard><m>Mute</m></keyboard>"), old_file(CLICK).replace(b"</keymap>", b"<home/></keymap>")])
def test_a_file_of_choices_changed_by_hand_stays(kodi, by_hand):
    kodi.chosen.parent.mkdir(parents=True)
    kodi.chosen.write_bytes(by_hand)
    kodi.new().settle()
    assert found(kodi.chosen) == by_hand


def test_the_volume_of_the_first_version_is_carried_over(kodi):
    """0.1.0 had a switch for it. 0.2.0 left its file working, but its settings no longer knew of it."""
    kodi.kept = {"own_keys_asked"}
    kodi.chosen.parent.mkdir(parents=True)
    kodi.chosen.write_bytes(CHOSE_VOLUME)
    service = kodi.new()
    service.settle()
    service.settle()
    assert does(kodi) == VOLUME and kodi.strings["player_arrows"] == "volume" and not kodi.chosen.exists()


def test_the_choices_of_another_profile_do_not_win_over_those_of_this_one(kodi):
    """Kodi reads the folder of the master profile for every profile."""
    kodi.master.mkdir(parents=True)
    others = kodi.master / kodi.chosen.name
    others.write_bytes(old_file("<keyboard>", OLD_CHAPTERS, MUTE, "</keyboard>"))
    kodi.new().settle()
    assert not others.exists() and does(kodi) == OURS and not kodi.strings


def test_the_old_files_go_in_one_look_where_both_folders_are_one(kodi, monkeypatch):
    """So it is in the master profile, the only one that most have."""
    kodi.profile = kodi.master
    kodi.master.mkdir(parents=True)
    copied, chosen = kodi.master / kodi.copied.name, kodi.master / kodi.chosen.name
    copied.write_bytes(OLD)
    chosen.write_bytes(CHOSE_VOLUME)
    kodi.strings["player_arrows"] = "volume"
    module = sys.modules["lexmedia.own_keys"]
    monkeypatch.setattr(module, "path_of", lambda address: kodi.master if "keymaps" in address else kodi.bound)
    kodi.new().settle()
    assert not copied.exists() and not chosen.exists() and does(kodi) == {**OURS, **VOLUME}
    assert not module.xbmc.log.called


def test_a_choice_saved_after_the_end_of_the_skin_goes_with_the_helper(kodi):
    service = kodi.new()
    service.settle()
    service.leave()
    sys.modules["lexmedia.own_keys"].change(player_arrows="volume")
    service.leave()
    assert not kodi.file.exists()


def test_a_choice_that_kodi_has_not_heard_of_is_told_at_the_next_look(kodi):
    service = kodi.new()
    service.settle()
    kodi.closing = 10 ** 9
    sys.modules["lexmedia.own_keys"].change(player_arrows="volume")
    kodi.closing, before = 0, len(kodi.calls)
    service.settle()
    assert kodi.calls[before:] == [RELOAD]


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("kept, strings, keys, remote", [
    ({"ok_menu"}, {}, {"return": "OSD", "enter": "OSD"}, {"select": "OSD"}),
    ({"ok_pause"}, {}, {"return": "PlayPause", "enter": "PlayPause"}, {"select": "PlayPause"}),
    (set(), {"player_arrows": "menu"}, {"up": "OSD", "down": "OSD"}, {"up": "OSD", "down": "OSD"}),
    (set(), {"player_arrows": "chapters"}, {"up": "ChapterOrBigStepForward", "down": "ChapterOrBigStepBack"}, {"up": "ChapterOrBigStepForward", "down": "ChapterOrBigStepBack"})])
def test_a_choice_does_what_it_says_with_the_keys_of_lexmedia_and_with_those_of_kodi(kodi, own, kept, strings, keys, remote):
    kodi.kept, kodi.strings = kept | {"own_keys_asked"} | ({"own_keys"} if own else set()), strings
    kodi.new().settle()
    assert does(kodi) == ({**OURS, **keys} if own else keys)
    assert does(kodi, "remote") == ({"back": "Stop", "select": "PlayPause", "up": "OSD", "down": "OSD", **remote} if own else remote)


def test_the_keys_that_were_bound_and_the_click_are_in_the_same_file(kodi):
    kodi.kept = {"own_keys_asked", "click_pauses"}
    kodi.bound.write_text('{"mute_toggle": 61517, "unknown": 5, "volume_up": "x"}')
    kodi.new().settle()
    assert does(kodi) == {"key61517": "Mute"} and does(kodi, "mouse") == {"leftclick": "PlayPause"}


def test_a_choice_goes_with_the_skin_and_comes_back_with_it(kodi):
    kodi.kept, kodi.strings = {"own_keys_asked"}, {"player_arrows": "volume"}
    service = kodi.new()
    service.settle()
    kodi.skin = "skin.estuary"
    service.settle()
    assert not kodi.file.exists()
    kodi.skin = "skin.lexmedia"
    service.settle()
    assert does(kodi) == VOLUME and kodi.calls == [RELOAD] * 3


TOUCH = {"FullscreenVideo": {"longpress": "noop"}, "VideoOSD": {"longpress": "noop"}}


def touches(text):
    return {window.tag: {one.tag: one.text for one in window.iterfind("touch/longpress")} for window in ET.fromstring(text) if window.find("touch/longpress") is not None}


def swipes(text):
    return [(window.tag, one.attrib, one.text) for window in ET.fromstring(text) for one in window.iterfind("touch/swipe")]


def test_a_long_press_on_a_film_does_nothing_with_the_keys_of_lexmedia(skin_built):
    """Kodi takes a long press on a touch screen for the right button of the mouse, which leaves the full screen, and a film that is left ends."""
    text = (skin_built.parent / "lexmedia.xml").read_text()
    assert touches(text) == TOUCH
    mouse = {window.tag for window in ET.fromstring(text) if window.findtext("mouse/rightclick") == "noop"}
    assert mouse == set(TOUCH), "as with the mouse"


@pytest.mark.parametrize("kept, strings, bound", [
    (set(), {}, ""), ({"own_keys_asked"}, {}, ""), ({"own_keys_asked", "click_pauses"}, {}, ""), ({"ok_menu"}, {"player_arrows": "volume"}, ""), (set(), {}, '{"mute_toggle": 61517}')])
def test_nor_with_the_keys_of_kodi_whatever_was_chosen(kodi, skin_built, kept, strings, bound):
    kodi.kept, kodi.strings = kept, strings
    if bound:
        kodi.bound.write_text(bound)
    service = kodi.new()
    service.settle()
    assert touches(found(kodi.file)) == TOUCH
    assert swipes(found(kodi.file)) == swipes(skin_built.parent.joinpath("lexmedia.xml").read_text()) != [], "a finger turns the pages of a text with either keys"
    kodi.skin = "skin.estuary"
    service.settle()
    assert found(kodi.file) is None, "another skin has its own way with a long press"


REMOTE = {"back": "escape", "select": "return", "up": "up", "down": "down", "title": "menu", "menu": "menu"}


def test_a_remote_over_hdmi_does_what_the_keyboard_does(skin_built):
    """The TV sends the names of a remote, which Kodi keeps apart from the keys of a keyboard."""
    missing = []
    for window in ET.parse(skin_built.parent / "lexmedia.xml").getroot():
        keyboard, remote = ({key.tag: key.text for section in window.findall(kind) for key in section if not key.get("mod")} for kind in ("keyboard", "remote"))
        missing += [(window.tag, button) for button, key in REMOTE.items() if key in keyboard and remote.get(button) != keyboard[key]]
    assert missing == []
