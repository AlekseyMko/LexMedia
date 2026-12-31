"""The two views of a page are one switch in its header: a track with a circle on the side of the view that is on."""
import re

import pytest
from kodi_walk import Walk
from test_page_header import number_of

TAB = {"Skin.String(library_tab)": "folders"}
NOW = ("Window.IsActive(musicplaylist)", "Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Player.Duration(secs),0)")
MUSIC = ("Window.IsActive(music)", "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums)", "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)")
PAGES = {"films": ("Custom_1140_LexMediaLibrary.xml", TAB, (), "Skin.HasSetting(folder_tree)", "311", "312"), "music": ("MyMusicNav.xml", {}, MUSIC, "Skin.HasSetting(music_tree)", "516", "517"),
         "radio": ("MyPVRChannels.xml", {}, ("Window.IsActive(radiochannels)",), None, "523", "520"), "playing": ("MyPlaylist.xml", {}, NOW, "Skin.HasSetting(queue_beside)", "717", "718")}


@pytest.fixture(params=PAGES)
def page(skin_built, request):
    """`page(right)`: the page with the view of the right half on, or of the left one."""
    file, properties, facts, setting, *halves = PAGES[request.param]

    def opened(right=False):
        walk = Walk(skin_built, file, dict(properties), (*facts, *([setting] if right and setting else [])))
        if not setting:  # the views of Radio are two lists of Kodi, of which one is there
            shown = walk.shown
            walk.shown = lambda one: right == (one.get("id") == "51") if one.get("id") in ("50", "51") else shown(one)
        return walk
    return opened, halves


def pictures(walk, number):
    """What this half shows: ((picture, colour), left, width)."""
    around = walk.parents[walk.one(number)]
    return [((one.findtext("texture"), re.sub(r"\$VAR\[LM_Profile_(\w+)\]", r"lm_\1", one.find("texture").get("colordiffuse"))), number_of(one, "left"), number_of(one, "width")) for one in around.iter("control")
            if one.get("type") == "image" and walk.shown(one)]


def circles(walk, number):
    return [colour for (picture, colour), left, width in pictures(walk, number) if picture == "lexmedia/circle.png" and (left, width) == (3, 34)]


def ink(walk, number):
    (_, colour), = [given for given, *_ in pictures(walk, number) if "/icons/" in given[0]]
    return colour


@pytest.mark.parametrize("right", [False, True])
def test_the_circle_lies_on_the_side_of_the_view_that_is_on(page, right):
    opened, halves = page
    walk, on, off = opened(right), halves[right], halves[not right]
    assert (circles(walk, on), circles(walk, off)) == (["lm_primaryRest"], []) and (ink(walk, on), ink(walk, off)) == ("lm_text", "lm_textMuted")
    from_below = [picture.rpartition("/")[2] for (picture, _), *_ in pictures(walk, halves[0])]
    assert from_below[:-1] == ["pill40.png", *["circle.png"] * (not right)], "what comes first lies below"


@pytest.mark.parametrize("right", [False, True])
def test_the_focus_fills_its_circle_and_the_other_one_still_says_what_is_on(page, right):
    opened, halves = page
    for number in halves:
        walk = opened(right)
        walk.point(number)
        assert circles(walk, number) == ["$VAR[LM_FocusFill]"] and ink(walk, number) == "$VAR[LM_FocusInk]"
        other, = {*halves} - {number}
        assert circles(walk, other) == (["lm_primaryRest"] if other == halves[right] else [])


def test_the_pointer_does_not_put_out_the_view_that_is_on(page):
    opened, halves = page
    for number in halves:
        walk = opened()
        walk.facts.add("Window.IsVisible(99)")
        walk.point(number)
        assert circles(walk, halves[0]) == ["lm_primaryRest"] and circles(walk, halves[1]) == (["$VAR[LM_FocusFill]"] if number == halves[1] else [])


def test_both_halves_lie_in_one_track_and_take_the_pointer_without_a_gap(page):
    opened, (left, right) = page
    walk = opened()
    track, = [(at, width) for (picture, colour), at, width in pictures(walk, left) if (picture, colour) == ("lexmedia/xml/pill40.png", "lm_surfaceHigh")]
    assert track == (0, 88) and not any("pill40" in picture for (picture, _), *_ in pictures(walk, right))
    ends = []
    for number in (left, right):
        button = walk.one(number)
        at = number_of(button, "left")
        ends.append((at, at + number_of(button, "width")))
        assert number_of(button, "height") == 40 and not button.findtext("texturefocus") and not button.findtext("texturenofocus")
    assert ends == [(0, 44), (-4, 40)], "the right one begins 48 further on"
