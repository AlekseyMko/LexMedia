"""The list "Side menu" as the viewer walks through it, with the remote and the pointer: the side sheet of the skin, the helper, and the menu behind them."""
import json
import re
from random import Random

import pytest
from builder.assemble import all_strings, text_width
from builder.template import SCALE
from kodi_walk import Walk, drawn
from lexmedia import languages
from test_home_sections_menu import opened  # noqa: F401 - fixture
from test_home_sections_sheet import MANAGE, SECTIONS, SHEET, Menu
from test_labels_fit import width
from test_side_menu import Menu as Behind

SIDE, LOOK, BACK, UNFOLDS, ICONS, ITSELF, BESIDE = "794", "1018", "1060", "1061", "1062", "1063", "690"
USUAL = ["Медиатеки", "Мультфильмы", "Фильмы", "Музыка", "Радио", "Сериалы", "Телеканалы", "Избранное", "Поиск", "Файлы"]
TICKED = [name for name in USUAL if name not in ("Медиатеки", "Избранное")]
FULL = [("shows" if number % 2 else "movies", f"Kids {number}") for number in range(7)]


def row(at):
    return str(1001 + at)


def up(at):
    return str(1021 + at)


def down(at):
    return str(1041 + at)


class List(Menu):
    def __init__(self, built, kodi):
        super().__init__(built, kodi)
        self.built = built

    def settle(self):
        """The strings that the skin sets itself, then what the helper is asked for."""
        for text in [one for one in self.done if one.startswith("Skin.")]:
            self.done.remove(text)
            command, name, value = re.fullmatch(r"Skin\.(SetString|Reset)\((\w+),?(.*)\)", text).groups()
            self.properties[f"Skin.String({name})"] = value if command == "SetString" else ""
        return super().settle()

    def rows(self):
        """[(name, whether it has a tick)] as they are drawn."""
        found = []
        for at in range(17):
            if self.shown(self.one(row(at))):
                ticked = [self.shown(one) for one in self.one(f"{row(at)}0").findall("control[@type='image']") if one.findtext("texture") == "lexmedia/icons/Check.png"]
                found.append((self.value(self.one(row(at)).findtext("label")), any(ticked)))
        return found

    def names(self):
        return [name for name, _ in self.rows()]

    def ticked(self):
        return [name for name, on in self.rows() if on]

    def held(self):
        return json.loads((self.kodi.profile / "addon_data/script.lexmedia/libraries.json").read_text(encoding="utf-8"))

    def behind(self, **more):
        """The entries of the menu of a window as it stands now, by their names."""
        from lexmedia import library_list
        self.menu = Behind(self.built, self.held(), **more)
        self.menu.properties.update({f"Skin.String({name})": text for name, text in self.kodi.strings.items() if isinstance(text, str)})
        return [library_list.called(name, self.held()) for name in [*self.menu.rows()][1:-1]]


@pytest.fixture
def side(skin_built, opened):  # noqa: F811
    def start(at=None, **given):
        made = List(skin_built, opened(enter=False, **given))
        made.click(SIDE)
        return made.point(at) if at else made
    return start


# --- the way there


def test_the_dots_of_home_lead_to_the_list(skin_built, opened):  # noqa: F811
    walk = List(skin_built, opened(enter=False))
    assert walk.at == SECTIONS and walk.goes("down", "down", "up", "up") == [SIDE, MANAGE, SIDE, SECTIONS]
    walk.click(SIDE)
    assert (walk.properties["lm.sheet"], walk.at, walk.done) == ("side", row(0), []), "in the same sheet"
    walk = List(skin_built, opened(enter=False, hidden=("own1", "movies", "music", "radio", "shows")))
    assert walk.at == SIDE and walk.goes("up") == [SIDE], "without a library there are no sections"


def test_the_settings_open_the_same_list_and_get_the_focus_back(skin_built, opened):  # noqa: F811
    from builder.areas import settings
    (ours,) = [one for one in settings.page_rows("manage_libraries") if one["section"] == 3]
    page = Walk(skin_built, "Settings.xml")
    button = page.one(ours["control"])
    for tag in ("onclick", "onright"):
        page.done, page.properties = [], {}
        page.run([(one.get("condition"), one.text) for one in button.findall(tag)])
        assert (page.properties["lm.sheet"], page.done) == ("side", ["ActivateWindow(1142)"])
    kodi = opened(enter=False)
    kodi.properties["lm.sheet"] = "side"
    walk = List(skin_built, kodi)
    assert walk.at == row(0) and walk.names() == USUAL
    walk.key("onback")
    assert walk.done == ["closed"], "the page behind keeps its focus"


def test_a_row_that_opens_has_the_names_in_the_language_of_now(skin_built, opened):  # noqa: F811
    """Another language of Kodi brings no change of the list."""
    kodi = opened(enter=False)
    kodi.properties["lm.side.0.name"] = "Libraries"
    assert List(skin_built, kodi).click(SIDE).names() == USUAL


# --- the rows


def test_every_entry_stands_there_with_its_tick_and_a_hidden_library_does_not(side):
    walk = side()
    assert walk.names() == USUAL and walk.ticked() == TICKED == walk.behind()
    walk = side(hidden=("movies",))
    assert walk.names() == [name for name in USUAL if name != "Фильмы"]


def test_the_title_and_the_words_below(side):
    walk = side()

    def texts(*fonts):
        return [walk.value(one.findtext("label")) for one in walk.root.iter("control") if one.findtext("font") in fonts and walk.shown(one) and walk.value(one.findtext("label"))]
    heading, = texts("lm_header")
    assert all_strings()[heading[10:-1]]["ru"] == "Боковое меню"
    assert texts("lm_caption") == ["$LOCALIZE[31949]"]
    walk.click(LOOK)
    assert texts("lm_section") == ["$LOCALIZE[31946]"]


def test_ok_turns_a_tick_at_once_and_the_menu_behind_follows(side):
    walk = side(row(2))
    walk.click()
    assert walk.at == row(2) and walk.names() == USUAL and walk.ticked() == [name for name in TICKED if name != "Фильмы"] == walk.behind()
    assert walk.click().at == row(2) and walk.ticked() == TICKED == walk.behind()
    walk.click(row(0)).click(row(7))
    assert walk.ticked() == USUAL == walk.behind(), "Libraries beside all of them"
    assert walk.kodi.strings["menu_favourites"] is True and "no_menu_libraries" not in walk.kodi.strings, "for an older version"


def test_with_nothing_ticked_home_and_the_settings_are_left(side):
    walk = side()
    for at, (_, on) in enumerate(walk.rows()):
        walk.click(row(at)) if on else None
    assert walk.ticked() == [] == walk.behind() and [*walk.menu.rows()] == ["home", "settings"]


def test_the_entry_the_viewer_stands_on_in_the_menu_behind_is_taken_out(side):
    """In the settings, over the menu left from Files."""
    walk = side(row(9)).click()
    assert "Файлы" not in walk.behind(window="1165", lm_menu_last="files", lm_menu_last_in="Window.Property(xmlfile)")
    assert walk.menu.entry(walk.menu.variable("LM_MenuWayIn")) == "settings" and walk.menu.focus(9009) is None and walk.menu.entry() == "settings"


# --- the arrows


def test_up_and_down_go_along_the_names_and_right_to_the_arrows(side):
    walk = side()
    assert walk.goes(*["down"] * 11) == [*(row(at) for at in range(1, 10)), LOOK, LOOK] and walk.goes("up") == [row(9)]
    walk.point(row(0))
    assert walk.goes("left", "up", "right", "right", "left", "down", "right", "right", "right", "left", "left") == [
        row(0), row(0), down(0), down(0), row(0), row(1), up(1), down(1), down(1), up(1), row(1)]
    walk.point(up(9))
    assert walk.goes("right", "up", "up", "down", "down", "down", "up") == [up(9), up(8), up(7), up(8), up(9), LOOK, row(9)]


def test_the_arrows_at_the_ends_are_dimmed(side):
    walk = side()
    for at in range(10):
        signs = [one.find("texture").get("colordiffuse") for one in walk.one(f"{row(at)}0").findall("control[@type='image']") if "/Arrow" in one.findtext("texture") and walk.shown(one)]
        assert signs == [f"$VAR[LM_Profile_{'text' if can else 'textFaint'}]" for can in (at > 0, at < 9)], at


def test_the_focus_goes_along_with_an_entry_down_to_the_end_and_up_again(side):
    walk = side(down(0))
    assert [walk.click().at for _ in range(9)] == [*(down(at) for at in range(1, 9)), up(9)] and walk.names() == [*USUAL[1:], USUAL[0]]
    assert [walk.click().at for _ in range(9)] == [*(up(at) for at in range(8, 0, -1)), down(0)] and walk.names() == USUAL and walk.refused == []


def test_the_menu_the_chips_and_the_picker_have_the_same_order(side):
    walk = side(up(5)).click().click()
    assert walk.names()[:6] == ["Медиатеки", "Мультфильмы", "Фильмы", "Сериалы", "Музыка", "Радио"]
    assert walk.behind() == [name for name in walk.names() if name in TICKED]
    assert [walk.kodi.strings[f"lib_{place}"] for place in range(1, 6)] == ["own1", "movies", "shows", "music", "radio"] and walk.kodi.strings["library_order"] == "1234"


def test_a_hidden_library_between_two_entries_stays_where_it_was(side):
    walk = side(down(1), hidden=("movies",)).click()
    assert walk.names()[1:3] == ["Музыка", "Мультфильмы"] and [name for name in walk.held()["order"] if name in ("own1", "movies", "music")] == ["music", "movies", "own1"]


def test_quick_presses_mean_the_list_after_the_one_before(side):
    """The skin has moved the focus by then, and the helper takes the presses in their order, see listener.IN_TURN."""
    walk = side(down(1))
    walk.settle = lambda: walk
    walk.click().click().key("onleft").key("onleft").click()
    assert walk.at == row(3) and [re.sub(r"\ufdd0", "|", one) for one in walk.done] == [f"NotifyAll(script.lexmedia,{call})" for call in ("menu_move|1|1", "menu_move|2|1", "in_menu|3")]
    del walk.settle
    walk.settle()
    assert walk.names()[:5] == ["Медиатеки", "Фильмы", "Музыка", "Мультфильмы", "Радио"] and "Мультфильмы" not in walk.ticked()


def test_seventeen_entries_by_the_remote(side):
    walk = side(own=FULL)
    assert len(walk.names()) == 17 and walk.goes(*["down"] * 18) == [*(row(at) for at in range(1, 17)), LOOK, LOOK]
    walk.point(down(0))
    assert [walk.click().at for _ in range(16)] == [*(down(at) for at in range(1, 16)), up(16)]
    for at in (0, 8, 16):
        before = walk.rows()[at]
        assert walk.click(row(at)).rows()[at] == (before[0], not before[1])
    assert walk.behind() == walk.ticked() and walk.refused == []


def test_whatever_is_pressed_the_list_and_the_menu_are_the_same(side):
    walk, random = side(own=FULL[:3], hidden=("own2",)), Random(25)
    count = len(walk.names())
    for _ in range(120):
        at = random.randrange(count)
        number = random.choice([row(at), up(at), down(at)])
        if walk.one(number) is not None and walk.can_focus(walk.one(number)):
            walk.click(number)
        assert walk.ticked() == walk.behind() and len(walk.names()) == count and walk.refused == []


# --- what a press costs


def test_a_press_on_home_counts_no_titles_and_loads_no_rows_anew(side):
    walk = side(down(1))
    walk.click().click(row(3)).click(up(4)).closes()
    assert walk.kodi.counted == 0 and walk.kodi.asked == [] and walk.kodi.told == []


# --- the look


def test_the_look_says_what_applies_and_leads_to_its_values(side):
    walk = side(LOOK)

    def says():
        return [walk.value(one.findtext("label")) for one in walk.one(f"{LOOK}0").findall("control[@type='label']") if walk.shown(one)]

    def chosen():
        return [any(walk.shown(one) for one in walk.one(f"{number}0").findall("control[@type='image']") if one.findtext("texture") == "lexmedia/icons/Check.png") for number in (UNFOLDS, ICONS, ITSELF)]
    assert says() == ["$LOCALIZE[31947]"] and walk.click().at == UNFOLDS and chosen() == [True, False, False]
    assert walk.goes("down", "down", "down", "up", "up", "up", "up", "down") == [ICONS, ITSELF, ITSELF, ICONS, UNFOLDS, BACK, BACK, UNFOLDS]
    walk.click(ITSELF)
    assert (walk.properties["Skin.String(menu_look)"], walk.at, chosen(), walk.done) == ("itself", ITSELF, [False, False, True], [])
    assert walk.goes("back") == [LOOK] and says() == ["$LOCALIZE[31969]"] and walk.click().at == ITSELF
    walk.click(ICONS)
    assert (walk.properties["Skin.String(menu_look)"], walk.at, chosen(), walk.done) == ("icons", ICONS, [False, True, False], [])
    assert walk.goes("back") == [LOOK] and walk.properties["lm.sheet"] == "side" and says() == ["$LOCALIZE[31948]"] and walk.done == []
    assert walk.click().at == ICONS, "on the one that applies"
    walk.click(UNFOLDS)
    assert walk.properties["Skin.String(menu_look)"] == "" and chosen() == [True, False, False]
    assert walk.click(BACK).at == LOOK and walk.names() == USUAL


@pytest.mark.parametrize("at", [UNFOLDS, ICONS, ITSELF, BACK])
def test_back_leads_one_level_up_from_everywhere(side, at):
    walk = side(LOOK).click().point(at)
    ways = [way.text for way in walk.one(at).findall("onback") if walk.holds(way.get("condition")) and way.text.isdigit()]
    assert ways == ["1064"], "Kodi still shows the level when it goes there, so a value would keep the focus"
    assert walk.goes("back") == [LOOK] and walk.done == []
    walk.key("onback")
    assert walk.done == ["closed"], "Back on the list, as in the sections"


def test_a_look_that_only_a_newer_version_knows_counts_as_the_usual_one(side):
    walk = side(LOOK)
    walk.properties["Skin.String(menu_look)"] = "newer"
    assert [walk.value(one.findtext("label")) for one in walk.one(f"{LOOK}0").findall("control[@type='label']") if walk.shown(one)] == ["$LOCALIZE[31947]"] and walk.click().at == UNFOLDS


def test_the_pointer_closes_it_beside(side):
    walk = side()
    walk.click(BESIDE)
    assert walk.done == ["Action(close)"]


# --- room


def test_the_names_end_before_the_tick_and_the_ticks_before_the_arrows(side):
    walk = side()
    group = walk.one(f"{row(1)}0")
    button = walk.one(row(1))
    check = next(one for one in group.findall("control[@type='image']") if one.findtext("texture") == "lexmedia/icons/Check.png")
    inset, room, wide, left, size, arrow = (float(text) / SCALE for text in (button.findtext("textoffsetx"), button.findtext("textwidth"), button.findtext("width"), check.findtext("left"),
                                                                              check.findtext("width"), walk.one(up(1)).findtext("left")))
    assert inset + room <= left and left + size <= wide <= arrow
    around = walk.one("1000")
    assert (float(around.findtext("top")) + float(around.findtext("height"))) / SCALE <= 720
    for code in ("en", "ru"):
        for number in ("31941", "31942", "31956", "31957", "31958", "31959"):
            assert width(number, code, "lm_body") <= room, (number, code)
        assert text_width(all_strings()["31949"][code], 12) * 1.03 <= 400
    for code in languages.CODES:
        assert width("31946", code, "lm_body") + max(width(number, code, "lm_plain") for number in ("31947", "31948", "31969")) <= 400, code
        assert width("31969", code, "lm_plain") <= 200 and width("31969", code, "lm_body") <= room, code


def test_the_last_row_can_be_read_in_the_light_theme_and_ends_above_the_edge_of_the_screen(side):
    """Its fill with the focus is black there. Kodi scrolls until the whole group of the row is seen."""
    walk = side()
    inks = {}
    for at in (LOOK, row(0)):
        walk.point(at)
        inks[at], = [one.findtext("textcolor") for one in walk.one(f"{LOOK}0").findall("control[@type='label']") if walk.shown(one)]
    assert inks == {LOOK: "$VAR[LM_SetMuted]", row(0): "$VAR[LM_Profile_textMuted]"}
    assert (float(walk.one(f"{LOOK}0").findtext("height")) - float(walk.one(LOOK).findtext("height"))) / SCALE >= 16


def test_the_words_of_the_list():
    texts = all_strings()
    assert {number: (texts[number]["en"], texts[number]["ru"]) for number in ("31946", "31947", "31948", "31949", "31969")} == {
        "31946": ("Look", "Вид"), "31947": ("Unfolds", "Раскрывается"), "31948": ("Icons only", "Только значки"),
        "31969": ("Icons, open at once", "Значки, сразу открывать"),
        "31949": ("Home and Settings are always there", "«Главная» и «Настройки» есть всегда")}


def test_no_number_of_the_list_stands_twice_in_the_sheet(skin_built):
    ours = [one.get("id") for one in drawn(skin_built, SHEET).iter("control") if (one.get("id") or "").startswith("10")]
    assert len(ours) == len({*ours}) and len(ours) > 17 * 3
