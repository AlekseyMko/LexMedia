"""A row that the edge of the screen cuts opens what it shows. Kodi finds the row under the pointer, but gives the focus only to rows that stand in the list
whole, and takes the last of those instead. So every such list is as high as its rows, and slides up when the focus comes to the cut one."""
import xml.etree.ElementTree as ET

import pytest
from kodi_walk import decided, drawn

SCREEN, PLAYER, HEADER = 720, 654, 52


def rows_of(control):
    return round(float(control.findtext("height")) / float(control.find("focusedlayout").get("height")), 3)


def slid(root, control, row, player=False):
    """How far down the row stands from where it is drawn at first, by the slides of the control and of what is around it."""
    parents = {child: parent for parent in root.iter() for child in parent}
    number, found, one = control.get("id"), 0, control
    facts = {"true", f"Container({number}).Row({row})", f"Container({number}).Position({row})", *(("Player.HasAudio",) if player else ())}
    while one is not None:
        for slide in one.findall("animation[@effect='slide']"):
            when = slide.get("condition").replace("$EXP[lm_player_space]", "true" if player else "false")
            if f"Container({number})" in when and decided(when, facts.__contains__):
                found += float(slide.get("end").split(",")[1])
        one = parents.get(one)
    return found


def numbered(root, number):
    return [one for one in root.iter("control") if one.get("id") == str(number)]


GRIDS = [*(("MyMusicNav.xml", 50, density) for density in range(5)), *(("MyPVRChannels.xml", 50, density) for density in range(5)),
         ("Custom_1140_LexMediaLibrary.xml", 70, 0), ("Custom_1143_LexMediaPlaylist.xml", 1350, 0)]


@pytest.mark.parametrize("file, number, place", GRIDS)
def test_every_row_that_is_seen_can_have_the_focus_and_then_stands_whole(skin_built, scale, file, number, place):
    root = drawn(skin_built, file)
    panel = numbered(root, number)[place]
    top, step, rows = float(panel.findtext("top")) / scale, float(panel.find("focusedlayout").get("height")) / scale, rows_of(panel)
    assert rows == int(rows), "the row at the edge does not count for Kodi"
    assert top + rows * step >= SCREEN, "the picture ends above the edge of the screen"
    assert slid(root, panel, 0) == slid(root, panel, 0, player=True) == 0
    for player, edge in ((False, SCREEN), (True, PLAYER)):
        for row in range(int(rows)):
            upper = top + row * step + slid(root, panel, row, player) / scale
            assert upper >= HEADER - 0.01 and upper + step <= edge + 0.01, (row, player)


@pytest.mark.parametrize("file, number", [("MyMusicNav.xml", 76), ("MyFavourites.xml", 50)])
def test_the_playlists_and_the_favourites_are_the_same_grid(skin_built, file, number):
    panel = next(one for one in numbered(drawn(skin_built, file), number) if one.get("type") == "panel")
    heights = [float(one.text) for one in panel.findall("height")][-5:]
    assert heights == [float(one.findtext("height")) for one in numbered(drawn(skin_built, "MyPVRChannels.xml"), 50)[:5]]


@pytest.mark.parametrize("file, number", [("MyMusicNav.xml", 50), ("MyMusicNav.xml", 76), ("MyPVRChannels.xml", 50), ("MyFavourites.xml", 50), ("Custom_1143_LexMediaPlaylist.xml", 1350)])
def test_what_slides_up_goes_under_the_header(skin_built, scale, file, number):
    root = drawn(skin_built, file)
    order = list(root.iter("control"))
    header = max(place for place, one in enumerate(order) if one.get("id") == "5291")
    lists = [place for place, one in enumerate(order) if one.get("id") in ("50", "76", "1350")]
    bands = [one for one in order[max(lists):header] if one.get("type") == "image" and one.findtext("top", "0") == "0" and float(one.findtext("height", "0")) >= HEADER * scale
             and one.findtext("texture") == "lexmedia/white.png" and one.find("texture").get("colordiffuse") == "$VAR[LM_Profile_background]"]
    facts = {"true", f"Control.IsVisible({number})"}
    assert [decided(band.findtext("visible"), facts.__contains__) for band in bands] == [True], "one strip, and it shows with this list"


WINDOWS = {"music": (50, 76), "radiochannels": (50,), "favouritesbrowser": (50,), "1140": (50, 70), "videos": (51,)}


@pytest.mark.parametrize("window, number", [(window, number) for window, numbers in WINDOWS.items() for number in numbers])
def test_a_grid_that_a_finger_has_pulled_to_its_top_stands_there_whole(skin_built, window, number):
    """A finger that pans takes the focus along on the row where it began, to the last row of the page. The grid would stay up for that row, with its first one
    under the header. Kodi counts a key and the mouse as an end of idleness and a finger not, so the focus of a remote is left where it is."""
    timer = next(one for one in ET.parse(skin_built / "xml/Timers.xml").iter("timer") if one.findtext("name") == f"lm_grid_top_{number}")
    here, further, first, idle, dialog = (f"Window.IsActive({window})", f"Container({number}).HasPrevious", f"Container({number}).Row(0)", "System.IdleTime(2)",
                                          "System.HasActiveModalDialog")
    focus = f"Control.HasFocus({number})"

    def holds(condition, *facts):
        return decided(condition, {"true", *facts}.__contains__)

    def moves(*facts):
        return [way.text for way in timer.findall("onstop") if holds(way.get("condition"), *facts)]
    assert holds(timer.findtext("start"), here, further) and not holds(timer.findtext("start"), here)
    filled = f"Integer.IsGreater(Container({number}).NumItems,0)"
    assert not holds(timer.findtext("stop"), here, filled, further) and holds(timer.findtext("stop"), here, filled)
    assert not holds(timer.findtext("stop"), here), "a list that Kodi reads again is empty for a moment, and keeps its place"
    assert not holds(timer.findtext("stop"), here, filled, dialog), "under a dialog Kodi looks for the list there"
    assert moves(here, focus, idle) == [f"SetFocus({number},0,absolute)"]
    assert moves(here, focus) == moves(here, focus, idle, first) == moves(here, idle) == moves(focus, idle) == []


def test_the_ninth_song_of_the_queue_is_played_by_a_press_on_it(skin_built, scale):
    root = drawn(skin_built, "MyPlaylist.xml")
    queue = next(one for one in numbered(root, 50) if one.get("type") == "list")
    top, step = float(queue.findtext("top")) / scale, float(queue.find("focusedlayout").get("height")) / scale
    assert rows_of(queue) == 9
    assert [round(slid(root, queue, row) / scale, 2) for row in range(9)] == [0] * 8 + [-18]
    assert top + 9 * step - 18 == pytest.approx(660), "the group of the queue stands at 60"
    for first in (5410, 5420, 5430):
        for row in range(9):
            button = numbered(root, first + row)[0]
            assert float(button.findtext("top")) / scale == pytest.approx(top + row * step + 8, abs=0.01)
            moved = [slide.get("end") for slide in button.findall("animation[@effect='slide']")]
            assert moved == [slide.get("end") for slide in queue.findall("animation[@effect='slide']")], "it goes along with its row"


@pytest.mark.parametrize("page", [False, True])
def test_the_last_filter_that_is_seen_is_the_one_a_press_takes(skin_built, scale, page):
    root = drawn(skin_built, "script-lexmedia-filters.xml")
    rows = next(one for one in numbered(root, 50) if one.get("type") == "list")
    down, seen_to, title = (20, 708, 80) if page else (0, 688, 61)
    top, step = float(rows.findtext("top")) / scale + down, float(rows.find("focusedlayout").get("height")) / scale
    assert rows_of(rows) == 13
    last = slid(root, rows, 12) / scale
    assert [slid(root, rows, row) for row in range(12)] == [0] * 12
    assert top + 13 * step + last == seen_to and top + last >= title
    cover = numbered(root, 52)[0]
    lower = [slide.get("end") for slide in cover.findall("animation") if slide.get("condition") == "!String.IsEmpty(Window.Property(page))"]
    assert float(cover.findtext("top")) / scale == 688 and lower == [f"0,{20 * scale:g}"], "the picture ends where it did"
    looks = [cover.find(look) for look in ("texturefocus", "texturenofocus")]
    assert [(look.text, look.get("colordiffuse")) for look in looks if look is not None] == [("lexmedia/white.png", "$VAR[LM_Profile_surface]")] * 2
    assert cover.get("type") == "button" and [way.text for way in cover.findall("onclick")] == ["noop"], "a press beside the rows is no press on a row"
    assert float(cover.findtext("top")) + float(cover.findtext("height")) == SCREEN * scale and cover.findtext("width") == rows.findtext("width")
    assert {cover.findtext(way) for way in ("onup", "ondown", "onleft", "onright")} == {"50"}
    assert [*root.iter("control")].index(cover) > [*root.iter("control")].index(rows)
