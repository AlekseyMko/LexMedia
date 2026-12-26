"""The settings, Kodi's windows of settings, the add-on browser and the file manager have the header of all pages: the name, the arrow back below the first page, the pill."""
import re
import xml.etree.ElementTree as ET

import pytest
from builder.areas import settings as pages
from builder.areas.shared import ARROW, PILL
from builder.assemble import all_strings
from kodi_walk import Walk
from test_labels_fit import width
from test_page_header import box, control, name_label, stands_at

CATCHER = "5291"
OWN = {"Settings.xml": "hub"} | {f"Custom_{number}_LexMediaSettings{name}.xml": page for number, name, page in (
    (1160, "General", "general"), (1161, "Appearance", "appearance"), (1163, "Playback", "video_playback"), (1165, "Libraries", "manage_libraries"),
    (1166, "Keys", "keyboard_shortcuts"), (1167, "Advanced", "advanced"), (1170, "PlayerButtons", "player_buttons"))}
KODI, ADDONS, FILES = "SettingsCategory.xml", "AddonBrowser.xml", "FileManager.xml"
PLAIN = {"SettingsProfile.xml": "$LOCALIZE[10034]", "SettingsSystemInfo.xml": "$LOCALIZE[10007]", "EventLog.xml": "$LOCALIZE[14111]", "SkinSettings.xml": "LexMedia"}
INNER = [page for page in pages.tree() if page != "hub"]


@pytest.fixture(scope="module")
def built_settings(skin_built):
    return Walk(skin_built, "Settings.xml")


@pytest.fixture
def settings(built_settings):
    """The window of the settings with the focus on a row."""
    def opened(page, row=0, facts=(), **properties):
        walk, wanted = built_settings, pages.page_rows(page)[row]
        there = {f"lm.settings.{number}": one for number, one in enumerate(pages.trail(page), 1)}
        there |= {"lm.settings.at": str(pages.level_of(page)), "Skin.String(k_match_refresh_rate)": "1"}  # without this one the row that opens the delay is not there
        walk.properties, walk.facts, walk.done, walk.at, walk.last = there | properties, {"true", *facts}, [], "", {}
        walk.focus(wanted["control"])
        assert walk.at or wanted.get("visible") or wanted.get("enabled"), wanted["id"]
        return walk
    return opened


def in_language(text, code):
    return re.sub(r"\$LOCALIZE\[(31\d+)\]", lambda found: all_strings()[found[1]][code], text)


def headers(walk):
    """[(whether it has the arrow, its name)] of the headers on the screen."""
    pills = [one for one in walk.numbered[str(PILL)] if walk.shown(one)]
    names = [one.findtext("label") for one in walk.root.iter("control") if one.findtext("font") == "lm_page_name" and walk.shown(one)]
    assert len(pills) == len(names)
    return [(walk.one(ARROW) is not None and walk.shown(walk.one(ARROW)), name) for name in names]


# our own pages

@pytest.mark.parametrize("file", OWN)
def test_every_window_of_the_settings_has_both_headers_over_its_columns_and_below_the_menu(skin_built, file):
    walk = Walk(skin_built, file)
    order = list(walk.root.find("controls"))
    heads = [next(one for one in order if inside in [one, *one.iter("control")]) for inside in walk.root.iter("control") if inside.get("id") == CATCHER]
    menu = next(one for one in order if walk.one(9000) in list(one.iter("control")))
    columns = next(one for one in order if one.get("id") == "5000")
    assert len(heads) == 2 and all(order.index(columns) < order.index(head) < order.index(menu) for head in heads)
    assert not [one for one in heads for moved in one.iter("animation") if moved.get("effect") == "slide"], "the header stays while the columns glide"
    walk.focus(pages.page_rows("hub")[0]["control"])
    assert headers(walk) == [(False, pages.text_label(pages.page_title("hub")))]


def test_the_first_page_says_settings_at_88_and_has_no_arrow(settings):
    walk = settings("hub")
    (arrow, name), = headers(walk)
    assert not arrow and in_language(name, "en") == "Settings" and in_language(name, "ru") == "Настройки"
    label = name_label(walk.root, name)
    left, top, wide, high = box(label)
    assert (left, top, high) == (88, 8, 40) and left.expected + wide.expected == pytest.approx(1052, abs=1), "as wide as up to the right part"
    assert label.find("scroll") is None


@pytest.mark.parametrize("code", ["en", "ru"])
def test_every_page_below_has_the_arrow_and_its_own_name(settings, code):
    for page in INNER:
        for row in range(len(pages.page_rows(page))):
            walk = settings(page, row)
            assert headers(walk) == [(True, "$VAR[LM_SettingsTitle]")], page
            assert in_language(walk.variable("LM_SettingsTitle"), code) == pages.page_title(page)[code], page


def test_the_name_is_there_after_a_reload_before_a_row_has_the_focus(settings):
    for page in pages.reloading():
        walk = settings("hub")
        walk.properties = {"Skin.String(settings_page)": page}
        assert walk.variable("LM_SettingsTitle") == pages.text_label(pages.page_title(page)) and headers(walk)[0][0], page


def title_due(properties):
    """The name of the deepest level that is reached and names a page; nothing on the first page."""
    at, after = properties.get("lm.settings.at", ""), properties.get("Skin.String(settings_page)", "")
    reloaded = after if not at and after in pages.reloading() else ""
    for page in sorted(INNER, key=pages.level_of, reverse=True):
        level = pages.level_of(page)
        reached = at in [str(deeper) for deeper in range(level, 4)] or reloaded and pages.level_of(reloaded) >= level
        if reached and (properties.get(f"lm.settings.{level}") == page or reloaded and page in pages.trail(reloaded)):
            return pages.text_label(pages.page_title(page))
    return ""


def test_the_name_is_that_of_the_deepest_level_in_every_state(settings):
    walk = settings("hub")
    states = []
    for page in pages.tree():
        opened = {f"lm.settings.{level}": one for level, one in enumerate(pages.trail(page), 1)}
        for beside in ["", *{pages.beside(row) for row in pages.page_rows(page)}]:
            there = opened | ({f"lm.settings.{pages.level_of(page) + 1}": beside} if beside else {})
            states += [there | ({"lm.settings.at": at} if at else {}) for at in ("", "0", "1", "2", "3")]
    for page in pages.reloading():  # the reload has cleared Home; the window that opens again may have named its own page
        after = {"Skin.String(settings_page)": page}
        states += [after, after | {"lm.settings.1": pages.trail(page)[0]}]
        states += [after | {"lm.settings.at": str(level)} | {f"lm.settings.{number}": one for number, one in enumerate(pages.trail(other), 1)}
                   for other in pages.tree() for level in (pages.level_of(other),)]
    for state in states:
        walk.properties = state
        assert walk.variable("LM_SettingsTitle") == title_due(state), state


def test_the_columns_have_no_title_of_their_own(settings):
    walk = settings("appearance")
    columns = walk.one(5000)
    assert not [one for one in columns.iter("control") if one.findtext("font") in ("lm_section", "lm_page_name")]
    strips = [one for one in columns.iter("control") if one.findtext("texture") == "lexmedia/white.png" and one.findtext("height") == "87" and one.findtext("top") == "0"]
    assert len(strips) == len(pages.tree()), "it hides the rows that moved up"


def test_the_heading_of_the_right_column_stands_between_the_name_and_the_pill(settings):
    walk = settings("hub", next(at for at, row in enumerate(pages.page_rows("hub")) if row.get("opens") == "appearance"))
    heading, = (one for one in walk.one(5000).iter("control") if one.findtext("font") == "lm_set_head" and one.findtext("top") == "30" and walk.shown(one)
                and [group for group in walk.above(one)][0].findtext("left") == f"{594 * 1.5:g}")
    assert stands_at(walk.root, 5000)[0] + 88 + 594 + float(heading.findtext("left")) / 1.5 == 698
    for page in pages.tree():
        for beside in {row["opens"] for row in pages.page_rows(page) if row.get("opens") in pages.tree()}:
            title = pages.heading_of(pages.page_rows(beside)[0])
            for code in pages.languages.CODES if title else ():
                assert (88 if page == "hub" else 140) + width(pages.text_label(pages.page_title(page))[10:-1], code, "lm_page_name") < 698, (page, code)
                assert 698 + width(pages.text_label(title)[10:-1], code, "lm_set_head") < 1049, (beside, code)


@pytest.mark.parametrize("way", ["click", "onleft", "onback"])
def test_the_arrow_goes_to_the_row_that_opened_the_page(settings, way):
    for page in INNER:
        level, parent, opener = pages.tree()[page]
        walk = settings(page)
        walk.point(ARROW)
        assert walk.at == str(ARROW)
        walk.click() if way == "click" else walk.key(way)
        assert walk.at == str(opener) and walk.properties["lm.settings.at"] == str(level - 1), page
        assert headers(walk)[0][0] == (level > 1)


@pytest.mark.parametrize("way", ["click", "onleft", "onback"])
def test_the_arrow_puts_a_library_down_first(settings, way):
    walk = settings("library_order", 2, **{"lm.settings.lifted": "1342"})
    row = walk.at
    walk.point(ARROW)
    walk.click() if way == "click" else walk.key(way)
    assert walk.done == ["NotifyAll(script.lexmedia,put_down)"] and walk.at == row


def test_the_arrow_goes_up_again_and_again_while_the_pointer_stays_on_it(settings):
    walk = settings("pick_grid_spacing")
    walk.click(ARROW)
    assert walk.at == str(pages.above("pick_grid_spacing"))
    walk.click(ARROW)
    assert walk.at == str(pages.above("appearance")) and headers(walk)[0][0] is False


def test_down_from_the_arrow_leads_to_the_row_that_had_the_focus(settings):
    for page in INNER:
        rows = pages.page_rows(page)
        walk = settings(page, len(rows) - 1)
        last = walk.at
        if last:
            walk.point(ARROW)
            assert walk.key("ondown").at == last, page
            walk.point(ARROW)
            assert walk.key("onup").at == str(ARROW) and walk.key("onright").at == str(PILL)


def test_up_from_the_first_row_leads_to_the_arrow_below_the_first_page(settings):
    for page in pages.tree():
        walk = settings(page)
        first = walk.at
        if page == "hub":
            assert walk.key("onup").at == str(pages.PROFILE) and walk.key("onup").at == str(PILL)
        elif first:
            assert walk.key("onup").at == str(ARROW), page
            assert walk.key("ondown").at == first
    lifted = settings("library_order", **{"lm.settings.lifted": "1342"})
    assert lifted.key("onup").at == str(pages.first_control("library_order")), "a library that is up has nowhere to go"


def test_the_header_changes_neither_the_level_nor_the_row(settings):
    for page in pages.tree():
        walk = settings(page)
        kept = {name: value for name, value in walk.properties.items() if name.startswith("lm.settings.")}
        for number in (ARROW, CATCHER) if page != "hub" else (CATCHER,):
            walk.point(number)
            assert walk.at == str(number)
            assert {name: value for name, value in walk.properties.items() if name.startswith("lm.settings.")} == kept, page


@pytest.mark.parametrize("before", [(), ("menu",)])
def test_the_pointer_in_the_header_loses_nothing(settings, before):
    for page in pages.tree():
        level, _, opener = pages.tree()[page]
        for tag, wanted in (("ondown", None), ("onleft", opener), ("onback", opener)):
            walk = settings(page)
            row = walk.at
            if before:
                walk.focus("9002")
                walk.properties["lm.menu"] = "open"
            walk.point(CATCHER)
            assert "lm.menu" not in walk.properties, "the side menu is folded again"
            walk.key(tag)
            if tag == "ondown":
                assert walk.at == row, page
            elif page == "hub":
                assert walk.at.startswith("90"), "the side menu"
            else:
                assert walk.at == str(wanted), page
    walk = settings("hub", 2)
    row = walk.at
    for tag in ("onup", "onright"):
        walk.point(CATCHER)
        assert walk.key(tag).at == row, "as over the empty part of the page"


@pytest.mark.parametrize("page", ["hub", "appearance"])
@pytest.mark.parametrize("before", [CATCHER, None])
def test_the_player_bar_and_the_menu_give_the_focus_back_to_the_row(settings, page, before):
    walk = settings(page, 3, facts=("Player.HasAudio", "Player.HasMedia"))
    row = walk.at
    if page == "hub":
        walk.point(before)
        walk.focus("9000")
        assert walk.at.startswith("90") and walk.properties["lm.menu"] == "open"
        assert walk.key("onright").at == row, "from the side menu that a key has opened"
    for number, tag, where in (("9002", "onright" if page == "hub" else "ondown", "an entry of the side menu"), ("8000", "onup", "the player bar"), ("8004", "onup", "a button of the bar")):
        walk.point(before)
        walk.point(number)
        assert walk.key(tag).at == row, where


def test_a_window_of_the_settings_never_opens_on_the_header():
    """Kodi gives the focus back to where it was when the window closed."""
    for page in pages.WINDOWS:
        window = ET.fromstring(pages.page_window(page).split("?>", 1)[1])
        conditions = [one.get("condition") or "" for one in window.findall("onload") if one.text.startswith("SetFocus")]
        assert [one for one in conditions if f"Control.HasFocus({CATCHER})" in one and f"Control.HasFocus({ARROW})" in one], page


# the windows of Kodi

@pytest.fixture
def kodi(skin_built):
    """The settings of the player with three categories, the focus on one, and in the open one a heading and three settings, as Kodi makes them from its patterns."""
    def opened(through="1", facts=(), category=-200):
        row = lambda number, kind="button": ET.fromstring(f'<control type="{kind}" id="{number}"/>')
        pattern = Walk(skin_built, KODI).one(10)
        ways = [one for one in pattern if one.tag in ("onfocus", "onleft", "onback", "onclick")]
        categories = [row(-200), row(-199), row(-198)]
        for one in categories:
            one.extend(ways)
        properties = {"lm.settings.through": through} if through else {}
        walk = Walk(skin_built, KODI, properties, ("Window.IsActive(playersettings)", *facts), {3: categories, 5: [row(-180, "label"), row(-179), row(-178), row(-177)]})
        walk.focus(category)
        return walk
    return opened


def inside(walk):
    walk.click()
    assert walk.properties["lm.settings.inside"] == "1" and walk.at == "-179"
    return walk


def test_kodi_still_writes_the_name_of_the_page_where_it_looks_for_it(kodi):
    walk = kodi()
    label = walk.one(2)
    assert label.get("type") == "label" and label.findtext("visible") == "false", "Kodi writes into a hidden label too"
    assert not [one for one in walk.root.iter("control") if one.findtext("font") == "lm_section"], "no title moves with the columns"


def test_the_header_of_kodis_settings_has_the_arrow_and_stays_while_the_columns_glide(kodi):
    walk = kodi()
    assert headers(walk) == [(True, "$VAR[LM_KodiSettingsTitle]")]
    for one in (walk.one(ARROW), walk.one(CATCHER), name_label(walk.root, "$VAR[LM_KodiSettingsTitle]")):
        around = [one, *walk.above(one)]
        assert "5000" not in [group.get("id") for group in around]
        assert not [moved for group in around for moved in group.findall("animation") if moved.get("effect") in ("slide", "fade") or moved.text in ("WindowOpen", "WindowClose")
                    if moved.get("condition") is None or "lm.settings" in moved.get("condition")]
    assert len([one for one in walk.root.iter("control") if one.get("id") == CATCHER]) == 1, "the copy of Advanced has none"


def test_the_name_is_that_of_the_page_then_of_the_category_and_of_advanced_on_the_way_out(kodi):
    walk = kodi()
    said = lambda: walk.variable("LM_KodiSettingsTitle")
    page, category = "$INFO[Control.GetLabel(2)]", "$INFO[Window(home).Property(lm.settings.category)]"
    assert said() == page
    inside(walk)
    assert said() == category
    assert walk.holds("ControlGroup(3).HasFocus"), "Kodi counts the chosen category as focused as well"
    for number in (ARROW, CATCHER, None):
        walk.point(number)
        assert said() == category
    walk.properties["lm.settings.leaving"] = "1"
    assert said() == pages.text_label(pages.page_title("advanced"))


@pytest.mark.parametrize("over_nothing", [False, True])
@pytest.mark.parametrize("category", ["-200", "-199"])
@pytest.mark.parametrize("way", ["click", "onleft", "onback"])
def test_the_arrow_goes_from_the_settings_to_the_categories_and_then_out_with_the_glide(kodi, way, category, over_nothing):
    walk = inside(kodi(category=category))

    def go():
        if over_nothing:
            walk.point()
        walk.point(ARROW)
        walk.click() if way == "click" else walk.key(way)
    go()
    assert walk.at == walk.chosen == category and "lm.settings.inside" not in walk.properties and not walk.done
    go()
    assert walk.at == str(pages.LEAVE) and walk.properties["lm.settings.leaving"] == "1" and walk.chosen == category
    assert walk.done == ["NotifyAll(script.lexmedia,leave_kodi)"] and walk.properties["lm.kodi.at.playersettings"] == category


def test_the_arrow_leaves_from_the_category_that_the_pointer_has_chosen(kodi):
    walk = kodi()
    walk.point("-199")
    walk.point()
    walk.click(ARROW)
    assert walk.chosen == "-199" == walk.properties["lm.kodi.at.playersettings"], "Kodi builds the settings of a category anew as soon as it has the focus"


def test_the_pointer_over_nothing_leaves_the_columns_where_they_are(kodi):
    walk = inside(kodi(category="-199"))
    shifts = [one.get("condition") for one in walk.root.iter("animation") if one.get("effect") == "slide" and one.get("end") == f"{-594 * 1.5:g},0"]
    moved = lambda: [walk.holds(condition) for condition in shifts]
    before = moved()
    assert any(before)
    walk.point("-178")
    for _ in range(2):
        walk.point()
        assert moved() == before and walk.properties["lm.settings.inside"] == "1"
        walk.point(ARROW)
        assert moved() == before
    walk.click()
    assert not any(moved()) and walk.at == "-199", "one click goes back"


@pytest.mark.parametrize("tag", ["ondown", "onup", "onright", "click"])
def test_a_key_after_the_pointer_was_over_nothing_goes_on_in_the_same_category(kodi, tag):
    walk = kodi()
    walk.point("-199")
    walk.point()
    walk.click() if tag == "click" else walk.key(tag)
    assert walk.at == "-199"
    walk = inside(walk)
    walk.point("-178")
    walk.point()
    walk.click() if tag == "click" else walk.key(tag)
    assert walk.at == "-179" and walk.properties["lm.settings.inside"] == "1", "Kodi has forgotten the setting by then, so it is the first one"


@pytest.mark.parametrize("tag", ["onleft", "onback"])
def test_left_and_back_over_nothing_go_one_step_up(kodi, tag):
    walk = inside(kodi(category="-199"))
    walk.point()
    assert walk.key(tag).at == "-199" and "lm.settings.inside" not in walk.properties
    walk.point()
    assert walk.key(tag).at == str(pages.LEAVE)


@pytest.mark.parametrize("tag", ["onleft", "onback"])
def test_left_and_back_on_a_setting_go_to_its_category_after_the_pointer_was_over_nothing(kodi, tag):
    walk = inside(kodi(category="-199"))
    walk.point()
    walk.point("-178")
    assert walk.key(tag).at == "-199" and "lm.settings.inside" not in walk.properties and not walk.done


def test_down_from_the_arrow_leads_to_the_setting_that_had_the_focus(kodi):
    walk = inside(kodi(category="-199"))
    walk.point("-177")
    walk.point(ARROW)
    assert walk.key("ondown").at == "-177"
    walk.point("-179")
    walk.key("onup")
    assert walk.at == str(ARROW) and walk.key("ondown").at == "-179"


def test_the_arrow_finds_the_category_of_a_page_that_opened_inside_it(kodi):
    """The helper opens the page of the languages at a setting, without a click on its category."""
    walk = kodi(category="-199")
    walk.properties["lm.settings.inside"] = "1"
    walk.focus("-179")
    walk.properties.pop("lm.kodi.category", None)
    walk.click(ARROW)
    assert walk.at == "-199"


@pytest.mark.parametrize("tag", ["onleft", "onback"])
def test_a_page_opened_on_a_setting_from_elsewhere_closes_in_two_steps(kodi, tag):
    """The menu of the clock does that. Kodi gives the focus to the category first and then to the setting, and closes the window for the page before it."""
    walk = kodi(category="-199", through="")
    walk.properties["lm.settings.inside"] = "1"
    walk.focus("-178")
    assert walk.at == "-178" and walk.holds(pages.KODI_INSIDE)
    assert walk.key(tag).at == "-199" and not walk.done
    assert walk.key(tag).done == ["closed"]


def test_another_level_of_the_settings_forgets_the_category(kodi):
    """Kodi makes the categories anew then, with other numbers."""
    walk = kodi(category="-198")
    walk.point("20")
    assert walk.properties["lm.kodi.category"] == "-198"
    walk.click()
    assert not walk.properties.get("lm.kodi.category")
    assert "ClearProperty(lm.kodi.category,home)" in {one.text for one in walk.root.findall("onunload")}, "nor does the next page begin with it"


def test_what_takes_the_pointer_behind_a_page_of_kodi_is_not_that_of_our_own_pages(kodi):
    """Control.IsVisible(5001) says that a page of ours is open."""
    walk = inside(kodi())
    walk.point()
    assert walk.at == str(pages.KODI_CATCHER) and walk.one(5001) is None and not walk.holds("$EXP[lm_menu_blocked]")
    first = walk.root.find("controls").find("control")
    assert first.get("id") == walk.at, "it lies behind everything"


@pytest.mark.parametrize("way", ["click", "onleft", "onback"])
def test_the_arrow_closes_a_window_that_does_not_glide(kodi, way):
    walk = kodi(through="")
    walk.click(ARROW) if way == "click" else (walk.point(ARROW), walk.key(way))
    assert walk.done == ["closed"]


def test_the_remote_reaches_the_arrow_of_kodis_settings_and_comes_back(kodi):
    walk = kodi()
    assert walk.key("onup").at == str(ARROW)
    assert walk.key("ondown").at == "-200"
    inside(walk)
    assert walk.key("onup").at == str(ARROW) and walk.properties["lm.settings.inside"] == "1"
    assert walk.key("ondown").at == "-179"
    walk.point(CATCHER)
    assert walk.key("ondown").at == "-179"
    walk.point(CATCHER)
    assert walk.key("onleft").at == "-200"


def test_up_from_a_category_forgets_settings_that_are_no_longer_open(kodi):
    """Otherwise the columns would glide into them as soon as the arrow has the focus."""
    walk = kodi()
    walk.properties["lm.settings.inside"] = "1"
    walk.key("onup")
    assert walk.at == str(ARROW) and "lm.settings.inside" not in walk.properties


def test_kodis_settings_do_not_open_on_the_header(skin_built):
    walk = Walk(skin_built, KODI, {"lm.settings.inside": "1"})
    opening = [(one.get("condition"), one.text) for one in walk.root.findall("onload")]
    for walk.at in (CATCHER, str(ARROW), "9602"):
        assert [text for when, text in opening if walk.holds(when)] == ["SetFocus($VAR[LM_KodiSettingsBelow])"]
    walk.at = "20"
    assert [text for when, text in opening if walk.holds(when)] == [], "the helper opens the window inside a category, and Kodi gives the setting the focus after this"
    assert walk.variable("LM_KodiSettingsBelow") == "5"
    walk.properties.clear()
    assert walk.variable("LM_KodiSettingsBelow") == "3"


# the others

@pytest.mark.parametrize("file", [*PLAIN, ADDONS, FILES, KODI])
def test_the_header_stands_where_it_stands_on_every_page(skin_built, file):
    walk = Walk(skin_built, file)
    assert stands_at(walk.root, ARROW) == (88, 8) and box(control(walk.root, CATCHER)) == (72, 0, 1208, 56)
    order = [one.get("id") for one in walk.root.iter("control")]
    content = [number for number in ("9500", "50", "2", "3", "5", "20", "21") if number in order]
    assert order.index(CATCHER) > max(order.index(number) for number in content) and order.index(CATCHER) < order.index(str(ARROW)) < order.index("9000")
    row = walk.parents[control(walk.root, PILL)]
    assert float(row.findtext("left")) + float(row.findtext("width")) == 1232 * 1.5 and row.findtext("align") == "right"
    assert not [one for one in walk.root.iter("control") if one.findtext("font") == "lm_section"]


@pytest.mark.parametrize("file, name", PLAIN.items())
def test_the_windows_beside_the_settings_say_their_name(skin_built, file, name):
    assert headers(Walk(skin_built, file)) == [(True, name)]


FIRST = [("SettingsProfile.xml", "9500"), ("SettingsProfile.xml", "2"), ("SettingsSystemInfo.xml", "95"), ("EventLog.xml", "50"), ("EventLog.xml", "4"), ("SkinSettings.xml", "10"),
         (ADDONS, "7")]


@pytest.mark.parametrize("file, first", FIRST)
def test_up_from_the_first_control_leads_to_the_arrow_and_down_from_it_back(skin_built, file, first):
    walk = Walk(skin_built, file, facts=("Container(9500).Hasfocus(2)", "Control.IsEnabled(7)", "Control.IsEnabled(8)"))
    walk.focus(first)
    assert walk.at == first and walk.key("onup").at == str(ARROW)
    assert walk.key("ondown").at == first


@pytest.mark.parametrize("file", [*PLAIN, ADDONS])
@pytest.mark.parametrize("way", ["click", "onleft", "onback"])
def test_the_arrow_does_what_back_does(skin_built, file, way):
    walk = Walk(skin_built, file)
    walk.focus(walk.root.findtext("defaultcontrol"))
    walk.point(ARROW)
    walk.click() if way == "click" else walk.key(way)
    assert walk.done == ["closed"], "Kodi itself goes to the folder above first"


def test_the_add_on_browser_is_named_after_its_folder(skin_built):
    walk = Walk(skin_built, ADDONS)
    assert headers(walk) == [(True, "$VAR[LM_AddonsTitle]")]
    said = lambda *facts: (walk.facts.clear(), walk.facts.update({"true", *facts}), walk.variable("LM_AddonsTitle"))[-1]
    assert said("String.IsEqual(Container.FolderPath,addons://)") == "$LOCALIZE[24001]" == said("String.IsEmpty(Container.FolderName)")
    assert said() == "$INFO[Container.FolderName]"
    filters = control(walk.root, 9500)
    assert float(filters.findtext("top")) / 1.5 == 68


def test_the_header_leaves_with_the_window_below_a_page_about_an_add_on(skin_built):
    for file in (ADDONS, FILES):
        walk = Walk(skin_built, file)
        around = [one for one in walk.above(walk.one(ARROW)) if one.findall("animation")]
        assert [one for group in around for one in group.findall("animation") if "movieinformation" in (one.get("condition") or "") or "lm_covered" in (one.get("condition") or "")]


@pytest.mark.parametrize("side", ["20", "21"])
@pytest.mark.parametrize("way", ["click", "onback"])
def test_the_arrow_of_the_file_manager_goes_up_in_the_list_that_had_the_focus(skin_built, side, way):
    """Kodi looks at the list with the focus. From any other control Back would close the window."""
    walk = Walk(skin_built, FILES)
    assert headers(walk) == [(True, "$LOCALIZE[7]")]
    walk.focus(side)
    assert walk.key("onup").at == str(ARROW)
    assert walk.key("ondown").at == side
    walk.point(ARROW)
    walk.click() if way == "click" else walk.key(way)
    assert walk.at == side and walk.done == ["closed"]


def test_left_of_the_arrow_of_the_file_manager_is_the_side_menu(skin_built):
    walk = Walk(skin_built, FILES)
    walk.focus("21")
    walk.point(ARROW)
    assert walk.key("onleft").at.startswith("90")


def test_nothing_uses_the_old_title(skin_built):
    assert not [file.name for file in (skin_built / "xml").glob("*.xml") if "LM_PageTitle" in file.read_text()]


@pytest.mark.parametrize("file, steps", [("Settings.xml", ("5002", "5003")), (KODI, ("9601",)), (FILES, ("5003",))])
def test_the_pointer_cannot_take_a_step_in_the_corner_of_the_screen(skin_built, file, steps):
    root = Walk(skin_built, file).root
    for step in steps:
        assert stands_at(root, step)[0] + 1 < 0, step


@pytest.mark.parametrize("file", [*OWN, *PLAIN, KODI, ADDONS, FILES])
def test_no_key_leaves_the_focus_on_a_button_nobody_can_see(skin_built, file):
    """The catcher and the steps show nothing. Down always leads to something that can be seen."""
    walk = Walk(skin_built, file, {"lm.settings.row": "5101", "lm.manager.list": "20"}, ("Container(9500).Hasfocus(1)", "Control.IsEnabled(7)"),
                {3: [ET.fromstring('<control type="button" id="-200"/>')]} if file == KODI else {})
    walk.point(CATCHER)
    walk.key("ondown")
    assert walk.at and walk.at not in (CATCHER, "5001", "5002", "5003", "9601", "9602")
