"""The weather and the time in the corner of every header are a button that opens their menu. It stands apart from the buttons of the page."""
import xml.etree.ElementTree as ET

import pytest
from builder.areas.shared import EMPTY_PART, PILL, PILL_ICON, HeaderPlace
from builder.assemble import names, text_width
from kodi_walk import Walk
from test_empty_folders import none, parent, timers  # noqa: F401 - a fixture
from test_home_focus_after_menu import ALL_HIDDEN
from test_kodi_skin_appearance import TITLE
from test_kodi_skin_appearance import width as width_of_text
from test_page_header import number_of
from test_playing_header import SONG, SONGS, STATES

HEADS = names()["HEADS"]
OFF = ("Skin.HasSetting(no_clock)",)
WEATHER = ("Weather.IsFetched",)
PILL, ICON, CATCHER, ARROW = str(PILL), str(PILL_ICON), str(EMPTY_PART), "9980"
MENU = "NotifyAll(script.lexmedia,clock_menu)"
MUSIC, VIDEOS = "Window.IsActive(music)", "Window.IsActive(videos)"
FILES = {"lm.music.files": "1"}
TABS = "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums)", "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)"
VIDEO_ROOT, MUSIC_ROOT = (f"String.IsEqual(Container.FolderPath,sources://{kind}/)" for kind in ("video", "music"))
SETTINGS = {"lm.settings.1": "general", "lm.settings.at": "1", "lm.settings.row": "5101"}
TV = "Window.IsActive(tvchannels)"
NO_TEXT = "String.IsEmpty(Control.GetLabel(2).index(1))"

# page: (window, properties of Home, facts, what stands before the pill and leads to it with Right, where Down leads or None for elsewhere)
PAGES = {
    "home": ("Home.xml", {}, (), "117", None),
    "video": ("Custom_1140_LexMediaLibrary.xml", {}, (), "307", None),
    "folders of the library": ("Custom_1140_LexMediaLibrary.xml", {"Skin.String(library_tab)": "folders"}, (), "307", None),
    "folder of the library": ("Custom_1140_LexMediaLibrary.xml", {"Skin.String(library_tab)": "folders", "lm.folder.at": "smb%253A"}, ("Integer.IsGreater(Container(50).NumItems,0)",), "315", "50"),
    "music": ("MyMusicNav.xml", {}, (MUSIC, *TABS), "515", "50"),
    "radio": ("MyPVRChannels.xml", {}, ("Window.IsActive(radiochannels)",), "520", None),
    "channels": ("MyPVRChannels.xml", {}, (TV,), "543", "56"),
    "guide": ("MyPVRGuide.xml", {}, (), "544", None),
    "page": ("Custom_1141_LexMediaPage.xml", {"lm.p.kind": "movie"}, (), ARROW, None),
    "video information": ("DialogVideoInfo.xml", {}, (), ARROW, "8"),
    "editor": ("Custom_1144_LexMediaEdit.xml", {}, (), ARROW, None),
    "editor with changes": ("Custom_1144_LexMediaEdit.xml", {"lm.ed.dirty": "1"}, (), "1401", None),
    "playlist": ("Custom_1143_LexMediaPlaylist.xml", {}, (), ARROW, "1301"),
    "album": ("MyMusicNav.xml", {}, (MUSIC,), ARROW, "601"),
    "folder": ("MyMusicNav.xml", {}, (MUSIC, "Container.HasFolders"), "616", "50"),
    "files": ("MyVideoNav.xml", {}, (VIDEOS,), ARROW, "50"),
    "music files": ("MyMusicNav.xml", FILES, (MUSIC,), ARROW, "52"),
    "search": ("Custom_1107_SearchDialog.xml", {}, (), "3", "2"),
    "empty search": ("Custom_1107_SearchDialog.xml", {}, (NO_TEXT,), "2", "2"),
    "playing": ("MyPlaylist.xml", {}, SONG, "709", "701"),
    "nothing playing": ("MyPlaylist.xml", {"lm.last": "music"}, (), ARROW, "704"),
    "settings page": ("Settings.xml", SETTINGS, (), ARROW, "5101"),
    "kodi settings": ("SettingsCategory.xml", {}, (), ARROW, "-200"),
    "profiles": ("SettingsProfile.xml", {}, (), ARROW, "9500"),
    "system information": ("SettingsSystemInfo.xml", {}, (), ARROW, "95"),
    "event log": ("EventLog.xml", {}, (), ARROW, None),
    "skin settings": ("SkinSettings.xml", {}, (), ARROW, "10"),
    "add-on browser": ("AddonBrowser.xml", {}, (), ARROW, None),
    "file manager": ("FileManager.xml", {"lm.manager.list": "20"}, (), ARROW, "20")}
# first pages have nothing else to focus in the header: (window, properties, facts, the first row)
FIRST = {
    "first page of files": ("MyVideoNav.xml", {}, (VIDEOS, VIDEO_ROOT), "50"),
    "first page of music files": ("MyMusicNav.xml", FILES, (MUSIC, MUSIC_ROOT), "52"),
    "favourites": ("MyFavourites.xml", {}, (), "50"),
    "live tv": ("Custom_1171_LexMediaLiveTv.xml", {}, (), "1171"),
    "settings": ("Settings.xml", {}, (), "100")}
ROWS = {"SettingsCategory.xml": {3: [ET.fromstring('<control type="button" id="-200"/>')]}}


@pytest.fixture
def opened(skin_built):
    def walk(page, *facts, **properties):
        window, own, there, *_ = PAGES.get(page) or FIRST[page]
        return Walk(skin_built, window, own | {name.replace("_", "."): value for name, value in properties.items()}, (*there, *facts), ROWS.get(window, {}))
    return walk


def test_the_way_to_the_left_of_the_pill_is_a_number():
    """Left goes through the start of the pill, which takes no focus, and from such a control Kodi follows only a number: SetFocus there does nothing."""
    assert {page: str(head.left_of_pill) for page, head in HEADS.items() if not str(head.left_of_pill).isdigit()} == {}


def seen(walk):
    return bool(walk.at) and walk.shown(walk.one(walk.at)) and walk.can_focus(walk.one(walk.at))


# the place

def edges(walk, one):
    """(left, right) of a list that ends at its right edge."""
    return number_of(one, "left"), number_of(one, "left") + number_of(one, "width")


@pytest.mark.parametrize("page", [*PAGES, *FIRST])
def test_the_pill_stands_in_the_corner_of_every_page(opened, page):
    walk = opened(page)
    pill, = (one for one in walk.numbered[PILL] if walk.shown(one))
    row = walk.parents[pill]
    assert (row.get("type"), row.findtext("align"), row.findtext("orientation")) == ("grouplist", "right", "horizontal")
    assert edges(walk, row)[1] == 1232 and (number_of(row, "top"), number_of(row, "height")) == (8, 40)
    assert all(number_of(group, "left") == number_of(group, "top") == 0 for group in walk.above(row)), "drawn where it says"


@pytest.mark.parametrize("page", HEADS)
def test_24_stay_free_between_the_last_button_and_the_pill(skin_built, page):
    """The buttons stand in a list that ends at the corner too, whose last two entries keep the room: 8 between any two, 8 for itself and the width of the pill."""
    include = next(one for one in ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot().findall("include") if one.get("name") == f"LM_Header_{page}")
    rows = [one for one in include.findall("control[@type='grouplist']") if one.findtext("align") == "right"]
    assert len(rows) == bool(HEADS[page].buttons), "without a button nothing keeps a room"
    for row in rows:
        *_, last, space, room = [one for one in row if one.tag in ("control", "include")]
        assert last.get("content") in ("LM_RoundButton", "LM_SwitchHalf") and room.get("content") == "LM_HeaderStatusRoom"
        gap = number_of(row, "itemgap")
        assert (gap, 2 * gap + number_of(space, "width")) == (8, 24)
        assert space.findtext("visible") == "$EXP[lm_header_pill]", "without the pill the buttons stand in the corner"
        assert edges(None, row)[1] == 1232


def test_the_room_beside_the_buttons_is_as_wide_as_the_pill(opened):
    for facts in (WEATHER, (), (*WEATHER, *OFF)):
        walk = opened("video", *facts)
        pill = next(one for one in walk.numbered[PILL])
        row = walk.parents[pill]
        shown = [one for one in row.findall("control") if walk.shown(one)]
        width = sum(number_of(one, "width") for one in shown[:-1]) + (len(shown) - 1) * number_of(row, "itemgap")
        rooms = [one for one in walk.root.iter("control") if one.get("type") == "button" and one.get("id") not in (PILL, None) and one.findtext("label") == pill.findtext("label")]
        rooms = [one for one in rooms if not any(group.get("id") == "5320" for group in walk.above(one))]  # the header of a folder has its own
        assert len(rooms) == 2, "beside the buttons, and under the finger that taps the icon"
        for one in rooms:
            around = walk.parents[one]
            before = [other for other in around.findall("control") if other is not one and walk.shown(other)]
            assert sum(number_of(other, "width") for other in before) + len(before) * number_of(around, "itemgap") == width
            for side in ("font", "textoffsetx", "label"):
                assert one.findtext(side) == pill.findtext(side)
            assert one.find("width").attrib == pill.find("width").attrib and one.find("width").text == pill.find("width").text == "auto"


MERIDIEMS = ("AM", "PM", "오전", "오후", "上午", "下午")  # of the regions in Kodi's language add-ons


@pytest.mark.parametrize("meridiem", MERIDIEMS)
@pytest.mark.parametrize("degrees", ["188°", "188°F"])
@pytest.mark.parametrize("buttons", [0, 1, 2])
def test_the_left_part_ends_before_the_right_one_with_every_clock(meridiem, degrees, buttons):
    place = HeaderPlace()
    pill = 2 * 16 + 28 + width_of_text(f"{degrees}   88:88 {meridiem}", TITLE)
    assert place.left_end(buttons, text_width) <= 1232 - pill - (24 + buttons * 48 - 8 if buttons else 0)
    assert place.left_end(0, text_width) == 1052, "nothing moves on a page without buttons"


# the look

def test_the_pill_lights_up_like_the_chips_and_does_not_grow(opened):
    walk = opened("video", *WEATHER)
    pill = walk.one(PILL)
    row = walk.parents[pill]
    assert pill.find("texturefocus").get("colordiffuse") == "$VAR[LM_FocusFill]" and pill.findtext("texturefocus") == "lexmedia/xml/chip_on_end.png"
    assert pill.findtext("focusedcolor") == "$VAR[LM_FocusInk]" and not list(row.iter("animation"))

    def drawn():
        return {(one.findtext("texture"), one.find("texture").get("colordiffuse")) for one in row.iter("control") if one.get("type") == "image" and walk.shown(one)}
    icon = "$INFO[Window(Weather).Property(Current.FanartCode),weather/small/,.png]"
    assert drawn() == {("lexmedia/xml/chip_start.png", "$VAR[LM_Profile_surfaceHigh]"), (icon, "$VAR[LM_Profile_text]")}
    for number in (PILL, ICON):
        walk.at = number
        assert drawn() == {("lexmedia/xml/chip_on_start.png", "$VAR[LM_FocusFill]"), (icon, "$VAR[LM_FocusInk]")}


# the ways

def leads_in(walk, page):
    """The focus on what stands before the pill. A chip gets it with the row of chips."""
    return walk.point(PAGES[page][3])


@pytest.mark.parametrize("page", PAGES)
def test_right_leads_to_the_pill_and_left_back_the_same_way(opened, page):
    walk = leads_in(opened(page), page)
    before = walk.at
    assert walk.key("onright").at == PILL and seen(walk)
    assert walk.key("onright").at == PILL and walk.key("onup").at == PILL
    assert walk.key("onleft").at == before and seen(walk)
    assert not walk.refused


@pytest.mark.parametrize("page", PAGES)
def test_without_the_pill_right_leads_nowhere(opened, page):
    walk = leads_in(opened(page, *OFF), page)
    before = walk.at
    assert walk.key("onright").at == before and not walk.refused and not walk.done


@pytest.mark.parametrize("page", PAGES)
def test_down_and_back_from_the_pill_are_those_of_the_header(opened, page):
    *_, below = PAGES[page]
    walk = leads_in(opened(page), page).key("onright").key("ondown")
    assert below is None or walk.at == below
    for tag in ("ondown", "onback"):
        ours, wanted = opened(page).point(PILL).key(tag), opened(page).point(CATCHER).key(tag)
        assert ({PILL: CATCHER}.get(ours.at, ours.at), ours.done) == (wanted.at, wanted.done), tag


@pytest.mark.parametrize("page", ["home", "video", "music", "radio"])
def test_the_pill_notes_where_the_viewer_is_as_the_button_before_it_does(opened, page):
    """The way back to the page and what Back does ask for it."""
    told = lambda number: opened(page).point(number).properties
    assert told(PILL) == told(PAGES[page][3]) and told(PILL)["lm.at"] == "header"


@pytest.mark.parametrize("page, held, facts", [("home", {}, ALL_HIDDEN), ("video", {"Skin.String(library_tab)": "playlists"}, ()), ("editor", {}, ()), ("search", {}, (NO_TEXT,))])
def test_the_player_bar_gives_the_focus_back(opened, page, held, facts):
    """Where nothing else is below, Down leads to the bar, and what gets the focus back is noted before."""
    walk = opened(page, "Player.HasAudio", "Player.HasMedia", *facts)
    walk.properties.update(held)
    walk.point(PILL).key("ondown")
    assert walk.at == "8000" and walk.properties["lm.before.bar"] == PILL


@pytest.mark.parametrize("page", FIRST)
def test_up_from_the_first_row_of_a_first_page_leads_to_the_pill(opened, page):
    first = FIRST[page][-1]
    walk = opened(page).point(first)
    assert walk.key("onup").at == PILL and seen(walk)
    assert walk.key("onup").at == PILL and walk.key("onright").at == PILL
    assert walk.key("ondown").at == first
    walk.point(PILL)
    walk.key("onleft")
    assert walk.at.startswith("90"), "nothing stands before it but the side menu"


@pytest.mark.parametrize("page", FIRST)
def test_without_the_pill_up_from_the_first_row_leads_nowhere(opened, page):
    first = FIRST[page][-1]
    walk = opened(page, *OFF).point(first)
    assert walk.key("onup").at == first and not walk.refused


@pytest.mark.parametrize("page", [*PAGES, *FIRST])
def test_no_page_opens_on_the_pill(opened, page):
    """Kodi gives a window without a default of its own the control back that had the focus as it was left, before the actions of its opening."""
    def opens(walk):
        walk.run([(action.get("condition"), action.text) for action in walk.root.findall("onload")])
        return walk
    walk = opened(page)
    default = walk.root.find("defaultcontrol")
    walk.focus(default.text)
    assert opens(walk).at != PILL
    if default.get("always") == "true":
        return
    for lit in (PILL, ICON):
        for held in ({}, {"lm.return": "1"}, {"lm.home.opened": "1"}):
            walk = opened(page, *WEATHER)
            walk.properties.update(held)
            walk.at = lit
            assert opens(walk).at not in (PILL, ICON) and not walk.refused and (seen(walk) or walk.at == CATCHER), (lit, held)


def test_the_pointer_in_the_pill_leaves_the_settings_of_kodi_open(opened):
    """The columns glide by where the focus is."""
    walk = opened("kodi settings", lm_settings_inside="1")
    shifts = [one.get("condition") for one in walk.root.iter("animation") if one.get("effect") == "slide" and one.get("end") == f"{-594 * 1.5:g},0"]
    for number in (CATCHER, PILL):
        walk.point(number)
        assert any(walk.holds(condition) for condition in shifts), number


def test_the_focus_stays_on_the_pill_of_an_empty_page_of_the_music(opened, timers):
    """The timer that gives a lost focus to the arrow must not take it away."""
    walk = opened("album", none(51), parent(51))
    for number in (PILL, ICON):
        walk.at = number
        assert not walk.holds(timers("lm_empty_focus").findtext("start"))
    walk.at = ""
    assert walk.holds(timers("lm_empty_focus").findtext("start"))


# the pointer and the finger

@pytest.mark.parametrize("page", [*PAGES, *FIRST])
def test_a_click_anywhere_on_the_pill_opens_the_menu(opened, page):
    assert opened(page).click(PILL).done == [MENU]
    walk = opened(page, *WEATHER)
    icon, = (one for one in walk.numbered[ICON] if walk.shown(one))
    assert (number_of(icon, "width"), number_of(icon, "height")) == (28, 40)
    walk.focus(ICON)
    assert walk.at == PILL, "the icon gives the focus on"
    walk.run([(way.get("condition"), way.text) for way in icon.findall("onclick")])
    assert walk.done == [MENU] and walk.at == PILL


def test_the_pill_and_its_icon_lie_above_the_empty_part_of_the_header(opened):
    for page in (*PAGES, *FIRST):
        walk = opened(page, *WEATHER)
        order = [one for one in walk.root.iter("control") if walk.shown(one)]
        place = {number: next(at for at, one in enumerate(order) if one.get("id") == number) for number in (CATCHER, PILL, ICON)}
        assert place[CATCHER] < place[PILL] < place[ICON], page


def test_the_part_of_the_icon_is_there_only_with_the_weather(opened):
    walk = opened("video")
    assert not [one for one in walk.numbered[ICON] if walk.shown(one)]


# the pill goes

@pytest.mark.parametrize("page", [*PAGES, *FIRST])
def test_the_focus_does_not_stay_on_a_pill_that_has_gone(opened, page):
    """The menu lies over the page while both switches go off."""
    walk = opened(page).point(PILL)
    walk.facts |= {*OFF}
    walk.look()
    assert walk.at != PILL
    walk = opened(page, *OFF)
    walk.focus(PILL)
    walk.look()
    assert walk.at != PILL, "nor when a way leads there by its number"


# the queue

@pytest.fixture
def queue(skin_built):
    def walk(name="playing", **properties):
        facts, own = STATES[name]
        return Walk(skin_built, "MyPlaylist.xml", own | {name.replace("_", "."): value for name, value in properties.items()},
                    (*facts, SONGS, "Integer.IsGreater(Playlist.Length(music),0)"))
    return walk


@pytest.mark.parametrize("control", ["50", "911", "26", "912", "813", "811"])
def test_the_menu_over_the_open_queue_gives_the_focus_back(queue, control):
    walk = queue().point(control)
    assert walk.properties["lm.queue.open"] == "1"
    walk.point()
    walk.click(PILL)
    assert walk.done == [MENU] and walk.at == control, "where it was, before the menu opens"
    walk = queue().point(control)
    walk.facts |= {*WEATHER}
    walk.point()
    icon, = (one for one in walk.numbered[ICON] if walk.shown(one))
    walk.focus(ICON)
    assert walk.at == PILL
    walk.run([(way.get("condition"), way.text) for way in icon.findall("onclick")])
    assert walk.done == [MENU] and walk.at == control, "nor does a click on the icon leave it on the pill"


@pytest.mark.parametrize("control", ["50", "911"])
def test_every_key_from_the_pill_over_the_queue_leads_into_the_queue(queue, control):
    for key in ("onleft", "ondown"):
        walk = queue().point(control)
        assert walk.point(PILL).at == PILL and walk.properties["lm.queue.open"] == "1"
        assert walk.key(key).at == control, key
    for key in ("onup", "onright"):
        assert queue().point(control).point(PILL).key(key).at == PILL
    assert queue().point(control).point(PILL).key("onback").at == queue().point(control).key("onback").at == "708"
    from_bar = queue(lm_np_queue="1").point(control).point(PILL).key("onback")
    assert "Action(PreviousMenu)" in from_bar.done


def test_no_key_leads_from_the_open_queue_to_the_pill(queue):
    for start in ("50", "911", "26", "913", "21", "912", "813", "811", "812"):
        for key in ("onup", "ondown", "onleft", "onright"):
            walk = queue().point(start)
            assert walk.key(key).at != PILL, (start, key)


def test_the_queue_leaves_the_focus_to_the_pill_under_the_pointer(queue, timers):
    walk, timer = queue().point("50"), timers("lm_queue_focus")
    walk.facts.add("Window.IsActive(musicplaylist)")
    for number in (PILL, ICON):
        walk.at = number
        assert not walk.holds(timer.findtext("start")) and walk.holds(timer.findtext("stop"))
    walk.at = ""
    assert walk.holds(timer.findtext("start"))


def test_the_playing_screen_has_one_pill_that_stays_over_the_queue(queue):
    walk = queue()
    assert len(walk.numbered[PILL]) == 1 and "7001" not in walk.groups(PILL)
