"""The page Manage libraries as the viewer walks through it, with the remote and the pointer: the settings of the skin and the helper together."""
import json
import re
import sys
from contextlib import suppress
from pathlib import Path
from threading import Thread
from unittest.mock import Mock

import pytest
from builder.areas import settings
from builder.areas.shared import ARROW
from builder.assemble import all_strings
from builder.layout import MINI_HEIGHT, SCREEN
from builder.template import SCALE
from fake_kodi_library import settings_of_the_skin
from kodi_walk import Walk, decided
from test_kodi_skin_calls import split_by_kodi

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
ADD, TICKS, HUB = "5413", "5460", str(settings.above("manage_libraries"))
PAGE = NAME, GENRES, TAGS, FOLDERS, CHOICE, SHOWN, DELETE = [*map(str, range(6001, 6008))]
CHOICES = MOVIES, SHOWS, BY_GENRES, BY_TAGS, BY_FOLDERS = [*map(str, range(6011, 6016))]
MENU = "5414"
CALL = "NotifyAll(script.lexmedia,"
SOURCES = [{"label": "Films", "file": "/films/"}, {"label": "Kids", "file": "/kids/"}, {"label": "Shows", "file": "/shows/"}]
STAYS = "Чтобы убрать, удалите медиатеку"


def row(at):
    return str(5401 + at)


def up(at):
    return str(5420 + at)


def down(at):
    return str(5440 + at)


class Page(Walk):
    """The settings with the helper behind them. Kodi draws the list of ticks anew at every `draw`, once a second in truth. What the helper is asked for comes after
    everything that the press itself does. answers: of the keyboard, the folder picker and the question; asked: their texts. titles: what Kodi has of each kind;
    counts: what it was asked about them."""

    def __init__(self, built, titles, sources, window):
        super().__init__(built, window, {}, ())
        self.titles, self.sources, self.strings, self.answers, self.asked, self.dialogs = titles, sources, {}, [], [], 0
        self.rows, self.item, self.counts = {}, 0, []

    # what the walk has to know beside

    def fact(self, fact):
        if found := re.fullmatch(r"Control\.IsEnabled\((\d+)\)", fact):
            return self.holds(self.one(found[1]).findtext("enable"))
        if found := re.fullmatch(r"Skin\.HasSetting\((\w+)\)", fact):
            return self.strings.get(found[1]) is True
        if fact == "System.HasVisibleModalDialog":
            self.dialogs -= 1
            return self.dialogs >= 0
        if found := re.fullmatch(rf"Integer\.IsGreater\(Container\({TICKS}\)\.Position,(\d+)\)", fact):
            return self.item > int(found[1])
        if fact.startswith(("Library.", "Window.IsActive(home)", "System.HasActiveModalDialog")):
            return False
        return super().fact(fact)

    def label_of(self, name):
        if name == f"Container({TICKS}).ListItemAbsolute(0).Property(stamp)":
            self.draw()
            return self.rows[0]["stamp"]
        if name == f"Container({TICKS}).CurrentItem":
            return str(self.item + 1) if self.rows else "0"
        return str(self.strings.get(re.fullmatch(r"Skin\.String\((\w+)\)", name)[1], ""))

    def value(self, text):
        text = text.replace(f"$ESCINFO[Container({TICKS}).ListItem.Property(stamp)]", self.rows.get(self.item, {}).get("stamp", ""))
        text = re.sub(r"\$ESCVAR\[(\w+)\]", lambda found: self.variable(found[1]), text)
        text = re.sub(r"\$INFO\[Window\(home\)\.Property\(([\w.]+)\),([^],]*),([^],]*)\]", lambda found: f"{found[2]}{self.properties[found[1]]}{found[3]}" if self.properties.get(found[1]) else "", text)
        return super().value(text)

    def builtin(self, command, *wait):
        name, given = command.partition("(")[0], split_by_kodi(command)
        assert not wait or name.startswith("Skin.")
        if name == "SetFocus":
            if self.dialogs <= 0:  # else the dialog that still fades out gets it
                self.do([f"SetFocus({given[0]})"])
                self.item = int(given[1]) if len(given) > 1 else self.item
        elif name in ("SetProperty", "ClearProperty"):
            self.properties.update({given[0]: given[1]}) if name == "SetProperty" else self.properties.pop(given[0], None)
        elif name == "Control.Move":
            assert given[0] == TICKS
            self.item = (self.item + int(given[1])) % len(self.rows)
        elif name == "Skin.Reset":
            self.strings.pop(given[0], None)
        elif name in ("Skin.SetString", "Skin.SetBool"):
            self.strings[given[0]] = given[1] if name == "Skin.SetString" else True
        else:
            assert name == "NotifyAll", command
            self.done += [command] if "library_folder" in command or "library_count" in command else []

    def json_rpc(self, text):
        call = json.loads(text)
        method, given = call["method"], call["params"]
        if method == "Settings.GetSkinSettings":
            return settings_of_the_skin(self.strings)
        if method == "Files.GetSources":
            return json.dumps({"id": 1, "result": {"sources": self.sources}})
        key, (field,) = {"VideoLibrary.GetMovies": "movies", "VideoLibrary.GetTVShows": "tvshows"}[method], given["properties"]
        self.counts.append((key, field))
        return json.dumps({"id": 1, "result": {key: [{field: one.get(field, [])} for one in self.titles[key]]}})

    def answer(self, *told):
        self.asked.append(told)
        self.dialogs = 2
        return self.answers.pop(0)

    # what the viewer does

    def settle(self):
        while calls := [one for one in self.done if one.startswith(CALL)]:
            self.done = [one for one in self.done if not one.startswith(CALL)]
            for one in calls:
                self.helper(*[part for part in re.split("[|\ufdd0]", one[len(CALL):-1])])
        return self

    def draw(self):
        count = int(self.properties.get("lm.tick.count", "0"))
        self.rows = {at: {field: self.properties.get(f"lm.tick.{at}.{field}", "") for field in ("name", "detail", "count", "shape", "turn", "stamp")} for at in range(count)}
        return self

    def key(self, tag):
        super().key(tag)
        return self.settle()

    def click(self, number=None):
        super().click(number)
        return self.settle()

    def goes(self, *tags):
        return [self.key(f"on{tag}").at for tag in tags]

    def press(self, name):
        """OK on a tag or a folder as it is drawn, or a click there."""
        self.item = next(at for at, one in self.rows.items() if one["name"] == name)
        self.focus(TICKS)
        assert self.at == TICKS
        item = self.one(TICKS).findall("content/item")[self.item]
        self.run([(one.get("condition"), one.text) for one in item.findall("onclick")])
        return self.settle()

    # what is seen

    def libraries(self):
        """[(name, second line, whether it is muted)] of the list."""
        found = []
        for at in range(12):
            button = self.one(row(at))
            if self.shown(button):
                texts = [self.value(one.findtext("label")) for one in self.parents[button].findall("control[@type='label']") if self.shown(one)]
                found.append((*(texts + [""])[:2], bool(self.properties.get(f"lm.libs.{at}.hidden"))))
        return found

    def names(self):
        return [name for name, *_ in self.libraries()]

    def beside(self):
        """[(control, value)] of the page to the right of the list."""
        found = []
        for number in PAGE:
            button = self.one(number)
            if self.shown(button):
                values = [self.value(one.findtext("label")) for one in self.parents[button].findall("control[@type='label']") if self.shown(one)]
                found.append((number, values[0] if values else self.holds(button.findtext("selected")) if number == SHOWN else ""))
        return found

    def picked(self):
        return [number for number in CHOICES if self.holds(self.one(number).findtext("selected"))]

    def listed(self):
        """[(name, the number beside the box)] of the ticks."""
        return [(one["name"], one["count"]) for one in self.draw().rows.values()]

    def heads(self):
        """What is written above the ticks."""
        return [one.findtext("label") for one in self.parents[self.one(TICKS)].findall("control[@type='label']") if one.find("visible") is not None and self.shown(one)]

    def ticks(self):
        """{name: its second line} of what is ticked, by the layout of the skin."""
        found = {}
        for one in self.rows.values():
            def fact(asked, one=one):
                field = re.search(r"ListItem\.Property\((\w+)\)", asked)
                if not field:
                    return self.fact(asked)
                held = one[field[1]]
                return not held if asked.startswith("String.IsEmpty(") else held in self.properties.get("lm.ticks", "") if asked.startswith("String.Contains(") else held == asked[:-1].rpartition(",")[2]
            seen = [part for part in self.one(TICKS).find("itemlayout/control").findall("control") if decided(part.findtext("visible"), fact)]
            signs, lines = ([part.findtext(tag) for part in seen if part.findtext(tag)] for tag in ("texture", "label"))
            assert lines[0] == "$INFO[ListItem.Label]" and lines.pop() == "$INFO[ListItem.Property(count)]" and len(lines) < 3 and len([sign for sign in signs if "tick_" in sign or "Add" in sign]) == (0 if one["turn"] else 1)
            if "lexmedia/xml/dialogs/tick_on.png" in signs:
                found[one["name"]] = "".join(all_strings()[line[10:-1]]["ru"] if line.startswith("$LOCALIZE") else one["detail"] for line in lines[1:])
        return found

    @property
    def own(self):
        return json.loads(self.file.read_text(encoding="utf-8"))["own"]


@pytest.fixture
def page(monkeypatch, tmp_path, skin_built):
    def start(at="5401", own=(), tags=(("Fun", "Kids"), ("Anime", "Night")), titles=None, sources=SOURCES, folders=None, hidden=(), window="Settings.xml", language="Russian"):
        monkeypatch.syspath_prepend(str(LIB))
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            monkeypatch.delitem(sys.modules, name)
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        titles = titles or {kind: [{"tag": [one]} for one in names] for kind, names in zip(("movies", "tvshows"), tags)}
        made, engine, gui = Page(skin_built, titles, sources, window), sys.modules["xbmc"], sys.modules["xbmcgui"]
        gui.WindowXMLDialog = object
        gui.Window = lambda _: Mock(setProperty=made.properties.__setitem__, getProperty=lambda name: made.properties.get(name, ""), clearProperty=lambda name: made.properties.pop(name, None))
        gui.Dialog = lambda: Mock(browse=made.answer, yesno=lambda *told, **buttons: made.answer(*told, buttons["nolabel"], buttons["yeslabel"]))
        engine.Keyboard = lambda shown, title: (lambda typed: Mock(isConfirmed=lambda: typed is not None, getText=lambda: typed))(made.answer(shown, title))
        sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path / path.replace("special://profile/", ""))
        engine.executeJSONRPC, engine.executebuiltin, engine.getCondVisibility, engine.getInfoLabel = made.json_rpc, made.builtin, made.holds, made.label_of
        engine.getLocalizedString, engine.getLanguage = (lambda number: all_strings()[str(number)]["ru"] if str(number) in all_strings() else str(number)), lambda _: language
        engine.Monitor, engine.getSkinDir = lambda: Mock(waitForAbort=lambda _: False), lambda: "skin.lexmedia"
        from lexmedia import libraries, library_folders, library_list, main
        made.file, made.state = library_list.stored(), libraries.sound({})
        for kind, by, values, name in own:
            made.state = libraries.add(kind, by, values, made.state)
            made.state = libraries.rename([*made.state["own"]][-1], made.state, name)
        for name in hidden:
            made.state = libraries.set_hidden(name, made.state, True)
        for name, paths in (folders or {}).items():
            library_folders.save(name, paths)
        library_list.save(made.state)
        library_list.publish()
        made.helper = lambda *arguments: main.run([*arguments])
        made.now = lambda: library_list.now()[0]
        made.focus(HUB)
        made.properties["lm.settings.way"] = "1"
        made.focus(at)
        return made.settle()
    return start


OWN = [("movies", "tags", ["Kids"], ""), ("shows", "folders", ["/shows/", "/anime/"], "Для вечера")]


# --- the list


def test_every_library_stands_in_the_list_with_what_an_own_one_holds_and_a_hidden_one_is_muted(page):
    walk = page(own=OWN, hidden=("music", "own1"))
    assert walk.libraries() == [("Фильмы", "", False), ("Kids", "Фильмы · Тег: Kids", True), ("Музыка", "", True), ("Радио", "", False), ("Сериалы", "", False),
                                ("Для вечера", "Сериалы · Папка: shows, anime", False)]
    colours = {}
    for at in range(6):
        names = [one for one in walk.parents[walk.one(row(at))].findall("control[@type='label']") if walk.shown(one)]
        colours[at] = names[0].findtext("textcolor")
    assert {at for at, colour in colours.items() if colour in ("$VAR[LM_Profile_textMuted]", "$VAR[LM_SetMuted]")} == {1, 2}
    assert "lexmedia/icons/Movie.png" in [walk.value(one.findtext("texture")) for one in walk.parents[walk.one(row(0))].findall("control[@type='image']") if walk.shown(one)]


def test_the_list_ends_where_the_libraries_do(page):
    walk = page()
    assert walk.names() == ["Фильмы", "Музыка", "Радио", "Сериалы"]
    assert walk.goes("down", "down", "down", "down", "down", "up", "up") == [row(1), row(2), row(3), ADD, MENU, ADD, row(3)]
    assert page().goes("up") == [str(ARROW)]


def test_the_row_of_the_side_menu_stands_below(page):
    """What it opens: test_side_menu_list."""
    rows = settings.page_rows("manage_libraries")
    assert rows[-1]["title"]["en"] == "Side menu" and len(rows) == 12 + 1 + 1 and [rows[12]["control"], rows[13]["control"]] == [int(ADD), int(MENU)]
    walk = page(MENU)
    assert walk.goes("down", "up", "down", "left") == [MENU, ADD, MENU, HUB] and marked_in(walk) == []


# --- the arrows


def test_the_arrows_at_the_ends_are_dimmed_and_the_keys_pass_them(page):
    walk = page(own=OWN)
    for at in range(6):
        group = walk.parents[walk.one(row(at))]
        signs = [one.find("texture").get("colordiffuse") for one in group.findall("control[@type='image']") if "/Arrow" in one.findtext("texture") and walk.shown(one)]
        assert signs == [f"$VAR[LM_Profile_{'text' if can else 'textFaint'}]" for can in (at > 0, at < 5)], at
        places = {float(one.findtext("left")) / SCALE for one in group.findall("control[@type='button']")[1:]} | {float(one.findtext("left")) / SCALE for one in group.findall("control[@type='image']")
                                                                                                                  if one.findtext("texture") == "lexmedia/circle.png"}
        assert places == {462, 522}
    assert walk.goes("right", "down", "down", "up", "left", "right", "right") == [down(0), down(1), down(2), down(1), up(1), down(1), NAME]
    walk = page(row(5), own=OWN)
    assert walk.goes("right", "down", "up", "up", "right", "left", "left", "left") == [up(5), ADD, row(5), row(4), up(4), row(4), HUB, "9001"]


def test_the_remote_goes_along_the_arrows_of_a_column(page):
    walk = page(up(4), own=OWN)
    assert walk.goes("down", "up", "up", "up", "up", "up") == [up(5), up(4), up(3), up(2), up(1), down(0)]
    walk.point(down(3))
    assert walk.goes("down", "down", "up") == [down(4), up(5), up(4)]
    walk.point(up(5))
    assert walk.goes("down") == [ADD] and walk.refused == []


def test_the_page_lies_behind_the_arrows_and_back_leaves_them_as_the_row(page):
    walk = page(row(1))
    assert walk.goes("right", "right", "right") == [up(1), down(1), CHOICE]
    assert walk.goes("left") == [row(1)]
    walk = page(row(3))
    assert walk.goes("right", "right") == [up(3), CHOICE], "the last one has a dimmed arrow"
    walk = page(up(3))
    assert walk.goes("back") == [HUB]


@pytest.mark.parametrize("by_pointer", [False, True])
def test_an_arrow_moves_its_library_alone_and_the_focus_and_the_page_go_along(page, by_pointer):
    """An own library does not go along with Movies. By the pointer the focus was in the page of another library."""
    walk = page(row(2) if by_pointer else down(0), own=OWN[:1])
    if by_pointer:
        walk.click(row(2)).point(down(0))
    seen = []
    for _ in range(5):
        walk.click()
        seen.append((walk.at, walk.names().index("Фильмы"), walk.properties["lm.settings.library"], walk.properties["lm.settings.at"]))
    assert seen == [(down(1), 1, row(1), "1"), (down(2), 2, row(2), "1"), (down(3), 3, row(3), "1"), (up(4), 4, row(4), "1"), (up(3), 3, row(3), "1")]
    assert walk.names() == ["Kids", "Музыка", "Радио", "Фильмы", "Сериалы"] and walk.refused == []


# --- the page of a library


def test_the_page_beside_the_list_is_that_of_the_library_with_the_focus(page):
    walk = page(own=OWN, folders={"movies": ["/films/"]}, hidden=("own1",))
    due = {0: [(CHOICE, "films"), (SHOWN, True)], 1: [(NAME, "Kids"), (TAGS, "Kids"), (SHOWN, False), (DELETE, "")], 2: [(CHOICE, ""), (SHOWN, True)],
           3: [(SHOWN, True)], 4: [(CHOICE, ""), (SHOWN, True)], 5: [(NAME, "Для вечера"), (FOLDERS, "shows, anime"), (SHOWN, True), (DELETE, "")]}
    for at, wanted in due.items():
        walk.point(row(at))
        assert walk.beside() == wanted, at
        first = wanted[0][0]
        assert walk.click().at == first and walk.properties["lm.settings.at"] == "2" and walk.beside() == wanted
        assert walk.goes("left") == [row(at)] and walk.properties["lm.settings.at"] == "1"
        assert walk.click().goes("back") == [row(at)]


def marked_in(walk):
    return [number for number in (*map(row, range(12)), ADD) if any(
        walk.shown(one) and "st_row_" in one.findtext("texture") for one in walk.parents[walk.one(number)].findall("control[@type='image']"))]


def test_the_pointer_alone_leaves_the_row_marked_whose_page_it_goes_to(page):
    """The pointer brings no page to the left by itself, so the level stays that of the list."""
    walk = page(own=OWN)
    walk.click(row(4))
    walk.key("onleft")
    walk.point(row(5)).point(SHOWN)
    assert walk.properties["lm.settings.at"] == "1" and marked_in(walk) == [row(5)]
    walk.point(ARROW)
    assert marked_in(walk) == [row(5)]
    walk.point(ADD).settle().draw().point(MOVIES)
    assert marked_in(walk) == [ADD]
    assert walk.point(row(1)).goes("back") == [HUB]
    assert walk.properties["lm.settings.at"] == "0" and marked_in(walk) == [], "in the settings the list is only looked at"


def test_a_click_on_a_tag_straight_from_the_list_goes_into_the_form(page):
    walk = page(ADD).draw()
    walk.press("Kids")
    assert (walk.properties["lm.settings.at"], walk.properties["lm.settings.way"], walk.properties["lm.settings.row"]) == ("2", "2", TICKS) and marked_in(walk) == [row(1)]
    assert walk.goes("left") == [row(1)] and walk.properties["lm.settings.at"] == "1"


def test_the_row_whose_page_has_the_focus_stays_marked(page):
    """The pages of Movies, Music and TV shows look the same, so the list says whose page is open."""
    walk = page(own=OWN)

    def marked():
        return marked_in(walk)
    for at in range(6):
        walk.point(row(at))
        assert marked() == [], "the focus says it"
        walk.click()
        assert marked() == [row(at)]
        walk.key("onleft")
        assert marked() == []
    walk.point(row(1)).click()
    walk.focus(TAGS)
    walk.click()
    assert walk.properties["lm.settings.2"] == "library_form" and marked() == [row(1)]
    walk.click(ADD)
    assert walk.at == MOVIES and marked() == [ADD]
    walk.draw().press("Fun")
    made = [f"lm.libs.{at}.id" for at in range(12) if walk.properties.get(f"lm.libs.{at}.id") == walk.properties["lm.form.slot"]]
    assert marked() == [row(int(made[0].split(".")[2]))], "what the first tick made"


def test_a_click_on_another_library_while_the_focus_is_in_a_page_opens_that_one(page):
    walk = page(row(4), own=OWN)
    for at, first in ((1, NAME), (3, SHOWN), (5, NAME), (0, CHOICE)):
        walk.click(row(at))
        assert (walk.at, walk.properties["lm.settings.library"], walk.beside()[0][0]) == (first, row(at), first)
    assert walk.refused == []
    for number in PAGE:
        assert walk.one(number).find("visible") is None and (number == SHOWN) == (walk.parents[walk.one(number)].find("visible") is None), "Kodi refuses the focus to a control that was hidden in the last picture"


def test_a_click_on_an_arrow_out_of_a_page_says_all_of_it_itself(page):
    """Kodi decides for a whole click before it does the first thing, and keeps for a picture what it knew about the way."""
    walk = page(row(3))
    walk.click()
    for arrow, target, there in ((down(0), down(1), row(1)), (up(2), up(1), row(1)), (down(2), up(3), row(3)), (up(1), down(0), row(0))):
        texts = walk.due([(one.get("condition"), one.text) for one in walk.one(arrow).findall("onclick")])
        assert {f"SetProperty(lm.settings.row,{target},home)", f"SetProperty(lm.settings.library,{there},home)", "SetProperty(lm.settings.at,1,home)", "SetProperty(lm.settings.2,library_page,home)"} <= {*texts}
        assert texts[-1] == f"SetFocus({target})"


def test_the_keys_pass_what_a_page_has_not(page):
    walk = page(row(1), own=OWN)
    walk.click()
    assert walk.goes("down", "down", "down", "down", "up", "up", "up", "up") == [TAGS, SHOWN, DELETE, DELETE, SHOWN, TAGS, NAME, str(ARROW)]
    walk = page(row(1))
    assert walk.click().goes("down") == [SHOWN]


def test_a_library_is_hidden_and_shown_on_its_page_and_ok_on_the_row_hides_nothing(page):
    walk = page(row(0), own=OWN[:1])
    walk.click()
    assert walk.now()["hidden"] == []
    walk.click(SHOWN)
    assert walk.now()["hidden"] == ["movies"] and walk.beside()[-1] == (SHOWN, False) and walk.libraries()[0] == ("Фильмы", "", True)
    walk.click(SHOWN)
    assert walk.now()["hidden"] == []


@pytest.mark.parametrize("typed, name, shown", [("1984, [B] 🎬", "1984, [B] 🎬", "1984, [B] 🎬"), ("", "", "Fun, Kids"), (None, "Старое", "Старое"), ("Старое", "Старое", "Старое")])
def test_a_name_is_typed_and_an_empty_one_is_that_of_the_tags(page, typed, name, shown):
    walk = page(row(1), own=[("movies", "tags", ["Fun", "Kids"], "Старое")])
    walk.answers = [typed]
    walk.click().click()
    assert walk.asked == [("Старое", "Название")] and walk.own["own1"]["name"] == name and walk.beside()[0] == (NAME, shown) and walk.names()[1] == shown


def test_the_name_of_the_tags_stays_that_of_the_tags_after_ok_on_it(page):
    walk = page(row(1), own=OWN[:1])
    walk.answers = ["Kids"]
    walk.click().click()
    assert walk.own["own1"]["name"] == ""


# --- the form


def test_the_form_begins_with_films_and_their_tags_and_makes_nothing_by_itself(page):
    walk = page(ADD)
    assert walk.shown(walk.one(TICKS)) and [one["name"] for one in walk.draw().rows.values()] == ["Fun", "Kids"], "seen before one goes in"
    assert walk.key("onright").at == MOVIES and walk.picked() == [MOVIES, BY_TAGS] and walk.properties["lm.settings.at"] == "2"
    assert walk.goes("down", "down", "down", "down", "down", "up") == [SHOWS, BY_GENRES, BY_TAGS, BY_FOLDERS, TICKS, BY_FOLDERS]
    assert walk.goes("left") == [ADD] and walk.own == {}
    assert walk.click().at == MOVIES and walk.goes("back") == [ADD]


def test_ok_on_add_library_goes_into_the_form_that_stands_beside_it(page):
    walk = page(ADD)
    before, walk.titles = walk.draw().rows, {}
    assert walk.click().at == MOVIES and walk.draw().rows == before


@pytest.mark.parametrize("touched", [lambda walk: walk.click(SHOWS), lambda walk: walk.click(BY_FOLDERS), lambda walk: walk.press("Tag 1"), lambda walk: walk.press("Загрузить ещё")])
def test_a_click_on_add_library_out_of_a_form_that_was_used_begins_a_new_one(page, touched):
    walk = page(ADD, tags=([f"Tag {number}" for number in range(301)], ("Anime",)))
    touched(walk.click().draw())
    walk.click(ADD).draw()
    assert walk.at == MOVIES and walk.picked() == [MOVIES, BY_TAGS] and walk.rows[0]["name"] == "Tag 0" and walk.ticks() == {} and walk.properties.get("lm.form.slot", "") == ""


def test_the_form_is_written_by_ok_when_the_helper_has_started_since(page):
    walk = page()
    usual, walk.helper = walk.helper, lambda *_: None
    walk.point(ADD).settle().helper = usual
    assert walk.click().at == MOVIES and [one["name"] for one in walk.draw().rows.values()] == ["Fun", "Kids"]


def test_the_first_tick_makes_the_library_and_more_add_to_it(page):
    walk = page(ADD)
    walk.click().click(SHOWS).draw()
    assert walk.picked() == [SHOWS, BY_TAGS] and [one["name"] for one in walk.rows.values()] == ["Anime", "Night"]
    walk.press("Anime")
    assert walk.own == {"own1": {"kind": "shows", "by": "tags", "values": ["Anime"], "name": ""}} and walk.ticks() == {"Anime": STAYS}
    assert walk.libraries()[-1] == ("Anime", "Сериалы · Тег: Anime", False) and walk.strings["lib_5"] == "own1" and walk.strings["home_place_4"] == "shows_own1"
    assert walk.at == TICKS and not [number for number in CHOICES if walk.can_focus(walk.one(number))]
    walk.press("Night")
    assert walk.own["own1"]["values"] == ["Anime", "Night"] and walk.ticks() == {"Anime": "", "Night": ""} and walk.names()[-1] == "Anime, Night"
    walk.press("Anime")
    assert walk.own["own1"]["values"] == ["Night"]
    walk.press("Night")
    assert walk.own["own1"]["values"] == ["Night"] and walk.ticks() == {"Night": STAYS}, "the last one stays"
    assert walk.goes("up") == [str(ARROW)], "the choices are fixed"


@pytest.mark.parametrize("way", ["left", "back"])
def test_out_of_the_form_the_focus_is_on_the_new_library_and_the_next_form_is_empty(page, way):
    walk = page(ADD)
    walk.click().draw().press("Kids")
    assert walk.goes(way) == [row(1)] and walk.beside()[0] == (NAME, "Kids")
    walk.point(ADD).settle()
    assert walk.properties.get("lm.form.slot", "") == walk.properties.get("lm.ticks", "") == "" and walk.picked() == [MOVIES, BY_TAGS]
    walk.click().draw().press("Fun")
    assert {slot: one["values"] for slot, one in walk.own.items()} == {"own1": ["Kids"], "own2": ["Fun"]}


def test_a_click_on_add_library_out_of_the_form_of_another_one_begins_a_new_one(page):
    walk = page(ADD)
    walk.click().draw().press("Kids")
    walk.click(ADD)
    assert walk.at == MOVIES and walk.picked() == [MOVIES, BY_TAGS] and walk.properties.get("lm.form.slot", "") == "" and walk.properties["lm.settings.opener"] == ADD


def test_without_tags_the_folders_come_first_and_the_tags_say_why(page):
    walk = page(ADD, tags=((), ("Anime",)))
    assert walk.click().picked() == [MOVIES, BY_FOLDERS]
    for by, says in ((BY_TAGS, "В Kodi нет тегов для фильмов"), (BY_GENRES, "В Kodi нет жанров для фильмов")):
        walk.click(by)
        assert walk.properties.get("lm.form.nothing", "") == says and not walk.shown(walk.one(TICKS))
    assert walk.goes("down", "down", "down") == [BY_TAGS, BY_FOLDERS, BY_FOLDERS]
    walk.click(BY_FOLDERS)
    assert walk.shown(walk.one(TICKS)) and walk.properties.get("lm.form.nothing", "") == ""
    assert walk.click(SHOWS).picked() == [SHOWS, BY_FOLDERS], "what the viewer has chosen stays"


FILMS = [{"genre": ["драма"], "tag": ["zombie", "Night 10"]}, {"genre": ["мультфильм", "семейный"], "tag": ["Night 2"]}, {"genre": ["мультфильм", "Боевик"], "tag": ["anime", "zombie"]},
         {"genre": ["мультфильм", "семейный", "драма"], "tag": ["Night 10", " "]}, {}]
LIBRARY = {"movies": FILMS, "tvshows": [{"genre": ["Animation"], "tag": ["netflix"]}]}


def test_the_form_begins_with_the_genres_and_the_most_titles_come_first(page):
    walk = page(ADD, titles=LIBRARY)
    assert walk.click().picked() == [MOVIES, BY_GENRES] and walk.heads() == ["$LOCALIZE[135]"]
    assert walk.listed() == [("мультфильм", "3"), ("драма", "2"), ("семейный", "2"), ("Боевик", "1")], "the same number by name"
    assert walk.click(BY_TAGS).listed() == [("Night 10", "2"), ("zombie", "2"), ("anime", "1"), ("Night 2", "1")] and walk.heads() == ["$LOCALIZE[31297]"], "one without a letter is none"
    assert walk.click(BY_FOLDERS).listed()[0] == ("Films", "") and walk.heads() == ["$LOCALIZE[31227]"]
    assert walk.click(SHOWS).click(BY_GENRES).listed() == [("Animation", "1")]


def test_a_library_is_made_of_genres(page):
    walk = page(ADD, titles=LIBRARY)
    walk.click().draw().press("семейный")
    assert walk.own == {"own1": {"kind": "movies", "by": "genres", "values": ["семейный"], "name": ""}} and walk.ticks() == {"семейный": STAYS}
    assert walk.libraries()[1] == ("Семейный", "Фильмы · Жанр: семейный", False) and walk.strings["by_own1"] == "genres"
    walk.press("драма")
    assert walk.libraries()[1][:2] == ("Семейный, драма", "Фильмы · Жанр: семейный, драма") and walk.ticks() == {"семейный": "", "драма": ""}
    assert walk.listed()[0] == ("мультфильм", "3") and [name for name, _ in walk.listed()].index("семейный") == 2, "the order does not move"
    assert walk.goes("left") == [row(1)] and walk.beside() == [(NAME, "Семейный, драма"), (GENRES, "семейный, драма"), (SHOWN, True), (DELETE, "")]
    assert walk.click().goes("down", "down", "down", "up", "up") == [GENRES, SHOWN, DELETE, SHOWN, GENRES]
    assert walk.click().at == TICKS and walk.draw().item == 1 and walk.picked() == [MOVIES, BY_GENRES] and walk.goes("left") == [GENRES]


def test_what_kodi_lacks_by_now_stands_at_the_end_without_a_number(page):
    walk = page(row(1), own=[("movies", "genres", ["Gone", "драма"], "")], titles=LIBRARY)
    walk.click().focus(GENRES)
    walk.click()
    assert walk.listed()[-2:] == [("Боевик", "1"), ("Gone", "")] and walk.ticks() == {"Gone": "", "драма": ""} and walk.item == 1


SPELLED = {"movies": [{"genre": ["Drama", "drama"]}, {"genre": ["DRAMA"]}, {"genre": ["drama"]}, {"genre": ["Comedy", "drama"]}, {"genre": ["Драма"]}, {"genre": ["драма"]}], "tvshows": []}


def test_a_genre_that_the_titles_spell_in_several_ways_is_one_row(page):
    """Kodi keeps one of them and finds it by any case of Latin letters, but only of those."""
    walk = page(ADD, titles=SPELLED)
    assert walk.click().listed() == [("drama", "4"), ("Comedy", "1"), ("Драма", "1"), ("драма", "1")]


def test_the_row_of_such_a_genre_is_that_of_the_library_whatever_its_spelling(page):
    walk = page(row(1), own=[("movies", "genres", ["DRAMA"], "")], titles=SPELLED)
    walk.click().focus(GENRES)
    walk.click()
    assert walk.listed()[0] == ("drama", "4") and len(walk.rows) == 4 and walk.ticks() == {"drama": STAYS} and (walk.at, walk.item) == (TICKS, 0)
    walk.press("Comedy")
    assert walk.own["own1"]["values"] == ["DRAMA", "Comedy"]
    walk.press("drama")
    assert walk.own["own1"]["values"] == ["Comedy"] and walk.ticks() == {"Comedy": STAYS}


def test_every_list_of_ticks_begins_at_its_top(page):
    """Kodi keeps the place of a list that gets other rows, and the first ones are the useful ones."""
    walk = page(ADD, titles=LIBRARY)
    walk.click().draw().focus(TICKS)
    for number in (BY_TAGS, BY_GENRES, SHOWS):
        walk.item = 3
        walk.click(number).draw()
        assert walk.item == 0
    walk.click(MOVIES).draw().press("Боевик")
    assert walk.item == 3 and walk.goes("left") == [row(1)]
    walk.point(ADD).settle()
    assert walk.item == 0
    walk.click().click(BY_FOLDERS).draw()
    walk.answers = ["/usb/Rare/"]
    walk.press("Выбрать другую папку")
    assert walk.item == 3 and walk.own["own2"]["values"] == ["/usb/Rare/"], "not under the hand of the viewer"


def test_kodi_is_asked_once_for_the_number_of_titles(page):
    walk = page(ADD, titles=LIBRARY)
    assert walk.counts == [("movies", "genre")], "as the focus comes past"
    for at in (row(3), ADD, row(1), ADD):
        walk.point(at).settle()
    walk.click().click(BY_TAGS).click(BY_GENRES).click(BY_TAGS).draw().press("zombie").press("anime")
    assert walk.counts == [("movies", "genre"), ("movies", "tag")]


@pytest.mark.parametrize("changed", ["library", "page"])
def test_the_numbers_are_new_when_the_library_has_changed_or_the_page_opens(page, changed):
    walk = page(ADD, titles=LIBRARY)
    walk.click().draw()
    walk.titles = {**LIBRARY, "movies": FILMS[:1]}
    from lexmedia import area_library, own_libraries
    area_library.invalidate_trees() if changed == "library" else own_libraries.count_anew()
    walk.click(BY_TAGS).click(BY_GENRES)
    assert len(walk.listed()) == 4, "not under the hand of the viewer"
    assert walk.goes("left") == [ADD]
    walk.point(row(1)).point(ADD).settle()
    assert walk.listed() == [("драма", "1")]


def later(walk):
    """The answer about the titles takes its time: the calls that wait for it."""
    calls, usual = [], walk.helper
    walk.helper = lambda *given: calls.append(given) if given[0] == "library_count" else usual(*given)
    return calls, usual


def test_nothing_waits_for_the_numbers_but_the_list_of_ticks(page):
    walk = page(titles=LIBRARY, own=OWN[:1])
    calls, usual = later(walk)
    walk.point(ADD).settle()
    assert walk.click().at == MOVIES and walk.picked() == [MOVIES] and walk.heads() == [] and walk.listed() == [] and walk.properties.get("lm.form.nothing", "") == ""
    second = walk.names()[1]
    assert walk.goes("down") == [SHOWS] and walk.click(up(1)).names()[0] == second
    walk.point(ADD).settle().click()
    assert len(calls) == 1 and walk.goes("down") == [SHOWS], "it is under way"
    usual(*calls[0])
    assert walk.picked() == [MOVIES, BY_GENRES] and len(walk.listed()) == 4 and walk.at == SHOWS


def test_the_ticks_of_a_library_wait_for_their_own_numbers(page):
    walk = page(titles=LIBRARY, own=[("movies", "tags", ["anime"], "")])
    calls, usual = later(walk)
    walk.point(ADD).settle().point(row(1)).click().focus(TAGS)
    walk.click()
    assert [one[1:] for one in calls] == [("movies", "genres"), ("movies", "tags")]
    usual(*calls[0])
    assert walk.at == "5461" and walk.listed() == []
    usual(*calls[1])
    assert walk.at == TICKS and walk.ticks() == {"anime": STAYS}


@pytest.mark.parametrize("meanwhile, picked, first", [(BY_FOLDERS, [MOVIES, BY_FOLDERS], "Films"), (SHOWS, [SHOWS], "")])
def test_the_numbers_of_a_list_that_was_left_change_nothing(page, meanwhile, picked, first):
    walk = page(titles=LIBRARY)
    calls, usual = later(walk)
    walk.point(ADD).settle().click().click(meanwhile)
    usual(*calls[0])
    assert walk.picked() == picked and walk.draw().rows.get(0, {"name": ""})["name"] == first
    walk.click(MOVIES).click(BY_GENRES)
    assert len(walk.listed()) == 4 and len([one for one in calls if one[1:] == ("movies", "genres")]) == 1, "they are kept for later"


def test_numbers_from_before_a_change_of_the_library_are_dropped(page):
    walk = page(titles=LIBRARY)
    calls, usual = later(walk)
    walk.point(ADD).settle()
    from lexmedia import area_library
    ask, asked = walk.json_rpc, []
    sys.modules["xbmc"].executeJSONRPC = lambda text: (ask(text), area_library.invalidate_trees(), walk.point(row(1)).point(ADD).settle())[0] if not asked and not asked.append(1) else ask(text)
    walk.titles = {**LIBRARY, "movies": FILMS[:1]}
    usual(*calls[0])
    assert walk.listed() == [] and len(calls) == 2
    usual(*calls[1])
    assert walk.listed() == [("драма", "1")]


def waits_for_genres(page):
    """OK on the genres of a library while Kodi still counts."""
    walk = page(row(1), own=[("movies", "genres", ["драма"], "")], titles=LIBRARY)
    calls, usual = later(walk)
    walk.answers = [None]
    walk.click().focus(GENRES)
    assert walk.click().at == "5461"
    return walk, lambda: usual(*calls[0])


@pytest.mark.parametrize("meanwhile", [lambda walk: walk, lambda walk: walk.point(GENRES), lambda walk: walk.point(row(3)), lambda walk: walk.point(SHOWN)], ids=["waits", "moved", "moved_to_the_list", "moved_down"])
def test_the_genres_of_a_library_get_the_focus_when_they_are_there(page, meanwhile):
    walk, answer = waits_for_genres(page)
    meanwhile(walk)
    answer()
    assert (walk.at, walk.item, walk.properties["lm.settings.2"], walk.properties["lm.settings.at"]) == (TICKS, 1, "library_form", "2") and walk.goes("left") == [GENRES]


def closed(walk):
    walk.run([(one.get("condition"), one.text) for one in walk.root.findall("onunload")])


WAYS_OUT = {"back": lambda walk: walk.key("onback"), "left": lambda walk: walk.key("onleft"), "another library": lambda walk: walk.click(row(3)), "its own row": lambda walk: walk.click(row(1)),
            "an arrow": lambda walk: walk.click(up(1)), "another arrow": lambda walk: walk.click(down(2)), "visible": lambda walk: walk.click(SHOWN), "name": lambda walk: walk.click(NAME), "add library": lambda walk: walk.click(ADD),
            "the header": lambda walk: walk.click(ARROW), "the row of the side menu": lambda walk: walk.click(MENU), "a key after the pointer": lambda walk: walk.point(GENRES).key("ondown"),
            "a key in the list": lambda walk: walk.point(row(3)).key("ondown"), "the settings close": closed}


@pytest.mark.parametrize("way", WAYS_OUT)
def test_who_has_left_a_form_that_waits_for_its_numbers_is_not_brought_back(page, way):
    walk, answer = waits_for_genres(page)
    WAYS_OUT[way](walk)
    before = walk.at, walk.properties.get("lm.settings.2"), walk.properties["lm.settings.at"], walk.beside()
    answer()
    assert (walk.at, walk.properties.get("lm.settings.2"), walk.properties["lm.settings.at"], walk.beside()) == before
    assert walk.at != TICKS and walk.refused == []


@pytest.mark.parametrize("way", WAYS_OUT)
def test_who_leaves_while_the_ticks_are_drawn_is_not_brought_back(page, way):
    walk, answer = waits_for_genres(page)
    usual, gone = sys.modules["xbmc"].getInfoLabel, []

    def leaves(name):
        if "ListItemAbsolute" in name and not gone:
            gone.append(name)
            WAYS_OUT[way](walk)
        return usual(name)
    sys.modules["xbmc"].getInfoLabel = leaves
    answer()
    assert gone and walk.at != TICKS


def test_a_library_that_changes_all_the_time_still_has_its_numbers(page):
    """A scan tells of every title."""
    walk = page(titles=LIBRARY)
    from lexmedia import area_library
    ask = walk.json_rpc
    sys.modules["xbmc"].executeJSONRPC = lambda text: (area_library.invalidate_trees(), ask(text))[1]
    walk.point(ADD).settle()
    assert len(walk.listed()) == 4 and walk.counts == [("movies", "genre")]


@pytest.mark.parametrize("answer", ['{"id": 1, "error": {"code": -32603, "message": "Internal error."}}', "", None], ids=["error", "nothing", "exception"])
@pytest.mark.parametrize("own", [False, True])
def test_an_error_of_kodi_is_no_answer_and_the_next_look_asks_again(page, answer, own):
    walk = page(own=[("movies", "genres", ["драма"], "")] if own else (), titles=LIBRARY)
    calls, usual = later(walk)
    engine = sys.modules["xbmc"]
    ask, engine.executeJSONRPC = engine.executeJSONRPC, Mock(return_value=answer, side_effect=RuntimeError if answer is None else None)

    def look():
        if own:
            walk.point(row(1)).click().focus(GENRES)
            walk.click()
        else:
            walk.point(ADD).settle()
    look()
    with suppress(RuntimeError, ValueError):  # the listener writes them to the log
        usual(*calls[0])
    assert walk.properties.get("lm.form.nothing", "") == "" and walk.listed() == [] and walk.at == ("5461" if own else ADD)
    engine.executeJSONRPC = ask
    if own:
        walk.key("onback")
    else:
        walk.point(row(2))
    look()
    assert len(calls) == 2
    usual(*calls[1])
    assert len(walk.listed()) == 4 and walk.picked() == [MOVIES, BY_GENRES]


def test_an_answer_that_arrives_while_the_form_is_written_waits_for_that(page):
    """The form would wait for ever for numbers that came before it said which ones it needs."""
    walk = page(ADD, titles=LIBRARY)
    walk.click().draw()
    engine, threads = sys.modules["xbmc"], []
    usual = engine.executebuiltin

    def at_once(command, *wait):
        if "library_count" not in command:
            return usual(command, *wait)
        threads.append(Thread(target=walk.helper, args=("library_count", "movies", "tags")))
        threads[0].start()
        threads[0].join(.3)
    engine.executebuiltin = at_once
    walk.click(BY_TAGS)
    threads[0].join()
    assert walk.listed() == [("Night 10", "2"), ("zombie", "2"), ("anime", "1"), ("Night 2", "1")] and walk.picked() == [MOVIES, BY_TAGS]


def test_an_answer_that_arrives_during_a_tick_waits_for_that(page):
    walk = page(ADD, titles=LIBRARY)
    walk.click().draw()
    from lexmedia import library_list, own_libraries
    kept, usual, seen = own_libraries.COUNTS, library_list.change, []

    def slow(*given, **named):
        answer = Thread(target=walk.helper, args=("library_count", "shows", "tags"))
        answer.start()
        answer.join(.3)
        seen.append((answer, ("shows", "tags") in kept))
        return usual(*given, **named)
    library_list.change = slow
    walk.press("драма")
    seen[0][0].join()
    assert not seen[0][1] and kept["shows", "tags"] == {"netflix": 1} and walk.ticks() == {"драма": STAYS}


def test_the_next_page_of_ticks_asks_nobody(page):
    walk = page(ADD, tags=([f"Tag {number:03}" for number in range(700)], ()))
    walk.click().draw()
    before = [*walk.counts]
    from lexmedia import area_library
    area_library.invalidate_trees()
    walk.titles = {"movies": [], "tvshows": []}
    walk.press("Загрузить ещё").draw()
    assert walk.rows[1]["name"] == "Tag 300" and walk.counts == before


def test_the_number_stands_before_the_box_and_no_text_runs_into_it(page):
    for layout in ("itemlayout", "focusedlayout"):
        for look in page().one(TICKS).findall(f"{layout}/control"):
            texts = {one.findtext("label"): one for one in look.findall("control[@type='label']")}
            number = texts.pop("$INFO[ListItem.Property(count)]")
            left, right = float(number.findtext("left")), float(number.findtext("left")) + float(number.findtext("width"))
            assert number.findtext("align") == "right" and right <= (settings.SIGN_LEFT - 10) * SCALE
            assert all(float(one.findtext("left")) + float(one.findtext("width")) <= left for one in texts.values()) and len(texts) == 3


def test_the_folders_are_those_of_kodi_and_say_whose_they_are(page):
    walk = page(ADD, folders={"movies": ["/films/"], "shows": ["/shows/"]})
    walk.click().click(BY_FOLDERS).draw()
    assert [(one["name"], one["detail"], one["shape"]) for one in walk.rows.values()] == [("Films", "Сейчас в «Фильмы»", "first"), ("Kids", "", ""), ("Shows", "", ""),
                                                                                       ("Выбрать другую папку", "", "other")]
    walk.press("Kids")
    assert walk.own == {"own1": {"kind": "movies", "by": "folders", "values": ["/kids/"], "name": ""}} and walk.names()[1] == "kids"
    assert "/kids/" in walk.strings["rule_own1"].replace("%2F", "/") and walk.ticks() == {"Kids": STAYS}


def test_another_folder_is_ticked_at_once(page):
    walk = page(ADD)
    walk.click().click(BY_FOLDERS).draw()
    walk.answers = ["", "smb://user:secret@server/films/", "/usb/Rare/", "smb://user:secret@server/films/"]
    walk.press("Выбрать другую папку")
    assert walk.own == {} and walk.asked[0][0] == 0 and walk.asked[0][2] == "video"
    walk.press("Выбрать другую папку")
    assert walk.own == {} and walk.properties.get("lm.form.slot", "") == "", "a password is never written"
    walk.press("Выбрать другую папку")
    assert walk.own["own1"]["values"] == ["/usb/Rare/"] and walk.draw().ticks() == {"Rare": STAYS}
    assert [one["name"] for one in walk.rows.values()] == ["Films", "Kids", "Shows", "Rare", "Выбрать другую папку"] and walk.at == TICKS
    walk.press("Выбрать другую папку")
    assert walk.own["own1"]["values"] == ["/usb/Rare/"]


@pytest.mark.parametrize("meanwhile", [lambda walk: walk.goes("back"), lambda walk: walk.click(BY_TAGS), lambda walk: walk.click(SHOWS)])
def test_a_folder_that_was_asked_for_in_another_form_is_dropped(page, meanwhile):
    """The picker takes a moment to open."""
    walk = page(ADD)
    walk.click().click(BY_FOLDERS).draw()
    calls, usual = [], walk.helper
    walk.helper = lambda *given: calls.append(given) if given[0] == "library_folder" else usual(*given)
    walk.press("Выбрать другую папку")
    meanwhile(walk)
    walk.answers = ["/usb/Rare/"]
    usual(*calls[0])
    assert len(walk.asked) == 1 and walk.own == {} and walk.properties.get("lm.form.slot", "") == ""


def test_the_tags_of_a_library_open_in_the_same_form_at_the_first_tick(page):
    walk = page(row(1), own=[("movies", "tags", ["Kids", "Gone"], "")])
    walk.click()
    for tag in ("click", "right"):
        walk.focus(TAGS)
        walk.click() if tag == "click" else walk.key("onright")
        assert (walk.at, walk.item, walk.properties["lm.settings.2"], walk.properties["lm.settings.at"]) == (TICKS, 1, "library_form", "2")
        assert walk.ticks() == {"Kids": "", "Gone": ""} and [one["name"] for one in walk.rows.values()] == ["Fun", "Kids", "Gone"], "one that Kodi lacks by now stays"
        assert walk.goes("left") == [TAGS] and walk.properties["lm.settings.2"] == "library_page" and walk.properties["lm.settings.at"] == "2"
    walk.click().press("Gone")
    assert walk.own["own1"]["values"] == ["Kids"] and walk.goes("back", "back") == [TAGS, row(1)]


def test_the_folders_of_a_library_open_in_the_form(page):
    walk = page(row(5), own=OWN)
    walk.click().focus(FOLDERS)
    walk.click()
    assert walk.ticks() == {"Shows": "", "anime": ""} and walk.picked() == [SHOWS, BY_FOLDERS]


def test_the_arrow_of_the_header_leads_out_of_the_form_and_the_page(page):
    walk = page(row(1), own=OWN)
    walk.click().focus(TAGS)
    walk.click().point(ARROW)
    assert walk.click().at == TAGS
    walk.point(ARROW)
    assert walk.click().at == row(1)
    walk.point(ARROW)
    assert walk.click().at == HUB


def test_nothing_waits_for_ever_when_the_helper_does_not_answer(page):
    walk = page(row(1), own=OWN)
    walk.click().focus(TAGS)
    walk.helper = lambda *_: None
    assert walk.click().at == "5461" and walk.goes("back") == [TAGS]


@pytest.mark.parametrize("meanwhile, at, shown", [("back", TAGS, "library_page"), ("another library", SHOWN, "library_page"), ("moved", TICKS, "library_form")])
def test_who_leaves_before_the_form_is_written_stays_out_and_a_moved_pointer_does_not_matter(page, meanwhile, at, shown):
    walk = page(row(1), own=OWN)
    walk.click().focus(TAGS)
    calls = []
    walk.helper, usual = lambda *given: calls.append(given), walk.helper
    walk.click()
    walk.point(TAGS) if meanwhile == "moved" else WAYS_OUT[meanwhile](walk)
    walk.helper = usual
    usual(*calls[0])
    walk.settle()
    assert (walk.at, walk.properties["lm.settings.2"]) == (at, shown)


# --- quick presses and a list that is drawn late


def test_two_quick_presses_are_two_ticks(page):
    walk = page(ADD)
    walk.click().draw()
    calls = []
    walk.helper, usual = lambda *given: calls.append(given), walk.helper
    walk.press("Fun").press("Kids")
    threads = [Thread(target=usual, args=call) for call in calls]
    for one in threads:
        one.start()
    for one in threads:
        one.join()
    assert sorted(walk.own["own1"]["values"]) == ["Fun", "Kids"] and len(walk.own) == 1
    walk.helper = usual
    walk.press("Fun").press("Fun").press("Kids")
    assert walk.own["own1"]["values"] == ["Fun"]


def test_who_ticks_and_goes_back_at_once_stays_in_the_list(page):
    walk, calls = page(ADD), []
    walk.click().draw()
    walk.helper, usual = lambda *given: calls.append(given), walk.helper
    walk.press("Kids").goes("left")
    walk.helper = usual
    for call in calls:
        usual(*call)
    assert walk.at == ADD and walk.properties["lm.settings.at"] == "1" and walk.properties["lm.settings.row"] == ADD and walk.own["own1"]["values"] == ["Kids"]


def test_a_late_press_of_the_form_before_makes_no_library(page):
    walk = page(row(1), own=OWN)
    walk.click().focus(TAGS)
    assert walk.click().goes("left", "left") == [TAGS, row(1)]
    walk.point(ADD).settle().press("Fun")
    assert walk.properties.get("lm.form.slot", "") == "" and [*walk.own] == ["own1", "own2"] and walk.own["own1"]["values"] == ["Kids"]


def test_a_press_means_the_row_that_is_drawn(page):
    walk = page(ADD)
    walk.click().draw()
    walk.click(SHOWS)
    walk.press("Kids")
    assert walk.own == {}, "a tag of films, seen for a moment under TV shows"
    walk.draw().click(BY_FOLDERS)
    walk.answers = ["/usb/"]
    walk.draw().press("Выбрать другую папку")
    walk.press("Films")
    assert walk.own["own1"]["values"] == ["/usb/", "/films/"] and walk.ticks() == {"Films": ""}, "the rows from before the picker are still right, and so are their ticks"


def test_a_long_list_has_pages(page):
    many = [f"Tag {number:03}" for number in range(700)]
    walk = page(ADD, tags=(many, ()))
    walk.click().draw()
    assert len(walk.rows) == 301 and walk.rows[300]["name"] == "Загрузить ещё"
    walk.press("Tag 007").press("Загрузить ещё").draw()
    assert len(walk.rows) == 302 and walk.rows[1]["name"] == "Tag 300" and walk.ticks() == {} and walk.properties.get("lm.turning", "") == ""
    walk.press("Tag 599")
    assert walk.own["own1"]["values"] == ["Tag 007", "Tag 599"]
    walk.press("Назад").draw()
    assert walk.ticks() == {"Tag 007": ""}


def test_a_library_of_a_rare_tag_opens_at_the_page_of_its_tick(page):
    walk = page(row(1), own=[("movies", "tags", ["Gone", "Tag 650"], "")], tags=([f"Tag {number:03}" for number in range(700)], ()))
    walk.click().focus(TAGS)
    walk.click().draw()
    assert walk.rows[walk.item]["name"] == "Tag 650" and walk.ticks() == {"Tag 650": "", "Gone": ""}
    walk.press("Назад").draw()
    assert walk.rows[1]["name"] == "Tag 300" and walk.ticks() == {}


def test_no_row_is_ticked_because_its_stamp_is_a_part_of_another(page):
    walk = page(ADD, tags=([f"Tag {number}" for number in range(20)], ()))
    walk.click().draw().press("Tag 12")
    assert walk.ticks() == {"Tag 12": STAYS}


def test_a_row_takes_no_text_from_home(page):
    """Kodi 21 writes such a text anew only when the item changes, and the line of the last tick stood on after the second one."""
    texts = {one.findtext("label") for layout in ("itemlayout", "focusedlayout") for one in page().one(TICKS).find(layout).iter("control") if one.get("type") == "label"}
    assert texts == {"$INFO[ListItem.Label]", "$INFO[ListItem.Property(count)]", "$INFO[ListItem.Property(detail)]", "$LOCALIZE[31988]"}


# --- the list of ticks above the player bar


def test_the_ticks_end_above_the_player_bar_and_cover_nothing(page):
    walk = page(ADD, tags=([f"Tag {number}" for number in range(20)], ()))
    walk.click().draw().focus(TICKS)
    ticks, scale = walk.one(TICKS), SCALE
    choices, top = str(settings.list_of("library_form")), float(ticks.findtext("top"))
    pitch, high = (float(ticks.find("itemlayout").get("height")), settings.ROW * scale)

    def risen(one):
        """How far a control and all around it have moved up for the bar."""
        return sum(-float(way.get("end").split(",")[1]) for node in (one, *walk.above(one)) for way in node.findall("animation")
                   if way.get("effect") == "slide" and way.get("end").startswith("0,") and "$EXP[lm_player_space]" in way.get("condition") and walk.holds(way.get("condition")))
    assert float(ticks.findtext("height")) == settings.TICK_ROWS * pitch
    head = next(one for one in walk.parents[walk.one(choices)].iter("control") if one.findtext("label") == "$LOCALIZE[31297]" and one.get("type") == "label")
    for music in (False, True):
        walk.facts = walk.facts | {"Player.HasAudio"} if music else walk.facts
        for walk.item in range(settings.TICK_ROWS):
            up = risen(ticks)
            assert up == risen(walk.one(choices)) == risen(head), "what stands above the list goes along"
            assert top + walk.item * pitch + high - up <= (SCREEN[1] - (MINI_HEIGHT if music else 0)) * scale
            assert (up == 0) == (not music or walk.item < 3), "no more than it has to"
    strip = next(one for one in walk.root.iter("control") if one.get("type") == "image" and walk.shown(one) and one in list(walk.parents[walk.parents[walk.one(choices)]]) and float(one.findtext("height")) == settings.TOP * scale)
    around = [*walk.parents[strip]]
    assert risen(strip) == 0 and around.index(strip) > around.index(walk.parents[walk.one(choices)]), "the choices go under it, or they would stand over the header"
    for leave in (lambda: walk.focus(BY_FOLDERS), lambda: walk.goes("left")):
        walk.focus(TICKS)
        assert risen(ticks) > 0
        leave()
        assert risen(ticks) == 0, "the first choice is not to stand under the header"


def test_down_from_the_last_tick_leads_to_the_player_bar(page):
    walk = page(ADD)
    walk.click().draw().focus(TICKS)
    walk.item = 1
    assert walk.goes("down") == [TICKS]
    walk.facts.add("Player.HasAudio")
    assert walk.goes("down") == ["8000"] and walk.properties["lm.before.bar"] == TICKS


# --- room for eight


FULL = [("movies", "tags", [f"Tag {number}"], "") for number in range(8)]


def test_with_all_places_taken_add_library_is_dimmed_and_says_so(page):
    walk = page(own=FULL)
    assert not walk.can_focus(walk.one(ADD)) and len(walk.names()) == 12
    texts = [walk.value(one.findtext("label")) for one in walk.parents[walk.one(ADD)].findall("control[@type='label']") if walk.shown(one)]
    assert [all_strings()[text[10:-1]]["en"] for text in texts] == ["Add library", "Up to 8 can be added"]
    from lexmedia import libraries
    assert len(libraries.SLOTS) == 8
    walk.point(row(11))
    assert walk.goes("down", "up", "right", "down") == [MENU, row(11), up(11), MENU]


def test_after_the_eighth_the_focus_goes_to_it(page):
    walk = page(ADD, own=FULL[:7])
    walk.click().draw().press("Kids")
    assert walk.goes("left") == [row(8)] and walk.names()[8] == "Kids" and not walk.can_focus(walk.one(ADD))


# --- the end of a library


ALL_BACK = "Всё из медиатеки «Для вечера» снова появится в «Сериалы». Файлы, теги и жанры не изменятся."
PARTLY_BACK = "Для медиатеки «Сериалы» выбраны папки: из «Для вечера» туда вернётся только то, что в них лежит. Остальное не будет видно ни в одной медиатеке. Файлы, теги и жанры не изменятся."


def test_a_library_is_deleted_only_after_a_yes(page):
    walk = page(row(5), own=OWN)
    walk.answers = [False, True]
    walk.click().focus(DELETE)
    walk.click()
    assert walk.asked == [("Удалить медиатеку?", ALL_BACK, "222", "117")]
    assert len(walk.own) == 2 and walk.at == DELETE
    walk.click()
    assert [*walk.own] == ["own1"] and walk.at == row(4) and walk.properties["lm.settings.at"] == "1" and walk.beside()[0][0] == CHOICE and walk.refused == []


@pytest.mark.parametrize("folders, by, values, told", [
    ({"shows": ["/series/"]}, "folders", ["/shows/"], PARTLY_BACK), ({"shows": ["/shows/"]}, "folders", ["/shows/new/", "/anime/"], PARTLY_BACK), ({"shows": ["/shows/"]}, "tags", ["Night"], PARTLY_BACK),
    ({"shows": ["/shows/", "/anime/"]}, "folders", ["/shows/new/", "/anime/"], ALL_BACK), ({"movies": ["/films/"]}, "folders", ["/shows/"], ALL_BACK)],
    ids=["outside", "some inside", "a tag", "all inside", "folders of the other kind"])
def test_with_folders_chosen_for_the_built_in_library_not_all_comes_back(page, folders, by, values, told):
    walk = page(row(5), own=[OWN[0], ("shows", by, values, "Для вечера")], folders=folders)
    walk.answers = [False]
    walk.click().focus(DELETE)
    walk.click()
    assert [question[1] for question in walk.asked] == [told]


def test_the_library_after_a_deleted_one_gets_the_focus(page):
    walk = page(row(1), own=OWN)
    walk.answers = [True]
    walk.click().focus(DELETE)
    walk.click()
    assert walk.at == row(1) and walk.names()[1] == "Музыка"


def test_a_deleted_library_leaves_nothing_for_the_next_one_in_its_place(page):
    walk = page(row(1), own=OWN)
    from lexmedia import area_library, libraries
    for slot in ("own1", "own2"):
        walk.strings.update({f"{name}_{slot}": "1" for name in ("sort", "order", "view", "grouping", "tab")})
        area_library.apply_filters(slot, {"genre": ["Drama"]})
        area_library.keep(slot, '[{"kind": "movie"}]')
        area_library.tree_state(slot)
    walk.properties["lm.tab.owner"] = "own1"
    walk.answers = [True]
    walk.click().focus(DELETE)
    walk.click()
    assert not [name for name in walk.strings if re.fullmatch("(sort|order|view|grouping|tab)_own1", name)] and "own1" not in json.dumps(area_library.kept_filters())
    assert walk.properties["lm.pages.kept"] == "own2" and not any(walk.properties.get(f"lm.{name}.own1") for name in ("pages", "chosen", "where", "filters"))
    assert [*area_library.TREES] == ["own2"] and walk.strings["sort_own2"] == "1" and "own2" in area_library.kept_filters()
    walk.strings.update(library="own1", library_tab="genres")
    area_library.bring_tab()
    assert walk.strings.get("library_tab", "") == "", "a new library in this place begins at its first tab"
    assert libraries.free_slot(walk.now()) == "own1"


@pytest.mark.parametrize("shown, how, hidden, now", [("own2", "delete", (), "shows"), ("own2", "hide", (), "shows"), ("own2", "hide", ("shows",), "own2"), ("own1", "delete", (), "own1"), ("own1", "hide", (), "own1")])
def test_the_library_page_behind_does_not_stay_at_what_is_gone_or_hidden(page, shown, how, hidden, now):
    """own2 goes, or is hidden, in each case. With no other of its kind the page looks for one of the other kind as it opens."""
    walk = page(row(5), own=OWN, hidden=hidden)
    walk.strings["library"], walk.answers = shown, [True]
    walk.click().click(DELETE if how == "delete" else SHOWN)
    assert walk.strings["library"] == now


# --- the words


@pytest.mark.parametrize("language", ["English", "Russian"])
def test_every_text_of_the_helper_is_filled(page, language):
    walk = page(own=OWN, language=language, folders={"movies": ["/films/"]})
    assert "{" not in "".join(text for name, text in walk.properties.items() if name.startswith("lm.libs."))
