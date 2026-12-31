"""The file with the list of the libraries and its copy in the settings of the skin: made once from those of an older version, written only where it differs."""
import json
import random
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Barrier, Lock, Thread
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi, settings_of_the_skin
from test_kodi_skin_calls import split_by_kodi

LEXMEDIA, ESTUARY = "skin.lexmedia", "skin.estuary"
KIDS = {"kind": "movies", "by": "tags", "values": ["Kids"], "name": ""}


class Kodi:
    """Kodi with one profile. It does what it was told at its next picture."""

    def __init__(self, profile, skin=LEXMEDIA, settings=None):
        self.profile, self.skin = profile, skin
        self.strings, self.told, self.waiting, self.lock = {}, [], [], Lock()
        self.window = SimpleNamespace(getProperty=lambda name: self.marks.get(name, ""), clearProperty=lambda name: self.marks.pop(name, None), setProperty=lambda name, text: self.marks.update({name: text}))
        self.marks, self.on_screen, self.calls = {}, (), []
        self.films, self.fails, self.language = [], False, "English (UK)"
        self.asked, self.met, self.unsafe, self.loaded = [], {*()}, [], {*()}
        for name, value in (settings or {}).items():
            self.strings[name] = value
        if settings and skin == LEXMEDIA:
            self.saves()

    def loads_the_skin(self):
        """From here on Kodi tells these settings in one answer, and none that comes later."""
        self.loaded = {*self.strings, *self.met}

    def saves(self):
        """Half a second after the last change."""
        said = "".join(f'<setting id="{name}" type="{"bool" if value is True else "string"}">{"true" if value is True else value}</setting>' for name, value in self.strings.items())
        self.settings_file(f"<settings>{said}</settings>")

    def meets(self, text, locked):
        """Kodi keeps every label it is asked for. A new one that is not asked under its lock, as those of a condition are, can bring it down while it loads windows."""
        for name in re.findall(r"Skin\.String\(\w+\)", text):
            self.unsafe += [name] if not locked and name[len("Skin.String("):-1] not in self.met else []
            self.met.add(name[len("Skin.String("):-1])

    def label(self, name):
        self.asked.append(name)
        self.meets(name, locked=False)
        found = self.strings.get(re.fullmatch(r"Skin\.String\((\w+)\)", name)[1], "")
        return found if isinstance(found, str) else ""

    def holds(self, condition):
        if condition in ("Window.IsActive(home)", "System.HasActiveModalDialog"):
            return condition in self.on_screen
        if condition.startswith("Skin.String("):
            self.asked.append(condition)
            self.meets(condition, locked=True)
            return any(self.strings.get(name) for name in re.findall(r"\((\w+)\)", condition))
        return self.strings.get(re.fullmatch(r"Skin\.HasSetting\((\w+)\)", condition)[1]) is True

    def builtin(self, command, *wait):
        assert not wait
        (self.calls if command.startswith("NotifyAll(") else self.waiting).append(command)

    def json_rpc(self, text):
        call = json.loads(text)
        self.calls.append((call["method"], call["params"]))
        if self.fails:
            return json.dumps({"id": 1, "error": {"code": -32603, "message": "Internal error."}})
        if call["method"] == "Settings.GetSkinSettings":
            self.calls.pop()
            return settings_of_the_skin(self.strings, self.loaded)
        return json.dumps({"id": 1, "result": FakeKodi(self.films).call(call["method"], call["params"]) if call["method"] == "VideoLibrary.GetMovies" else "OK"})

    def opens_home(self):
        self.on_screen = ("Window.IsActive(home)",)
        self.marks["lm.home.kinds"] = "-".join(self.strings.get(f"row_{place}_kind", "") for place in range(1, 9))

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
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc, sys.modules["xbmcgui"].WindowXMLDialog = sys.modules["xbmc"], object
        xbmc.getInfoLabel, xbmc.getCondVisibility, xbmc.executebuiltin, xbmc.getSkinDir = kodi.label, kodi.holds, kodi.builtin, lambda: kodi.skin
        xbmc.Monitor, xbmc.executeJSONRPC = lambda: SimpleNamespace(waitForAbort=kodi.picture), kodi.json_rpc
        xbmc.getLanguage = lambda _: kodi.language
        sys.modules["xbmcgui"].Window = lambda _: kodi.window
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path) + "/" + path.partition("special://profile/")[2]
        from lexmedia import area_library, home_places, home_sections, libraries, library_list
        kodi.list, kodi.libraries, kodi.sections, kodi.places, kodi.trees = library_list, libraries, home_sections, home_places, Mock()
        monkeypatch.setattr(area_library, "invalidate_trees", kodi.trees)
        return kodi
    return loaded


def assert_in_step(kodi, state, folders=None):
    said = {name: text for name, text in {**kodi.libraries.printed(state, folders or {}), **kodi.places.printed(state, folders or {}, kodi.label)}.items() if text}
    ours = {name: text for name, text in kodi.strings.items() if re.match("(entry|lib|kind|by|name|rule|row)_", name)}
    assert ours == said and kodi.held() == state
    digits, on = kodi.libraries.to_settings(state)
    assert kodi.strings["library_order"] == digits and {name for name in kodi.libraries.SWITCHES if kodi.strings.get(name) is True} == on


def test_the_list_is_made_once_from_the_settings_of_the_skin(helper):
    kodi = helper(settings={"library_order": "3142", "hide_radio": True, "menu_favourites": True, "hide_series": ""})
    kodi.list.publish()
    state = kodi.libraries.from_settings("3142", {"hide_radio", "menu_favourites"})
    assert_in_step(kodi, state)
    assert [kodi.strings[f"lib_{place}"] for place in range(1, 4)] == ["music", "movies", "shows"] and "lib_4" not in kodi.strings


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
    assert sorted(kodi.told) == ["entry_4", "entry_4_for", "entry_4_icon", "entry_5", "entry_5_icon", "entry_6", "entry_6_icon", "entry_7", "entry_7_icon", "hide_series", "lib_4", "lib_4_icon", "row_4_kind", "row_4_library"]
    assert kodi.waiting == [] and [name for name in kodi.marks if name.startswith("lm.done.")] == []


# --- Kodi 21 can crash over a label that is new to it while it loads windows, see kodi.skin_strings


def test_at_a_start_no_label_is_asked_for_the_strings_of_the_skin(helper):
    kodi = helper()
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": KIDS}}))
    kodi.list.publish()
    kodi.loads_the_skin()
    kodi.met, kodi.asked, kodi.told = {*()}, [], []
    kodi.opens_home()
    kodi.list.publish()
    assert kodi.asked == [] and kodi.told == [] and kodi.calls == []


def test_strings_that_came_since_the_skin_was_loaded_are_asked_for_in_a_condition_first(helper):
    """After an update all of them are new. Kodi locks its list of labels for a condition, so none of them is new when it is asked by itself."""
    kodi = helper(settings={"library_order": "1342"})
    kodi.loads_the_skin()
    kodi.list.publish()
    assert_in_step(kodi, kodi.held())
    assert kodi.asked and kodi.unsafe == []
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == [] and kodi.unsafe == []
    kodi.list.change(kodi.libraries.set_hidden, "shows", hidden=True)
    assert "row_4_library" not in kodi.strings and "lib_4" not in kodi.strings, "one that has to go is seen too"
    assert_in_step(kodi, kodi.held())


@pytest.mark.parametrize("told", ["all", "none"])
def test_after_a_reset_of_the_settings_of_the_skin_all_strings_are_there_again(helper, told):
    kodi = helper()
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": KIDS}, "hidden": ["radio"]}))
    kodi.list.publish()
    if told == "all":
        kodi.loads_the_skin()
    before = dict(kodi.strings)
    kodi.strings.clear()
    kodi.list.publish()
    assert kodi.strings == before and kodi.unsafe == []


@pytest.mark.parametrize("seed", range(40))
def test_what_is_written_is_what_a_look_at_every_string_would_write(helper, seed):
    """Whatever stands in the strings, and whichever of them came since the skin was loaded."""
    kodi, chance = helper(), random.Random(seed)
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": KIDS, "own2": {**KIDS, "kind": "shows"}}, "hidden": chance.sample(["movies", "own1", "music"], 1)}))
    kodi.list.publish()
    usual = dict(kodi.strings)
    for name in chance.sample([*usual], len(usual) // 3):
        if chance.random() < .5:
            del kodi.strings[name]
        elif isinstance(usual[name], str):
            kodi.strings[name] = chance.choice(["movies", "own2", "other", "none"])
    kodi.strings.update({name: "left" for name in ("entry_16_name", "row_8_title", "name_own7") if chance.random() < .5})
    kodi.loaded = {*chance.sample(sorted({*usual, *kodi.met}), chance.randrange(len(usual)))}
    wanted = kodi.list.in_settings(kodi.list.load(), kodi.label)
    differs = [name for name, value in wanted.items() if value != (kodi.holds(f"Skin.HasSetting({name})") if isinstance(value, bool) else kodi.label(f"Skin.String({name})"))]
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == differs and len(differs) > 5


def test_when_kodi_does_not_tell_its_settings_nothing_is_written_that_stands_already(helper):
    kodi = helper()
    kodi.list.publish()
    kodi.told, kodi.fails = [], True
    kodi.list.publish()
    assert kodi.told == [] and kodi.unsafe == []


@pytest.mark.parametrize("settings, said", [({}, {}), ({"hide_series": True}, {}), ({"hide_series": True}, None)])
def test_where_no_string_is_to_be_told_none_is_asked(helper, monkeypatch, settings, said):
    kodi, asked = helper(), []
    monkeypatch.setattr(kodi.list.kodi, "call", lambda method, params: asked.append(method) or {})
    assert kodi.list.tell_skin(settings, said) == bool(settings)
    assert asked == [] == kodi.asked and kodi.told == [*settings]


# --- what follows a change of the list


def test_what_the_helper_has_read_of_the_libraries_is_read_again_after_a_change_and_only_then(helper):
    kodi = helper()
    kodi.list.publish()
    kodi.marks["lm.genre.library"] = "movies"
    kodi.list.change(kodi.libraries.move, "shows", step=1)
    assert not kodi.trees.called and kodi.marks["lm.genre.library"] == "movies", "nothing has changed"
    kodi.list.change(kodi.libraries.add, "movies", "tags", ["Kids"])
    kodi.trees.assert_called_once_with()
    assert kodi.marks["lm.genre.library"] == ""


def test_under_another_skin_a_change_is_stored_and_no_window_opens(helper):
    kodi = helper(skin=ESTUARY)
    kodi.on_screen, kodi.marks["lm.home.kinds"] = ("Window.IsActive(home)",), "movies"
    kodi.list.change(kodi.libraries.set_hidden, "shows", hidden=True)
    assert kodi.held()["hidden"] == ["shows"] and kodi.calls == [] and kodi.waiting == []


NEW_ROWS = [("GUI.ActivateWindow", {"window": "home"})]
COUNTED, HELD = ["NotifyAll(script.lexmedia,refresh|list)"], ["NotifyAll(script.lexmedia,count_titles)"]


@pytest.fixture
def on_home(helper):
    """Home as it was opened with nothing stored."""
    kodi = helper()
    kodi.list.publish()
    kodi.opens_home()
    return kodi


def test_a_new_own_library_is_on_home_at_once_and_leaves_it_when_it_is_deleted(on_home):
    kodi = on_home
    kodi.list.change(kodi.libraries.add, "movies", "tags", ["Kids"])
    assert kodi.strings["home_place_1"] == "movies_own1" and "row_1_rule" not in kodi.strings and kodi.strings["row_1_library"] == "movies", "the row held all films before"
    assert kodi.calls == COUNTED, "without another load of Home"
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == [] and kodi.calls == COUNTED
    kodi.list.change(kodi.libraries.delete, "own1")
    assert kodi.strings["home_place_1"] == "movies" and "row_1_rule" not in kodi.strings and kodi.calls == COUNTED * 2


def test_an_own_library_is_told_to_home_whenever_it_changes(on_home):
    kodi = on_home
    kodi.list.change(kodi.libraries.add, "shows", "tags", ["Anime"])
    kodi.strings.update({"home_place_3": "shows", "home_place_4": "own1"})
    kodi.list.change(kodi.libraries.rename, "own1", name="Late")
    assert (kodi.strings["row_4_title"], kodi.strings["row_4_library"], kodi.strings["row_4_kind"]) == ("Late", "own1", "shows")
    kodi.list.change(kodi.libraries.set_values, "own1", values=["Night"])
    assert "Night" in kodi.strings["row_4_rule"]


def test_another_kind_of_row_needs_home_to_be_opened_anew(on_home):
    kodi = on_home
    kodi.list.change(kodi.libraries.set_hidden, "movies", hidden=True)
    assert kodi.calls == NEW_ROWS and kodi.marks["lm.home.anew"] == "1" and "row_1_kind" not in kodi.strings
    kodi.opens_home()
    kodi.list.publish()
    assert kodi.calls == NEW_ROWS


def test_under_a_dialog_home_waits_for_the_next_time(on_home):
    kodi = on_home
    kodi.on_screen = ("Window.IsActive(home)", "System.HasActiveModalDialog")
    kodi.list.change(kodi.libraries.set_hidden, "movies", hidden=True)
    assert kodi.calls == [] and "lm.home.anew" not in kodi.marks and kodi.list.home_is_old()
    kodi.on_screen = ("Window.IsActive(home)",)
    kodi.list.publish()
    assert kodi.calls == NEW_ROWS


def test_another_window_is_left_alone(on_home):
    kodi = on_home
    kodi.on_screen = ()
    kodi.list.change(kodi.libraries.set_hidden, "movies", hidden=True)
    assert kodi.calls == HELD and not kodi.list.home_is_old()


@pytest.mark.parametrize(("how", "given", "named", "calls"), [
    ("add", ["movies", "tags", ["Fun"]], {}, 1), ("set_values", ["own1"], {"values": ["Fun"]}, 1), ("delete", ["own1"], {}, 1), ("toggled", ["movies"], {"where": "hidden"}, 1),
    ("move", ["shows"], {"step": -1}, 0), ("move_at", [0], {"step": 1}, 0), ("rename", ["own1"], {"name": "Mine"}, 0), ("set_in_menu", ["search"], {"inside": False}, 0), ("set_values", ["own1"], {"values": ["Kids"]}, 0)])
def test_away_from_home_the_titles_are_counted_when_a_library_holds_others_and_not_on_an_arrow(helper, how, given, named, calls):
    """An empty library says at once that all its titles are in another one."""
    kodi = helper()
    kodi.keeps("libraries.json", json.dumps({"own": {"own1": KIDS}}))
    kodi.list.publish()
    kodi.list.change(getattr(kodi.libraries, how), *given, **named)
    assert kodi.calls == HELD * calls and kodi.trees.call_count == calls


def test_new_folders_of_a_built_in_library_count_the_titles_too(helper):
    kodi = helper()
    kodi.list.moved()
    assert kodi.calls == HELD


def test_the_helper_knows_the_commands_that_are_named_here(helper):
    helper()
    sys.modules["xbmc"].Monitor = type("Monitor", (), {})
    from lexmedia import area_home, listener, main, own_libraries
    assert main.found("COMMANDS", "count_titles") is area_home.count_titles and all(main.found("COMMANDS", name) for name in listener.IN_TURN)
    assert main.found("COMMANDS", "library_count") is own_libraries.count and "library_count" not in listener.IN_TURN, "no press waits for the numbers"


def test_after_an_update_home_that_came_first_gets_its_rows(helper):
    kodi = helper()
    kodi.opens_home()
    kodi.list.publish()
    assert kodi.calls == NEW_ROWS and [kodi.strings[f"row_{place}_library"] for place in range(1, 5)] == ["movies", "music", "radio", "shows"]


# --- every change


@pytest.mark.parametrize(("name", "given", "named"), [
    ("set_hidden", ["own1"], {"hidden": True}), ("toggled", ["live_tv"], {"where": "no_menu"}), ("move", ["shows"], {"step": 1}), ("move_at", [3], {"step": -1}), ("move_entry", ["files"], {"step": -1}),
    ("add", ["shows", "tags", ["Anime"]], {}), ("set_values", ["own1"], {"values": ["Kids", "Fun"]}), ("rename", ["own1"], {"name": "Kinder"}), ("delete", ["own1"], {}), ("set_in_menu", ["search"], {"inside": False})])
def test_every_change_is_stored_and_printed_with_the_settings_of_an_older_version(helper, name, given, named):
    kodi = helper()
    state = kodi.libraries.add("movies", "tags", ["Kids"], kodi.libraries.from_settings("2134", {"hide_radio"}))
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
    kodi, together = helper(), Barrier(4)
    names = ("movies", "shows", "music", "radio")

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
    of_the_tag = name[0].upper() + name[1:]
    assert (kodi.strings["name_own1"], kodi.strings["name_own2"], kodi.strings["lib_2_name"]) == (of_the_tag, name.strip(), of_the_tag)
    kodi.told = []
    kodi.list.publish()
    assert kodi.told == []


def test_the_chosen_folders_are_in_the_rules(helper):
    kodi = helper()
    kodi.keeps("library-folders.json", '{"movies": ["/films/Kids & Family/"]}')
    kodi.list.publish()
    assert_in_step(kodi, kodi.libraries.from_settings("", ()), {"movies": ["/films/Kids & Family/"]})
    assert "&" not in kodi.strings["rule_movies"] and json.loads(unquote(kodi.strings["rule_movies"]))["value"] == ["/films/Kids & Family/"]
    kodi.keeps("library-folders.json", "{}")
    kodi.list.publish()
    assert_in_step(kodi, kodi.libraries.from_settings("", ()))


@pytest.mark.parametrize("broken", ["", "{", "[]", "null", "\x00"])
def test_a_broken_file_is_made_anew(helper, broken):
    kodi = helper(settings={"hide_movies": True})
    kodi.keeps("libraries.json", broken)
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("", {"hide_movies"})
    aside = kodi.data / "libraries.json.broken"
    assert aside.read_text(encoding="utf-8") == broken, "own libraries may still be told from it"
    kodi.list.publish()
    kodi.list.change(kodi.libraries.set_hidden, "shows", hidden=True)
    assert aside.read_text(encoding="utf-8") == broken
    kodi.keeps("libraries.json", '{"own": {"own1"')
    kodi.list.publish()
    assert aside.read_text(encoding="utf-8") == '{"own": {"own1"' and [file.name for file in kodi.data.iterdir() if "libraries" in file.name and file.name not in ("libraries.json", aside.name)] == []


def test_a_list_that_was_never_there_leaves_nothing_aside(helper):
    kodi = helper()
    kodi.list.publish()
    assert [file.name for file in kodi.data.iterdir()] == ["libraries.json"]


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
    """Some of what an older version kept goes to other strings, so the list is stored once those can be written, see test_cartoons_of_before."""
    kodi = helper(skin=ESTUARY, settings={"hide_radio": True})
    kodi.settings_file(SETTINGS)
    kodi.list.publish()
    assert kodi.list.now()[0] == kodi.libraries.from_settings("4321", {"hide_movies"}) and not kodi.file.exists()
    assert kodi.waiting == [] and kodi.strings == {"hide_radio": True}
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("4321", {"hide_movies"})


@pytest.mark.parametrize("skin", [LEXMEDIA, ESTUARY])
@pytest.mark.parametrize(("text", "digits", "on"), [(SETTINGS, "4321", {"hide_movies"}), (None, "", set())])
def test_after_a_change_of_the_profile_the_list_is_not_that_of_the_profile_before(helper, skin, text, digits, on):
    """Kodi starts the service before it loads the skin with the settings of the new profile, and tells those of the one before until then."""
    kodi = helper(skin=skin)
    kodi.strings.update(library_order="2134", hide_radio=True, menu_favourites=True)
    if text:
        kodi.settings_file(text)
    usual = kodi.libraries.from_settings(digits, on)
    assert kodi.list.now()[0] == usual
    kodi.list.publish()
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert kodi.held() == usual


@pytest.mark.parametrize("torn", ["", SETTINGS[:120], SETTINGS[:-4]])
def test_settings_that_kodi_is_writing_now_are_read_when_they_are_whole(helper, torn):
    """Kodi empties the file and writes it anew. Taken for a file without settings it would show every hidden library for good."""
    kodi = helper()
    kodi.settings_file(torn)
    pictures = []

    def picture(_):
        pictures.append(1)
        if len(pictures) == 2:
            kodi.settings_file(SETTINGS)
        return Kodi.picture(kodi)
    sys.modules["xbmc"].Monitor = lambda: SimpleNamespace(waitForAbort=picture)
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("4321", {"hide_movies"})


def test_a_setting_that_is_not_utf_8_hides_no_other_one(helper):
    """A folder on Linux may have such a name."""
    kodi = helper()
    kodi.settings_file(SETTINGS)
    kodi.settings_file().write_bytes(SETTINGS.encode().replace(b">shows<", b">/songs/\xe4/<"))
    kodi.list.publish()
    assert kodi.held() == kodi.libraries.from_settings("4321", {"hide_movies"})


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


@pytest.fixture
def opens(helper, monkeypatch):
    """A page of the settings opens over this list; what is no matter of the libraries stays out."""
    kodi = helper()
    kodi.list.publish()
    from lexmedia import area_settings
    for name in ("show_rows", "sync_theme", "custom_sync", "kodi_pages", "library_folders"):
        monkeypatch.setattr(area_settings, name, Mock())
    kodi.opens = area_settings.sync
    kodi.rows = lambda: [kodi.marks.get(f"lm.libs.{at}.id", "") for at in range(4)]
    return kodi


def test_a_page_of_the_settings_that_opens_has_the_libraries(opens):
    before = opens.rows()
    for name in [name for name in opens.marks if name.startswith("lm.libs.")]:
        del opens.marks[name]
    opens.opens()
    assert opens.rows() == before == ["movies", "music", "radio", "shows"]


def test_a_page_of_the_settings_that_opens_has_the_genres_and_tags_counted_anew(opens, monkeypatch):
    from lexmedia import own_libraries
    monkeypatch.setattr(own_libraries, "count_anew", counted := Mock())
    opens.opens()
    assert counted.call_count == 1


def test_an_arrow_pressed_while_a_page_opens_is_not_overwritten_by_the_older_order(opens, monkeypatch):
    """The next arrow goes by the place that is shown."""
    now, presses = opens.list.now, []

    def reads():
        found = now()
        presses.append(Thread(target=opens.list.change, args=(opens.libraries.move_at, 0), kwargs={"step": 1}))
        presses[0].start()
        presses[0].join(.3)
        return found
    monkeypatch.setattr(opens.list, "now", reads)
    opens.opens()
    presses[0].join()
    assert opens.rows() == ["music", "movies", "radio", "shows"]


def test_a_fresh_install_has_the_strings_before_the_skin_is_loaded(helper):
    kodi = helper(skin=ESTUARY)
    kodi.keeps("libraries.json", json.dumps(kodi.libraries.sound({"hidden": ["radio"], "no_menu": ["favourites"], "own": {"own1": {**KIDS, "name": "Tom & <Jerry>"}}})))
    kodi.sections.first()
    kodi.list.publish()
    for one in ET.parse(kodi.settings_file()).getroot():
        assert (one.attrib["type"], one.text) == ("bool", "true") or one.attrib["type"] == "string" and one.text
        kodi.strings[one.attrib["id"]] = one.text if one.attrib["type"] == "string" else True
    assert kodi.strings["home_place_1"] == "movies_own1" and kodi.strings["row_1_kind"] == "movies" and kodi.strings["name_own1"] == "Tom & <Jerry>"
    kodi.skin = LEXMEDIA
    kodi.list.publish()
    assert kodi.told == []
    assert_in_step(kodi, kodi.held())


def test_a_task_of_the_helper_reads_the_list_and_the_chosen_folders_and_writes_nothing(helper):
    kodi = helper(settings={"hide_movies": True})
    kodi.keeps("library-folders.json", '{"shows": ["/shows/"]}')
    assert kodi.list.now() == (kodi.libraries.from_settings("", {"hide_movies"}), {"shows": ["/shows/"]}), "what is hidden stays so before the list is made"
    own = kodi.libraries.add("movies", "tags", ["Kids"], kodi.libraries.sound({}))
    kodi.keeps("libraries.json", json.dumps(own))
    assert kodi.list.now()[0] == own and kodi.told == [] == kodi.waiting and kodi.held() == own


# --- when it is called


@pytest.fixture
def hears(helper, monkeypatch):
    """The listener of the service, where the first calls take longer before they come to anything."""
    helper()
    sys.modules["xbmc"].Monitor = type("Monitor", (), {})
    from lexmedia import listener
    longer, came = iter((.06, .03)), []
    monkeypatch.setattr(listener, "xbmc", Mock(Monitor=object, getSkinDir=lambda: ESTUARY))
    monkeypatch.setattr(listener.main, "run", lambda arguments: sleep(next(longer, 0)) or came.append(arguments))

    def heard(*calls):
        one = listener.Listener()
        for call in calls:
            one.onNotification("script.lexmedia", f"Other.{call}", "null")
        for thread in one.running:
            thread.join()
        return ["|".join(arguments) for arguments in came]
    return heard


def test_quick_presses_change_the_list_in_their_order(hears):
    """A row is told by its place, and the second press means the list after the first."""
    presses = ["library_move|0|1", "library_move|1|1", "library_shown|movies", "menu_move|0|1", "in_menu|1", "out_of_menu|live_tv"]
    assert hears(*presses) == presses


@pytest.mark.parametrize("presses", [("library_form", "library_open"), ("library_set|by|folders", "library_tick|1"), ("library_tick|1", "library_tick|2")])
def test_quick_presses_in_the_form_come_in_their_order(hears, presses):
    """The first tick names the library, and a second one on the same row takes the first away."""
    assert hears(*presses) == [*presses]


def test_nothing_else_waits_for_a_change_of_the_list(hears):
    assert hears("library_move|0|1", "refresh|list", "keys|ok")[-1] == "library_move|0|1"


def test_a_change_that_fails_holds_up_no_other_one(hears, monkeypatch):
    from lexmedia import listener
    came = []

    def runs(arguments):
        came.append(arguments[1])
        raise OSError
    monkeypatch.setattr(listener.main, "run", runs)
    hears("library_shown|movies", "library_shown|shows")
    assert came == ["movies", "shows"]


def test_the_folder_picker_of_the_settings_prints_the_new_rules(helper, monkeypatch):
    kodi = helper()
    kodi.list.publish()
    from lexmedia import area_settings
    monkeypatch.setattr(area_settings, "kodi", Mock(home=lambda: Mock(), call=lambda *_: {}, spoken=lambda: "en"))
    monkeypatch.setattr(area_settings.library_folders, "choose", lambda name, *_: area_settings.library_folders.save(name, ["/shows/"]) or True)
    monkeypatch.setitem(sys.modules, "lexmedia.area_library", Mock())
    monkeypatch.setattr(sys.modules["lexmedia"], "area_library", Mock(), raising=False)
    sys.modules["xbmc"].getLocalizedString = str
    area_settings.choose_folders("shows")
    assert "shows" in kodi.strings["rule_shows"]


@pytest.mark.parametrize(("skins", "calls"), [([LEXMEDIA] * 4, 1), ([ESTUARY] * 4, 1), ([LEXMEDIA, ESTUARY, ESTUARY, LEXMEDIA, LEXMEDIA], 2)])
def test_the_service_prints_at_its_start_and_when_the_skin_comes_back(helper, monkeypatch, skins, calls):
    """After a change of the skin or of the profile Kodi has the settings of the new one only once the skin is loaded. Its answer to a notification comes behind that."""
    kodi = helper()
    kodi.skin, looks = skins[0], iter(skins)
    monkeypatch.setitem(sys.modules, "xbmcplugin", Mock())
    sys.modules["xbmcgui"].WindowXMLDialog = object
    sys.modules["xbmc"].Monitor = object
    from lexmedia import area_settings, listener, main, next_episode, parent_items
    done = []

    def waits(_):
        kodi.skin = next(looks, None)
        return kodi.skin is None

    monkeypatch.setattr(listener, "Listener", lambda: done.append("hears") or SimpleNamespace(start=lambda _: None, waitForAbort=waits, art=SimpleNamespace(due=None), worker=None, running=[]))
    monkeypatch.setattr(listener, "time", SimpleNamespace(monotonic=iter(range(0, 1000, 10)).__next__))
    monkeypatch.setattr(listener, "guarded", lambda arguments: done.append(arguments[0]))
    for name in ("kodi", "profile_marks", "video_scan", "video_sleep", "area_music", "area_library", "library_folders"):
        monkeypatch.setattr(listener, name, Mock())
    listener.area_music.WAITING = {"words": None}
    monkeypatch.setattr(next_episode, "forget", Mock())
    monkeypatch.setattr(parent_items, "Keeper", Mock())
    for name, does in (("expect_theme_reset", lambda: None), ("ask_after_queue", lambda command: done.append(f"asks for {command}")), ("skin_in_question", lambda: True)):
        monkeypatch.setattr(area_settings, name, does)
    listener.attend(Mock(), lambda: False)
    assert "libraries" not in done and done.count("asks for libraries") == calls and main.found("COMMANDS", "libraries") is kodi.list.publish
    assert listener.library_folders.publish.called, "the menu of a station asks what it tells"
    first = [step for step in done if step in ("hears", "sections_first", "asks for libraries")]
    assert first[:first.index("asks for libraries")] == ["hears", *(["sections_first"] if skins[0] == ESTUARY else [])]
