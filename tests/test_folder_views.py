"""The folders of films and shows are a tab of the library: tiles with a page of their own for every folder, or the tree."""
import re
import xml.etree.ElementTree as ET
from copy import deepcopy

import pytest
from builder.areas import library, shared
from builder.template import SCALE
from kodi_walk import Walk
from lexmedia import languages
from lexmedia.calls import BETWEEN_FILLED
from test_empty_folders import actions, timers  # noqa: F401 - a fixture
from test_kodi_skin_appearance import TITLE
from test_kodi_skin_appearance import width as width_of_text
from test_kodi_skin_next_episode import includes_of
from test_labels_fit import width as width_of_label
from test_listening_bar_skin import holds
from test_page_header import number_of

WINDOW, SHEET = "Custom_1140_LexMediaLibrary.xml", "Custom_1142_LexMediaSheet.xml"
HERE, TREE, BAR, POINTER, NO_JUMPS = "Window.IsActive(1140)", "Skin.HasSetting(folder_tree)", "Player.HasAudio", "Window.IsVisible(99)", "Skin.HasSetting(no_quick_jumps)"
TAB = {"Skin.String(library_tab)": "folders"}
INSIDE = {**TAB, "lm.folder.at": "smb%253A%252F%252Fnas%252FFilms%252F", "lm.folder.name": "Films"}
FILLED, LOADS, TOP = "Integer.IsGreater(Container(50).NumItems,0)", "Container(50).IsUpdating", "Container(50).Row(0)"
ROWS, FIRST_ROW = "Integer.IsGreater(Container(55).NumItems,0)", "Integer.IsEqual(Container(55).CurrentItem,1)"
TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, ARROW, PILL = "311", "312", "306", "317", "307", "9980", "5290"
FOLDER_PLAY, FOLDER_SHUFFLE, FOLDER_REFRESH, FOLDER_DOTS = "313", "314", "316", "315"
UP = "NotifyAll(script.lexmedia,folder_up)"
OTHER_TABS = ("", "recommended", "collections", "playlists", "genres")


@pytest.fixture
def opened(skin_built):
    def walk(properties=TAB, *facts):
        return Walk(skin_built, WINDOW, properties, (HERE, *facts))
    return walk


@pytest.fixture(scope="module")
def includes(skin_built):
    return ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()


def seen(walk):
    return walk.shown(walk.one(walk.at)) and walk.can_focus(walk.one(walk.at))


def shown_buttons(walk, *numbers):
    return [number for number in numbers if walk.shown(walk.one(number))]


# the tab and the sheets

def sheet(skin_built, name, **properties):
    return Walk(skin_built, SHEET, {"lm.sheet": name, **properties})


def test_folders_are_the_tab_after_browse(skin_built):
    assert [name for name, _ in library.TABS] == ["recommended", "", "folders", "collections", "playlists", "genres"]
    walk = sheet(skin_built, "tab")
    walk.focus("711")
    rows = [walk.at]
    while walk.key("ondown").at != rows[-1]:
        rows.append(walk.at)
    assert rows == ["711", "712", "713", "714", "715", "716"] and not walk.refused
    clicks = [next(way.text for way in walk.one(row).findall("onclick") if "tab" in way.text) for row in rows]
    assert clicks == [f"NotifyAll(script.lexmedia,tab|{name})" for name, _ in library.TABS]
    assert walk.one("713").findtext("label") == "$LOCALIZE[31227]"
    while walk.key("onup").at != rows[0]:
        assert walk.at in rows


def test_the_sheet_of_tabs_opens_on_the_tab_that_is_shown(skin_built):
    for number, (name, _) in enumerate(library.TABS, 711):
        walk = sheet(skin_built, "tab", **{"Skin.String(library_tab)": name})
        walk.run([(way.get("condition"), way.text) for way in walk.root.findall("onload")])
        assert walk.at == str(number), name


def test_no_number_stands_twice_in_the_sheets(skin_built):
    found = [one.get("id") for one in Walk(skin_built, SHEET).root.iter("control") if one.get("id")]
    rows = [number for number in found if re.fullmatch(r"7[1-5]\d0?", number)]
    assert "7160" in rows
    assert len(rows) == len(set(rows))


@pytest.mark.parametrize("name, rows", [("movies", ["741", "743", "744"]), ("cartoons", ["741", "743", "744"]), ("shows", ["741", "745", "746", "743", "744"])])
def test_the_sheet_of_the_third_chip_has_no_folders(skin_built, name, rows):
    walk = sheet(skin_built, "grouping", **{"Skin.String(library)": name})
    walk.focus("741")
    down = [walk.at]
    while walk.key("ondown").at != down[-1]:
        down.append(walk.at)
    up = [walk.at]
    while walk.key("onup").at != up[-1]:
        up.append(walk.at)
    assert down == rows == up[::-1] and not walk.refused
    assert walk.one("742") is None and "grouping|folders" not in "".join(way.text for way in walk.root.iter("onclick"))
    assert walk.shown(walk.one("7490")), "the heading of the view"


def test_the_grouping_of_before_says_nothing_any_more(skin_built, includes):
    drawn = "".join((skin_built / "xml" / file).read_text() for file in (WINDOW, SHEET, "Includes_LexMedia_Library.xml", "Includes_LexMedia_Shared.xml", "Timers.xml"))
    assert not re.search(r"grouping_\w+\),folders", drawn) and "EXP[lm_folders]" not in drawn


# the header of the first level

@pytest.mark.parametrize("facts", [(), (TREE,)])
def test_the_header_of_the_tab_has_the_two_chips_and_the_two_views(opened, facts):
    walk = opened(TAB, *facts)
    assert shown_buttons(walk, "301", "302", "303", "304", "305") == ["301", "302"]
    assert walk.variable("LM_TabName") == "$LOCALIZE[31227]"
    walk.point("302")
    row = [walk.at]
    while walk.key("onright").at != row[-1]:
        assert seen(walk)
        row.append(walk.at)
    assert row == ["302", TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL]
    back = [walk.at]
    while not walk.key("onleft").at.startswith("90"):
        back.append(walk.at)
    assert back[:6] == row[:0:-1] and not walk.refused


@pytest.mark.parametrize("tab", OTHER_TABS)
def test_no_other_tab_has_the_views(opened, tab):
    walk = opened({"Skin.String(library_tab)": tab}, FILLED)
    assert shown_buttons(walk, TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS) == [SHUFFLE, REFRESH, DOTS]
    assert walk.point("302") and walk.key("onright").at in ("303", SHUFFLE)
    walk.point(SHUFFLE).key("onleft")
    assert walk.at not in (TILES_BUTTON, TREE_BUTTON) and seen(walk)


@pytest.mark.parametrize("facts, lit", [((), TILES_BUTTON), ((TREE,), TREE_BUTTON)])
def test_the_view_in_use_is_tinted_as_in_radio(opened, facts, lit):
    walk = opened(TAB, *facts)
    icons = {TILES_BUTTON: "Dashboard", TREE_BUTTON: "SetListAll"}
    for number, view in ((TILES_BUTTON, "tiles"), (TREE_BUTTON, "tree")):
        rest = walk.one(number).find("texturenofocus").get("colordiffuse")[len("$VAR["):-1]
        tint = next(value.text for value in walk.variables[rest].findall("value") if walk.holds(value.get("condition")))
        assert tint == f"$VAR[LM_Profile_{'accentRest' if number == lit else 'surfaceHigh'}]"
        assert f"lexmedia/icons/{icons[number]}.png" in [one.findtext("texture") for one in walk.parents[walk.one(number)].iter("control")]
        assert opened(TAB, *facts).click(number).done == [f"NotifyAll(script.lexmedia,folder_view|{view})"]


@pytest.mark.parametrize("code", languages.CODES)
def test_the_chips_of_the_tab_end_before_the_buttons(code):
    """The five buttons are never there with all five chips, so the row of chips keeps the room it had."""
    head = library.HEADS["video"]
    names = max(width_of_label(str(library.TEXTS[name]), code, "lm_title") for name in library.BUILT_IN)
    chips = names + width_of_label("31227", code, "lm_title") + 2 * (20 + 34 + 47.67)
    wide = width_of_text("188°   88:88 PM", TITLE)
    assert shared.HeaderPlace.left + chips < 1232 - wide - 60 - 24 - len(head.buttons) * 48


# the tiles

def test_the_tiles_are_read_from_the_helper(opened):
    path = "plugin://script.lexmedia/folders?library={}$INFO[Window(home).Property(lm.folder.at),&at=,]$INFO[Window(home).Property(lm.folder.page),&page=,]$INFO[Window(home).Property(lm.folder.stamp),&stamp=,]"
    assert opened(TAB).variable("LM_LibraryPath") == path.format("movies")
    for name in ("movies", "cartoons", "shows"):
        assert opened({**INSIDE, "Skin.String(library)": name}).variable("LM_LibraryPath") == path.format(name)
        assert "plugin://" not in opened({**INSIDE, "Skin.String(library)": name}, TREE).variable("LM_LibraryPath")


@pytest.mark.parametrize("own", [{}, {"Skin.String(sort_movies)": "rating", "Skin.String(order_movies)": "descending"}])
def test_kodi_does_not_sort_the_tiles(opened, own):
    walk = opened({**TAB, **own})
    assert (walk.variable("LM_SortBy"), walk.variable("LM_SortOrder")) == ("none", "ascending")
    content = walk.one("50").find("content")
    assert (content.get("sortby"), content.get("sortorder")) == ("$VAR[LM_SortBy]", "$VAR[LM_SortOrder]")


@pytest.mark.parametrize("facts", [(), (FILLED, "Integer.IsGreater(Container(50).NumItems,79)"), ("Skin.HasSetting(library_list)",)])
@pytest.mark.parametrize("held", [TAB, INSIDE, {**TAB, "Skin.String(view_movies)": "list"}, {**TAB, "lm.lettered": "1"}])
def test_the_tiles_are_a_grid_without_letters(opened, facts, held):
    walk = opened(held, *facts)
    assert walk.shown(walk.one("50")) and not walk.shown(walk.one("55")) and not walk.shown(walk.one("60")) and not walk.shown(walk.one("5070"))
    wide = {(library.card(density, False)[0] + 16) * SCALE for density in range(1, 6)}
    found = {float(one.get("width")) for one in walk.one("50").findall("itemlayout") if walk.holds(one.get("condition"))}
    assert found and all(any(abs(one - width) <= 0.5 for width in wide) for one in found), "the cards without a lane for the letters, no rows"


@pytest.mark.parametrize("tab", OTHER_TABS)
def test_the_other_tabs_show_what_they_showed(opened, tab):
    walk = opened({"Skin.String(library_tab)": tab, "lm.folder.at": "left"}, FILLED)
    assert walk.shown(walk.one("50")) == (tab in ("", "collections")) and not walk.shown(walk.one("55"))
    assert walk.shown(walk.one("302")) and not walk.shown(walk.one(ARROW))


def test_the_tree_is_there_in_place_of_the_tiles(opened):
    for held in (TAB, INSIDE):
        walk = opened(held, TREE, ROWS)
        assert walk.shown(walk.one("55")) and not walk.shown(walk.one("50"))
        assert not walk.holds(walk.one("50").findtext("visible")), "a hidden group alone would let the panel take the focus"
        assert walk.shown(walk.one("302")) and not walk.shown(walk.one(ARROW)), "the tree has no page for a folder"


# OK on a tile

FOLDER, STEP = "ListItem.Property(folder)", "ListItem.Property(turn)"
OPEN = "NotifyAll(script.lexmedia,folder_ok)"


def empty(*names):
    return tuple(f"String.IsEmpty({name})" for name in names)


@pytest.mark.parametrize("facts, ours", [(empty(STEP), True), (empty(FOLDER), True), (empty(FOLDER, STEP), False)])
@pytest.mark.parametrize("held", [TAB, {}])
def test_ok_opens_a_folder_and_a_page_and_a_title_as_ever(opened, facts, ours, held):
    walk = opened(held, *facts)
    due = walk.due([(way.get("condition"), way.text) for way in walk.one("50").findall("onclick")])
    calls = [one for one in due if one.startswith("NotifyAll")]
    assert len(calls) == 1 and (calls[0] == OPEN) == ours
    assert ours or calls[0].split(BETWEEN_FILLED)[1:] == ["$ESCINFO[ListItem.DBTYPE]", "$ESCINFO[ListItem.DBID]", "$ESCVAR[LM_LibraryCardAction]", "$ESCVAR[LM_PageName])"]
    held_key = opened({**held, "lm.hold": "1"}, *facts)
    assert not [one for one in held_key.due([(way.get("condition"), way.text) for way in held_key.one("50").findall("onclick")]) if one.startswith("NotifyAll")], "a held key"


# the card of a folder

CARDS = [(density, rail, "") for density in range(1, 6) for rail in (0, 1)] + [(5, 1, "_lettered")]


@pytest.fixture(scope="module")
def cards(skin_built):
    """{(density, rail, suffix, look): the layout with the quarters in place}"""
    found = includes_of(skin_built)

    def brought(layout):
        parent, use = next((parent, child) for parent in layout.iter() for child in parent if (child.text or "").startswith("LM_FolderTile"))
        place = list(parent).index(use)
        parent[place:place + 1] = found[use.text].findall("control")
        return layout
    return {(density, rail, end, look): brought(deepcopy(found[f"LM_GridLayout_{density}_{rail}{end}"].find(look)))
            for density, rail, end in CARDS for look in ("itemlayout", "focusedlayout")}


def folder_group(layout):
    group, = (one for one in layout.iter("control") if one.findtext("visible") == f"!String.IsEmpty({FOLDER})")
    return group


def box(one):
    return tuple(number_of(one, side) for side in ("left", "top", "width", "height"))


@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
@pytest.mark.parametrize("density, rail, end", CARDS)
def test_a_folder_is_a_card_with_four_quarters(cards, skin_built, density, rail, end, look):
    group = folder_group(cards[density, rail, end, look])
    fill, *quarters = group.findall("control")
    width, height = library.grid_card(density, rail, bool(end))
    assert box(fill) == pytest.approx((0, 0, width, height), abs=0.4) and "surfaceHigh]" in fill.find("texture").get("colordiffuse")
    assert len(quarters) == 4 and {one.get("type") for one in quarters} == {"group"}
    side, tall = (width - 18) / 2, (height - 18) / 2
    for number, quarter in enumerate(quarters):
        plain, icon, picture = quarter.findall("control")
        assert (number_of(quarter, "left"), number_of(quarter, "top")) == pytest.approx((6 + number % 2 * (side + 6), 6 + number // 2 * (tall + 6)), abs=0.4)
        assert box(plain) == pytest.approx((0, 0, side, tall), abs=0.4) and box(picture) == pytest.approx((0, 0, side, tall), abs=0.4)
        assert "surfaceHighest" in plain.find("texture").get("colordiffuse")
        assert plain.findtext("texture") == picture.find("texture").get("diffuse") and (skin_built / "media" / plain.findtext("texture")).exists()
        assert picture.findtext("aspectratio") == "scale" and picture.find("texture").get("background") == "true"
        left, top, wide, high = box(icon)
        assert wide == high == pytest.approx(min(side, tall) / 3, abs=0.4)
        assert (left + wide / 2, top + high / 2) == pytest.approx((side / 2, tall / 2), abs=0.4) and "textMuted" in icon.find("texture").get("colordiffuse")


@pytest.mark.parametrize("held, looks", [("movie", (True, False)), ("tvshow", (True, False)), ("folder", (True, False)), ("", (False, False)), ("image://a.jpg/", (False, True))])
def test_a_quarter_shows_a_picture_or_the_icon_of_its_kind_or_nothing(cards, skin_built, held, looks):
    for number, quarter in enumerate(folder_group(cards[1, 0, "", "itemlayout"]).findall("control")[1:], 1):
        info = f"ListItem.Property(q{number})"
        facts = ("true", *((f"String.IsEmpty({info})",) if not held else (f"String.IsEqual({info},{held})",)))
        plain, icon, picture = quarter.findall("control")
        assert plain.find("visible") is None and (holds(icon.findtext("visible"), *facts), holds(picture.findtext("visible"), *facts)) == looks
        assert picture.findtext("texture") == f"$INFO[{info}]"
        assert icon.findtext("texture") == f"$INFO[{info},lexmedia/quarter_,.png]"
        assert not looks[0] or (skin_built / f"media/lexmedia/quarter_{held}.png").exists()


@pytest.mark.parametrize("density, rail, end", CARDS)
def test_other_cards_ask_for_a_folder_once(cards, density, rail, end):
    """The layouts serve the films of every page. Kodi has room for 2499 variables, and every window counts its own: the quarters need none."""
    for look in ("itemlayout", "focusedlayout"):
        layout = cards[density, rail, end, look]
        assert "".join(ET.tostring(layout, encoding="unicode")).count(FOLDER) == 1
        used = set(re.findall(r"\$VAR\[(\w+)", ET.tostring(folder_group(layout), encoding="unicode")))
        assert all(name.startswith("LM_Profile_") for name in used)


@pytest.mark.parametrize("density, rail, end", CARDS)
def test_the_quarters_follow_the_card_and_lie_under_its_ring_and_its_title(cards, density, rail, end):
    layout = cards[density, rail, end, "focusedlayout"]
    group = folder_group(layout)
    parents = {child: parent for parent in layout.iter() for child in parent}
    art = parents[group]
    zoomed = parents[art]
    assert {one.text for one in zoomed.findall("animation")} >= {"Focus", "Unfocus", "Conditional"}, "the spacing of the grid and the growth are of the group around"
    after = list(art)[list(art).index(group) + 1:]
    assert [one for one in after if "ring_card" in (one.findtext("texture") or "")]
    assert "$VAR[LM_LibraryPoster]" in [one.findtext("texture") for one in list(art)[:list(art).index(group)]]
    whole = [one for one in layout if one is not zoomed and one.tag in ("control", "include")]
    assert any(one.get("content") == "LM_FullCardText" for one in whole), "the title over the foot of a full card"


# the page of a folder

def test_a_folder_has_a_header_of_its_own(opened):
    walk = opened(INSIDE, FILLED)
    assert not shown_buttons(walk, "301", "302", TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS)
    name, = (one for one in walk.root.iter("control") if one.findtext("font") == "lm_page_name" and walk.shown(one))
    assert walk.value(name.findtext("label")) == "Films"
    walk.point(ARROW)
    row = [walk.at]
    while walk.key("onright").at != row[-1]:
        row.append(walk.at)
    assert row == [ARROW, FOLDER_PLAY, FOLDER_SHUFFLE, FOLDER_REFRESH, FOLDER_DOTS, PILL] and not walk.refused
    clicks = {number: opened(INSIDE, FILLED).click(number) for number in row[:-1]}
    assert clicks[ARROW].done == [UP]
    assert clicks[FOLDER_PLAY].done == ["NotifyAll(script.lexmedia,folder_play|ordered)"] and clicks[FOLDER_SHUFFLE].done == ["NotifyAll(script.lexmedia,folder_play|shuffled)"]
    assert clicks[FOLDER_REFRESH].done == ["NotifyAll(script.lexmedia,library_refresh)"]
    assert clicks[FOLDER_DOTS].properties["lm.sheet"] == "more" and clicks[FOLDER_DOTS].done == ["ActivateWindow(1142)"]


def test_the_first_level_has_no_arrow_and_one_header(opened):
    for held, arrow in ((TAB, False), (INSIDE, True)):
        walk = opened(held, FILLED)
        assert walk.shown(walk.one(ARROW)) is arrow
        assert [len([one for one in walk.numbered[number] if walk.shown(one)]) for number in (PILL, "5291")] == [1, 1]


# the ways of the focus

@pytest.mark.parametrize("held, head", [(TAB, "302"), (INSIDE, ARROW)])
def test_the_ways_between_the_tiles_and_the_header(opened, held, head):
    walk = opened(held, FILLED, TOP).point("50")
    assert walk.key("onup").at == head and seen(walk)
    assert walk.key("ondown").at == "50" and seen(walk)
    assert opened(held, FILLED).point("50").key("onleft").at.startswith("90")
    assert opened(held, FILLED).point("50").key("onright").at == "50"
    buttons = (TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL) if held is TAB else (FOLDER_PLAY, FOLDER_SHUFFLE, FOLDER_REFRESH, FOLDER_DOTS, PILL)
    for number in (head, *buttons):
        assert opened(held, FILLED).point(number).key("ondown").at == "50"


@pytest.mark.parametrize("held", [TAB, INSIDE])
def test_the_tiles_and_the_bar(opened, held):
    walk = opened(held, FILLED, BAR).point("50").key("ondown")
    assert walk.at == "8000" and walk.properties["lm.before.bar"] == "50"


def test_the_ways_between_the_tree_and_the_header(opened):
    walk = opened(TAB, TREE, ROWS, FIRST_ROW).point("55")
    assert walk.key("onup").at == "302" and seen(walk)
    for number in ("302", TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL):
        assert opened(TAB, TREE, ROWS).point(number).key("ondown").at == "55"


@pytest.mark.parametrize("facts", [(), (TREE,)])
def test_with_no_folders_the_focus_stays_in_the_header_or_finds_the_bar(opened, facts):
    held = {**TAB, "lm.tree.count": "0"}
    assert opened(held, *facts).point("302").key("ondown").at == "302"
    walk = opened(held, *facts, BAR).point(TREE_BUTTON).key("ondown")
    assert walk.at == "8000" and walk.properties["lm.before.bar"] == TREE_BUTTON


def test_down_waits_for_tiles_that_are_read(opened):
    assert opened(TAB, LOADS, BAR).point("302").key("ondown").at == "50"


# Back

@pytest.mark.parametrize("held, facts, number, at, done", [
    (INSIDE, (), "50", ARROW, []), (INSIDE, (TOP,), "50", "50", [UP]), (INSIDE, (NO_JUMPS,), "50", "50", [UP]), (INSIDE, (), ARROW, "50", [UP]),
    (INSIDE, (), FOLDER_PLAY, "50", [UP]), (INSIDE, (), PILL, "50", [UP]), (TAB, (), "50", "302", [])])
def test_back_inside_a_folder(opened, held, facts, number, at, done):
    """The step of Back shows nothing, and the helper gives the focus on only from the tiles or the header, so it waits among the tiles."""
    walk = opened(held, FILLED, *facts).point(number).key("onback")
    assert (walk.at, walk.done) == (at, done) and not walk.refused


def test_the_arrow_goes_one_folder_up_at_once(opened):
    walk = opened(INSIDE, FILLED).click(ARROW)
    assert (walk.at, walk.done) == ("50", [UP])


def test_back_from_a_folder_with_nothing_in_it(opened):
    for walk in (opened(INSIDE).click(ARROW), opened(INSIDE).point(FOLDER_PLAY).key("onback")):
        assert (walk.at, walk.done, walk.refused) == (ARROW, [UP], [])


@pytest.mark.parametrize("held, facts, number", [(TAB, (TOP,), "50"), (TAB, (), "302"), (TAB, (), TREE_BUTTON), (TAB, (TREE, FIRST_ROW), "55"), ({**INSIDE}, (TREE,), "302")])
def test_back_on_the_first_level_leads_to_the_menu(opened, held, facts, number):
    walk = opened(held, FILLED, ROWS, *facts).point(number).key("onback")
    assert walk.at.startswith("90") and UP not in walk.done


def test_back_from_the_menu_beside_a_folder_leaves_and_does_not_climb(opened):
    walk = opened(INSIDE, FILLED, TOP).point("50").key("onleft")
    assert walk.properties["lm.menu"] == "open"
    assert walk.key("onback").done == ["ActivateWindow(Home)"]


def test_back_from_the_bar_returns_to_the_tile(opened):
    walk = opened(INSIDE, FILLED, BAR).point("50").key("ondown")
    walk.properties["lm.bar.in"] = "1"
    assert walk.key("onback").at == "50" and UP not in walk.done


# a focus whose header has gone

def moved(walk, timers):
    """The library after Kodi has drawn what is new and the timer has looked."""
    timer = timers("lm_library_stray")
    walk.look()
    if walk.holds(timer.findtext("start")):
        walk.run(actions(timer, "onstart"))
    assert walk.look() and walk.holds(timer.findtext("stop")) and not walk.holds(timer.findtext("start"))
    return walk


@pytest.mark.parametrize("number", ["301", "302", TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS])
def test_the_focus_goes_from_the_chips_to_the_arrow_when_a_folder_opens(opened, timers, number):
    walk = opened(TAB, FILLED).point(number)
    walk.properties |= INSIDE
    assert moved(walk, timers).at == ARROW and seen(walk) and not walk.refused


@pytest.mark.parametrize("number", [ARROW, FOLDER_PLAY, FOLDER_SHUFFLE, FOLDER_REFRESH, FOLDER_DOTS])
@pytest.mark.parametrize("facts, at", [((FILLED,), "50"), ((LOADS,), "50"), ((), "302")])
def test_the_focus_goes_from_the_arrow_to_the_tiles_on_the_first_level(opened, timers, number, facts, at):
    walk = opened(INSIDE, *facts).point(number)
    walk.properties.pop("lm.folder.at")
    assert moved(walk, timers).at == at and seen(walk) and not walk.refused


def test_the_focus_goes_to_the_chips_when_the_tab_has_changed(opened, timers):
    walk = opened(INSIDE, FILLED).point(ARROW)
    walk.properties["Skin.String(library_tab)"] = "genres"
    assert moved(walk, timers).at == "302" and seen(walk)


def test_nothing_moves_a_focus_that_is_seen_nor_one_under_a_sheet(opened, timers):
    start = timers("lm_library_stray").findtext("start")
    for held, number in ((TAB, "302"), (TAB, "50"), (INSIDE, ARROW), (INSIDE, "50"), ({}, "302"), (INSIDE, "8000"), (INSIDE, "9001")):
        assert not opened(held, FILLED, BAR).point(number).holds(start), (held, number)
    walk = opened(INSIDE, FILLED, "System.HasActiveModalDialog")
    walk.at = "302"
    assert not walk.holds(start)


@pytest.mark.parametrize("held, at", [(TAB, "302"), (INSIDE, ARROW)])
def test_the_library_opens_in_the_header_that_is_seen(opened, held, at):
    for left_on in ("", "50", PILL):
        walk = opened(held, FILLED)
        walk.focus(left_on or walk.root.findtext("defaultcontrol"))
        walk.run(actions(walk.root, "onload"))
        assert walk.at == at and seen(walk), left_on
    walk = opened({**held, "lm.return": "1"}, FILLED).point("50")
    walk.run(actions(walk.root, "onload"))
    assert walk.at == "50", "back from the page of a film"


def test_the_menu_beside_a_folder_leads_to_what_is_seen(opened):
    walk = opened(INSIDE, FILLED).point("9001")
    walk.focus("5000")
    assert walk.at == "50"


def test_the_tree_is_read_as_the_library_opens(opened):
    """By tab_sync alone: two threads would read the whole library, and the later one would close what was opened meanwhile."""
    for facts in ((TREE,), ()):
        walk = opened(TAB, *facts)
        asked = walk.due(actions(walk.root, "onload"))
        assert "NotifyAll(script.lexmedia,tab_sync)" in asked and "NotifyAll(script.lexmedia,tree|keep)" not in asked


# nothing there

def said(walk):
    return [one.findtext("label") for one in walk.root.iter("control") if one.get("type") == "label" and one.findtext("label") in ("$LOCALIZE[31226]", "$VAR[LM_EmptyText]") and walk.shown(one)]


@pytest.mark.parametrize("facts, held, words", [
    ((), {}, ["$LOCALIZE[31226]"]), ((LOADS,), {}, []), ((FILLED,), {}, []), ((TREE,), {"lm.tree.count": "0"}, ["$LOCALIZE[31226]"]), ((TREE,), {}, []), ((TREE,), {"lm.tree.count": "3"}, [])])
def test_no_folders_says_so_in_both_views(opened, facts, held, words):
    walk = opened({**TAB, **held}, *facts)
    assert said(walk) == words and not walk.shown(walk.one("992"))


def test_the_words_wait_as_those_of_an_empty_library_do(opened):
    walk = opened(TAB)
    text, = (one for one in walk.root.iter("control") if one.findtext("label") == "$LOCALIZE[31226]" and walk.shown(one))
    fade, = walk.parents[text].findall("animation")
    assert (fade.text, fade.get("effect"), fade.get("delay")) == ("Visible", "fade", "300")


def test_the_spinner_turns_while_the_first_tiles_are_read(opened):
    def turns(walk):
        return [one for one in walk.root.iter("control") if one.findtext("texture") == "lexmedia/spinner.png" and walk.shown(one) and number_of(one, "width") == 64]
    assert turns(opened(TAB, LOADS)) and not turns(opened(TAB, LOADS, FILLED)) and not turns(opened(TAB, LOADS, TREE))


# the tree

@pytest.fixture(scope="module")
def row(includes):
    return includes.find("include[@name='LM_TreeLayout']")


def tree_row(row, look, *facts):
    """(icons as (texture, box, place), names as (text, middle)) of a row of the tree at the first depth, as its parts are shown."""
    layout = row.find(f"definition/{look}")
    parents = {child: parent for parent in layout.iter() for child in parent}

    def shown(one):
        while one is not layout:
            if one.tag == "control" and not holds(one.findtext("visible") or "true", "true", "String.IsEqual(ListItem.Property(depth),0)", *facts):
                return False
            one = parents[one]
        return True

    def middle(one):
        y = number_of(one, "height") / 2
        while one is not layout:
            y, one = y + number_of(one, "top"), parents[one]
        return y
    parts = [one for one in layout.iter("control") if one.get("type") in ("image", "label") and shown(one)]
    icons = [(one.findtext("texture"), number_of(one, "width"), number_of(one, "left") + number_of(one, "width") / 2, middle(one)) for one in parts
             if one.findtext("texture") in ("$VAR[LM_PlaceholderVideo]", "lexmedia/icons/Folder.png")]
    names = [middle(one) for one in parts if one.findtext("label") == "$INFO[ListItem.Label]"]
    return icons, names


NO_ART, NOT_WIDE = "String.IsEmpty(ListItem.Art(thumb))", "String.IsEmpty(ListItem.Property(wide))"


@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
def test_a_folder_of_the_tree_has_the_icon_of_a_folder_and_its_name_in_the_middle(row, look):
    icons, names = tree_row(row, look, NO_ART, NOT_WIDE)
    assert icons == [("lexmedia/icons/Folder.png", 24, 84, 44)] and names == [44]
    icons, names = tree_row(row, look, NO_ART, NOT_WIDE, f"String.IsEmpty({FOLDER})")
    assert icons == [("$VAR[LM_PlaceholderVideo]", 16, 84, 44)] and names == [23], "a film as ever"


def test_the_round_buttons_of_the_tree_go_with_it(opened):
    assert not [number for number in range(5600, 5617) if (one := opened(TAB, FILLED).one(number)) is not None and opened(TAB, FILLED).shown(one)]
    walk = opened(TAB, TREE, ROWS)
    assert walk.shown(walk.one("5600")) and walk.shown(walk.one("5610"))
