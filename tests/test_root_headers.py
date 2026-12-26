"""Files, the search, the favourites and Live TV without channels have the header of all pages: a first page without the arrow, a folder in Files with it."""
import xml.etree.ElementTree as ET

import pytest
from builder.template import SCALE
from kodi_walk import Walk
from test_kodi_skin_appearance import BODY, TITLE
from test_kodi_skin_appearance import width as width_of_text
from test_page_header import control, number_of, stands_at

from builder.assemble import without_expressions

CATCHER, ARROW, MENU = "5291", "9980", ("9009", "9001", "9005", "9008")
VIDEO, MUSIC, SEARCH, FAVOURITES, LIVE_TV, PLAYING = ("MyVideoNav.xml", "MyMusicNav.xml", "Custom_1107_SearchDialog.xml", "MyFavourites.xml", "Custom_1171_LexMediaLiveTv.xml",
                                                      "MyPlaylist.xml")
ROOT = {VIDEO: "String.IsEqual(Container.FolderPath,sources://video/)", MUSIC: "String.IsEqual(Container.FolderPath,sources://music/)"}
LIST = {VIDEO: "50", MUSIC: "52"}
HERE = {VIDEO: "Window.IsActive(videos)", MUSIC: "Window.IsActive(music)"}
EMPTY_PATH = "String.IsEmpty(Container.FolderPath)"
SAME = "String.IsEqual(Container.FolderPath,Window(home).Property(lm.files.path))"
NO_TEXT = "String.IsEmpty(Control.GetLabel(2).index(1))"


def files(built, window, *facts, **properties):
    own = {"lm.music.files": "1"} if window == MUSIC else {}
    return Walk(built, window, own | {name.replace("_", "."): value for name, value in properties.items()}, (HERE[window], *facts))


def names(walk):
    return [one.findtext("label") for one in walk.root.iter("control") if one.findtext("font") == "lm_page_name" and walk.shown(one)]


def pills(walk):
    """The pills that are seen: that of the playing screen is there once more, to keep its room in the header."""
    rows = [walk.parents[one] for one in walk.root.iter("control") if one.get("id") == "5290"]
    return [row for row in rows if walk.shown(walk.parents[row]) and row.find("animation") is None]


def catchers(walk):
    return [one for one in walk.root.iter("control") if one.get("id") == CATCHER and walk.shown(one)]


ALWAYS_THERE = {"true", "!Window.IsActive(tvchannels)"}  # the second: Kodi has two windows of that file, one for TV and one for the radio


@pytest.mark.parametrize("window", [VIDEO, MUSIC, SEARCH, FAVOURITES, LIVE_TV, PLAYING, "Home.xml", "AddonBrowser.xml", "MyPVRChannels.xml", "EventLog.xml", "FileManager.xml", "SettingsCategory.xml",
                                    "SettingsProfile.xml", "SettingsSystemInfo.xml", "SkinSettings.xml", "Custom_1140_LexMediaLibrary.xml", "Custom_1141_LexMediaPage.xml",
                                    "Custom_1143_LexMediaPlaylist.xml"])
def test_a_focus_that_is_lost_does_not_go_to_a_control_in_a_hidden_group(skin_built, window):
    """Kodi gives it to the default control of the window and asks only that one whether it is shown, not the groups around it."""
    walk = Walk(skin_built, window)
    default = walk.numbered[walk.root.findtext("defaultcontrol")]
    asked = {without_expressions(group.findtext("visible")) for one in default for group in walk.above(one) if group.tag == "control" and group.findtext("visible")}
    assert default and {condition.strip("[]").replace("![", "!") for condition in asked} <= ALWAYS_THERE


# one header, never two

ALBUMS_ROOT = "String.IsEqual(Container.FolderPath,plugin://script.lexmedia/albums)"


@pytest.mark.parametrize("window, properties, facts, name, arrow", [
    (VIDEO, {}, (ROOT[VIDEO],), "$VAR[LM_FilesHeading]", False), (VIDEO, {}, (), "$VAR[LM_FilesHeading]", True),
    (MUSIC, {"lm.music.files": "1"}, (ROOT[MUSIC],), "$VAR[LM_FilesHeading]", False), (MUSIC, {"lm.music.files": "1"}, (), "$VAR[LM_FilesHeading]", True),
    (MUSIC, {"lm.music.files": "1"}, ("Container.HasFolders",), "$VAR[LM_FilesHeading]", True),
    (MUSIC, {}, (ALBUMS_ROOT, "String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)"), None, False),
    (MUSIC, {}, ("Container.HasFolders",), "$VAR[LM_MusicPageName]", True), (MUSIC, {}, (), "$VAR[LM_MusicPageName]", True),
    (SEARCH, {}, (NO_TEXT,), None, False), (SEARCH, {}, (), None, False),
    (FAVOURITES, {}, (), "$LOCALIZE[1036]", False), (LIVE_TV, {}, (), "$LOCALIZE[31942]", False), (PLAYING, {}, (), "$LOCALIZE[31944]", True),
    (PLAYING, {"lm.queue.open": "1"}, (), "$LOCALIZE[31944]", True)])
def test_a_page_has_exactly_one_header(skin_built, window, properties, facts, name, arrow):
    walk = Walk(skin_built, window, properties, facts)
    assert names(walk) == ([name] if name else [])
    assert len(pills(walk)) == len(catchers(walk)) == 1
    assert (walk.one(ARROW) is not None and walk.shown(walk.one(ARROW))) is arrow


@pytest.mark.parametrize("window, name", [(FAVOURITES, "$LOCALIZE[1036]"), (LIVE_TV, "$LOCALIZE[31942]")])
def test_a_first_page_says_its_name_at_88(skin_built, window, name):
    walk = Walk(skin_built, window)
    label, = (one for one in walk.root.iter("control") if one.findtext("label") == name and one.findtext("font") == "lm_page_name")
    assert (number_of(label, "left"), number_of(label, "top"), number_of(label, "height")) == (88, 8, 40)
    assert [one.findtext("label") for one in control(walk.root, "5000").iter("control")].count(name) == 1, "said once"


@pytest.mark.parametrize("window, content", [(FAVOURITES, "50"), (LIVE_TV, "1171")])
def test_the_empty_part_of_a_first_page_leads_into_it(skin_built, window, content):
    for key in ("ondown", "onleft", "onright", "onup"):
        assert Walk(skin_built, window).point(CATCHER).key(key).at == content
    walk = Walk(skin_built, window).point("9001")
    walk.focus("5000")
    assert walk.at == content, "the menu leads to the content and not to a header nobody sees"
    order = [one.get("id") for one in walk.root.iter("control")]
    assert order.index(content) < order.index(CATCHER) < order.index("9000")


# files

@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_name_of_a_first_page_of_files(skin_built, window):
    said = files(skin_built, window, ROOT[window]).variable("LM_FilesHeading")
    assert said == f"$LOCALIZE[744] / $LOCALIZE[{3 if window == VIDEO else 2}]"


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_name_of_a_folder_is_its_way_once_that_is_there(skin_built, window):
    now, way = "$LOCALIZE[744]$INFO[Container.FolderName, / ,]", "$INFO[Window(home).Property(lm.files.way)]"
    said = lambda *facts, **held: files(skin_built, window, *facts, **held).variable("LM_FilesHeading")
    assert said() == now
    media, other = ("video", "music") if window == VIDEO else ("music", "video")
    held = {"lm_files_way": "Files / Video / Films", "lm_files_media": media}
    assert said(SAME, **held) == way
    assert said(**held) == now, "the way of the folder before"
    assert said(SAME, **held | {"lm_files_media": other}) == now, "a folder can be a source of both kinds"
    assert said(SAME, lm_files_media=media) == now, "a folder without a way"
    assert said(ROOT[window], **held) != way


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_arrow_of_files_is_back(skin_built, window):
    walk = files(skin_built, window).point(ARROW)
    assert walk.click().done == ["closed"], "Kodi's own Back: one folder up, and out at the folder the window was opened with"
    assert files(skin_built, window).point(ARROW).key("onleft").at in MENU
    for number in (ARROW, CATCHER):
        assert files(skin_built, window).point(number).key("ondown").at == LIST[window]
    assert files(skin_built, window).point(CATCHER).key("onleft").at == files(skin_built, window).point(CATCHER).key("onright").at == ARROW


def opened_again(walk):
    walk.run([(action.get("condition"), action.text) for action in walk.root.findall("onload")])
    return walk


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
@pytest.mark.parametrize("left_from", [ARROW, CATCHER])
def test_a_folder_left_by_the_arrow_opens_on_its_list_the_next_time(skin_built, window, left_from):
    """Kodi gives a window the control back that had the focus as it was left. On the arrow OK would leave at once."""
    assert opened_again(files(skin_built, window).point(left_from)).at == LIST[window]


def test_the_list_of_files_keeps_its_row_when_the_window_comes_back(skin_built):
    walk = files(skin_built, VIDEO).point(LIST[VIDEO])
    assert walk.due([(action.get("condition"), action.text) for action in walk.root.findall("onload")]) == ["SetFocus(50)"], "no row is named, so Kodi keeps the one of the film"


def test_the_bar_keeps_the_focus_when_files_come_back(skin_built):
    walk = files(skin_built, VIDEO, "Player.HasAudio").point("8000")
    assert opened_again(walk).at == "8000"


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_up_from_the_first_row_of_files(skin_built, window):
    assert files(skin_built, window).point(LIST[window]).key("onup").at == ARROW
    assert files(skin_built, window, ROOT[window]).point(LIST[window]).key("onup").at == LIST[window]
    assert files(skin_built, window, EMPTY_PATH).point(LIST[window]).key("onup").at == LIST[window], "before Kodi has read the folder"
    walk = files(skin_built, window, ROOT[window])
    assert not [way for when, way in walk.ways(walk.one(LIST[window]), "onup") if way == ARROW and walk.holds(when)], "nothing names an arrow that is not there"


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_empty_part_of_the_first_page_of_files_leads_to_the_list(skin_built, window):
    for key in ("ondown", "onleft", "onright", "onup"):
        assert files(skin_built, window, ROOT[window]).point(CATCHER).key(key).at == LIST[window]


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_menu_leads_to_the_list_of_files(skin_built, window):
    walk = files(skin_built, window)
    walk.point("9001").focus("5000")
    assert walk.at == LIST[window]


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_list_of_files_and_its_strip_stay_where_they_were(skin_built, window):
    walk = files(skin_built, window)
    rows = walk.one(LIST[window])
    assert [number_of(rows, side) for side in ("left", "top", "width", "height")] == [88, 68, 1144, 640]
    strip = next(one for one in walk.root.iter("control") if one.get("type") == "group" and one.find("control/texture") is not None
                 and one.findtext("control/texture") == "lexmedia/white.png" and number_of(one, "height") == 68)
    assert (number_of(strip, "left"), number_of(strip, "width")) == (72, 1208) and walk.shown(strip)
    order = [*walk.root.iter("control")]
    assert order.index(rows) < order.index(strip) < min(order.index(one) for one in catchers(walk))


def timer(built, name):
    return next(one for one in ET.parse(built / "xml/Timers.xml").findall("timer") if one.findtext("name") == name)


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_way_is_asked_for_when_the_folder_changes_and_not_again(skin_built, window):
    one = timer(skin_built, "lm_file_way")
    runs = lambda *facts, **held: (files(skin_built, window, *facts, **held).holds(one.findtext("start")), files(skin_built, window, *facts, **held).holds(one.findtext("stop")))
    assert runs() == (True, False)
    media, other = ("video", "music") if window == VIDEO else ("music", "video")
    assert runs(SAME, lm_files_media=media) == (False, True) and runs(ROOT[window]) == (False, True)
    assert runs(SAME, lm_files_media=other) == (True, False)
    assert runs(EMPTY_PATH)[0] is False
    assert [action.text for action in one.findall("onstart")] == ["NotifyAll(script.lexmedia,file_way)"]
    elsewhere = Walk(skin_built, window, {}, ("Window.IsActive(home)",))
    assert (elsewhere.holds(one.findtext("start")), elsewhere.holds(one.findtext("stop"))) == (False, True)


def test_a_page_of_the_music_window_asks_for_no_way(skin_built):
    walk = Walk(skin_built, MUSIC, {}, (HERE[MUSIC],))
    assert not walk.holds(timer(skin_built, "lm_file_way").findtext("start"))


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
@pytest.mark.parametrize("lost", [ARROW, CATCHER])
def test_the_focus_of_the_arrow_that_has_gone_goes_to_the_list(skin_built, window, lost):
    walk, one = files(skin_built, window).point(lost), timer(skin_built, "lm_files_focus")
    assert not walk.holds(one.findtext("start")), "it stays while the arrow is there"
    walk.facts |= {ROOT[window], "ControlGroup(5220).HasFocus"}
    assert walk.holds(one.findtext("start")) and not walk.holds(one.findtext("stop"))
    walk.run([(action.get("condition"), action.text) for action in one.findall("onstart")])
    assert walk.at == LIST[window]


@pytest.mark.parametrize("window", [VIDEO, MUSIC])
def test_the_group_of_the_arrow_is_the_one_the_timer_asks_for(skin_built, window):
    walk = files(skin_built, window)
    assert "5220" in [one.get("id") for one in walk.above(walk.one(ARROW))]


# search

FIELD, CLOSE = "2", "3"
END = 1052  # 16 before the widest pill of a header without buttons
MERIDIEMS = ("AM", "PM", "오전", "오후", "上午", "下午")  # of the regions in Kodi's language add-ons


@pytest.fixture
def search(skin_built):
    def opened(*facts, **properties):
        return Walk(skin_built, SEARCH, {name.replace("_", "."): value for name, value in properties.items()}, facts)
    return opened


def outlines(walk):
    return [one for one in walk.root.iter("control") if (one.findtext("texture") or "").startswith("lexmedia/xml/outline")]


def test_the_field_stands_in_the_header_as_high_as_everything_there(search):
    walk = search()
    found = outlines(walk)
    assert len(found) == 2
    for one in found:
        assert [number_of(one, side) for side in ("left", "top", "width", "height")] == [88, 8, END - 88, 40]
        assert one.find("texture").get("border") == "30,0,30,0", "the round end is half the height"
    field = walk.one(FIELD)
    assert (number_of(field, "left"), number_of(field, "top"), number_of(field, "height")) == (88, 8, 40)
    touched = field.find("hitrect")
    assert [float(touched.get(side)) / SCALE for side in "xywh"] == [88, 8, END - 88, 40]


def test_the_outline_is_drawn_for_that_height():
    from builder.areas import library
    pieces = library.shape_textures(lambda dp: round(dp * SCALE))
    for name in ("outline", "outline_focus"):
        assert pieces[name].shape[0] == round(40 * SCALE) and pieces[name].shape[1] > 2 * 20 * SCALE


@pytest.mark.parametrize("meridiem", MERIDIEMS)
def test_the_field_ends_before_the_widest_pill_of_every_clock(meridiem):
    pill = 2 * 16 + 28 + width_of_text(f"188°   88:88 {meridiem}", TITLE)
    assert END + 8 <= 1232 - pill


def test_the_text_keeps_its_place_in_the_field(search):
    walk = search()
    field, icon = walk.one(FIELD), next(one for one in walk.root.iter("control") if one.findtext("texture") == "lexmedia/icons/Search.png" and number_of(one, "width") == 24)
    place = next(one for one in walk.root.iter("control") if one.findtext("label") == "$LOCALIZE[31250]")
    cursor = round(width_of_text("|", BODY))
    assert number_of(field, "textoffsetx") == 44
    assert (number_of(place, "left"), number_of(place, "top"), number_of(place, "height")) == (pytest.approx(88 + 44 + cursor, abs=0.4), 8, 40)
    assert (number_of(icon, "left"), number_of(icon, "top")) == (100, 16), "in the middle of the height"
    spinner = next(one for one in walk.root.iter("control") if one.get("type") == "group" and one.findtext("control/texture") == "lexmedia/spinner.png" and one.get("id") is None)
    close = stands_at(walk.root, CLOSE)
    assert (number_of(spinner, "left") + 24 + 8, number_of(spinner, "top")) == (close[0], 16)
    assert number_of(place, "left") + number_of(place, "width") <= number_of(spinner, "left")


def test_close_stands_at_the_end_of_the_field_and_is_reached_by_all_three(search):
    walk = search()
    close = walk.one(CLOSE)
    assert (stands_at(walk.root, CLOSE), number_of(close, "width"), number_of(close, "height")) == ((END - 40, 8), 40, 40)
    assert walk.point(FIELD).key("onright").at == CLOSE and walk.key("onright").at == CLOSE and walk.key("onleft").at == FIELD
    assert search().click(CLOSE).done == ["NotifyAll(script.lexmedia,clear)"]
    assert search(NO_TEXT).point(FIELD).key("onright").at == FIELD
    order = [one.get("id") for one in walk.root.iter("control")]
    assert order.index(CATCHER) < order.index(FIELD) < order.index(CLOSE), "the pointer finds what was drawn last"


def test_the_header_lies_over_the_results_that_slide_under_it(search):
    walk = search()
    order = [*walk.root.iter("control")]
    catcher, results = control(walk.root, CATCHER), control(walk.root, "5100")
    assert [number_of(catcher, side) for side in ("left", "top", "width", "height")] == [72, 0, 1208, 56]
    strip = next(one for one in order if one.findtext("texture") == "lexmedia/white.png" and number_of(one, "width") == 1208)
    assert (number_of(strip, "left"), number_of(strip, "height")) == (72, 104)
    assert order.index(results) < order.index(strip) < order.index(catcher)


def test_chips_and_results_have_moved_up(search):
    walk = search()
    assert stands_at(walk.root, "320") == (88, 56)
    rows = control(walk.root, "5100")
    assert (number_of(rows, "top"), number_of(rows, "height")) == (104, 616)


FOUND, KINDS = {"lm_r_0_name": "A film"}, {"lm_q_many": "1"}


@pytest.mark.parametrize("facts, held, below", [
    ((), FOUND, "1000"), ((), FOUND | KINDS, "321"), ((NO_TEXT,), {}, FIELD), ((), {}, FIELD), ((NO_TEXT,), FOUND | KINDS, FIELD), (("Player.HasAudio",), {}, "8000"),
    (("Player.HasAudio", NO_TEXT), {}, "8000")])
def test_down_from_beside_the_field_finds_the_first_thing_there(search, facts, held, below):
    walk = search(*facts, **held).point(CATCHER).key("ondown")
    assert walk.at == below
    if below == "8000":
        assert walk.properties["lm.before.bar"] == FIELD, "the way back from the bar"
    if NO_TEXT not in facts:
        assert search(*facts, **held).point(CLOSE).key("ondown").at == below


def test_beside_the_field_the_keys_lead_to_it(search):
    assert search().point(CATCHER).key("onleft").at == search().point(CATCHER).key("onup").at == FIELD
    walk = search(lm_menu="open").point(CATCHER)
    assert "lm.menu" not in walk.properties, "Back from there is not Back from the menu"
    assert search().click(CATCHER).done == []
