import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder import assemble  # noqa: E402
from builder.areas import home, settings, shared  # noqa: E402
from builder.check import FOCUSABLE  # noqa: E402
from builder.template import SCALE  # noqa: E402
from kodi_walk import Walk  # noqa: E402
from lexmedia import libraries  # noqa: E402

ORDER = "Skin.String(library_order)"
MOVES = [(1, "down"), (2, "up"), (2, "down"), (3, "up"), (3, "down"), (4, "up")]  # (row, arrow) of every arrow that does something


def dp(control, *names):
    return tuple(float(control.findtext(name) or 0) / SCALE for name in names)


class Order(Walk):
    """The page for the order of the libraries. Its arrows go by what is drawn: (row, "up" or "down")."""

    def __init__(self, built):
        super().__init__(built, "Settings.xml")
        self.rows = [group for group in self.one(settings.list_of("library_order")).findall("control") if group.findall("control")]
        self.icons, self.arrows = {}, {}
        for place, row in enumerate(self.rows, 1):
            buttons = {dp(button, "left")[0]: button.get("id") for button in row.findall("control") if button.get("type") in FOCUSABLE}
            for picture in row.findall("control[@type='image']"):
                if found := re.search(r"/Arrow(Up|Down)\.png", picture.findtext("texture")):
                    arrow = (place, found[1].lower())
                    self.icons.setdefault(arrow, []).append(picture)
                    if number := buttons.get(dp(picture, "left")[0] - 12):
                        self.arrows[arrow] = number

    def opened(self, arrow=None, order="", facts=()):
        self.properties = {"lm.settings.1": "manage_libraries", "lm.settings.2": "library_order", "lm.settings.at": "2", ORDER: order}
        self.facts, self.done, self.at, self.last = {"true", *facts}, [], "", {}
        self.focus(self.arrows[arrow] if arrow else settings.above("library_order"))
        return self

    @property
    def here(self):
        return next((arrow for arrow, number in self.arrows.items() if number == self.at), self.at)

    def moves(self):
        """[(place from the top, step)] that the helper is asked for, see libraries.move_row."""
        return [tuple(int(one) for one in found.groups()) for action in self.done if (found := re.fullmatch(r"NotifyAll\(script\.lexmedia,library_move\|(\d)\|(-?1)\)", action))]


@pytest.fixture(scope="module")
def order_page(skin_built):
    return Order(skin_built)


def test_every_library_has_two_round_arrows_like_the_queue(order_page):
    assert len(order_page.rows) == 4 and list(order_page.arrows) == MOVES
    assert set(order_page.icons) == {(row, way) for row in range(1, 5) for way in ("up", "down")}
    for place, row in enumerate(order_page.rows, 1):
        fill, *_ = row.findall("control[@type='image']")
        assert dp(fill, "left", "width", "height") == (0, 450, 56) and "st_row_" in fill.findtext("texture")
        assert f"$VAR[LM_OrderName_{place}]" in [one.findtext("label") for one in row.findall("control[@type='label']")]
        round_ones = [one for one in row.findall("control") if "lexmedia/circle.png" in (one.findtext("texture"), one.findtext("texturenofocus"))]
        assert [dp(one, "left", "top", "width", "height") for one in round_ones] == [(462, 4, 48, 48), (522, 4, 48, 48)]


def test_an_arrow_that_leads_nowhere_is_dimmed_and_takes_no_focus(order_page):
    for arrow, pictures in order_page.icons.items():
        colours = [re.sub(r"\$VAR\[LM_Profile_(\w+)\]", r"lm_\1", one.find("texture").get("colordiffuse")) for one in pictures]
        if arrow in MOVES:
            number = order_page.arrows[arrow]
            assert [(one.findtext("visible"), colour) for one, colour in zip(pictures, colours)] == [(f"!Control.HasFocus({number})", "lm_text"), (f"Control.HasFocus({number})", "$VAR[LM_FocusInk]")]
        else:
            assert colours == ["lm_textFaint"] and pictures[0].find("visible") is None


def test_only_the_arrows_take_the_focus(order_page):
    inside = [one.get("id") for one in order_page.one(settings.list_of("library_order")).iter("control") if one.get("type") in FOCUSABLE]
    assert sorted(inside) == sorted(order_page.arrows.values()) and len(set(inside)) == 6


OPENER, HEADER = str(settings.above("library_order")), str(shared.ARROW)
WAYS = {  # {arrow: where Up, Down, Left and Right lead}
    (1, "down"): (HEADER, (2, "down"), OPENER, (1, "down")),
    (2, "up"): ((1, "down"), (3, "up"), OPENER, (2, "down")),
    (2, "down"): ((1, "down"), (3, "down"), (2, "up"), (2, "down")),
    (3, "up"): ((2, "up"), (4, "up"), OPENER, (3, "down")),
    (3, "down"): ((2, "down"), (4, "up"), (3, "up"), (3, "down")),
    (4, "up"): ((3, "up"), (4, "up"), OPENER, (4, "up"))}


@pytest.mark.parametrize("arrow", MOVES)
@pytest.mark.parametrize("passed", [False, True])
def test_the_remote_goes_from_arrow_to_arrow(order_page, arrow, passed):
    """passed: only the pointer has led to the arrow, while the page was still in the right column."""
    for tag, wanted in zip(("onup", "ondown", "onleft", "onright", "onback"), (*WAYS[arrow], OPENER)):
        walk = order_page.opened(None if passed else arrow)
        if passed:
            walk.properties["lm.settings.way"] = "1"
            walk.point(walk.arrows[arrow])
        assert walk.key(tag).here == wanted, tag
        assert not walk.done and not walk.refused
        if wanted in MOVES and wanted != arrow:
            assert (walk.properties["lm.settings.at"], walk.properties["lm.settings.row"]) == ("2", walk.at)
        if wanted == OPENER:
            assert walk.properties["lm.settings.at"] == "1"


def test_down_from_the_last_row_leads_to_the_player_bar_while_music_plays(order_page):
    walk = order_page.opened((4, "up"), facts=("Player.HasAudio", "Player.HasMedia"))
    last = walk.at
    assert walk.key("ondown").at == "8000" and walk.properties["lm.before.bar"] == last
    assert order_page.opened((3, "down"), facts=("Player.HasAudio", "Player.HasMedia")).key("ondown").here == (4, "up")


@pytest.mark.parametrize("order", ["", "3142"])
def test_an_arrow_moves_the_library_of_its_row_and_the_focus_goes_along(order_page, order):
    for (row, way), wanted in zip(MOVES, ((2, "down"), (1, "down"), (3, "down"), (2, "up"), (4, "up"), (3, "up"))):
        walk = order_page.opened((row, way), order)
        walk.click()
        assert walk.moves() == [(row - 1, -1 if way == "up" else 1)] and len(walk.done) == 1, (row, way)
        assert walk.here == wanted and not walk.refused, (row, way)


@pytest.mark.parametrize("arrow", MOVES)
def test_a_click_works_without_the_focus_before(order_page, arrow):
    """The page stands in the right column then. Kodi decides for a whole click before it does the first thing, and keeps what it knew about the way."""
    walk = order_page.opened()
    walk.properties["lm.settings.way"] = "1"
    texts = walk.due([(one.get("condition"), one.text) for one in walk.one(walk.arrows[arrow]).findall("onclick")])
    walk.do(texts)
    target = walk.at
    assert walk.here in MOVES and walk.moves() and walk.properties["lm.settings.at"] == "2"
    assert f"SetProperty(lm.settings.row,{target},home)" in texts


@pytest.mark.parametrize("way", ["click", "onright"])
def test_the_page_opens_on_an_arrow(order_page, way):
    walk = order_page.opened()
    walk.click() if way == "click" else walk.key(way)
    assert walk.here == (1, "down")


@pytest.mark.parametrize("tag", ["onleft", "onback"])
def test_a_key_leaves_the_page_for_the_row_that_opened_it(order_page, tag):
    walk = order_page.opened((1, "down"))
    walk.key("ondown").key("onup").key(tag)
    assert walk.at == OPENER and walk.properties["lm.settings.at"] == "1" and not walk.done


def test_only_the_helper_changes_the_list_of_the_libraries(skin_built):
    """A switch that the skin turns by itself would be unknown to the list, and the next start would turn it back."""
    known = {"library_order", *libraries.SWITCHES, *libraries.printed(libraries.from_settings("", ()), {})}
    written = {(file.name, name) for file in (skin_built / "xml").glob("*.xml")
               for name in re.findall(r"Skin\.(?:ToggleSetting|SetBool|SetString|Reset)\((\w+)", file.read_text(encoding="utf-8")) if name in known}
    assert {file for file, _ in written} == {"Startup.xml"}


def test_a_new_order_loads_nothing_anew(skin_built):
    assert "ReloadSkin" not in (skin_built / "xml/Timers.xml").read_text(encoding="utf-8")
    assert not [file.name for file in (skin_built / "xml").glob("*.xml") if "lm.settings.order" in file.read_text(encoding="utf-8")]


def test_no_library_is_picked_up_any_more(skin_built):
    assert "move" not in settings.HELP and not [row for row in settings.page_rows("library_order") if settings.beside(row)]
    assert not [file.name for file in (skin_built / "xml").glob("*.xml") if re.search(r"lm\.settings\.lifted|put_down", file.read_text(encoding="utf-8"))]


def test_refresh_and_the_dots_of_home_are_no_chips():
    head = home.HEADS["home"]
    assert [button.id for button in head.buttons] == [116, 117]
    (_, chips), = head.sets
    assert [(chip.id, chip.library) for chip in chips] == [*shared.CHIP_PLACES]


def test_the_side_menu_has_its_group_below_the_libraries():
    rows = settings.page_rows("manage_libraries")
    group = [row for row in rows if row.get("heading") and row["heading"]["en"] == "Side menu"]
    assert [(row["id"], row["state"], row["click"]) for row in group] == [
        ("menu_libraries", "!Skin.HasSetting(no_menu_libraries)", "LexMedia(in_menu,libraries)"),
        ("menu_favourites", "Skin.HasSetting(menu_favourites)", "LexMedia(in_menu,favourites)"),
        ("menu_live_tv", "!Skin.HasSetting(no_menu_live_tv)", "LexMedia(in_menu,live_tv)")]
    assert rows[-3:] == group


def test_one_icon_per_library_type_everywhere():
    icons = shared.LIBRARY_ICONS
    assert icons == {"movies": "Movie", "cartoons": "Movie", "series": "Tv", "music": "MusicNote", "radio": "Radio", "podcasts": "Podcasts"}
    assert {name: libraries.ICONS[name] for name in libraries.KINDS} == {name: icons["series" if name == "shows" else name] for name in libraries.KINDS}
    for name in ("Podcasts", *libraries.ICONS.values()):
        assert name in assemble.icons()


def test_favourites_is_a_section_with_the_side_menu_and_music_cards(skin_built):
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    assert window.findtext("defaultcontrol") == "50" and window.findtext("views") == "50"
    assert any(item.get("content") == "LM_SideMenu" for item in window.iter("include"))
    panel = window.find(".//control[@id='50']")
    assert panel.get("type") == "panel"
    assert sorted(item.get("content") for item in panel.findall("include")) == [f"LM_MusicGrid_{d}" for d in range(1, 6)]
    assert [action.text for action in panel.findall("onleft")][-1] == "9000"


def test_empty_favourites_show_the_message_instead_of_the_parent_item(skin_built):
    """With no favourites Kodi still lists a ".." item: the panel fades out while the message shows, and stays focusable."""
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    panel = window.find(".//control[@id='50']")
    message = next(params for params in ({param.get("name"): param.text for param in item.findall("param")} for item in window.iter("include") if item.get("content") == "LM_NothingHere")
                   if params["label"] == "$LOCALIZE[31945]")
    hidden = [node.get("condition") for node in panel.findall("animation") if node.text == "Conditional"]
    assert hidden == [message["visible"]]
    assert panel.find("visible") is None
