"""The first level of Music > Folders is tiles or a tree whose folders open in place, with the rows of the tree of films."""
import xml.etree.ElementTree as ET

import pytest
from builder.areas import library
from builder.layout import MINI_HEIGHT, SCREEN
from kodi_walk import Walk
from test_empty_folders import actions, timers  # noqa: F401 - a fixture
from test_folder_views import seen
from test_listening_bar_skin import holds
from test_page_header import number_of

WINDOW, PLUGIN = "MyMusicNav.xml", "plugin://script.lexmedia/"
HERE, TREE, BAR, NO_JUMPS = "Window.IsActive(music)", "Skin.HasSetting(music_tree)", "Player.HasAudio", "Skin.HasSetting(no_quick_jumps)"
ROWS, FIRST_ROW, FURTHER = "Integer.IsGreater(Container(55).NumItems,0)", "Integer.IsEqual(Container(55).CurrentItem,1)", "Integer.IsGreater(Container(55).CurrentItem,1)"
TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL = "516", "517", "514", "518", "515", "5290"
TAB, NOTHING = "512", "$LOCALIZE[31418]"
OF_PAGE = "ControlGroup(5210).HasFocus"  # of the header with the arrow, which is hidden on the first level
SLOTS = range(10)


def at(path):
    """What Kodi says of the address of the list."""
    return (f"String.IsEqual(Container.FolderPath,{PLUGIN}{path})", f"String.StartsWith(Container.FolderPath,{PLUGIN})",
            *((f"String.StartsWith(Container.FolderPath,{PLUGIN}albums)",) if path.startswith("albums") else (f"String.StartsWith(Container.FolderPath,{PLUGIN}tagtracks)",)))


FOLDERS = at("albums")
OTHER_TABS = [at(f"albums?group={name}") for name in ("artists", "albums", "genres")] + [at("tagtracks?group=tracks")]
INSIDE = at("albums?artist=7")


@pytest.fixture
def opened(skin_built):
    def walk(*facts, place=FOLDERS, **properties):
        return Walk(skin_built, WINDOW, {name.replace("_", "."): value for name, value in properties.items()}, (HERE, *place, *facts))
    return walk


def playlists(skin_built, *facts):
    return Walk(skin_built, WINDOW, {"Skin.String(music_tab)": "playlists", "lm.plist.count": "2"}, (HERE, *FOLDERS, *facts))


def views(walk):
    return [number for number in (TILES_BUTTON, TREE_BUTTON) if walk.shown(walk.one(number))]


# the two buttons

@pytest.mark.parametrize("place", [FOLDERS, at("albums/")])
@pytest.mark.parametrize("facts", [(), (TREE,)])
def test_the_two_views_stand_before_shuffle(opened, place, facts):
    walk = opened(*facts, place=place).point(TAB)
    row = [walk.at]
    while walk.key("onright").at != row[-1]:
        assert seen(walk)
        row.append(walk.at)
    assert row[-6:] == [TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL] and not walk.refused
    back = [walk.at]
    while walk.key("onleft").at in row[-6:]:
        back.append(walk.at)
    assert back == row[:-7:-1]


@pytest.mark.parametrize("place", [*OTHER_TABS, INSIDE])
def test_no_other_list_of_music_has_the_views_or_the_tree(opened, place):
    walk = opened(TREE, ROWS, place=place)
    assert not views(walk) and not walk.shown(walk.one("55")) and not walk.shown(walk.one("5600"))


def test_the_playlists_have_neither(skin_built):
    walk = playlists(skin_built, TREE, ROWS, "Integer.IsGreater(Window(home).Property(lm.plist.count),0)")
    assert not views(walk) and not walk.shown(walk.one("55")) and walk.shown(walk.one("76"))
    assert walk.point(TAB).key("ondown").at == "76"


@pytest.mark.parametrize("facts, lit", [((), TILES_BUTTON), ((TREE,), TREE_BUTTON)])
def test_the_view_in_use_is_tinted_as_in_radio(opened, facts, lit):
    walk = opened(*facts)
    for number, view, icon in ((TILES_BUTTON, "tiles", "Dashboard"), (TREE_BUTTON, "tree", "SetListAll")):
        rest = walk.one(number).find("texturenofocus").get("colordiffuse")[len("$VAR["):-1]
        tint = next(value.text for value in walk.variables[rest].findall("value") if walk.holds(value.get("condition")))
        assert tint == f"$VAR[LM_Profile_{'accentRest' if number == lit else 'surfaceHigh'}]"
        assert f"lexmedia/icons/{icon}.png" in [one.findtext("texture") for one in walk.parents[walk.one(number)].iter("control")]
        assert opened(*facts).click(number).done == [f"NotifyAll(script.lexmedia,music_view|{view})"]


# the tree in place of the tiles

def test_the_tree_stands_in_place_of_the_tiles(opened):
    assert [opened(ROWS).shown(opened(ROWS).one(number)) for number in ("50", "55")] == [True, False]
    walk = opened(TREE, ROWS)
    assert [walk.shown(walk.one(number)) for number in ("50", "55")] == [False, True]


def test_the_choice_is_not_that_of_the_films(opened):
    walk = opened("Skin.HasSetting(folder_tree)", ROWS)
    assert walk.shown(walk.one("50")) and not walk.shown(walk.one("55"))


# the rows

def test_a_row_shows_what_the_helper_wrote_and_tells_it_which_one_was_pressed(opened):
    items = opened(TREE).one("55").findall("content/item")
    assert len(items) == 302, "300 rows, Back and Load more"
    for number in (0, 1, 299, 300, 301):
        def held(field):
            return f"$INFO[Window(home).Property(lm.mtree.{number}.{field})]"
        item = items[number]
        assert (item.findtext("label"), item.findtext("thumb")) == (held("name"), held("thumb"))
        fields = ["stamp", "depth", "folder", "open", "loading", "second", "facts", *(["turn"] if number in (0, 300, 301) else [])]
        assert [(one.get("name"), one.text) for one in item.findall("property")] == [(field, held(field)) for field in fields]
        assert item.findtext("visible") == f"!String.IsEmpty(Window(home).Property(lm.mtree.{number}.name))"
        assert item.findtext("onclick") == "NotifyAll(script.lexmedia,music_tree_ok\ufdd0$ESCINFO[Container(55).ListItem.Property(stamp)])"


@pytest.fixture(scope="module")
def rows(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()
    return {look: includes.find(f"include[@name='LM_MusicTreeLayout']/definition/{look}") for look in ("itemlayout", "focusedlayout")}


def drawn(layout, *facts, depth=0):
    """[(what is drawn, (left, top, width, height) in the row), ...] of a row, as its parts are shown."""
    parents = {child: parent for parent in layout.iter() for child in parent}
    found = []
    for one in layout.iter("control"):
        if one.get("type") not in ("image", "label"):
            continue
        around = [one]
        while parents[around[-1]] is not layout:
            around.append(parents[around[-1]])
        if all(holds(part.findtext("visible") or "true", "true", f"String.IsEqual(ListItem.Property(depth),{depth})", *facts) for part in around):
            left, top = (sum(number_of(part, side) for part in around if part.findtext(side)) for side in ("left", "top"))
            found.append((one.findtext("texture") or one.findtext("label"), (left, top, number_of(one, "width"), number_of(one, "height"))))
    return found


def without(*fields):
    return tuple(f"String.IsEmpty(ListItem.Property({field}))" for field in fields)


NAME, NO_ART = "$INFO[ListItem.Label]", "String.IsEmpty(ListItem.Art(thumb))"
CLOSED_FOLDER, SONG, SHORT_SONG = without("open", "loading", "second", "facts"), without("folder", "open", "loading"), without("folder", "open", "loading", "second")


def centre(box):
    return box[0] + box[2] / 2, box[1] + box[3] / 2


@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
def test_a_folder_is_an_arrow_a_square_picture_and_its_name(rows, look):
    parts = dict(drawn(rows[look], *CLOSED_FOLDER, NO_ART))
    assert centre(parts["lexmedia/icons/ChevronRight.png"]) == (40, 30) and centre(parts["lexmedia/icons/Folder.png"]) == (84, 30)
    assert parts["lexmedia/fine/mask_row_square.png"] == (60, 6, 48, 48)
    assert parts[NAME][0] == 120 and centre(parts[NAME])[1] == 30
    with_cover = dict(drawn(rows[look], *CLOSED_FOLDER))
    assert with_cover["$INFO[ListItem.Art(thumb)]"] == (60, 6, 48, 48) and "lexmedia/icons/Folder.png" not in with_cover


@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
def test_the_arrow_turns_and_waits(rows, look):
    opened, reading = (dict(drawn(rows[look], *without(*fields), NO_ART)) for fields in (("loading", "second"), ("second",)))
    assert "lexmedia/icons/ArrowDropDown.png" in opened and "lexmedia/icons/ChevronRight.png" not in opened
    assert "lexmedia/spinner.png" in reading and not {"lexmedia/icons/ArrowDropDown.png", "lexmedia/icons/ChevronRight.png"} & set(reading)


@pytest.mark.parametrize("look", ["itemlayout", "focusedlayout"])
def test_a_song_has_a_note_its_artist_and_its_length(rows, look):
    parts = dict(drawn(rows[look], *SONG, NO_ART))
    assert not [name for name in parts if "Chevron" in name or "ArrowDrop" in name or "Folder" in name]
    assert centre(parts["$VAR[LM_PlaceholderSong]"]) == (84, 30)
    artist, length = parts["$INFO[ListItem.Property(second)]"], parts["$INFO[ListItem.Property(facts)]"]
    assert parts[NAME][1] + parts[NAME][3] <= artist[1] and artist[1] + artist[3] <= 60 and artist[0] == parts[NAME][0]
    assert length[0] + length[2] == 1144 and centre(length)[1] == 30 and parts[NAME][0] + parts[NAME][2] <= length[0]
    assert centre(dict(drawn(rows[look], *SHORT_SONG))[NAME])[1] == 30, "a song without an artist"


def test_the_length_ends_at_the_right(rows):
    for layout in rows.values():
        assert next(one.findtext("align") for one in layout.iter("control") if one.findtext("label") == "$INFO[ListItem.Property(facts)]") == "right"


def test_a_step_has_an_arrow_and_a_song_a_note(opened):
    said = opened().variables["LM_PlaceholderSong"].findall("value")
    assert [(value.get("condition"), value.text) for value in said] == [("!String.IsEmpty(ListItem.Property(turn))", "$VAR[LM_StepIcon]"), (None, "lexmedia/icons/MusicNote.png")]


def test_a_row_inside_a_folder_stands_further_right_and_keeps_its_end(rows):
    first, inner = (dict(drawn(rows["itemlayout"], *CLOSED_FOLDER, depth=depth)) for depth in (0, 3))
    assert inner[NAME][0] - first[NAME][0] == 72 and inner[NAME][0] + inner[NAME][2] == first[NAME][0] + first[NAME][2]


def test_the_name_of_a_folder_ends_before_its_buttons(opened, rows):
    walk = opened(TREE)
    name = dict(drawn(rows["itemlayout"], *CLOSED_FOLDER))[NAME]
    assert number_of(walk.one("55"), "left") + name[0] + name[2] <= number_of(walk.parents[walk.parents[walk.one("5600")]], "left")


# the ways of the focus

def test_the_ways_between_the_tree_and_the_header(opened):
    walk = opened(TREE, ROWS, FIRST_ROW).point("55")
    assert walk.properties["lm.at"] == "tree"
    assert walk.key("onup").at == TAB and seen(walk) and walk.properties["lm.at"] == "header"
    for number in ("511", TAB, "513", TILES_BUTTON, TREE_BUTTON, SHUFFLE, REFRESH, DOTS, PILL):
        walk = opened(TREE, ROWS).point(number).key("ondown")
        assert walk.at == "55" and seen(walk), number


def test_left_opens_the_menu_and_right_comes_back(opened):
    walk = opened(TREE, ROWS).point("55").key("onleft")
    assert walk.at.startswith("90") and walk.properties["lm.menu.from"] == "55"
    walk.focus("5000")
    assert walk.at == "55"


@pytest.mark.parametrize("slot", SLOTS)
def test_right_from_a_folder_leads_to_play_and_shuffle(opened, slot):
    folder = opened(TREE, ROWS, f"Integer.IsEqual(Container(55).Position,{slot})").point("55")
    row = [folder.at, *(folder.key("onright").at for _ in range(3))]
    assert row == ["55", f"560{slot}", f"561{slot}", f"561{slot}"] and folder.properties["lm.at"] == "tree"
    assert [folder.key("onleft").at for _ in range(2)] == [f"560{slot}", "55"]
    for number in (f"560{slot}", f"561{slot}"):
        assert folder.point(number).key("ondown").at == "55" and folder.point(number).key("onup").at == "55"
    song = opened(TREE, ROWS, f"Integer.IsEqual(Container(55).Position,{slot})", "String.IsEmpty(Container(55).ListItem.Property(folder))").point("55")
    assert song.key("onright").at == "55" and not song.refused


@pytest.mark.parametrize("slot", SLOTS)
def test_the_buttons_of_a_row_stand_in_it_and_play_its_folder(opened, slot):
    walk = opened(TREE, ROWS)
    rows = walk.one("55")
    for number, how in ((f"560{slot}", "ordered"), (f"561{slot}", "shuffled")):
        button = walk.parents[walk.parents[walk.one(number)]]
        assert number_of(button, "top") + number_of(button, "height") / 2 == number_of(rows, "top") + 64 * slot + 30
        assert opened(TREE, ROWS).click(number).done == [f"NotifyAll(script.lexmedia,music_tree_play\ufdd0{how}\ufdd0$ESCINFO[Container(55).ListItemPosition({slot}).Property(stamp)])"]
        song = opened(TREE, ROWS, f"String.IsEmpty(Container(55).ListItemPosition({slot}).Property(folder))")
        assert not song.shown(song.one(number)), "a song has none"


def test_every_row_that_fits_has_its_buttons(opened):
    """Kodi shows as many whole rows as fit after the focused one."""
    walk = opened(TREE)
    height = library.TREES["music"].pitch
    assert int((number_of(walk.one("55"), "height") - height) / height) + 1 == len(SLOTS) == library.TREES["music"].slots
    assert library.TREES["films"].slots == 7
    assert walk.one("5609") is not None and len(walk.numbered.get("5610")) == 1


def test_down_from_the_last_row_leads_to_the_bar_and_back(opened):
    walk = opened(TREE, ROWS, BAR).point("55").key("ondown")
    assert walk.at == "8000" and walk.properties["lm.before.bar"] == "55"
    assert walk.key("onup").at == "55"
    assert opened(TREE, ROWS).point("55").key("ondown").at == "55"


def test_the_last_row_goes_up_over_the_bar(opened):
    walk = opened(TREE, ROWS, BAR, "Container(55).Position(9)")
    slides = [float(one.get("end").split(",")[1]) for group in walk.above(walk.one("55")) for one in group.findall("animation[@effect='slide']") if walk.holds(one.get("condition"))]
    top = number_of(walk.one("55"), "top")
    assert [round(slide / 1.5) for slide in slides] == [SCREEN[1] - MINI_HEIGHT - (top + 9 * 64 + 60)]
    assert walk.parents[walk.one("55")] in list(walk.above(walk.one("5609"))), "the buttons go with the rows"
    assert top + 8 * 64 + 60 <= SCREEN[1] - MINI_HEIGHT, "the row before needs no room"


def test_rows_that_have_gone_up_do_not_show_through_the_header(opened):
    walk = opened(TREE, ROWS)
    order = list(walk.root.iter("control"))
    strip, = (one for one in order if one.get("type") == "image" and one.findtext("texture") == "lexmedia/white.png" and walk.shown(one)
              and number_of(one, "height") == 56 and number_of(one, "width") == SCREEN[0] - 72)
    assert order.index(walk.one("55")) < order.index(strip) < order.index(walk.one(TAB))
    assert opened(ROWS).shown(strip), "the grid slides up under the header as well"


# Back as an action, from a gamepad or a phone; the key goes to the helper

@pytest.mark.parametrize("number", ["55", "5600", "5610"])
def test_back_goes_to_the_first_row_first(opened, number):
    walk = opened(TREE, ROWS, FURTHER).point(number).key("onback")
    assert walk.at == "55" and not walk.done
    assert "SetFocus(55,0,absolute)" in [way.text for way in walk.one(number).findall("onback")]
    for facts in ((), (FURTHER, NO_JUMPS)):
        assert opened(TREE, ROWS, *facts).point(number).key("onback").done == ["closed"]


# nothing there, and ways that lead to the list

def said(walk):
    return [walk.value(one.findtext("label")) for one in walk.root.iter("control") if one.get("type") == "label" and walk.shown(one) and walk.value(one.findtext("label", "")) == NOTHING]


def test_a_tree_without_folders_says_so(opened):
    assert said(opened(TREE, lm_mtree_count="0")) == [NOTHING]
    assert not said(opened(TREE)), "while it is read"
    assert not said(opened(TREE, ROWS, lm_mtree_count="3"))
    assert not said(opened(TREE, ROWS, "Container(50).HasParent", lm_mtree_count="3")), "what the hidden tiles held before"
    assert said(opened("Container(50).HasParent", lm_mtree_count="3")) == [NOTHING], "the tiles as ever"


def test_down_from_the_header_of_an_empty_tree(opened):
    assert opened(TREE).point(TAB).key("ondown").at == TAB
    walk = opened(TREE, BAR).point(TREE_BUTTON).key("ondown")
    assert walk.at == "8000" and walk.properties["lm.before.bar"] == TREE_BUTTON
    assert walk.key("onup").at == TREE_BUTTON
    assert "lm.before.bar" not in opened(BAR).point(TAB).key("ondown").properties, "above the tiles nothing is noted"


@pytest.mark.parametrize("facts, to", [((TREE, ROWS), "55"), ((TREE,), TAB), ((), "50")])
def test_the_way_back_from_a_page_leads_to_the_list_that_is_seen(opened, timers, facts, to):
    walk = opened(place=INSIDE, lm_albums_seen="1", lm_page_path="/music/a/").point("9980")
    walk.facts = {"true", HERE, *FOLDERS, *facts, OF_PAGE}
    walk.run(actions(timers("lm_albums"), "onstart"))
    assert walk.at == to and seen(walk) and not walk.refused


@pytest.mark.parametrize("facts, to", [((TREE, ROWS), "55"), ((TREE,), TAB)])
def test_a_focus_whose_page_or_bar_has_gone_goes_to_the_tree(opened, timers, facts, to):
    timer = timers("lm_music_focus")
    for number, before, group in (("9980", INSIDE, (OF_PAGE,)), ("8000", FOLDERS, ())):
        walk = opened(*facts, BAR, place=before).point(number)
        walk.facts = {"true", HERE, *FOLDERS, *facts, *group}
        assert walk.holds(timer.findtext("start"))
        walk.run(actions(timer, "onstart"))
        assert walk.at == to and seen(walk), number
