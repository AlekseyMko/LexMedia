"""The file with the list of the libraries and its copy in the settings of the skin: made once from those of an older version, written only where it differs."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Barrier, Lock, Thread
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_kodi_skin_calls import split_by_kodi

LEXMEDIA, ESTUARY = "skin.lexmedia", "skin.estuary"
KIDS = {"kind": "movies", "by": "tags", "values": ["Kids"], "name": ""}


class Kodi:
    """Kodi with one profile. It does what it was told at its next picture."""

    def __init__(self, profile, skin=LEXMEDIA, settings=None):
        self.profile, self.skin = profile, skin
        self.strings, self.told, self.waiting, self.lock = {}, [], [], Lock()
        self.window = SimpleNamespace(getProperty=lambda name: self.marks.get(name, ""), clearProperty=lambda name: self.marks.pop(name, None))
        self.marks = {}
        for name, value in (settings or {}).items():
            self.strings[name] = value

    def label(self, name):
        found = self.strings.get(re.fullmatch(r"Skin\.String\((\w+)\)", name)[1], "")
        return found if isinstance(found, str) else ""

    def holds(self, condition):
        return self.strings.get(re.fullmatch(r"Skin\.HasSetting\((\w+)\)", condition)[1]) is True

    def builtin(self, command, *wait):
        assert not wait
        self.waiting.append(command)

    def picture(self, _=0):
        with self.lock:
            waiting, self.waiting = self.waiting, []
            for command in waiting:
                name, given = command.partition("(")[0], split_by_kodi(command)
                if name == "SetProperty":
                    self.marks[given[0]] = given[1]
                    continue
                assert self.skin == LEXMEDIA, "another skin would get the string"
                assert (name, len(given)) in (("Skin.SetString", 2), ("Skin.SetBool", 1), ("Skin.Reset", 1)), command
                self.told.append(given[0])
                if name == "Skin.Reset":
                    self.strings.pop(given[0], None)
                else:
                    self.strings[given[0]] = given[1] if name == "Skin.SetString" else True
        return False

    @property
    def data(self):
        return self.profile / "addon_data/script.lexmedia"

    @property
    def file(self):
        return self.data / "libraries.json"

    def held(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def keeps(self, name, text):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / name).write_text(text, encoding="utf-8")

    def settings_file(self, text=None):
        file = self.profile / "addon_data/skin.lexmedia/settings.xml"
        if text is not None:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        return file


@pytest.fixture
def helper(tmp_path, monkeypatch):
    def loaded(**given):
        kodi = Kodi(tmp_path, **given)
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc = sys.modules["xbmc"]
        xbmc.getInfoLabel, xbmc.getCondVisibility, xbmc.executebuiltin, xbmc.getSkinDir = kodi.label, kodi.holds, kodi.builtin, lambda: kodi.skin
        xbmc.Monitor = lambda: SimpleNamespace(waitForAbort=kodi.picture)
        sys.modules["xbmcgui"].Window = lambda _: kodi.window
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path) + "/" + path.partition("special://profile/")[2]
        from lexmedia import home_sections, libraries, library_list
        kodi.list, kodi.libraries, kodi.sections = library_list, libraries, home_sections
        return kodi
    return loaded


def assert_in_step(kodi, state, folders=None):
    said = {name: text for name, text in kodi.libraries.printed(state, folders or {}).items() if text}
    ours = {name: text for name, text in kodi.strings.items() if re.match("(entry|lib|kind|name|rule)_", name)}
    assert ours == said and kodi.held() == state
    digits, on = kodi.libraries.to_settings(state)
    assert kodi.strings["library_order"] == digits and {name for name in kodi.libraries.SWITCHES if kodi.strings.get(name) is True} == on


def test_the_list_is_made_once_from_the_settings_of_the_skin(helper):
    kodi = helper(settings={"library_order": "3142", "hide_radio": True, "menu_favourites": True, "hide_series": ""})
    kodi.list.publish()
    state = kodi.libraries.from_settings("3142", {"hide_radio", "menu_favourites"})
    assert_in_step(kodi, state)
    assert [kodi.strings[f"lib_{place}"] for place in range(1, 5)] == ["music", "cartoons", "movies", "shows"] and "lib_5" not in kodi.strings


def test_nothing_is_written_a_second_time(helper):
    kodi = helper()
    kodi.list.publish()
    before, kodi.told = kodi.file.stat().st_mtime_ns, []
    kodi.list.publish()
    assert kodi.told == [] and kodi.waiting == [] and kodi.file.stat().st_mtime_ns == before


def test_only_the_strings_that_differ_are_written_and_done_when_it_is_over(helper):
    kodi = helper()
    kodi.list.publish()
    kodi.told = []
    kodi.list.change(kodi.libraries.set_hidden, "shows", hidden=True)
    assert sorted(kodi.told) == ["entry_5", "entry_5_icon", "entry_6", "entry_6_icon", "entry_7", "entry_7_icon", "entry_8", "entry_8_icon", "hide_series", "lib_5", "lib_5_icon"]
    assert kodi.waiting == [] and not kodi.marks


@pytest.mark.parametrize(("name", "given", "named"), [
    ("set_hidden", ["own1"], {"hidden": True}), ("toggled", ["live_tv"], {"where": "no_menu"}), ("move", ["shows"], {"step": 1}), ("move_row", [3], {"step": -1}), ("move_entry", ["files"], {"step": -1}),
    ("add", ["shows", "tags", "Anime"], {}), ("set_values", ["own1"], {"values": ["Kids", "Fun"]}), ("rename", ["own1"], {"name": "Kinder"}), ("delete", ["own1"], {}), ("set_in_menu", ["search"], {"inside": False})])
def test_every_change_is_stored_and_printed_with_the_settings_of_an_older_version(helper, name, given, named):
    kodi = helper()
    state = kodi.libraries.add("movies", "tags", "Kids", kodi.libraries.from_settings("2134", {"hide_radio"}))
    kodi.keeps("libraries.json", json.dumps(state))
    kodi.list.publish()
    kodi.list.change(getattr(kodi.libraries, name), *given, **named)
    changed = getattr(kodi.libraries, name)(*given, state=state, **named)
    assert changed != state
    assert_in_step(kodi, changed)


def test_the_settings_of_an_older_version_are_read_once(helper):
    """From then on the file is right and they are only written."""
    kodi = helper(settings={"library_order": "2134", "hide_radio": True})
    kodi.list.publish()
    state = kodi.held()
    kodi.strings.update(library_order="4321", hide_movies=True, menu_favourites=True)
    del kodi.strings["hide_radio"]
    kodi.list.publish()
    assert_in_step(kodi, state)


def test_a_change_that_changes_nothing_writes_nothing(helper):
    kodi = helper()
    kodi.list.publish()
    before, kodi.told = kodi.file.stat().st_mtime_ns, []
    kodi.list.change(kodi.libraries.move, "shows", step=1)
    assert kodi.told == [] and kodi.waiting == [] and kodi.file.stat().st_mtime_ns == before


def test_changes_at_the_same_moment_all_count(helper):
    kodi, together = helper(), Barrier(5)
    names = ("movies", "cartoons", "shows", "music", "radio")

    def call(name):
        together.wait()
        kodi.list.change(kodi.libraries.toggled, name, where="hidden")
    calls = [Thread(target=call, args=(name,)) for name in names]
    for one in calls:
        one.start()
    for one in calls:
        one.join()
    assert sorted(kodi.held()["hidden"]) == sorted(names)
    assert_in_step(kodi, kodi.held())


@pytest.mark.parametrize("name", ["Kids, Fun (2)", "1984", "[B]Bold[/B]", "🎬 Für, Süß", 'say "hi"', "back\\slash\\", " (", "x" * 3000])
def test_every_name_arrives_whole(helper, name):
    kodi = helper()
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": {**KIDS, "values": [name]}, "own2": {**KIDS, "name": name.strip()}}}))
    kodi.list.publish()
    assert (kodi.strings["name_own1"], kodi.strings["name_own2"], kodi.strings["lib_3_name"]) == (name, name.strip(), name)
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == []


def test_the_chosen_folders_are_in_the_rules(helper):
    kodi = helper()
    kodi.keeps("library-folders.json", '{"cartoons": ["/films/Kids & Family/"]}')
    kodi.list.publish()
    assert_in_step(kodi, kodi.libraries.from_settings("", ()), {"cartoons": ["/films/Kids & Family/"]})
    assert "Family" in kodi.strings["rule_cartoons"] and "Family" in kodi.strings["rule_movies"]


@pytest.mark.parametrize("broken", ["", "{", "[]", "null", "\x00"])
def test_a_broken_file_is_made_anew(helper, broken):
    kodi = helper(settings={"hide_movies": True})
    kodi.keeps("libraries.json", broken)
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("", {"hide_movies"})


def test_a_file_that_cannot_be_read_now_is_not_replaced(helper, monkeypatch):
    """A share that does not answer for a moment would else cost the viewer the own libraries."""
    kodi = helper()
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": KIDS}}))

    def fails(path):
        raise PermissionError(path)
    monkeypatch.setattr(Path, "read_bytes", fails)
    with pytest.raises(PermissionError):
        kodi.list.publish()
    monkeypatch.undo()
    assert json.loads(kodi.file.read_text()) == {"own": {"own1": KIDS}}


SETTINGS = """<settings>
    <setting id="hide_movies" type="bool">true</setting>
    <setting id="hide_music" type="bool">false</setting>
    <setting id="library_order" type="string">4321</setting>
    <setting id="home_place_1" type="string">shows</setting>
</settings>"""


def test_under_another_skin_the_list_comes_from_the_file_of_the_settings_and_no_string_is_written(helper):
    kodi = helper(skin=ESTUARY, settings={"hide_radio": True})
    kodi.settings_file(SETTINGS)
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("4321", {"hide_movies"})
    assert kodi.waiting == [] and kodi.strings == {"hide_radio": True}


def test_settings_that_are_broken_change_nothing(helper):
    kodi = helper(skin=ESTUARY)
    kodi.settings_file("<settings>")
    with pytest.raises(ET.ParseError):
        kodi.list.publish()
    assert not kodi.file.exists()


def test_two_calls_at_once_write_the_strings_once(helper):
    kodi, together = helper(), Barrier(4)
    looks = sys.modules["xbmc"].getInfoLabel
    sys.modules["xbmc"].getInfoLabel = lambda name: sleep(.0002) or looks(name)

    def call():
        together.wait()
        kodi.list.publish()
    calls = [Thread(target=call) for _ in range(4)]
    for one in calls:
        one.start()
    for one in calls:
        one.join()
    assert len(kodi.told) == len({*kodi.told}) > 20


def test_a_fresh_install_has_the_strings_before_the_skin_is_loaded(helper):
    kodi = helper(skin=ESTUARY)
    kodi.keeps("libraries.json", json.dumps(kodi.libraries.sound({"hidden": ["radio"], "no_menu": ["favourites"], "own": {"own1": {**KIDS, "name": "Tom & <Jerry>"}}})))
    kodi.sections.first()
    kodi.list.publish()
    for one in ET.parse(kodi.settings_file()).getroot():
        assert (one.attrib["type"], one.text) == ("bool", "true") or one.attrib["type"] == "string" and one.text
        kodi.strings[one.attrib["id"]] = one.text if one.attrib["type"] == "string" else True
    assert kodi.strings["home_place_1"] == "movies_cartoons" and kodi.strings["name_own1"] == "Tom & <Jerry>"
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert kodi.told == []
    assert_in_step(kodi, kodi.held())


# --- when it is called


def test_the_folder_picker_of_the_settings_prints_the_new_rules(helper, monkeypatch):
    kodi = helper()
    kodi.list.publish()
    from lexmedia import area_settings
    monkeypatch.setattr(area_settings, "kodi", Mock(home=lambda: Mock(), call=lambda *_: {}, spoken=lambda: "en"))
    monkeypatch.setattr(area_settings.library_folders, "choose", lambda name, *_: area_settings.library_folders.save(name, ["/shows/"]) or True)
    monkeypatch.setitem(sys.modules, "lexmedia.area_library", Mock())
    monkeypatch.setattr(sys.modules["lexmedia"], "area_library", Mock(), raising=False)
    sys.modules["xbmc"].getLocalizedString = str
    area_settings.choose_folders("series")
    assert "shows" in kodi.strings["rule_shows"]


@pytest.mark.parametrize(("skins", "calls"), [([LEXMEDIA] * 4, 0), ([ESTUARY] * 4, 0), ([LEXMEDIA, ESTUARY, ESTUARY, LEXMEDIA, LEXMEDIA], 1)])
def test_the_service_prints_at_its_start_and_when_the_skin_comes_back(helper, monkeypatch, skins, calls):
    """After a change of the skin Kodi has the settings of the new one only once it is loaded. Its answer to a notification comes behind that."""
    kodi = helper()
    kodi.skin, looks = skins[0], iter(skins)
    monkeypatch.setitem(sys.modules, "xbmcplugin", Mock())
    sys.modules["xbmcgui"].WindowXMLDialog = object
    sys.modules["xbmc"].Monitor = object
    from lexmedia import area_settings, listener, main, next_episode, parent_items
    begun, asked = [], []

    def waits(_):
        kodi.skin = next(looks, None)
        return kodi.skin is None

    monkeypatch.setattr(listener, "Listener", lambda: SimpleNamespace(start=lambda _: None, waitForAbort=waits, art=SimpleNamespace(due=None), worker=None, running=[]))
    monkeypatch.setattr(listener, "time", SimpleNamespace(monotonic=iter(range(0, 1000, 10)).__next__))
    monkeypatch.setattr(listener, "guarded", begun.append)
    for name in ("kodi", "profile_marks", "video_scan", "video_sleep", "area_music", "area_library", "library_folders"):
        monkeypatch.setattr(listener, name, Mock())
    listener.area_music.WAITING = {"words": None}
    monkeypatch.setattr(next_episode, "forget", Mock())
    monkeypatch.setattr(parent_items, "Keeper", Mock())
    for name, does in (("expect_theme_reset", lambda: None), ("ask_after_queue", asked.append), ("skin_in_question", lambda: True)):
        monkeypatch.setattr(area_settings, name, does)
    listener.attend(Mock(), lambda: False)
    assert ["libraries"] in begun and main.found("COMMANDS", "libraries") is kodi.list.publish
    assert asked == ["libraries"] * calls
    if skins[0] == ESTUARY:
        assert begun.index(["sections_first"]) < begun.index(["libraries"])
