"""The menu "Sections" of Home, run by the helper: what each level says, where the focus goes, and what Kodi is told as the menu closes."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import Thread
from unittest.mock import Mock

import pytest
from fake_kodi_library import settings_of_the_skin

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
WORDS = {31956: "Фильмы", 31957: "Музыка", 31958: "Радио", 31959: "Сериалы", 31941: "Медиатеки", 31942: "Телеканалы", 1036: "Избранное", 137: "Поиск", 744: "Файлы"}
HIDE = {"movies": "hide_movies", "music": "hide_music", "radio": "hide_radio", "shows": "hide_series"}
CARTOONS = ("movies", "Мультфильмы")  # own1, which stands before Movies
THREE = ("movies_own1", "shows", "music", "none", "none")
AS_EVER = ("own1", "movies", "music", "radio", "shows")
LAST, ONLY = "На главной должен остаться хотя бы один раздел", "Единственная в разделе"
ANEW = {"method": "GUI.ActivateWindow", "params": {"window": "home"}}
FIRST, ADD, LIBRARY = 801, 809, 831


def moves(name):
    return f"Перенести из раздела «{name}»"


class Kodi:
    """Kodi with the strings of the skin, the libraries that are hidden, the sheet and the focus. told: what was stored of the sections. counted: how often the titles of
    the libraries were counted anew. own: (kind, tag) of the libraries of the viewer besides CARTOONS, own2 and on."""

    def __init__(self, stored=AS_EVER, hidden=(), stations=True, language="Russian", own=()):
        self.strings = {f"home_place_{place}": word for place, word in enumerate(stored, 1)}
        self.hidden, self.stations, self.language, self.own = set(hidden), stations, language, (CARTOONS, *own)
        self.properties, self.told, self.asked, self.log, self.counted = {"lm.sheet": "home"}, [], [], [], 0
        self.focus, self.sheet, self.window = 793, True, "home"
        self.meanwhile = []  # what comes while the helper waits, one for each look

    def opens_home(self):
        self.properties["lm.home.kinds"] = "-".join(self.strings.get(f"row_{place}_kind", "") for place in range(1, 9))

    def waits(self, _):
        if self.meanwhile:
            self.meanwhile.pop(0)()
        return False

    def holds(self, condition):
        known = {"PVR.HasRadioChannels": self.stations, "Window.IsVisible(1142) | Window.IsVisible(1152)": self.sheet, "System.HasActiveModalDialog": self.sheet, "Window.IsActive(home)": self.window == "home"}
        if condition in known:
            return known[condition]
        if condition.startswith("Skin.String("):
            return any(self.strings.get(name) for name in re.findall(r"\((\w+)\)", condition))
        flag = re.fullmatch(r"Skin\.HasSetting\((\w+)\)", condition)[1]
        return self.strings.get(flag) is True or flag in {HIDE.get(name) for name in self.hidden}

    def builtin(self, action, *wait):
        assert not wait
        name, _, inside = action[:-1].partition("(")
        first, _, rest = inside.partition(",")
        if name == "SetProperty":
            self.properties[first] = rest.partition(",")[0]
        elif name == "SetFocus":
            assert self.sheet
            self.focus = int(first)
        elif name == "Dialog.Close":
            assert first == "1142"
            self.sheet = False
        elif name == "NotifyAll":
            assert inside == "script.lexmedia,refresh|list"
            self.counted += 1
        elif name == "Skin.Reset":
            assert not first.startswith("home_place_")
            self.strings.pop(first, None)
        elif name == "Skin.SetBool":
            self.strings[first] = True
        else:
            assert name == "Skin.SetString"
            self.strings[first] = rest[1:-1] if rest.startswith('"') else rest
            self.told += [(first, rest)] if first.startswith("home_place_") else []

    def json_rpc(self, text):
        call = json.loads(text)
        if call["method"] == "Settings.GetSkinSettings":
            return settings_of_the_skin(self.strings)
        if call["method"] == "VideoLibrary.GetMovies":
            return json.dumps({"id": 1, "result": {"limits": {"total": 1}}})
        self.asked.append({"method": call["method"], "params": call["params"]})
        assert not self.sheet, "Kodi opens no window under a dialog"
        self.opens_home()
        return json.dumps({"id": 1, "result": "OK"})

    def lines(self, kind, *fields):
        """What the rows of a level show: (name, second line, tick)"""
        found = []
        for at in range(13):
            row ={field: self.properties.get(f"lm.{kind}.{at}.{field}", "") for field in ("name", "label", "detail", "on")}
            if row["name"]:
                assert row["label"] == ("" if row["detail"] else row["name"])
                found.append((row["name"], row["detail"], row["on"]) if kind == "section" else (row["name"], row["detail"]))
        return found

    @property
    def level(self):
        return self.properties["lm.sheet"]

    def close(self):
        self.sheet = False
        self.run("sections_done")

    def stored(self):
        """What the places say, without those at the end that hold nothing."""
        said = [self.strings.get(f"home_place_{place}", "") for place in range(1, 9)]
        while said and said[-1] in ("", "none"):
            said.pop()
        return tuple(said)


@pytest.fixture
def opened(monkeypatch, tmp_path):
    def start(*given, enter=True, **more):
        monkeypatch.syspath_prepend(str(LIB))
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            monkeypatch.delitem(sys.modules, name)
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        made, engine, gui = Kodi(*given, **more), sys.modules["xbmc"], sys.modules["xbmcgui"]
        gui.WindowXMLDialog = object
        gui.Window = lambda _: Mock(setProperty=made.properties.__setitem__, getProperty=lambda name: made.properties.get(name, ""), clearProperty=lambda name: made.properties.pop(name, None))
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path / path.replace("special://profile/", ""))
        engine.executeJSONRPC, engine.executebuiltin, engine.getCondVisibility = made.json_rpc, made.builtin, made.holds
        engine.getInfoLabel = lambda name: made.strings.get(re.fullmatch(r"Skin\.String\((\w+)\)", name)[1], "")
        engine.getLocalizedString, engine.getLanguage = WORDS.__getitem__, lambda _: made.language
        engine.Monitor, engine.getSkinDir = lambda: Mock(waitForAbort=made.waits), lambda: "skin.lexmedia"
        from lexmedia import libraries, library_list, main
        state = libraries.from_settings("", {HIDE[name] for name in made.hidden & {*HIDE}})
        for kind, tag in made.own:
            state = libraries.add(kind, "tags", [tag], state)
        state = libraries.move("own1", state, -1)
        library_list.save(libraries.sound({**state, "hidden": [*made.hidden]}))
        made.strings.update({f"kind_{slot}": one["kind"] for slot, one in state["own"].items()})
        library_list.publish()
        made.opens_home()
        made.counted, made.told[:] = 0, []
        made.run = lambda *arguments: main.run([str(one) for one in arguments])
        made.profile = tmp_path
        if enter:
            made.run("sections")
        return made
    return start


def test_the_list_says_the_sections_from_the_top(opened):
    kodi = opened(THREE)
    assert kodi.level == "sections" and kodi.focus == FIRST
    assert kodi.lines("sections") == [("Фильмы", "Фильмы, Мультфильмы"), ("Сериалы", ""), ("Музыка", "")]
    assert kodi.properties["lm.sections.add"] == "1"


def test_every_library_in_a_section_of_its_own_leaves_nothing_to_add(opened):
    kodi = opened()
    assert kodi.lines("sections") == [(name, "") for name in ("Мультфильмы", "Фильмы", "Музыка", "Радио", "Сериалы")]
    assert kodi.properties["lm.sections.add"] == ""


def test_a_hidden_library_is_named_nowhere(opened):
    kodi = opened(THREE, hidden=("movies", "music"), stations=False)
    assert kodi.lines("sections") == [("Мультфильмы", ""), ("Сериалы", "")] and kodi.properties["lm.sections.add"] == ""
    kodi.run("sections_open", 0)
    assert kodi.lines("section") == [("Мультфильмы", ONLY, "1")]
    assert not {"Фильмы", "Радио"} & {text for name, text in kodi.properties.items() if not name.startswith(("lm.libs.", "lm.side."))}, "but in Manage libraries, and Radio without a station in the side menu"


def test_without_a_file_the_settings_say_which_library_is_hidden(opened):
    kodi = opened(THREE, hidden=("movies",), enter=False)
    (kodi.profile / "addon_data/script.lexmedia/libraries.json").unlink()
    (kodi.profile / SETTINGS).parent.mkdir(parents=True)
    (kodi.profile / SETTINGS).write_text('<settings><setting id="hide_movies" type="bool">true</setting></settings>')
    kodi.run("sections")
    assert kodi.lines("sections") == [("Мультфильмы", ""), ("Сериалы", ""), ("Музыка", "")]


def test_with_no_section_to_see_the_focus_is_on_the_row_that_adds_one(opened):
    kodi = opened(("movies", "none", "none", "none", "none"), hidden=("movies",))
    assert kodi.lines("sections") == [] and kodi.focus == ADD


def test_an_arrow_moves_a_section_and_the_list_says_so_at_once(opened):
    kodi = opened()
    kodi.run("sections_move", 3, 1)
    assert [name for name, _ in kodi.lines("sections")] == ["Мультфильмы", "Фильмы", "Музыка", "Сериалы", "Радио"]
    kodi.run("sections_move", 1, -1)
    assert [name for name, _ in kodi.lines("sections")][:2] == ["Фильмы", "Мультфильмы"]
    assert kodi.focus == FIRST, "the skin moves it, at the press"
    assert kodi.told == kodi.asked == []


def test_a_section_says_where_a_library_would_come_from_and_takes_it(opened):
    kodi = opened()
    kodi.run("sections_open", 1)
    assert (kodi.level, kodi.properties["lm.section.title"], kodi.focus) == ("section", "Раздел «Фильмы»", LIBRARY)
    assert kodi.lines("section") == [("Фильмы", ONLY, "1"), ("Мультфильмы", moves("Мультфильмы"), "")] and kodi.properties["lm.section.delete"] == "1"
    kodi.run("sections_press", 1)
    assert kodi.lines("section") == [("Фильмы", "", "1"), ("Мультфильмы", "", "1")]
    kodi.run("sections_back")
    assert (kodi.level, kodi.focus) == ("sections", FIRST), "the section above it has gone"
    assert kodi.lines("sections")[0] == ("Фильмы", "Фильмы, Мультфильмы") and len(kodi.lines("sections")) == 4


def test_a_page_begins_on_a_library_of_the_section(opened):
    """A second OK right after the one that opened it must not bring another library in."""
    kodi = opened()
    kodi.run("sections_open", 0)
    assert kodi.lines("section") == [("Фильмы", moves("Фильмы"), ""), ("Мультфильмы", ONLY, "1")] and kodi.focus == LIBRARY + 1


def test_a_section_takes_its_new_name_at_once(opened):
    kodi = opened(THREE)
    kodi.run("sections_open", 0)
    kodi.run("sections_press", 0)
    assert kodi.properties["lm.section.title"] == "Раздел «Мультфильмы»" and kodi.lines("section") == [("Фильмы", "", ""), ("Мультфильмы", ONLY, "1")]
    kodi.run("sections_press", 1)
    assert kodi.lines("section") == [("Фильмы", "", ""), ("Мультфильмы", ONLY, "1")], "the only one stays"


@pytest.mark.parametrize("at, focus", [(0, FIRST), (1, FIRST + 1), (2, FIRST + 1)])
def test_a_deleted_section_leads_back_to_the_one_that_stands_there_now(opened, at, focus):
    kodi = opened(THREE)
    kodi.run("sections_open", at)
    kodi.run("sections_delete")
    assert (kodi.level, kodi.focus) == ("sections", focus) and len(kodi.lines("sections")) == 2


def test_the_last_section_cannot_go_and_says_why(opened):
    kodi = opened(("shows", "none", "none", "none", "none"))
    kodi.run("sections_open", 0)
    assert kodi.lines("section") == [("Сериалы", LAST, "1")] and kodi.properties["lm.section.delete"] == ""
    kodi.run("sections_press", 0)
    kodi.run("sections_delete")
    assert kodi.lines("section") == [("Сериалы", LAST, "1")] and kodi.level == "section"


def test_one_of_two_libraries_can_leave_the_last_section(opened):
    kodi = opened(("movies_own1", "none", "none", "none", "none"))
    kodi.run("sections_open", 0)
    assert [detail for _, detail, _ in kodi.lines("section")] == ["", ""]
    kodi.run("sections_press", 1)
    assert kodi.lines("section") == [("Фильмы", LAST, "1"), ("Мультфильмы", "", "")]


def test_a_new_section_is_made_with_one_press_and_stands_at_the_end(opened):
    kodi = opened(THREE)
    kodi.run("sections_new")
    assert (kodi.level, kodi.properties["lm.section.title"], kodi.properties["lm.section.delete"], kodi.focus) == ("section", "Новый раздел", "", LIBRARY)
    assert kodi.lines("section") == [("Мультфильмы", moves("Фильмы"), ""), ("Фильмы", moves("Фильмы"), ""), ("Радио", "", "")]
    kodi.run("sections_press", 0)
    assert kodi.lines("sections") == [("Фильмы", ""), ("Сериалы", ""), ("Музыка", ""), ("Мультфильмы", "")] and (kodi.level, kodi.focus) == ("sections", FIRST + 3)


def test_back_from_a_new_section_leads_to_the_row_that_adds_one(opened):
    kodi = opened(THREE)
    kodi.run("sections_new")
    kodi.run("sections_back")
    assert (kodi.level, kodi.focus) == ("sections", ADD) and len(kodi.lines("sections")) == 3


@pytest.mark.parametrize("level, late", [
    (("sections_open", 0), ("sections_open", 1)), (("sections_open", 0), ("sections_move", 0, 1)), (("sections_open", 0), ("sections_new",)), (("sections_new",), ("sections_delete",)),
    (("sections_back",), ("sections_press", 0)), (("sections_back",), ("sections_delete",))])
def test_a_press_that_comes_after_the_level_has_changed_does_nothing(opened, level, late):
    kodi = opened(THREE)
    kodi.run(*level)
    before = dict(kodi.properties)
    kodi.run(*late)
    assert kodi.properties == before


@pytest.mark.parametrize("press", [("sections_back",), ("sections_press", 0), ("sections_delete",), ("sections_open", 0), ("sections_move", 0, 1), ("sections_new",)])
def test_a_press_in_a_menu_that_the_helper_does_not_know_closes_it(opened, press):
    """The helper was started anew while the menu was open: nothing would answer, and Back would go round between the arrow and the rows."""
    kodi = opened(THREE, enter=False)
    kodi.run(*press)
    assert not kodi.sheet
    kodi.close()
    assert kodi.told == kodi.asked == []


def test_the_menu_closes_without_a_change_and_kodi_hears_nothing(opened):
    kodi = opened()
    kodi.run("sections_move", 0, 1)
    kodi.run("sections_move", 1, -1)
    kodi.meanwhile = [lambda: pytest.fail("there is nothing to wait for")]
    kodi.run("sections_done")
    assert kodi.told == kodi.asked == [] and kodi.stored() == AS_EVER and kodi.counted == 0


def test_a_change_is_stored_once_in_all_strings_and_home_is_loaded_anew(opened):
    kodi = opened()
    kodi.run("sections_open", 1)
    kodi.run("sections_press", 1)
    kodi.close()
    assert kodi.told == [(f"home_place_{place}", word) for place, word in enumerate(("none", "movies_own1", "music", "radio", "shows", "none", "none", "none"), 1)]
    assert kodi.asked == [ANEW] and kodi.properties["lm.home.anew"] == "1"
    kodi.sheet = True
    kodi.run("sections")
    kodi.close()
    assert len(kodi.told) == 8 and kodi.asked == [ANEW], "nothing has changed since"


def test_a_menu_that_is_open_again_puts_the_new_home_off_until_it_closes(opened):
    kodi = opened()
    kodi.run("sections_move", 1, 1)
    kodi.run("sections_done")
    assert kodi.stored()[:3] == ("own1", "music", "movies") and kodi.asked == []
    kodi.run("sections")
    kodi.close()
    assert kodi.asked == [ANEW] and kodi.properties["lm.home.anew"] == "1"


def test_posters_take_the_place_of_posters_without_another_load_of_home(opened):
    kodi = opened()
    kodi.run("sections_move", 0, 1)
    kodi.close()
    assert kodi.stored()[:2] == ("movies", "own1") and kodi.asked == [] and "lm.home.anew" not in kodi.properties
    assert (kodi.strings["row_1_library"], kodi.strings["row_2_library"], kodi.counted) == ("movies", "own1", 1)


def test_sections_opened_again_at_once_come_at_once_with_what_was_changed(opened):
    kodi, held = opened(), []
    kodi.run("sections_move", 0, 1)

    def again():
        press = Thread(target=kodi.run, args=("sections",))
        press.start()
        press.join(1)
        held.append(press.is_alive())
    kodi.meanwhile = [again]
    kodi.run("sections_done")
    assert held == [False] and kodi.told == [], "the menu is open, so it is stored as that closes"
    assert [name for name, _ in kodi.lines("sections")][:2] == ["Фильмы", "Мультфильмы"]
    kodi.run("sections_move", 1, 1)
    kodi.close()
    assert kodi.stored()[:3] == ("movies", "music", "own1") and len(kodi.told) == 8 and kodi.asked == [ANEW]


def test_another_window_is_left_alone_for_home_loads_itself_when_it_opens(opened):
    kodi = opened()
    kodi.run("sections_move", 0, 1)
    kodi.window = "settings"
    kodi.close()
    assert kodi.stored()[:2] == ("movies", "own1") and kodi.asked == []


def test_a_hidden_library_comes_back_to_its_place(opened):
    kodi = opened(hidden=("movies", "music"))
    kodi.run("sections_move", 0, 1)
    kodi.close()
    assert kodi.stored() == ("radio", "movies", "music", "own1", "shows")


def test_broken_strings_are_mended_only_with_a_change(opened):
    kodi = opened(("shows", "podcasts", "music", "", "shows", "radio"))
    kodi.close()
    assert kodi.told == []
    kodi.sheet = True
    kodi.run("sections")
    kodi.run("sections_move", 0, 1)
    kodi.close()
    assert kodi.stored() == ("music", "none", "shows", "none", "none", "radio")


KIDS, HORROR, ANIME = ("movies", "Дети"), ("movies", "Ужасы"), ("shows", "Аниме")


def test_own_libraries_stand_in_the_menu_by_their_names(opened):
    kodi = opened(("movies_own1", "shows", "own2", "music"), own=(KIDS, HORROR, ANIME))
    assert kodi.lines("sections") == [("Фильмы", "Фильмы, Мультфильмы"), ("Сериалы", ""), ("Дети", ""), ("Музыка", "")]
    kodi.run("sections_open", 2)
    assert (kodi.properties["lm.section.title"], kodi.focus) == ("Раздел «Дети»", LIBRARY + 2)
    assert kodi.lines("section") == [("Фильмы", moves("Фильмы"), ""), ("Мультфильмы", moves("Фильмы"), ""), ("Дети", ONLY, "1"), ("Ужасы", "", "")]
    kodi.run("sections_press", 3)
    assert kodi.properties["lm.section.title"] == "Раздел «Дети, Ужасы»"
    kodi.run("sections_back")
    kodi.run("sections_new")
    assert [name for name, *_ in kodi.lines("section")] == ["Мультфильмы", "Фильмы", "Дети", "Ужасы", "Радио", "Аниме"]
    kodi.run("sections_press", 5)
    kodi.close()
    assert kodi.stored() == ("movies_own1", "shows", "own2_own3", "music", "own4") and kodi.asked == [ANEW]
    assert (kodi.strings["row_3_title"], kodi.strings["row_5_title"], kodi.strings["row_5_kind"]) == ("Дети, Ужасы", "Аниме", "shows")


def test_with_every_place_taken_nothing_can_be_added(opened):
    kodi = opened((*AS_EVER, "own2", "own3"), own=(KIDS, HORROR, ANIME))
    kodi.run("sections_new")
    assert kodi.lines("section") == [("Аниме", "", "")]
    kodi.run("sections_press", 0)
    assert len(kodi.lines("sections")) == 8 and kodi.focus == FIRST + 7 and kodi.properties["lm.sections.add"] == ""
    kodi.close()
    assert kodi.stored() == (*AS_EVER, "own2", "own3", "own4")


def test_every_library_there_can_be_has_a_row_on_the_page_of_a_new_section(opened):
    kodi = opened(("none",) * 5, own=[KIDS] * 7)
    kodi.run("sections_new")
    assert len(kodi.lines("section")) == 12


def test_english_words(opened):
    kodi = opened(THREE, language="English (UK)")
    kodi.run("sections_new")
    assert kodi.properties["lm.section.title"] == "New section" and kodi.lines("section")[0][1] == 'Move from the section "Фильмы"'
    kodi.run("sections_back")
    kodi.run("sections_open", 1)
    assert kodi.lines("section") == [("Сериалы", "The only one in this section", "1")]


# a fresh install

SETTINGS = "addon_data/skin.lexmedia/settings.xml"


def test_a_profile_that_never_had_the_skin_gets_the_three_sections_before_it_is_loaded(opened):
    """Kodi writes this file half a second after the skin has been loaded for the first time, whatever its version, and reads it as it loads the skin."""
    kodi = opened(enter=False)
    (kodi.profile / "addon_data/script.lexmedia/libraries.json").unlink()
    kodi.run("sections_first")
    root = ET.parse(kodi.profile / SETTINGS).getroot()
    said = {one.attrib["id"]: one.text for one in root}
    assert root.tag == "settings" and {(one.tag, one.attrib["type"]) for one in root} == {("setting", "string")} and len(said) == len(root)
    assert {name: word for name, word in said.items() if name.startswith("home_")} == {f"home_place_{place}": word for place, word in enumerate(("movies", "shows", "music", "none", "none"), 1)}
    assert [said[f"lib_{place}"] for place in range(1, 5)] == ["movies", "music", "radio", "shows"] and "lib_5" not in said  # all of them in test_library_list


def test_a_profile_that_had_the_skin_keeps_what_it_has(opened):
    kodi = opened(enter=False)
    file = kodi.profile / SETTINGS
    file.parent.mkdir(parents=True)
    file.write_text("<settings/>")
    kodi.run("sections_first")
    assert file.read_text() == "<settings/>"
