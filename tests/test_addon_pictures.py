"""A folder of a video add-on in Files shows its pictures: posters for films and shows, wide cards for clips and episodes. Without pictures of its own, or by the choice of
the viewer, it is the list. Kodi puts the rows into the view that is on and only then asks which view it shall be."""
import re
import xml.etree.ElementTree as ET

import pytest
from builder.areas.library import ASKED_ROWS
from builder.layout import size
from kodi_walk import Walk, decided, drawn
from test_cut_rows import HEADER, PLAYER, SCREEN, rows_of, slid
from test_page_header import number_of

WINDOW = "MyVideoNav.xml"
LIST, PICTURES, ARROW, PILL = "50", "51", "9980", "5290"
VIDEOS, ADDON, AS_LIST = "Window.IsActive(videos)", "String.StartsWith(Container.FolderPath,plugin://)", "Skin.HasSetting(addon_list)"
FILMS, CLIPS = ("movies", "tvshows"), ("videos", "episodes", "musicvideos")
POSTER, THUMB, LANDSCAPE, ICON = {"poster": "/a.jpg"}, {"thumb": "/b.jpg"}, {"landscape": "/c.jpg"}, {"thumb": "DefaultFolder.png", "poster": "DefaultVideo.png"}
ART = re.compile(r"String\.(IsEmpty|StartsWith)\((?:Container\((\d+)\)\.ListItemAbsolute\((\d+)\)|ListItem)\.Art\(([\w.]+)\)(?:,(\w+))?\)")


class Folder(Walk):
    """rows: what each row has of pictures, {key: address}. held: the view they are in. row: what the picture of a card belongs to."""

    def __init__(self, built, content="movies", rows=(), *facts, held=LIST, row=None, addon=True, file=WINDOW):
        self.pictures, self.held, self.row = [*rows], held, row or {}
        super().__init__(built, file, {}, (VIDEOS, f"Container.Content({content})", *((ADDON,) if addon else ()), *facts))

    def fact(self, fact):
        if not (found := ART.fullmatch(fact)):
            return super().fact(fact)
        what, view, row, key, start = found.groups()
        art = self.row if view is None else self.pictures[int(row)] if view == self.held and int(row) < len(self.pictures) else {}
        return not art.get(key) if what == "IsEmpty" else art.get(key, "").startswith(start)

    def views(self):
        return [number for number in (LIST, PICTURES) if self.shown(self.one(number))]


@pytest.fixture
def folder(skin_built):
    return lambda *given, **more: Folder(skin_built, *given, **more)


def cards(walk):
    """The shape of the cards that the panel draws, by its layouts: (width, height) of the picture in the row and in the one with the focus."""
    found = []
    for look in ("itemlayout", "focusedlayout"):
        layouts = [one for one in walk.one(PICTURES).findall(look) if walk.holds(one.get("condition"))]
        found.append({(round(number_of(one, "width")), round(number_of(one, "height"))) for layout in layouts for one in layout.iter("control") if any("mask_" in (texture.get("diffuse") or "")
                      and texture.get("background") for texture in one.findall("texture"))})
    assert found[0] == found[1]
    return "wide" if all(width > height for width, height in found[0]) else "posters" if all(width < height for width, height in found[0]) else "both"


# which view

@pytest.mark.parametrize("held", [LIST, PICTURES])
@pytest.mark.parametrize("content, row, shape", [
    *((content, POSTER, "posters") for content in FILMS), *((content, POSTER | THUMB | LANDSCAPE, "posters") for content in FILMS),
    *((content, art, "wide") for content in FILMS for art in (THUMB, LANDSCAPE)), *((content, art, "wide") for content in CLIPS for art in (POSTER, THUMB, LANDSCAPE))])
def test_the_pictures_say_which_cards_a_folder_has(folder, content, row, shape, held):
    walk = folder(content, [row] * 3, held=held)
    assert walk.views() == [PICTURES] and cards(walk) == shape


@pytest.mark.parametrize("content", [*FILMS, *CLIPS])
@pytest.mark.parametrize("rows", [[], [{}] * 20, [ICON] * 20])
def test_a_folder_without_a_picture_of_its_own_is_the_list(folder, content, rows):
    assert folder(content, rows).views() == [LIST]


@pytest.mark.parametrize("content", ["files", "", "seasons", "songs", "sets", "addons"])
def test_any_other_content_is_the_list(folder, content):
    assert folder(content, [POSTER] * 20).views() == [LIST]


def test_everything_else_in_files_is_the_list(folder):
    assert folder("movies", [POSTER] * 20, addon=False).views() == [LIST]


def test_one_picture_after_folders_without_any_is_enough(folder):
    for before in range(0, 31):
        assert folder("movies", [{}] * before + [POSTER] * 30).views() == [PICTURES], before
    assert ASKED_ROWS[0] == 0 and sorted(set(ASKED_ROWS)) == [*ASKED_ROWS]


@pytest.mark.parametrize("held", [LIST, PICTURES])
def test_the_choice_of_the_viewer_is_the_list_in_every_folder(folder, held):
    for content, row in (("movies", POSTER), ("movies", THUMB), ("videos", THUMB)):
        assert folder(content, [row] * 3, AS_LIST, held=held).views() == [LIST]


class Opened(Folder):
    """A folder in the view that Kodi has on. Kodi hides the other one whatever its condition says, and chooses between them only when rows come or when it is told to."""

    def __init__(self, built, content="movies", rows=(), *facts, held="", **more):
        super().__init__(built, content, rows, *facts, held=held, **more)
        self.timer = timer(built, "lm_addon_view")
        self.look_again()

    def look_again(self):
        """The conditions are asked while the rows are still where they were."""
        self.held, = self.views()

    def fact(self, fact):
        if found := re.fullmatch(r"Control\.IsVisible\((50|51)\)", fact):
            return found[1] == self.held and super().fact(fact)
        if found := re.fullmatch(r"Integer\.IsGreater\(Container\((\d+)\)\.NumItems,0\)", fact):
            return found[1] == self.held and bool(self.pictures)
        return super().fact(fact)

    def focus(self, number):
        """Kodi gives the focus of either view to the one that it chooses."""
        super().focus(self.views()[0] if number in (LIST, PICTURES) else number)

    def seen(self):
        return [view for view in (LIST, PICTURES) if self.holds(f"Control.IsVisible({view})")]

    def starts(self):
        return self.holds(self.timer.findtext("start"))

    def tick(self):
        """What the timer does, once."""
        assert self.starts() and not self.holds(self.timer.findtext("stop"))
        self.run([(one.get("condition"), one.text) for one in self.timer.findall("onstart")])
        assert self.done.pop() == "Container.SetViewMode(50)" and not self.done
        self.look_again()
        assert not self.starts() and self.holds(self.timer.findtext("stop"))


@pytest.mark.parametrize("content, row", [("movies", POSTER), ("videos", THUMB)])
def test_the_first_folder_since_the_start_shows_its_pictures(skin_built, content, row):
    """Its rows lie in no view while Kodi chooses one, so it takes the list, and the pictures in there hide that."""
    walk = Opened(skin_built, content, [row] * 3)
    assert walk.seen() == []
    walk.tick()
    assert walk.seen() == [PICTURES]


@pytest.mark.parametrize("content, row", [("movies", POSTER), ("videos", THUMB)])
@pytest.mark.parametrize("lost", [True, False])
def test_pictures_that_come_after_the_rows_change_the_view(skin_built, content, row, lost):
    """Kodi takes the focus from a view that hides a picture later, which is before or after the timer looks."""
    walk = Opened(skin_built, content, [{}] * 3).point(LIST)
    assert walk.seen() == [LIST] and not walk.starts()
    walk.pictures[1] = row
    assert walk.seen() == []
    walk.at = "" if lost else LIST
    walk.tick()
    assert walk.seen() == [PICTURES] and walk.at == PICTURES
    walk.point(ARROW)
    walk.pictures[1] = {}
    walk.tick()
    assert walk.seen() == [LIST] and walk.at == ARROW, "it stays where the viewer has it"


def test_pictures_that_come_late_again_are_not_missed(skin_built):
    """Kodi looks at a timer twice a second, and one that runs is only asked whether it ends: the next folder may be in the same state by then."""
    walk = Opened(skin_built, "movies", [{}] * 3).point(LIST)
    walk.pictures[1] = POSTER
    assert walk.starts() and not walk.holds(walk.timer.findtext("stop"))
    walk.facts.add("Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(lm_addon_view),1)")
    assert walk.holds(walk.timer.findtext("stop"))


def test_kodi_is_told_nothing_before_the_rows_are_there(skin_built):
    """Whatever changes the view has Kodi write down the order of the rows for the path, and before they are there that is the order of no folder."""
    assert not [one.text for one in drawn(skin_built, WINDOW).findall("onload") if "Container." in one.text]
    walk = Opened(skin_built, "movies", [POSTER] * 3)
    walk.tick()
    walk.pictures = []
    assert walk.seen() == [] and not walk.starts(), "the view of the folder before hides as its rows go"
    walk = Opened(skin_built, "movies")
    assert not walk.starts()
    walk.pictures = [POSTER] * 3
    walk.facts.add("System.HasActiveModalDialog")
    assert not walk.starts(), "the numbers of the views are those of controls in the dialog then"
    elsewhere = Opened(skin_built, "movies", [POSTER] * 3)
    elsewhere.facts.remove(VIDEOS)
    assert not elsewhere.starts() and elsewhere.holds(elsewhere.timer.findtext("stop"))


def test_kodi_can_tell_the_two_views_apart(skin_built):
    root = drawn(skin_built, WINDOW)
    assert sorted(root.findtext("views").split(",")) == [LIST, PICTURES]
    labels = [one.find("viewtype").get("label") for one in root.iter("control") if one.get("id") in (LIST, PICTURES)]
    assert all(labels) and len(set(labels)) == 2


# the header

@pytest.mark.parametrize("as_list", [False, True])
def test_the_switch_is_there_where_the_folder_has_pictures(folder, as_list):
    facts = (AS_LIST,) if as_list else ()
    walk = folder("movies", [POSTER] * 3, *facts)
    assert [walk.shown(walk.one(number)) for number in ("5221", "5222")] == [True, True]
    for walk in (folder("movies", [{}] * 3, *facts), folder("files", [POSTER], *facts), folder("movies", [POSTER], *facts, addon=False)):
        assert [walk.shown(walk.one(number)) for number in ("5221", "5222")] == [False, False]
        assert walk.point(ARROW).key("onright").at == PILL and walk.key("onleft").at == ARROW


def test_each_half_changes_the_setting_and_then_has_kodi_look_again(folder):
    walk = folder("movies", [POSTER] * 3)
    assert walk.point(ARROW).key("onright").at == "5221" and walk.key("onright").at == "5222" and walk.key("onright").at == PILL
    assert walk.click("5222").done == ["Skin.SetBool(addon_list)", "Container.SetViewMode(50)"]
    walk.done.clear()
    assert walk.click("5221").done == ["Skin.Reset(addon_list)", "Container.SetViewMode(50)"]


def test_an_add_on_says_its_own_name_and_the_folder(folder):
    named = ("String.IsEmpty(System.AddonTitle(Container.PluginName))",)
    own = "$INFO[System.AddonTitle(Container.PluginName)]$INFO[Container.PluginCategory, / ,]"
    assert folder().variable("LM_FilesHeading") == own
    assert folder("movies", [], *named).variable("LM_FilesHeading") != own, "Kodi knows no add-on of that name"
    assert folder(addon=False).variable("LM_FilesHeading") != own
    music = folder()
    music.facts -= {VIDEOS}
    assert music.variable("LM_FilesHeading") != own


@pytest.mark.parametrize("half, facts", [("5221", ()), ("5222", (AS_LIST,))])
@pytest.mark.parametrize("rows, name, where", [([{}] * 3, "lm_files_focus", LIST), ([], "lm_empty_focus", ARROW)])
def test_the_focus_does_not_stay_on_a_switch_that_has_gone(skin_built, half, facts, rows, name, where):
    """Kodi leaves it there, no row is lit then, and OK changes the setting for all add-ons. An empty list cannot take it, so there the arrow does."""
    walk, one = Opened(skin_built, "movies", [POSTER] * 3, *facts, held=PICTURES), timer(skin_built, name)
    walk.point(half)
    assert not walk.holds(one.findtext("start")), "it stays while the switch is there"
    walk.pictures[:] = rows
    walk.look_again()
    if not rows:
        walk.facts |= {"Container(50).HasParent", "Integer.IsEqual(Container(50).NumItems,0)"}
        assert not walk.holds(timer(skin_built, "lm_files_focus").findtext("start")), "it would ask once, and run on with nothing done"
    assert walk.at == half and walk.holds(one.findtext("start")) and not walk.holds(one.findtext("stop"))
    walk.run([(action.get("condition"), action.text) for action in one.findall("onstart")])
    assert walk.at == where and not walk.holds(one.findtext("start")) and walk.holds(one.findtext("stop"))


def test_only_the_switch_takes_room_from_the_name(folder):
    def rooms(walk):
        return [number_of(one, "width") for one in walk.root.iter("control") if one.findtext("font") == "lm_page_name" and number_of(one, "left") > 88 and walk.shown(one)]
    (with_it,), (without,) = rooms(folder("movies", [POSTER] * 3)), rooms(folder("movies", [{}] * 3))
    assert without - with_it == 112


def test_what_slides_up_goes_under_the_header_and_leaves_the_card_with_the_focus_whole(folder):
    """That card grows into the gap above the rows."""
    def strips(walk):
        return [number_of(one, "height") for one in walk.root.iter("control") if one.get("type") == "image" and one.findtext("texture") == "lexmedia/white.png" and walk.shown(one)
                and number_of(one, "width") == 1208]
    assert strips(folder("movies", [POSTER])) == [56] and strips(folder("movies", [{}])) == [68]


# the keys

def test_the_ways_out_of_the_pictures_are_those_of_the_list(folder):
    for player in ((), ("Player.HasAudio",)):
        def to(key, player=player):
            return folder("movies", [POSTER] * 3, *player, held=PICTURES).point(PICTURES).key(key)
        assert (to("onup").at, to("ondown").at, to("onright").at) == (ARROW, "8000" if player else PICTURES, PICTURES)
        assert to("onleft").at.startswith("90") and to("onleft").properties["lm.menu.from"] == PICTURES


# the cards

LAYOUTS = {"posters": "LM_GridLayout_%d_0_addon", "wide": "LM_ClipGrid_%d"}


@pytest.mark.parametrize("density", range(1, 6))
@pytest.mark.parametrize("shape", ["posters", "wide"])
def test_a_row_that_can_have_the_focus_stands_whole(skin_built, scale, density, shape):
    """As high as whole rows of either shape, so a press on a row that the edge cuts takes that one."""
    library = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml")
    layout = library.find(f"include[@name='{LAYOUTS[shape] % density}']/focusedlayout")
    height = float(library.find(f"include[@name='LM_AddonSize_{density}']").findtext("height")) / scale
    step = float(layout.get("height")) / scale
    rows = int(height // step)
    assert rows == (2 if shape == "posters" else 3)
    panel = next(one for one in drawn(skin_built, WINDOW).iter("control") if one.get("id") == PICTURES)
    top = float(panel.findtext("top")) / scale
    assert top + rows * step >= SCREEN
    facts = {"true", f"$EXP[lm_density_{density}]", *(("Control.IsVisible(5231)",) if shape == "posters" else ())}

    def up(row, player=False):
        found = 0
        for slide in panel.findall("animation[@effect='slide']"):
            when = slide.get("condition").replace("$EXP[lm_player_space]", "true" if player else "false")
            if decided(when.replace(f"$EXP[lm_density_{density}]", "true"), {*facts, f"Container(51).Row({row})", *(("Integer.IsGreater(Container(51).Row,0)",) if row else ())}.__contains__):
                found += float(slide.get("end").split(",")[1]) / scale
        return found
    assert up(0) == up(0, player=True) == 0
    end = max(float(one.findtext("top")) + float(one.findtext("height")) for one in layout.iter("control") if one.get("type") in ("label", "textbox") and one.findtext("top")) / scale
    for player, edge in ((False, SCREEN), (True, PLAYER)):
        for row in range(rows):
            upper = top + row * step + up(row, player)
            assert upper >= HEADER - (0.01 if shape == "wide" else 20) and upper + end <= edge + 0.5, (row, player)


def test_four_wide_cards_stand_in_a_row_at_the_usual_density(skin_built, scale):
    library = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml")
    for density, columns in ((1, 4), (2, 4), (3, 3), (4, 3), (5, 3)):
        layout = library.find(f"include[@name='LM_ClipGrid_{density}']/itemlayout")
        width, _ = size("wide", max(density, 2))
        assert float(layout.get("width")) / scale == pytest.approx(width + 16, abs=0.4) and round(1160 / (width + 16)) == columns


def one_card(walk, shape):
    """What the card of a row shows: (pictures with their way to fill the card, icons)."""
    layout = next(one for one in walk.one(PICTURES).findall("itemlayout") if walk.holds(one.get("condition")))
    images = [one for one in layout.iter("control") if one.get("type") == "image" and walk.holds(one.findtext("visible"))]
    found = [(walk.value(one.findtext("texture")), one.findtext("aspectratio")) for one in images]
    return [given for given in found if given[0].startswith("$INFO[ListItem.Art")], [name.rpartition("/")[2] for name, _ in found if "/icons/" in name]


@pytest.mark.parametrize("content, row, picture", [
    ("movies", POSTER | THUMB | LANDSCAPE, "poster"), ("movies", THUMB, "thumb"), ("movies", LANDSCAPE, "landscape"), ("movies", ICON | LANDSCAPE, "landscape")])
def test_a_card_of_a_film_shows_its_poster_else_what_there_is_whole(folder, content, row, picture):
    walk = folder(content, [POSTER] * 3, row=row)
    assert one_card(walk, "posters") == ([(f"$INFO[ListItem.Art({picture})]", "keep")], [])


@pytest.mark.parametrize("content, rows, row, picture", [
    ("movies", [THUMB] * 3, THUMB | LANDSCAPE, "landscape"), ("movies", [THUMB] * 3, THUMB, "thumb"), ("videos", [THUMB] * 3, THUMB | LANDSCAPE, "thumb"),
    ("videos", [THUMB] * 3, LANDSCAPE, "landscape"), ("episodes", [THUMB] * 3, POSTER, "poster"), ("episodes", [THUMB] * 3, ICON | POSTER, "poster")])
def test_a_wide_card_shows_the_wide_picture_first(folder, content, rows, row, picture):
    walk = folder(content, rows, row=row)
    assert one_card(walk, "wide") == ([(f"$INFO[ListItem.Art({picture})]", "keep")], [])


@pytest.mark.parametrize("content, rows", [("movies", [POSTER]), ("videos", [THUMB])])
def test_a_row_without_a_picture_has_the_icon_of_what_it_is(folder, content, rows):
    for row in ({}, ICON):
        assert one_card(folder(content, rows, "ListItem.IsFolder", row=row), "") == ([], ["Folder.png"])
        assert one_card(folder(content, rows, "String.IsEmpty(ListItem.Property(turn))", row=row), "") == ([], ["Movie.png"])


@pytest.mark.parametrize("facts, line", [
    (("Integer.IsGreater(ListItem.Duration(mins),0)", "String.IsEmpty(ListItem.Year)"), "$INFO[ListItem.Duration(mins),, $LOCALIZE[31293]]"),
    (("String.IsEqual(ListItem.DBTYPE,movie)", "Integer.IsGreater(ListItem.Duration(mins),0)"), "$INFO[ListItem.Year]"),
    (("String.IsEmpty(ListItem.Duration)", "String.IsEmpty(ListItem.Year)"), "$INFO[ListItem.Label2]"),
    (("String.IsEmpty(ListItem.Duration)", "String.IsEmpty(ListItem.Year)", "ListItem.IsFolder"), "")])
def test_the_line_below_a_clip(folder, facts, line):
    assert folder("videos", [THUMB], *facts).variable("LM_ClipLine") == line


def test_an_episode_says_its_number_and_length(folder):
    said = folder("episodes", [THUMB], "String.IsEqual(ListItem.DBTYPE,episode)").variable("LM_ClipLine")
    assert said.endswith("$INFO[ListItem.Duration(mins), • , $LOCALIZE[31293]]") and "$INFO[ListItem.Episode" in said


def test_the_line_follows_a_title_of_one_or_two_lines(skin_built, scale):
    """Kodi cannot measure a text, so the line stands in a second text below the same title, which is not seen there."""
    library = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml")
    for density in range(1, 6):
        for look in ("itemlayout", "focusedlayout"):
            title, line = library.findall(f"include[@name='LM_ClipGrid_{density}']/{look}/control[@type='textbox']")
            assert [one.findtext("label") for one in (title, line)] == ["$VAR[LM_LibraryTitle]", "[COLOR 00FFFFFF]$VAR[LM_LibraryTitle][/COLOR][CR]$VAR[LM_ClipLine]"]
            assert all(title.findtext(side) == line.findtext(side) for side in ("left", "top", "width", "font"))
            assert [round(float(one.findtext("height")) / scale) for one in (title, line)] == [41, 61]


# what goes on by itself

def timer(built, name):
    return next(one for one in ET.parse(built / "xml/Timers.xml").iter("timer") if one.findtext("name") == name)


def test_pictures_end_the_wait_of_an_empty_page(skin_built):
    stop = timer(skin_built, "lm_empty_here").findtext("stop")
    assert decided(stop, {"true", VIDEOS, "Integer.IsGreater(Container(51).NumItems,0)"}.__contains__)
    assert not decided(stop, {"true", VIDEOS}.__contains__)


def test_ordinary_rows_are_slid_by_nothing(skin_built):
    root = drawn(skin_built, WINDOW)
    rows = next(one for one in root.iter("control") if one.get("id") == LIST)
    assert rows_of(rows) == 10 and slid(root, rows, 9) == 0
