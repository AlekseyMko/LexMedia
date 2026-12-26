import re
import sys
import xml.etree.ElementTree as ET
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from test_listening_bar_skin import holds  # noqa: E402

from builder import assemble  # noqa: E402
from builder.areas import home, settings, shared  # noqa: E402
from builder.check import FOCUSABLE  # noqa: E402
from builder.template import SCALE  # noqa: E402
from kodi_walk import Walk  # noqa: E402
from lexmedia import music  # noqa: E402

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
        self.properties = {"lm.settings.1": "manage_libraries", "lm.settings.2": "library_order", "lm.settings.at": "2", ORDER: order, "lm.settings.order": order}
        self.facts, self.done, self.at, self.last = {"true", *facts}, [], "", {}
        self.focus(self.arrows[arrow] if arrow else settings.above("library_order"))
        return self

    @property
    def here(self):
        return next((arrow for arrow, number in self.arrows.items() if number == self.at), self.at)

    def new_orders(self):
        return [action[len("Skin.SetString(library_order,"):-1] for action in self.done if action.startswith("Skin.SetString(library_order,")]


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


@pytest.mark.parametrize("order", ["", *shared.orders()])
def test_an_arrow_swaps_two_libraries_from_every_order_and_the_focus_goes_along(order_page, order):
    for (row, way), beside, wanted in zip(MOVES, (2, 1, 3, 2, 4, 3), ((2, "down"), (1, "down"), (3, "down"), (2, "up"), (4, "up"), (3, "up"))):
        walk = order_page.opened((row, way), order)
        walk.click()
        due = list(order or "1342")
        due[row - 1], due[beside - 1] = due[beside - 1], due[row - 1]
        assert walk.new_orders() == ["".join(due)] and len(walk.done) == 1, (row, way)
        assert walk.here == wanted and not walk.refused, (row, way)


@pytest.mark.parametrize("arrow", MOVES)
def test_a_click_works_without_the_focus_before(order_page, arrow):
    """The page stands in the right column then. Kodi decides for a whole click before it does the first thing, and keeps what it knew about the way."""
    walk = order_page.opened()
    walk.properties["lm.settings.way"] = "1"
    texts = walk.due([(one.get("condition"), one.text) for one in walk.one(walk.arrows[arrow]).findall("onclick")])
    walk.do(texts)
    target = walk.at
    assert walk.here in MOVES and walk.new_orders() and walk.properties["lm.settings.at"] == "2"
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


BUILT, CHOSEN = "Window(home).Property(lm.settings.order)", "Skin.String(library_order)"
SAME, IN_MENU, IN_PAGES = f"String.IsEqual({CHOSEN},{BUILT})", "ControlGroup(9000).HasFocus", "ControlGroup(5000).HasFocus"
AT_ORDER, IN_ORDER = "String.IsEqual(Window(home).Property(lm.settings.at),2)", f"ControlGroup({settings.list_of('library_order')}).HasFocus"


@pytest.mark.parametrize("facts, due", [
    ((IN_PAGES, IN_ORDER, AT_ORDER), False), ((IN_PAGES, AT_ORDER), False), ((IN_PAGES,), True), ((IN_MENU, AT_ORDER), True), ((AT_ORDER,), False),
    ((IN_MENU, SAME), False), ((IN_PAGES, SAME), False), ((IN_MENU, f"String.IsEmpty({BUILT})"), False), ((IN_MENU, f"String.IsEmpty({CHOSEN})"), False)])
def test_the_side_menu_gets_a_new_order_when_it_is_reached_or_the_page_is_left(skin_built, facts, due):
    """The side menu of an open window is built for one order. The pointer reaches it without any key of the page."""
    timer, = (one for one in ET.parse(skin_built / "xml/Timers.xml").findall("timer") if one.findtext("name") == "lm_new_order")
    assert IN_ORDER in timer.findtext("start") and holds(timer.findtext("start"), *facts) == due
    assert [one.text for one in timer.findall("onstart")] == ["SetProperty(lm.settings.order,$VAR[LM_LibraryOrder],home)", "NotifyAll(script.lexmedia,order_changed)"]
    assert holds(timer.findtext("stop"), SAME) and not holds(timer.findtext("stop"))


def test_every_window_of_the_settings_notes_the_order_it_is_built_for():
    for page in settings.WINDOWS:
        window = ET.fromstring(settings.page_window(page).split("?>", 1)[1])
        assert "SetProperty(lm.settings.order,$VAR[LM_LibraryOrder],home)" in [one.text for one in window.findall("onload") if one.get("condition") is None], page


def test_no_library_is_picked_up_any_more(skin_built):
    assert "move" not in settings.HELP and not [row for row in settings.page_rows("library_order") if settings.beside(row)]
    assert not [file.name for file in (skin_built / "xml").glob("*.xml") if re.search(r"lm\.settings\.lifted|put_down", file.read_text(encoding="utf-8"))]


def test_chips_follow_the_order_with_cartoons_before_movies():
    assert [chip.id for chip in dict(home.HEADS["home"].sets)[shared.order_when("3142")]] == [113, 111, 112, 114, 115]


def test_refresh_and_the_dots_of_home_are_no_chips_in_any_order():
    head = home.HEADS["home"]
    assert [button.id for button in head.buttons] == [116, 117]
    assert [when for when, _ in head.sets] == [shared.order_when(digits) for digits in shared.orders()]
    assert all(sorted(chip.id for chip in chips) == [111, 112, 113, 114, 115] for _, chips in head.sets)


def test_the_music_sheet_follows_the_order_and_leaves_hidden_ones_out():
    names = lambda order, hidden=(): [row["label"] for row in music.sheet("library", music.texts("en"), arrangement=order, hidden=lambda flag: flag in hidden)[1]]
    assert names("") == ["Cartoons", "Movies", "Music", "Radio", "TV shows"]
    assert names("4213") == ["Radio", "TV shows", "Cartoons", "Movies", "Music"]
    assert names("2431", ("hide_movies", "hide_cartoons", "hide_radio")) == ["TV shows", "Music"]


def test_the_menu_passes_over_a_library_that_is_not_shown():
    ups, downs = shared.menu_ways("1342", 2)
    assert [target for _, target in ups] == [9022, 9021] and [target for _, target in downs] == [9024, 9025]
    assert all(condition.startswith("$EXP[lm_menulib_") for condition, _ in ups + downs)
    assert [target for _, target in shared.menu_ways("1342", 5)[0]] == [9025, 9024, 9023, 9022, 9021]
    assert [target for _, target in shared.menu_ways("2431", None)[1]] == [9025, 9024, 9023, 9021, 9022]


def test_every_order_has_its_side_menu(skin_built):
    built = skin_built
    shared_text = (built / "xml/Includes_LexMedia_Shared.xml").read_text()
    assert len(set(re.findall(r'<include name="LM_MenuLibs_(\d{4})">', shared_text))) == 24


def test_the_side_menu_has_its_group_below_the_libraries():
    rows = settings.page_rows("manage_libraries")
    group = [row for row in rows if row.get("heading") and row["heading"]["en"] == "Side menu"]
    assert [(row["id"], row["state"], row["click"]) for row in group] == [
        ("menu_libraries", "!Skin.HasSetting(no_menu_libraries)", "Skin.ToggleSetting(no_menu_libraries)"),
        ("menu_favourites", "Skin.HasSetting(menu_favourites)", "Skin.ToggleSetting(menu_favourites)"),
        ("menu_live_tv", "!Skin.HasSetting(no_menu_live_tv)", "Skin.ToggleSetting(no_menu_live_tv)")]
    assert rows[-3:] == group


def test_one_icon_per_library_type_in_menu_chips_and_picker():
    icons = shared.LIBRARY_ICONS
    assert icons == {"movies": "Movie", "cartoons": "Movie", "series": "Tv", "music": "MusicNote", "radio": "Radio", "podcasts": "Podcasts"}
    assert {name: row[1] for name, row in shared.MENU_LIBRARIES.items()} == {name: icons[name] for name in shared.MENU_LIBRARIES}
    chips = {111: "cartoons", 112: "movies", 113: "music", 114: "radio", 115: "series"}
    assert {chip.id: chip.icon for _, row in home.HEADS["home"].sets for chip in row} == {chip: f"lexmedia/icons/{icons[name]}.png" for chip, name in chips.items()}
    assert [row[2] for row in music.LIBRARIES] == [icons[name] for name in ("cartoons", "movies", "music", "radio", "series")]
    for name in ("Radio", "Podcasts"):
        assert name in assemble.icons()


def test_the_libraries_entry_gives_way_to_the_libraries_in_the_menu(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml")
    variants = [variant for variant in includes.findall("include") if variant.get("name", "").startswith("LM_MenuLibs_")]
    assert len(variants) == 24
    for variant in variants:
        digits = variant.get("name").rsplit("_", 1)[1]
        items = {param_of(item, "id"): item for item in variant.iter("include") if item.get("content") == "LM_MenuItem"}
        params = {key: {param.get("name"): param.text for param in item.findall("param")} for key, item in items.items()}
        entry = params["9003"]
        assert entry["visible"] == "Skin.HasSetting(no_menu_libraries)" and entry["icon"] == "VideoLibrary" and entry["down"] == "9005"
        assert (entry["downif"], entry["downto"]) == ("$EXP[lm_menu_live_tv]", "9004")
        assert (entry["d1if"], entry["d1to"]) == ("$EXP[lm_menu_favourites]", "9007")
        first = [(f"$EXP[lm_menulib_{name}]", str(ident)) for name, ident, *_ in shared.menu_libraries(digits)]
        for above in ("9001", "9002"):
            ways = [(params[above][f"d{n}if"], params[above][f"d{n}to"]) for n in range(1, 9) if f"d{n}if" in params[above]]
            assert ways == [*first, ("$EXP[lm_menu_libs] + $EXP[lm_menu_live_tv]", "9004"),
                            ("$EXP[lm_menu_libs] + $EXP[lm_menu_favourites]", "9007"), ("$EXP[lm_menu_libs]", "9005")]
            assert params[above]["down"] == "9003"
        assert (params["9001"]["downif"], params["9001"]["downto"]) == ("$EXP[lm_bar]", "9002")
        for name, ident, *_ in shared.menu_libraries(digits):
            assert params[str(ident)]["up"] == "9001" and (params[str(ident)]["u6if"], params[str(ident)]["u6to"]) == ("$EXP[lm_bar]", "9002")
        search = params["9005"]
        assert (search["u7if"], search["u7to"], search["u8if"], search["u8to"]) == ("$EXP[lm_menu_libs] + $EXP[lm_bar]", "9002", "$EXP[lm_menu_libs]", "9001")
        assert search["up"] == "9003" and params["9004"]["label"] == "$LOCALIZE[31942]"
        assert params["9024"]["click"] == "NotifyAll(script.lexmedia,radio)"
        assert params["9004"]["click"] == "NotifyAll(script.lexmedia,live_tv)"


def test_up_and_down_follow_every_visible_side_menu_entry(skin_built):
    includes = ET.parse(skin_built / "xml" / "Includes_LexMedia_Shared.xml")
    template = includes.find("include[@name='LM_MenuItem']")
    defaults = {p.get("name"): p.text for p in template.findall("param")}
    # Follow the actions in the order Kodi sees them, including the final unconditional target.
    directions = {}
    for direction in ("up", "down"):
        actions = template.findall(f".//on{direction}")
        directions[direction] = [(a.get("condition", "")[7:-1], a.text[7:-1]) for a in actions if a.text.startswith("$PARAM[")]

    for digits in shared.orders():
        variant = includes.find(f"include[@name='LM_MenuLibs_{digits}']")
        entries = {}
        for item in variant.iter("include"):
            if item.get("content") == "LM_MenuItem":
                params = defaults | {p.get("name"): p.text for p in item.findall("param")}
                entries[params["id"]] = params
        libraries = shared.menu_libraries(digits)
        for shortcuts, live_tv, favourites, audio in product((False, True), repeat=4):
            for mask in range(1 << len(libraries) if shortcuts else 1):
                shown = {"true": True, "false": False, "$EXP[lm_bar]": audio, "Skin.HasSetting(no_menu_libraries)": not shortcuts,
                         "$EXP[lm_menu_libs]": shortcuts, "$EXP[lm_menu_live_tv]": live_tv, "$EXP[lm_menu_favourites]": favourites}
                for i, (name, *_) in enumerate(libraries):
                    shown[f"$EXP[lm_menulib_{name}]"] = bool(mask & (1 << i))
                visible = [key for key, entry in entries.items() if shown[entry["visible"]]]
                for upper, lower in zip(visible, visible[1:]):
                    for key, direction, expected in ((upper, "down", lower), (lower, "up", upper)):
                        entry = entries[key]
                        target = next(entry[to] for condition, to in directions[direction]
                                      if not condition or all(shown[part] for part in entry[condition].split(" + ")))
                        assert target == expected, (digits, visible, key, direction)


def test_radio_opened_through_libraries_marks_libraries():
    text = (ROOT / "src/areas/shared/includes.xml").read_text()
    section = text.split('<expression name="lm_section_9003">')[1].split("</expression>")[0]
    assert "Window.IsActive(radiochannels)" in section and "Skin.HasSetting(no_menu_libraries)" in section
    tv = text.split('<expression name="lm_section_9004">')[1].split("</expression>")[0]
    assert "Window.IsActive(tvchannels)" in tv and "radiochannels" not in tv


def param_of(item, name):
    return next(param.text for param in item.findall("param") if param.get("name") == name)


def test_the_favourites_entry_stands_before_search_in_every_order(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml")
    variants = [variant for variant in includes.findall("include") if variant.get("name", "").startswith("LM_MenuLibs_")]
    assert len(variants) == 24
    for variant in variants:
        items = [{param.get("name"): param.text for param in item.findall("param")} for item in variant.iter("include") if item.get("content") == "LM_MenuItem"]
        ids = [item["id"] for item in items]
        assert ids.index("9007") == ids.index("9005") - 1
        entry, search = items[ids.index("9007")], items[ids.index("9005")]
        assert entry["visible"] == "$EXP[lm_menu_favourites]" and entry["click"] == "ActivateWindow(favouritesbrowser)"
        assert (entry["up"], entry["down"]) == ("9003", "9005")
        assert (entry["u6to"], entry["u7to"]) == ("9002", "9001")
        assert (search["upif"], search["upto"]) == ("$EXP[lm_menu_favourites]", "9007")
        for item in items:
            if item["id"].startswith("902"):
                assert (item["d7if"], item["d7to"]) == ("$EXP[lm_menu_favourites]", "9007")


def test_favourites_is_a_section_with_the_side_menu_and_music_cards(skin_built):
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    assert window.findtext("defaultcontrol") == "50" and window.findtext("views") == "50"
    assert any(item.get("content") == "LM_SideMenu" for item in window.iter("include"))
    panel = window.find(".//control[@id='50']")
    assert panel.get("type") == "panel"
    assert sorted(item.get("content") for item in panel.findall("include")) == [f"LM_MusicGrid_{d}" for d in range(1, 6)]
    assert [action.text for action in panel.findall("onleft")][-1] == "9000"
    shared_text = (skin_built / "xml/Includes_LexMedia_Shared.xml").read_text()
    assert '<expression name="lm_section_9007">Window.IsActive(favouritesbrowser) + $EXP[lm_menu_favourites]</expression>' in shared_text


def test_empty_favourites_show_the_message_instead_of_the_parent_item(skin_built):
    """With no favourites Kodi still lists a ".." item: the panel fades out while the message shows, and stays focusable."""
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    panel = window.find(".//control[@id='50']")
    message = next(params for params in ({param.get("name"): param.text for param in item.findall("param")} for item in window.iter("include") if item.get("content") == "LM_NothingHere")
                   if params["label"] == "$LOCALIZE[31945]")
    hidden = [node.get("condition") for node in panel.findall("animation") if node.text == "Conditional"]
    assert hidden == [message["visible"]]
    assert panel.find("visible") is None
