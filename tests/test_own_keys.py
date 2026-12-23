"""LexMedia's keys lie in Kodi's folder only while LexMedia is the skin and its helper runs."""
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock

import pytest

SHIPPED, OLD = b"<keymap>shipped</keymap>\n", b"<keymap>released</keymap>\n"
RELOAD = "Action(reloadkeymaps)"


@pytest.fixture
def kodi(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    kodi = Mock(skin="skin.lexmedia", off=False, asking=False, closing=0, calls=[], profile=tmp_path / "profile/keymaps", master=tmp_path / "master/keymaps")

    def told(command):
        """Kodi drops every action while a dialog closes."""
        if not kodi.closing:
            kodi.calls.append(command)

    def passes(_):
        kodi.closing = max(0, kodi.closing - 1)
    xbmc = Mock(executebuiltin=told, getSkinDir=lambda: kodi.skin, sleep=passes, getCondVisibility=lambda asked: {
        "Skin.HasSetting(no_own_keys)": kodi.off, "Window.IsActive(yesnodialog)": kodi.asking,
        "System.HasVisibleModalDialog + !System.HasActiveModalDialog": kodi.closing > 0}[asked])
    monkeypatch.setitem(sys.modules, "xbmc", xbmc)
    folders = {"special://profile/keymaps/": kodi.profile, "special://masterprofile/keymaps/": kodi.master}
    monkeypatch.setitem(sys.modules, "xbmcvfs", Mock(translatePath=lambda path: str(folders[path])))
    from lexmedia import own_keys
    shipped = tmp_path / "keymap.xml"
    shipped.write_bytes(SHIPPED)
    monkeypatch.setattr(own_keys, "SHIPPED", shipped)
    monkeypatch.setattr(own_keys, "RELEASED", {hashlib.sha256(OLD).hexdigest()})
    kodi.new = own_keys.Keys
    kodi.file = kodi.master / own_keys.NAME
    kodi.copied = kodi.profile / own_keys.COPIED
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


@pytest.mark.parametrize("change", [{"skin": "skin.estuary"}, {"off": True}])
def test_another_skin_or_the_switch_takes_them_away_and_they_come_back(kodi, change):
    keys = kodi.new()
    keys.settle()
    before = {name: getattr(kodi, name) for name in change}
    kodi.configure_mock(**change)
    keys.settle()
    assert found(kodi.file) is None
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
    names = [kodi.file.name, "gen.xml", "keyboard.xml", kodi.copied.name, "zz-lexmedia-choices.xml"]
    assert sorted(names, key=str.lower) == names


def test_a_folder_that_cannot_be_written_does_not_stop_the_helper(kodi):
    kodi.master.parent.mkdir(parents=True)
    kodi.master.write_text("not a folder")
    kodi.new().settle()
    assert kodi.calls == []


def test_the_helper_carries_the_keys_and_knows_every_released_file(skin_built):
    lib = skin_built.parent / "script.lexmedia/resources/lib/lexmedia"
    assert (lib / "keymap.xml").read_text() == (skin_built.parent / "lexmedia.xml").read_text()
    assert len(set(re.findall(r'"([0-9a-f]{64})"', (lib / "own_keys.py").read_text()))) == 3


REMOTE = {"back": "escape", "select": "return", "up": "up", "down": "down", "title": "menu", "menu": "menu"}


def test_a_remote_over_hdmi_does_what_the_keyboard_does(skin_built):
    """The TV sends the names of a remote, which Kodi keeps apart from the keys of a keyboard."""
    missing = []
    for window in ET.parse(skin_built.parent / "lexmedia.xml").getroot():
        keyboard, remote = ({key.tag: key.text for section in window.findall(kind) for key in section if not key.get("mod")} for kind in ("keyboard", "remote"))
        missing += [(window.tag, button) for button, key in REMOTE.items() if key in keyboard and remote.get(button) != keyboard[key]]
    assert missing == []
