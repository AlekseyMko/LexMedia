"""The pages one goes into have the header of all pages: the arrow back, the name of the page, its buttons, the weather and the time."""
import itertools
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from builder.assemble import names
from builder.template import SCALE, fill
from test_kodi_skin_appearance import TITLE
from test_kodi_skin_appearance import width as width_of_text
from test_home_focus_after_menu import value
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds

SHARED = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/shared/includes.xml"
PAGE, EDITOR = "Custom_1141_LexMediaPage.xml", "Custom_1144_LexMediaEdit.xml"
PLACE = ("left", "top", "width", "height")


def prop(name, value=None):
    held = f"Window(home).Property(lm.{name})"
    return f"String.IsEmpty({held})" if value is None else f"String.IsEqual({held},{value})"


FILM, SHOW, EPISODE = (prop("p.kind", kind) for kind in ("movie", "tvshow", "episode"))
PERSON, SET = prop("p.kind", "person"), prop("p.kind", "set")
READ, AT_HERO, IN_ROWS = prop("p.failed"), prop("row", "title"), prop("row", "cast")


@pytest.fixture(scope="module")
def page(skin_built):
    return window(skin_built, PAGE)


@pytest.fixture(scope="module")
def editor(skin_built):
    return window(skin_built, EDITOR)


def control(root, number):
    found, = (one for one in root.iter("control") if one.get("id") == str(number))
    return found


def number_of(control, side):
    return float(control.findtext(side) or 0) / SCALE


def box(control):
    return tuple(pytest.approx(number_of(control, side), abs=0.01) for side in PLACE)


def ways(control, tag, *true):
    return [way.text for way in control.findall(tag) if way.text != "noop" and holds(way.get("condition") or "true", "true", *true)]


def stands_at(root, number):
    """Where a control is drawn, with the places of the groups it stands in."""
    parents = {child: parent for parent in root.iter() for child in parent}
    one, x, y = control(root, number), 0, 0
    while one is not None:
        x, y = x + number_of(one, "left"), y + number_of(one, "top")
        one = parents.get(one)
    return x, y


def name_label(root, text):
    found, = (one for one in root.iter("control") if one.get("type") == "label" and one.findtext("label") == text and one.findtext("font") == "lm_page_name")
    return found


NAME = "$INFO[Window(home).Property(lm.p.name)]"


@pytest.mark.parametrize("file, text, buttons, room", [(PAGE, NAME, 0, 912), (EDITOR, "$LOCALIZE[31287]", 1, 848)])
def test_the_name_stands_beside_the_arrow_and_ends_before_the_right_part(skin_built, file, text, buttons, room):
    root = window(skin_built, file)
    assert stands_at(root, 9980) == (88, 8)
    arrow = control(root, 9980)
    assert (number_of(arrow, "width"), number_of(arrow, "height")) == (40, 40)
    label = name_label(root, text)
    left, top, width, height = (number_of(label, side) for side in PLACE)
    assert (left, top, height, label.findtext("aligny")) == (140, 8, 40, "center")
    assert width == pytest.approx(room, abs=1)
    assert left + width + 16 <= 1232 - buttons * 48 - width_of_text("188°   88:88 PM", TITLE) - 60
    assert label.find("scroll") is None and label.findtext("textcolor") == "$VAR[LM_Profile_text]", "a name too long is cut, it does not move"


def test_the_name_is_drawn_in_28_and_bold(skin_built):
    font = next(one for one in ET.parse(skin_built / "xml/Font.xml").iter("font") if one.findtext("name") == "lm_page_name")
    assert font.findtext("size") == f"{28 * SCALE:g}" and "Bold" in font.findtext("filename")


def test_the_arrow_is_a_round_button_like_the_others(page):
    texture = control(page, 9980)
    assert texture.findtext("texturefocus") == texture.findtext("texturenofocus") == "lexmedia/circle.png"
    assert texture.find("texturefocus").get("colordiffuse") == "$VAR[LM_FocusFill]"
    icons = {one.text for one in page.iter("texture") if one.text and "ArrowBack" in one.text}
    assert icons == {"lexmedia/icons/ArrowBack.png"}


@pytest.mark.parametrize("file", [PAGE, EDITOR])
def test_the_arrow_goes_back_and_to_the_menu(skin_built, file):
    arrow = control(window(skin_built, file), 9980)
    assert ways(arrow, "onclick")[-1] == "SetFocus(9990)"
    assert ways(arrow, "onleft") == ["9000"] and ways(arrow, "onup") == []
    assert "ClearProperty(lm.menu,home)" in ways(arrow, "onfocus")


def test_right_of_the_arrow_is_the_first_button_or_the_pill(page, editor):
    assert ways(control(page, 9980), "onright") == ["5290"]
    assert ways(control(editor, 9980), "onright") == ["1401"]
    assert ways(control(editor, 1401), "onleft") == ["9980"] and ways(control(editor, 1401), "onright") == ["5290"]


@pytest.mark.parametrize("facts, row", [((FILM,), "title"), ((SHOW,), "title"), ((EPISODE,), "title"), ((PERSON,), "header"), ((SET,), "header")])
def test_the_arrow_brings_the_hero_back(skin_built, page, facts, row):
    """Back asks lm.row where the viewer stands: from an episode or a film of a collection it would go to the first one, so the click says it too."""
    top = "SetProperty(lm.row,$VAR[LM_PageTop],home)"
    assert value(skin_built, "Library", "LM_PageTop", *facts) == row
    assert [way for way in ways(control(page, 9980), "onfocus") if "lm.row" in way] == ["SetProperty(lm.row,$VAR[LM_ArrowRow],home)"]
    assert value(skin_built, "Library", "LM_ArrowRow", *facts) == row
    assert ways(control(page, 9980), "onclick") == [top, "SetFocus(9990)"]


def test_the_pointer_over_the_arrow_moves_nothing(skin_built):
    assert value(skin_built, "Library", "LM_ArrowRow", FILM, "Window.IsVisible(99)") == "$INFO[Window(home).Property(lm.row)]"


def test_down_from_a_page_that_failed_reaches_the_arrow(page):
    """Its focus waits on a button that shows nothing."""
    waits = control(page, 9991)
    for way in ("onup", "ondown", "onright"):
        assert ways(waits, way) == ["9980"] and ways(waits, way, READ) == ["5000"]


@pytest.mark.parametrize("file, below, right", [(PAGE, "SetFocus($VAR[LM_Below_back])", "9980"), (EDITOR, "SetFocus($VAR[LM_Below_editor])", "1401")])
def test_the_empty_part_of_the_header_leads_to_the_arrow_and_the_first_button(skin_built, file, below, right):
    root = window(skin_built, file)
    catcher = control(root, 5291)
    assert box(catcher) == (72, 0, 1208, 56)
    assert (ways(catcher, "onleft"), ways(catcher, "onright"), ways(catcher, "ondown"), ways(catcher, "onup")) == (["9980"], [right], [below], [])
    assert ways(control(root, 9980), "ondown")[-1] == below


def test_a_click_on_the_empty_part_brings_the_hero_back_and_hovering_does_nothing(page, editor):
    catcher = control(page, 5291)
    for kind in (FILM, SHOW, EPISODE):
        assert ways(catcher, "onclick", kind, READ, IN_ROWS) == ["SetFocus(802)"]
        assert ways(catcher, "onclick", kind, READ, AT_HERO) == []
        assert ways(catcher, "onclick", kind, IN_ROWS) == [], "a page that failed has no hero"
    for kind in (PERSON, SET):
        assert ways(catcher, "onclick", kind, READ) == []
    assert not catcher.findall("onfocus") and not control(editor, 5291).findall("onfocus")
    assert ways(control(editor, 5291), "onclick") == []


def test_the_header_is_drawn_over_the_page_and_takes_the_pointer_first(page, editor):
    """Kodi gives the pointer to the control that was drawn last. The first focus of a group goes to its first control, so the header comes after the rows there too."""
    for root, content in ((page, ("810", "860", "880", "910", "920")), (editor, ("1400",))):
        order = [one.get("id") for one in root.iter("control")]
        for number in ("5291", "9980"):
            assert order.count(number) == 1 and order.index(number) > max(order.index(one) for one in content)
        assert order.index("5291") < order.index("9980")


@pytest.mark.parametrize("file, arrows", [(PAGE, 1), (EDITOR, 1), ("Custom_1140_LexMediaLibrary.xml", 1),("Custom_1143_LexMediaPlaylist.xml", 1), ("MyPlaylist.xml", 1), ("MyVideoNav.xml", 1), ("MyMusicNav.xml", 2)])
def test_there_is_one_way_back_in_a_window(skin_built, file, arrows):
    """The music window shows Files too, whose arrow goes another way: test_root_headers.py holds that the two are never there together."""
    root = window(skin_built, file)
    assert [one.get("id") for one in root.iter("control")].count("9980") == arrows


def test_everything_that_names_the_arrow_finds_it(skin_built, page):
    assert dict((way, own) for way, own, _ in names()["PAGE_WAYS"])["Above_title"] == 9980
    library = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()
    for name in ("LM_Below_back", "LM_Above_setplay", "LM_Above_title"):
        assert "9980" in [value.text for value in library.find(f"variable[@name='{name}']")], name
    assert ways(control(page, 910), "onup") == ["9980"]
    assert ways(control(page, 801), "onup") == ways(control(page, 901), "onup") == ["9980"]


# what is under the header

def shade(root):
    group, = (one for one in root.iter("control") if [image.findtext("texture") for image in one.findall("control[@type='image']")] == ["lexmedia/white.png", "lexmedia/fade_down.png"])
    solid, fade = group.findall("control[@type='image']")
    assert (box(solid)[1], box(solid)[3], box(fade)[1], box(fade)[3]) == (0, 48, 48, 24)
    return group.findtext("visible")


@pytest.mark.parametrize("kind", [FILM, SHOW, EPISODE])
def test_the_shade_comes_once_a_title_is_below_its_hero(page, kind):
    assert holds(shade(page), kind, READ, IN_ROWS)
    assert not holds(shade(page), kind, READ, AT_HERO)
    assert not holds(shade(page), kind, IN_ROWS), "a page that failed has nothing to scroll"


AS_LIST = ("Skin.HasSetting(library_list)", prop("from", "home"))


@pytest.mark.parametrize("kind, grid, group", [(PERSON, 910, 5910), (SET, 920, 5920)])
def test_the_shade_comes_exactly_when_a_person_or_a_collection_slides(page, kind, grid, group):
    """The photo and the poster begin in the fade, so it must not stand there while they do."""
    slides = [one.get("condition") for one in control(page, group).findall("animation") if one.get("effect") == "slide" and one.get("condition")]
    assert len(slides) == 1 + 5 + 5
    seen = set()
    for row, before, view, density in itertools.product(range(10), ((), (f"Container({grid}).HasPrevious",)), ((), AS_LIST), range(1, 6)):
        facts = (kind, READ, f"Container({grid}).Row({row})", f"String.IsEqual(Skin.String(density),{density})", *before, *view)
        slid = any(holds(condition, *facts) for condition in slides)
        assert holds(shade(page), *facts) == slid, facts
        seen.add(slid)
    assert seen == {True, False}


def test_a_page_has_neither_the_old_strip_nor_the_old_names(page, editor):
    drawn = "".join(ET.tostring(root, encoding="unicode") for root in (page, editor))
    assert "lexmedia/page_band.png" not in drawn and drawn.count("lm.p.name)]") == 1, "the name is not repeated below"
    for name in ("lm.p.logo", "lm.p.name.lines", "lm.p.name.count"):
        assert name not in drawn
    assert not {one.get("id") for one in page.iter("control")} & {"5860", "5861", "8310", "8311", "8312", "8313"}


# the hero and the rows below it

HERO, ROWS = 8300, 5810
PARTS = {8315: prop("p.part"), 8330: prop("p.score"), 8350: prop("p.plot.cut"), 8370: prop("p.picture")}  # what is hidden while its property is empty


def slid(control, *true):
    return sum(float(one.get("end").split(",")[1]) / SCALE for one in control.findall("animation") if one.get("effect") == "slide" and holds(one.get("condition"), *true))


def states():
    for given in itertools.product((True, False), repeat=len(PARTS)):
        empty = tuple(fact for fact, there in zip(PARTS.values(), given) if not there)
        empty += () if given[1] else (prop("p.critics"),)
        for lines in range(4):
            yield (FILM, READ, *empty, *((prop("p.plot.count", lines),) if lines else ()))


def height(page, *true):
    """What the hero holds is as high as Kodi makes a list of these parts."""
    return sum(number_of(part, "height") for part in control(page, HERO).findall("control") if holds(part.findtext("visible") or "true", "true", *true))


def test_the_rows_stand_under_the_hero_whatever_it_holds(page):
    hero, rows = control(page, HERO), control(page, ROWS)
    seen = set()
    for facts in states():
        whole = height(page, *facts)
        assert number_of(hero, "top") == 60 and slid(hero, *facts, AT_HERO) == 0
        assert -slid(hero, *facts, IN_ROWS) == pytest.approx(60 + whole + 24, abs=0.5), "gone to the last line"
        stands = number_of(rows, "top") + slid(rows, *facts, AT_HERO)
        assert stands == pytest.approx(60 + whole + 24, abs=0.5), facts
        assert -slid(hero, *facts, IN_ROWS) - number_of(rows, "top") == pytest.approx(slid(rows, *facts, AT_HERO), abs=0.5), "one sum in both groups"
        seen.add(whole)
    assert len(seen) > 20


def test_the_facts_of_a_film_stand_as_in_the_picture(page):
    """Their middle is at 84: the hero begins at 60 and the line of 24 has 12 above it."""
    info = control(page, 8320)
    first = [part.get("id") for part in control(page, HERO).findall("control")]
    assert first.index("8320") == 1 and first[0] == "8315"
    assert 60 + number_of(info.find("control"), "top") + 12 == 84


def test_the_rows_come_to_rest_clear_of_the_fade(page):
    """The chips of the seasons begin 4 below the group of the rows, and the fade under the header ends at 72."""
    chips = [one for one in page.iter("control") if one.get("id") == "820"]
    assert len(chips) == 5, "one for each density"
    assert {number_of(control(page, ROWS), "top") + number_of(one, "top") for one in chips} == {72}


# the editor

CLEAN, IDLE = prop("ed.dirty"), prop("ed.saving")


def save_group(editor):
    parents = {child: parent for parent in editor.iter() for child in parent}
    return parents[control(editor, 1401)]


def test_save_is_dimmed_without_a_change_and_turns_while_it_saves(editor):
    save, group = control(editor, 1401), save_group(editor)
    assert ways(save, "onclick") == ["NotifyAll(script.lexmedia,edit_save)"]
    dimmed, = (one for one in group.findall("animation") if one.get("effect") == "fade")
    assert dimmed.get("end") == "38"
    for facts, can, dim, turns in (((CLEAN, IDLE), False, True, False), ((IDLE,), True, False, False), ((), False, False, True)):
        assert holds(save.findtext("enable"), *facts) is can
        assert holds(dimmed.get("condition"), "true", *facts) is dim
        spinners = [one for one in group.findall("control[@type='group']") if holds(one.findtext("visible"), "true", *facts)]
        icons = [one for one in group.findall("control[@type='image']") if holds(one.findtext("visible"), "true", *facts)]
        assert (len(spinners), len(icons)) == ((1, 0) if turns else (0, 1))


def test_other_round_buttons_are_never_dimmed_or_disabled(page):
    for number in (803, 805, 806, 9980):
        assert holds(control(page, number).findtext("enable"), "true")
    for one in (one for one in page.iter("animation") if one.get("end") == "38"):
        assert not holds(one.get("condition"), "true")


def test_the_list_of_the_editor_begins_under_the_header_and_ends_where_it_did(editor):
    rows = control(editor, 1400)
    assert (number_of(rows, "left"), number_of(rows, "top"), number_of(rows, "height")) == (88, 68, 628) and number_of(rows, "width") == 1144
    scroll, = (one for one in rows.findall("animation") if one.get("effect") == "slide")
    assert 68 + 628 + float(scroll.get("end").split(",")[1]) / SCALE == 720 - 66, "the last row stands on the bar"


def test_the_shade_of_the_editor_covers_the_rows_that_slide_under_the_header(editor):
    scroll, = (one for one in control(editor, 1400).findall("animation") if one.get("effect") == "slide")
    bar, low = "Player.HasAudio", "Integer.IsGreater(Container(1400).Position,7)"
    assert holds(scroll.get("condition"), "true", bar, low) and holds(shade(editor), "true", bar, low)
    assert holds(shade(editor), "true", "Container(1400).HasPrevious")
    assert not holds(shade(editor), "true", low) and not holds(shade(editor), "true", bar)


@pytest.mark.parametrize("facts, below", [((), "1420"), (("Player.HasAudio",), "1420"), ((prop("ed.1420.label"), "Player.HasAudio"), "8000"),
                                          ((prop("ed.1420.label"),), "$INFO[System.CurrentControlID]")])
def test_down_from_the_header_of_the_editor_finds_the_first_thing_there(skin_built, editor, facts, below):
    variable = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").find("variable[@name='LM_Below_editor']")
    assert next(value.text for value in variable if holds(value.get("condition") or "true", "true", *facts)) == below
    for number in (9980, 1401):
        note = ["SetProperty(lm.before.bar,$INFO[System.CurrentControlID],home)"] if below == "8000" else []
        assert ways(control(editor, number), "ondown", *facts) == [*note, "SetFocus($VAR[LM_Below_editor])"]


# the component by itself

def drawn(head):
    """The header of a page that is only there in this test, in the words of the source."""
    root = ET.fromstring(fill(SHARED.read_text(), names() | {"HEADS": {"test": head}}))
    return root.find("include[@name='LM_Header_test']")


def given(use):
    return {one.get("name"): one.text or "" for one in use.findall("param")}


def test_a_page_says_what_its_arrow_does():
    from builder.areas.shared import Back, Head
    head = drawn(Head(name="Name", below="50", leave="SetProperty(way,down,home)",
                      back=Back(click="Action(Back)", then="SetFocus(1)", left="Action(Left)", focus="SetProperty(a,b,home)")))
    arrow, = head.findall("include[@content='LM_RoundButton']")
    values = given(arrow)
    assert (values["id"], values["click"], values["then"], values["prev"], values["next"], values["up"], values["down"], values["leave"], values["focus"]) == (
        "9980", "Action(Back)", "SetFocus(1)", "Action(Left)", "5290", "noop", "50", "SetProperty(way,down,home)", "SetProperty(a,b,home)")
    assert not head.findall("control[@type='image']") and not head.findall("control[@type='grouplist']"), "no chips, no fades of chips and no buttons"


def test_a_button_can_be_hidden_and_dimmed():
    from builder.areas.shared import Back, Button, Head
    head = drawn(Head(name="Name", below="50", back=Back(), buttons=(Button(1, "Shuffle", "noop", shown="Here", enabled="Ready"), Button(2, "MoreVert", "noop"))))
    first, second = (given(use) for use in head.findall("control[@type='grouplist']/include[@content='LM_RoundButton']"))
    assert (first["visible"], first["enabled"], first["prev"], second["prev"]) == ("Here", "Ready", "9980", "1")
    assert not {"visible", "enabled"} & set(second)


@pytest.mark.parametrize("buttons", range(4))
def test_the_name_is_cut_before_as_many_buttons_as_there_can_be(buttons):
    from builder.areas.shared import Back, Button, Head
    head = drawn(Head(name="Name", below="50", back=Back(), buttons=tuple(Button(number, "Shuffle", "noop") for number in range(1, buttons + 1))))
    label = head.find("control[@type='label']")
    assert float(label.findtext("width")) / SCALE == pytest.approx((912, 848, 800, 752)[buttons], abs=1)
