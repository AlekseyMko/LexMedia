"""A list with nothing in it. Kodi puts the entry ".." there whatever its setting says; with that off the page says that nothing is here, and the focus waits on the arrow."""
import xml.etree.ElementTree as ET

import pytest
from builder.template import SCALE
from kodi_walk import Walk
from test_page_header import number_of

ARROW, CATCHER, BAR, PLAY, LISTEN, CHIPS = "9980", "5291", "8000", "601", "604", "512"
SHOWN, DIALOG, POINTER = "System.GetBool(filelists.showparentdiritems)", "System.HasActiveModalDialog", "Window.IsVisible(99)"
VIDEOS, MUSIC, ADDONS = "Window.IsActive(videos)", "Window.IsActive(music)", "Window.IsActive(addonbrowser)"
ALBUMS = "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)"
SONGS = "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/tagtracks)"
ALBUMS_TAB = "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums?group=albums)"
TRACKS_TAB = "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/tagtracks?group=tracks)"
PLACES = {"files of videos": ("MyVideoNav.xml", (VIDEOS,), {}, "50"), "files of music": ("MyMusicNav.xml", (MUSIC,), {"lm.music.files": "1"}, "52"),
          "a folder of music": ("MyMusicNav.xml", (MUSIC,), {}, "51"), "an artist": ("MyMusicNav.xml", (MUSIC, ALBUMS), {}, "50"), "a genre": ("MyMusicNav.xml", (MUSIC, SONGS), {}, "51"),
          "add-ons": ("AddonBrowser.xml", (ADDONS,), {}, "50")}
STATION = {"a station": ("MyMusicNav.xml", (MUSIC, "String.IsEqual(Window(home).Property(lm.station.open),Container.FolderPath)"), {"lm.station.open": "Container.FolderPath"}, "51")}
TABS = {"albums": (("MyMusicNav.xml", (MUSIC, ALBUMS, ALBUMS_TAB), {}, "50")), "tracks": ("MyMusicNav.xml", (MUSIC, SONGS, TRACKS_TAB), {}, "51")}
ROOTS = {"files of videos": "String.IsEqual(Container.FolderPath,sources://video/)", "files of music": "String.IsEqual(Container.FolderPath,sources://music/)"}
NOTHING, NO_MUSIC = "$LOCALIZE[31410]", "$LOCALIZE[31418]"
pages = pytest.mark.parametrize("place", PLACES)


def none(number):
    return f"Integer.IsEqual(Container({number}).NumItems,0)"


def parent(number):
    return f"Container({number}).HasParent"


def some(number):
    return f"Integer.IsGreater(Container({number}).NumItems,0)"


@pytest.fixture
def page(skin_built):
    def opened(place, *facts, empty=True):
        window, here, own, number = {**PLACES, **TABS, **STATION}[place]
        walk = Walk(skin_built, window, own, (*here, *facts, *((none(number), parent(number)) if empty else (some(number),))))
        walk.list = number
        return walk
    return opened


@pytest.fixture
def emptied(page):
    """The list, or a button that goes with it, had the focus, and then nothing was in the list any more: an empty folder was opened or the last file went. Kodi has drawn that."""
    def opened(place, *facts, start=None):
        walk = page(place, *facts, empty=False)
        walk.point(start or walk.list).look()
        assert walk.at == (start or walk.list)
        walk.facts -= {some(walk.list)}
        walk.facts |= {none(walk.list), parent(walk.list)}
        walk.refused.clear()
        return walk.look()
    return opened


@pytest.fixture
def timers(skin_built):
    found = {one.findtext("name"): one for one in ET.parse(skin_built / "xml/Timers.xml").findall("timer")}
    return lambda name: found[name]


def actions(timer, tag):
    return [(one.get("condition"), one.text) for one in timer.findall(tag)]


def said(walk):
    return [walk.value(one.findtext("label")) for one in walk.root.iter("control") if one.get("type") == "label" and walk.shown(one) and walk.value(one.findtext("label", "")) in (NOTHING, NO_MUSIC)]


def seen(walk):
    """Whether the list is drawn."""
    return walk.shown(walk.one(walk.list)) and not any(walk.holds(one.get("condition")) for one in walk.one(walk.list).findall("animation[@effect='fade'][@end='0']"))


@pages
def test_the_page_says_that_nothing_is_here_and_shows_no_row(page, place):
    walk = page(place)
    assert said(walk) == [NOTHING] and not seen(walk)
    assert not walk.can_focus(walk.one(walk.list)), "nor can the pointer find what is not seen"
    filled = page(place, empty=False)
    assert said(filled) == [] and seen(filled) and filled.can_focus(filled.one(filled.list))


@pages
def test_the_list_stays_a_list_that_kodi_fills(page, place):
    """Kodi gives a new folder only to a list whose own <visible> holds. One that hides because it is empty would stay empty."""
    walk = page(place)
    assert walk.shown(walk.one(walk.list)) and not any("NumItems" in (one.text or "") for one in walk.one(walk.list).findall("visible"))


@pages
def test_a_page_that_is_still_read_does_not_say_that_nothing_is_here(page, place):
    """Until Kodi has read a folder its list has no entry at all, not even that for the parent."""
    walk = page(place, none(PLACES[place][3]), empty=False)
    walk.facts.discard(some(walk.list))
    assert said(walk) == []


@pages
def test_who_wants_the_entry_has_it_there_too(page, place):
    walk = page(place, SHOWN)
    assert seen(walk) and walk.can_focus(walk.one(walk.list)) and said(walk) == ([NOTHING] if place == "an artist" else [])


@pytest.mark.parametrize("place", ROOTS)
def test_the_first_page_of_files_has_no_arrow_so_its_list_keeps_the_focus(page, timers, place):
    walk = page(place, ROOTS[place])
    assert said(walk) == [NOTHING] and not seen(walk) and walk.can_focus(walk.one(walk.list))
    walk.at = ""
    assert not walk.holds(timers("lm_empty_focus").findtext("start"))


@pytest.mark.parametrize("place, words, number", [("files of videos", NOTHING, None), ("add-ons", NOTHING, None), ("an artist", NOTHING, "5391"), ("albums", NO_MUSIC, "5391"),
                                                  ("a folder of music", NOTHING, None), ("a genre", NOTHING, None), ("tracks", NO_MUSIC, "5390"), ("a station", NOTHING, "5390")])
def test_where_it_stands(page, place, words, number):
    walk = page(place)
    assert said(walk) == [words]
    text = next(one for one in walk.root.iter("control") if one.get("type") == "label" and walk.shown(one) and walk.value(one.findtext("label", "")) == words)
    if number:
        assert text.get("id") == number
    else:
        middle = number_of(text, "left") + number_of(text, "width") / 2
        icon = walk.parents[text].find("control[@type='image']")
        assert middle == number_of(icon, "left") + number_of(icon, "width") / 2 == 660 and number_of(text, "top") == 384


def beside_the_cover(walk):
    """What is drawn above the songs: the cover, the lines and the buttons."""
    return [one for one in walk.one("5200").iter("control") if one.get("type") not in ("group", "grouplist") and one.get("id") != "5390" and walk.shown(one)]


@pytest.mark.parametrize("place", ["a folder of music", "a genre", "tracks"])
def test_an_empty_page_of_songs_has_no_cover_and_no_buttons(page, place):
    """There is nothing to play."""
    walk = page(place)
    assert beside_the_cover(walk) == [] and not walk.takes_focus(walk.one(PLAY))
    filled = page(place, empty=False)
    assert "$VAR[LM_HeadPlaceholder]" in [one.findtext("texture") for one in beside_the_cover(filled)] and filled.can_focus(filled.one(PLAY))


def test_an_empty_station_keeps_its_cover_and_its_buttons(page, emptied):
    walk = page("a station")
    assert walk.shown(walk.one("5390")) and beside_the_cover(walk) == beside_the_cover(page("a station", empty=False)) != []
    assert walk.point(ARROW).key("ondown").at == LISTEN and walk.refused == []
    lost = emptied("a station")
    assert lost.shown(lost.one(lost.at)) and "5300" in lost.groups(lost.at)


# the focus

STARTS = [(place, None) for place in PLACES] + [(place, number) for place in ("a folder of music", "a genre") for number in (PLAY, "602", "603")]


@pytest.mark.parametrize("place, start", STARTS)
def test_the_focus_that_is_lost_goes_to_the_arrow(emptied, timers, place, start):
    """Kodi takes the focus from a list that cannot have it any more, when an empty folder opens and when a list empties under it. It leaves it on a round button,
    which the group around it hides."""
    walk, timer = emptied(place, start=start), timers("lm_empty_focus")
    assert walk.at in ("", CATCHER, "602", "603")
    walk.refused.clear()
    assert walk.holds(timer.findtext("start")) and not walk.holds(timer.findtext("stop"))
    walk.facts |= {"Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(lm_empty_focus),1)"}
    assert walk.holds(timer.findtext("stop")), "it tries again when the arrow did not get it"
    walk.facts -= {"Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(lm_empty_focus),1)"}
    walk.run(actions(timer, "onstart"))
    assert walk.look().at == ARROW and walk.refused == []
    assert not walk.holds(timer.findtext("start")) and walk.holds(timer.findtext("stop")), "it can start again"


@pytest.mark.parametrize("button", ["618", "619"])
def test_a_button_of_a_folder_with_folders_does_not_keep_the_focus_on_an_empty_page(page, timers, button):
    walk = page("a folder of music", "Container.HasFolders", empty=False).point(button)
    walk.facts -= {"Container.HasFolders", some(walk.list)}
    walk.facts |= {none(walk.list), parent(walk.list)}
    assert walk.look().at == button and not walk.shown(walk.one(button))
    assert walk.holds(timers("lm_empty_focus").findtext("start"))
    walk.run(actions(timers("lm_empty_focus"), "onstart"))
    assert walk.look().at == ARROW and walk.refused == []


@pytest.mark.parametrize("place, button", [("albums", PLAY), ("albums", "602"), ("albums", "603"), ("albums", "618"), ("tracks", "618")])
def test_the_focus_of_a_button_that_has_gone_finds_the_chips_of_an_empty_tab(page, timers, place, button):
    walk, timer = page(place), timers("lm_music_focus")
    walk.at = button
    assert walk.look().at == button and not walk.shown(walk.one(button)) and walk.holds(timer.findtext("start"))
    walk.run(actions(timer, "onstart"))
    assert walk.look().at == CHIPS and walk.refused == []


@pytest.mark.parametrize("place", [*PLACES, *TABS])
def test_a_player_bar_that_goes_leaves_no_focus_behind_on_an_empty_page(page, timers, place):
    walk = page(place, "Player.HasAudio")
    walk.run(actions(timers("lm_empty_here"), "onstart"))
    walk.point(BAR).facts -= {"Player.HasAudio"}
    assert walk.look().at == BAR and not walk.shown(walk.one(BAR))
    going, = (timer for timer in map(timers, ("lm_music_focus", "lm_bar_gone")) if walk.holds(timer.findtext("start")))
    walk.run(actions(going, "onstart"))
    if walk.refused:
        walk.at = ""  # Kodi takes the focus from the one before first
    if walk.holds(timers("lm_empty_focus").findtext("start")):
        walk.run(actions(timers("lm_empty_focus"), "onstart"))
    assert walk.look().at == (CHIPS if place in TABS else ARROW)


@pages
def test_ok_before_the_arrow_has_the_focus_opens_nothing(emptied, place):
    walk = emptied(place)
    assert not walk.at or walk.click().done == []


@pages
def test_an_empty_folder_that_is_opened_with_the_arrow_leaves_the_focus_there(emptied, place):
    assert emptied(place, start=ARROW).at == ARROW


@pytest.mark.parametrize("place", ["files of music", "a folder of music", "an artist", "a genre"])
def test_a_key_without_a_focus_finds_what_is_seen_on_a_page_of_the_music(page, place):
    """As after the pointer has left everything."""
    walk = page(place, empty=False)
    walk.key("ondown")
    assert walk.at and walk.shown(walk.one(walk.at))


@pages
def test_the_focus_is_taken_from_nowhere_else(page, timers, place):
    start = timers("lm_empty_focus").findtext("start")
    for number in ("9001", BAR, ARROW):
        assert not page(place, "Player.HasAudio").point(number).holds(start), number
    lost = page(place)
    for reason in (DIALOG, POINTER):
        lost.at = ""
        lost.facts |= {reason}
        assert not lost.holds(start), reason
        lost.facts -= {reason}
    filled = page(place, empty=False)
    filled.at = ""
    assert not filled.holds(start)


@pages
def test_the_empty_part_of_the_header_keeps_only_the_pointer(page, timers, place):
    """Right from the side menu can lead there when every group has forgotten its control."""
    walk = page(place).point(CATCHER)
    assert walk.holds(timers("lm_empty_focus").findtext("start"))
    walk.facts |= {POINTER}
    assert not walk.holds(timers("lm_empty_focus").findtext("start"))


@pages
def test_the_focus_goes_back_to_the_list_when_something_comes(page, timers, place):
    walk, timer = page(place), timers("lm_empty_here")
    assert walk.holds(timer.findtext("start")) and not walk.holds(timer.findtext("stop"))
    walk.point(ARROW)
    walk.facts -= {none(walk.list), parent(walk.list)}
    assert not walk.holds(timer.findtext("stop")), "Kodi is reading the folder"
    walk.facts |= {some(walk.list)}
    assert walk.holds(timer.findtext("stop")) and not walk.holds(timer.findtext("start"))
    walk.run(actions(timer, "onstop"))
    assert walk.at == (PLAY if walk.list == "51" else walk.list) and walk.refused == [], "on a page with songs that is where the focus begins"


@pages
def test_who_has_left_the_arrow_stays_where_he_is(page, timers, place):
    for number in ("9001", BAR):
        walk = page(place, "Player.HasAudio", empty=False)
        walk.at = number
        walk.run(actions(timers("lm_empty_here"), "onstop"))
        assert walk.at == number
    elsewhere = page(place, "Window.IsActive(home)", empty=False)
    elsewhere.facts -= set(PLACES[place][1])
    elsewhere.at = ARROW
    assert elsewhere.holds(timers("lm_empty_here").findtext("stop")) and elsewhere.due(actions(timers("lm_empty_here"), "onstop")) == []


@pytest.mark.parametrize("place", TABS)
def test_a_tab_that_comes_after_an_empty_page_gives_the_focus_itself(page, timers, place):
    walk = page(place, empty=False)
    walk.at = ARROW
    assert walk.holds(timers("lm_empty_here").findtext("stop")) and walk.due(actions(timers("lm_empty_here"), "onstop")) == []


# the ways

@pages
@pytest.mark.parametrize("start", [ARROW, CATCHER])
def test_down_leads_to_the_player_bar_or_nowhere(page, timers, place, start):
    walk = page(place).point(start)
    ways = {"7","8", "9", "5"} if place == "add-ons" else {start}
    assert walk.key("ondown").at in ways and walk.refused == []
    for _ in range(3):
        walk.key("ondown")
    assert walk.refused == [] and walk.at in ways
    walk = page(place, "Player.HasAudio")
    walk.run(actions(timers("lm_empty_here"), "onstart"))
    walk.point(start)
    for _ in range(3):
        if walk.at != BAR:
            before = walk.at
            walk.key("ondown")
    assert walk.at == BAR and walk.refused == []
    walk.key("onup")
    assert walk.at == (before if before != CATCHER else ARROW) and walk.refused == []


@pages
def test_the_side_menu_leads_back_to_the_page(page, place):
    walk = page(place).point(ARROW).point("9001").key("onright")
    assert walk.at in walk.numbered and "9000" not in walk.groups(walk.at) and walk.refused == []


@pages
def test_every_way_back_from_the_arrow_is_there(page, place):
    walk = page(place).point(ARROW)
    assert walk.click().done in (["closed"], ["NotifyAll(script.lexmedia,music_back)"])


@pytest.mark.parametrize("place", ["a folder of music", "a genre"])
def test_an_empty_page_of_songs_does_not_begin_on_play(page, timers, place):
    opens = actions(timers("lm_page"), "onstart")
    assert "SetFocus(601)" in page(place, empty=False).due(opens) and "SetFocus(601)" not in page(place).due(opens)


# the tabs of the music

@pytest.mark.parametrize("place", TABS)
def test_a_tab_opens_with_the_focus_on_its_chip(page, place):
    walk = page(place, empty=False)
    walk.focus(walk.root.findtext("defaultcontrol"))
    assert walk.at == CHIPS


@pytest.mark.parametrize("place", TABS)
def test_an_empty_tab_shows_no_tile_and_the_focus_is_on_the_chips(emptied, timers, place):
    walk = emptied(place)
    assert not seen(walk) and not walk.can_focus(walk.one(walk.list))
    assert walk.at == CHIPS and walk.refused == [], "at once"
    walk.at = ""
    assert walk.holds(timers("lm_empty_focus").findtext("start"))
    walk.run(actions(timers("lm_empty_focus"), "onstart"))
    assert walk.at == CHIPS
    assert walk.key("ondown").at == CHIPS and walk.refused == []
    walk.facts |= {"Player.HasAudio"}
    assert walk.key("ondown").at == BAR and walk.refused == []


def test_the_focus_of_an_arrow_that_has_gone_finds_the_chips_of_an_empty_tab(page, timers):
    """Kodi leaves it on the arrow when only the group around that hides, and would give it back to the arrow too."""
    walk = page("albums", "ControlGroup(5210).HasFocus")
    walk.at = ARROW
    walk.run(actions(timers("lm_music_focus"), "onstart"))
    assert walk.at == CHIPS and walk.refused == []


@pages
def test_a_list_with_something_in_it_is_not_empty_while_the_entry_goes(page, place):
    """The setting is off at once, the entry goes when Kodi has read the list again."""
    walk = page(place, parent(PLACES[place][3]), empty=False)
    assert seen(walk) and said(walk) == [] and walk.can_focus(walk.one(walk.list))


@pages
def test_the_text_is_on_the_screen(page, place):
    walk = page(place)
    text = next(one for one in walk.root.iter("control") if one.get("type") == "label" and walk.shown(one) and walk.value(one.findtext("label", "")) == NOTHING)
    assert 56 < number_of(text, "top") < 720 - 66 and float(text.findtext("width")) / SCALE >= 600
