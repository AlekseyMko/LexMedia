"""The menu "Sections" of Home as the viewer walks through it, with the remote and the pointer: the side sheet of the skin and the helper together."""
import xml.etree.ElementTree as ET

import pytest
from builder.areas import settings
from builder.assemble import all_strings, text_width
from builder.template import SCALE
from kodi_walk import Walk
from lexmedia import shortcuts
from lexmedia.translations import HELPER
from test_home_sections_menu import ANEW, THREE, opened  # noqa: F401 - fixture
from test_labels_fit import width

SHEET = "Custom_1142_LexMediaSheet.xml"
SECTIONS, SIDE, MANAGE, CLOCK, ADD, DELETE, ARROW, BESIDE = "793", "794", "791","792", "809", "843", "849", "690"
EVERY = ("own1", "movies", "music", "radio", "shows")
CALL = "NotifyAll(script.lexmedia,"


def row(at):
    return str(801 + at)


def up(at):
    return str(811 + at)


def down(at):
    return str(821 + at)


def library(at):
    return str(831 + at)


class Menu(Walk):
    """The sheet with the helper behind it. What the helper is asked for comes after everything that the press itself does."""

    def __init__(self, built, kodi):
        strings = {f"Skin.String({name})": text for name, text in kodi.strings.items() if name.startswith("lib_")}
        super().__init__(built, SHEET, {**kodi.properties, **strings}, {"PVR.HasRadioChannels"} if kodi.stations else ())
        self.kodi, kodi.properties, usual = kodi, self.properties, kodi.builtin

        def builtin(action, *wait):
            usual(action, *wait)
            if action.startswith("SetFocus("):
                self.focus(action[len("SetFocus("):-1])
        kodi.builtin = builtin
        import xbmc
        xbmc.executebuiltin = builtin
        self.run([(one.get("condition"), one.text) for one in self.root.findall("onload")])

    def settle(self):
        calls, self.done = [one for one in self.done if one.startswith(CALL)], [one for one in self.done if not one.startswith(CALL)]
        for one in calls:
            self.kodi.run(*one[len(CALL):-1].split("|"))
        return self

    def key(self, tag):
        super().key(tag)
        return self.settle()

    def click(self, number=None):
        super().click(number)
        return self.settle()

    def goes(self, *tags):
        return [self.key(f"on{tag}").at for tag in tags]

    def names(self):
        return [self.value(f"$INFO[Window(home).Property(lm.sections.{at}.name)]") for at in range(8) if self.shown(self.one(row(at)))]

    def closes(self, open_again=False):
        for one in self.root.findall("onunload"):
            if self.holds(one.get("condition")):
                self.done.append(one.text)
        self.kodi.sheet = open_again
        return self.settle()


@pytest.fixture
def menu(skin_built, opened):  # noqa: F811
    return lambda *given, enter=True, **more: (lambda made: made.click(SECTIONS) if enter else made)(Menu(skin_built, opened(*given, enter=False, **more)))


def test_the_dots_of_home_lead_to_the_sections_first(menu):
    walk = menu(enter=False)
    assert walk.at == SECTIONS and walk.one(SECTIONS).findtext("label") == "$LOCALIZE[31966]"
    assert walk.goes("down", "down", "down", "down", "up", "up", "up", "up") == [SIDE, MANAGE, CLOCK, CLOCK, MANAGE, SIDE, SECTIONS, SECTIONS]
    walk.click(SECTIONS)
    assert (walk.properties["lm.sheet"], walk.at, walk.done) == ("sections", row(0), []), "in the same sheet"


@pytest.mark.parametrize("hidden, stations", [(EVERY, True), (("own1", "movies", "music", "shows"), False)])
def test_without_a_library_to_show_there_are_no_sections(menu, hidden, stations):
    walk = menu(enter=False, hidden=hidden, stations=stations)
    assert walk.at == SIDE and not walk.shown(walk.one(SECTIONS)) and walk.goes("up", "down", "up") == [SIDE, MANAGE, SIDE]


def test_the_title_of_each_level(menu):
    walk = menu(THREE)

    def title():
        return [walk.value(one.findtext("label")) for one in walk.root.iter("control") if one.findtext("font") in ("lm_header", "lm_section") and walk.shown(one) and walk.value(one.findtext("label"))]
    assert title() == ["$LOCALIZE[31966]"]
    assert walk.click() and title() == ["Раздел «Фильмы»"]
    walk.key("onback").click(ADD)
    assert title() == ["Новый раздел"]


def test_up_and_down_go_along_the_names_and_right_to_the_arrows(menu):
    walk = menu(THREE)
    assert walk.goes("down", "down", "down", "down", "up", "up", "up", "up") == [row(1), row(2), ADD, ADD, row(2), row(1), row(0), row(0)]
    assert walk.goes("left", "right", "right", "left", "left") == [row(0), down(0), down(0), row(0), row(0)]
    walk.point(row(1))
    assert walk.goes("right", "right", "right", "left", "left", "left") == [up(1), down(1), down(1), up(1), row(1), row(1)]
    walk.point(row(2))
    assert walk.goes("right", "right", "down", "up") == [up(2), up(2), ADD, row(2)]


def test_an_arrow_leads_to_its_like_and_past_a_dimmed_one_to_the_other(menu):
    walk = menu()
    walk.point(up(4))
    assert walk.goes("up", "up", "up", "up", "up", "down", "down", "down", "down", "down") == [up(3), up(2), up(1), down(0), down(0), down(1), down(2), down(3), up(4), up(4)]
    short = menu(THREE)
    assert short.point(down(0)).goes("down", "down", "down") == [down(1), up(2), ADD] and short.refused == []


@pytest.mark.parametrize("count, words", [(5, EVERY), (3, THREE), (2, ("shows", "music", "none", "none", "none")), (1, ("shows", "none", "none", "none", "none"))])
def test_the_arrows_at_the_ends_are_dimmed(menu, count, words):
    walk = menu(words)
    for at in range(count):
        for number, can in ((up(at), at > 0), (down(at), at < count - 1)):
            button = walk.one(number)
            assert (button is not None and walk.can_focus(button)) == can, number
        group = walk.one(f"{row(at)}0")
        signs = [one.find("texture").get("colordiffuse") for one in group.findall("control[@type='image']") if "/Arrow" in one.findtext("texture") and walk.shown(one)]
        assert signs == [f"$VAR[LM_Profile_{'text' if can else 'textFaint'}]" for can in (at > 0, at < count - 1)], at
    assert [at for at in range(8) if walk.shown(walk.one(row(at)))] == [*range(count)]


def test_the_arrows_are_those_of_the_libraries(menu, skin_built):
    """The same size, circle, icons and room between them, in the middle of the row."""
    def looks(root, number):
        button = root.find(f".//control[@id='{number}']")
        return [button.findtext(name) for name in ("width", "height", "texturefocus", "texturenofocus")]
    ours = menu().root
    from kodi_walk import drawn
    assert looks(ours, down(0)) == looks(drawn(skin_built, "Settings.xml"), settings.ARROWS_DOWN)
    left = [float(ours.find(f".//control[@id='{number}']").findtext("left")) / SCALE for number in (up(1), down(1))]
    top = float(ours.find(f".//control[@id='{up(1)}']").findtext("top")) / SCALE
    assert left == [432 - 48 - 12 - 48, 432 - 48] and top == (60 - 48) / 2


def test_the_focus_goes_along_with_a_section_down_to_the_end_and_up_again(menu):
    walk = menu()
    walk.point(down(0))
    way = [walk.click().at for _ in range(4)]
    assert way == [down(1), down(2), down(3), up(4)] and walk.names() == ["Фильмы", "Музыка", "Радио", "Сериалы", "Мультфильмы"]
    assert [walk.click().at for _ in range(4)] == [up(3), up(2), up(1), down(0)] and walk.names() == ["Мультфильмы", "Фильмы", "Музыка", "Радио", "Сериалы"]
    assert walk.refused == [] and walk.closes().kodi.asked == []


def test_in_a_shorter_list_the_last_row_is_the_last_one_there(menu):
    walk = menu(THREE)
    assert walk.point(down(1)).click().at == up(2) and walk.names() == ["Фильмы", "Музыка", "Сериалы"]


FULL = (*EVERY, "own2", "own3", "own4")
OWN = [("movies", "Дети"), ("movies", "Ужасы"), ("movies", "Старое"), *[("movies", "Ещё")] * 4]


def test_eight_sections_by_the_remote(menu):
    walk = menu(FULL, own=OWN)
    assert walk.goes(*["down"] * 9) == [*(row(at) for at in range(1, 8)), row(7), row(7)] and walk.names()[5:] == ["Дети", "Ужасы", "Старое"]
    walk.point(down(0))
    assert [walk.click().at for _ in range(7)] == [*(down(at) for at in range(1, 7)), up(7)] and walk.names()[7] == "Мультфильмы"
    assert [walk.click().at for _ in range(7)] == [*(up(at) for at in range(6, 0, -1)), down(0)] and walk.refused == []


def test_every_library_there_can_be_is_reached_by_the_remote_and_pressed(menu):
    walk = menu(own=OWN).click(row(1))
    assert walk.goes(*["down"] * 8) == [library(at) for at in range(1, 9)]
    assert walk.goes("down", "down", "up", "back") == [DELETE, DELETE, library(8), row(1)]
    new = menu(("none",) * 5, own=OWN).click(ADD)
    assert new.goes(*["down"] * 11) == [library(at) for at in range(1, 12)] and new.click().at == row(0)


def test_a_section_by_the_remote_and_the_way_back(menu):
    walk = menu()
    assert walk.goes("down") == [row(1)] and walk.click().at == library(0)
    assert walk.goes("down", "down", "down", "up", "up", "up", "up", "down") == [library(1), DELETE, DELETE, library(1), library(0), ARROW, ARROW, library(0)]
    walk.goes("down")
    assert walk.click().at == library(1) and walk.kodi.lines("section") == [("Фильмы", "", "1"), ("Мультфильмы", "", "1")]
    assert walk.goes("back") == [row(0)] and walk.names() == ["Фильмы", "Музыка", "Радио", "Сериалы"] and walk.done == []
    walk.key("onback")
    assert walk.done == ["closed"], "Back on the first level"
    assert walk.closes().kodi.stored() == ("none", "movies_own1", "music", "radio", "shows") and walk.kodi.asked == [ANEW]


def test_home_gets_its_new_rows_though_the_dots_were_opened_again_at_once(menu):
    walk = menu().click(down(1)).closes(open_again=True)
    assert walk.kodi.stored()[:3] == ("own1", "music", "movies") and walk.kodi.asked == []
    walk.properties["lm.sheet"] = "home"
    assert walk.closes().kodi.asked == [ANEW]


@pytest.mark.parametrize("at", [library(0), library(1), DELETE, ARROW])
def test_back_leads_one_level_up_from_everywhere_on_a_page(menu, at):
    walk = menu(THREE).click(row(0)).point(at)
    assert walk.goes("back") == [row(0)] and walk.properties["lm.sheet"] == "sections" and walk.done == []


@pytest.mark.parametrize("at, to", [(library(0), ARROW), (library(4), ARROW), (DELETE, ARROW), (ARROW, library(0))])
def test_back_on_a_page_also_names_a_control(menu, at, to):
    """After an action alone Kodi goes on and closes the menu (CGUIWindow::OnMove), and it asks no group around a control (CGUIControlGroup::OnAction)."""
    walk = menu()
    assert [way.text for way in walk.one(at).findall("onback") if walk.holds(way.get("condition"))] == ["NotifyAll(script.lexmedia,sections_back)", to]


def test_the_pointer_has_an_arrow_that_leads_back(menu):
    walk = menu(THREE).click(row(2))
    assert walk.click(ARROW).at == row(2)
    assert walk.click(ADD).click(ARROW).at == ADD
    walk.click(BESIDE)
    assert walk.done == ["Action(close)"]


def test_a_new_section_by_one_press(menu):
    walk = menu(THREE).click(ADD)
    assert walk.goes("down", "down", "down") == [library(1), library(2), library(2)], "there is nothing to delete"
    assert walk.click().at == row(3) and walk.names() == ["Фильмы", "Сериалы", "Музыка", "Радио"]


def test_only_what_is_chosen_has_a_tick(menu):
    walk = menu().click(row(1))

    def ticks():
        return [any(one.findtext("texture") == "lexmedia/icons/Check.png" and walk.shown(one) for one in walk.one(f"{library(at)}0").findall("control")) for at in range(2)]
    assert ticks() == [True, False]
    walk.click(library(1))
    assert ticks() == [True, True]


def test_a_name_is_drawn_once_with_or_without_a_second_line(menu):
    walk = menu(THREE)
    for at, said in ((0, ["Фильмы", "Фильмы, Мультфильмы"]), (1, ["Сериалы"])):
        for focus in (row(at), ADD):
            walk.point(focus)
            texts = [walk.value(walk.one(row(at)).findtext("label")), *(walk.value(one.findtext("label")) for one in walk.one(f"{row(at)}0").findall("control[@type='label']") if walk.shown(one))]
            assert [text for text in texts if text] == said


def test_the_words_of_the_menu():
    texts = all_strings()
    assert {number: (texts[number]["en"], texts[number]["ru"]) for number in ("31966", "31967", "31968")} == {
        "31966": ("Sections", "Разделы"), "31967": ("Add section", "Добавить раздел"), "31968": ("Delete section", "Удалить раздел")}


def names_of(code):
    """The built-in libraries, and the one that an update makes."""
    return [HELPER["titles"]["TEXT"][code]["lib_cartoons"], *(all_strings()[str(number)][code] for number in (31956, 31957, 31958, 31959))]


@pytest.mark.parametrize("code", sorted(HELPER["sections"]["TEXT"]))
def test_every_text_has_the_room_it_needs(code):
    say = HELPER["sections"]["TEXT"][code]
    for text in (say["last"], say["only"], *(say["from"].format(name) for name in names_of(code))):
        assert text_width(text, 12) * 1.03 <= 394 - 12 - 16, text
    for name in names_of(code):
        assert text_width(say["section"].format(name), 24) <= 380 and text_width(name, 16) * 1.045 <= 432 - 2 * (48 + 12) - 32, name
    assert width("31967", code, "lm_body") + 52 <= 416
    cartoons, movies, *_ = names_of(code)
    assert text_width(f"{movies}, {cartoons}", 12) * 1.03 <= 432 - 2 * (48 + 12) - 32


@pytest.mark.parametrize("own", [True, False])
def test_escape_is_back_in_the_sheets_with_the_keys_of_lexmedia_and_of_kodi(skin_built, own):
    """Escape of Kodi closes the window whatever its controls say. A window without a key of its own has that of <global>."""
    root = ET.fromstring(shortcuts.keymap((skin_built.parent / "lexmedia.xml").read_bytes() if own else None, "", "", False, {}))
    keys = [one.text for window in ("window1142", "global") for one in root.iterfind(f"{window}/keyboard/escape") if not one.get("mod")]
    assert keys[:1] == ["Back"]


def test_home_does_not_fade_in_from_black_when_its_rows_have_changed(skin_built):
    """Kodi takes the window apart and builds it anew within a picture or two. The fade is for a way from another page."""
    page = Walk(skin_built, "Home.xml")
    fades = [one for one in page.root.findall("animation") if one.text == "WindowOpen"]
    assert [page.holds(one.get("condition")) for one in fades] == [True]
    page.properties["lm.home.anew"] = "1"
    assert [page.holds(one.get("condition")) for one in fades] == [False]
    page.run([(one.get("condition"), one.text) for one in page.root.findall("onload")])
    assert "lm.home.anew" not in page.properties
