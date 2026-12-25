"""The playing screen has the header of all pages, which goes with it when the queue comes up; the weather and the time stay over the queue."""
import re
import xml.etree.ElementTree as ET

import pytest
from builder.template import SCALE
from kodi_walk import Walk
from test_page_header import box, control, name_label, number_of, stands_at

FILE = "MyPlaylist.xml"
CATCHER, ARROW, DOTS, SEEK, PLAY = "5291", "9980", "709", "701", "704"
SONG = ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Player.Duration(secs),0)")
STREAM = SONG[:2]
STATION = (*STREAM, "PVR.IsPlayingRadio")
VISUALS = (*SONG, "Visualisation.Enabled")
SONGS = "Integer.IsGreater(Container(50).NumItems,0)"
QUEUE = ("50", "911", "26", "913", "21", "912", "811", "812", "5410", "5427")
STATES = {"playing": (SONG, {}), "radio": (STATION, {}), "a stream without a length": (STREAM, {}), "lyrics": (SONG, {"lm.lyrics": "1"}), "visualisation": (VISUALS, {}),
          "idle": ((), {"lm.last": "music"}), "idle radio": ((), {"lm.last": "radio"}), "a film": (("Player.HasMedia", "Player.HasVideo"), {})}
BELOW = dict.fromkeys(STATES, PLAY) | dict.fromkeys(("playing", "lyrics", "visualisation"), SEEK)
IDLE = ("idle", "idle radio")


@pytest.fixture
def screen(skin_built):
    def opened(name, **properties):
        facts, own = STATES[name]
        return Walk(skin_built, FILE, {**own, **properties}, facts)
    return opened


def pills(root):
    """The pill of the header, which only keeps its room there, and the one that is seen."""
    walked = {child: parent for parent in root.iter() for child in parent}
    rows = [walked[one] for one in root.iter("control") if one.get("id") == "5290"]
    inside = [one for one in control(root, 7001).iter("control")]
    return [row for row in rows if row in inside], [row for row in rows if row not in inside]


def test_the_header_has_the_arrow_the_name_and_the_dots(screen):
    root = screen("playing").root
    assert stands_at(root, ARROW) == (88, 8)
    label = name_label(root, "$LOCALIZE[31944]")
    left, top, wide, high = box(label)
    assert (left, top, high) == (140, 8, 40) and wide == pytest.approx(864, abs=1), "one button beside the pill"
    dots = control(root, DOTS)
    assert (number_of(dots, "width"), number_of(dots, "height")) == (40, 40)
    icons = [texture.text for texture in root.iter("texture") if texture.text]
    assert icons.count("lexmedia/icons/ArrowBack.png") == 2 and icons.count("lexmedia/icons/MoreVert.png") == 2, "at rest and lit"
    assert icons.count("lexmedia/icons/KeyboardArrowDown.png") == 1, "the arrow down is the queue's alone"


def test_the_old_arrow_down_is_gone_and_nothing_asks_for_it(skin_built, screen):
    assert not [one for one in screen("playing").root.iter("control") if one.get("id") == "712"]
    for file in ("MyPlaylist.xml", "Includes_LexMedia_Music.xml", "Timers.xml"):
        assert not re.search(r"\b712\b", (skin_built / "xml" / file).read_text()), file


@pytest.mark.parametrize("name", STATES)
def test_down_from_the_header_goes_to_the_first_thing_there(screen, name):
    for start in (ARROW, CATCHER, *(() if name in IDLE else (DOTS,))):
        assert screen(name).point(start).key("ondown").at == BELOW[name], start


@pytest.mark.parametrize("name", STATES)
def test_up_from_the_first_thing_goes_to_the_dots_or_with_nothing_playing_to_the_arrow(screen, name):
    assert screen(name).point(BELOW[name]).key("onup").at == (ARROW if name in IDLE else DOTS)


@pytest.mark.parametrize("name", ["playing", "lyrics", "visualisation"])
def test_up_from_play_and_from_the_knob_of_the_bar(screen, name):
    assert screen(name).point(PLAY).key("onup").at == SEEK
    assert screen(name).point("710").key("onup").at == DOTS


@pytest.mark.parametrize("name", STATES)
def test_every_button_of_the_screen_reaches_the_header_with_up(screen, name):
    for start in ("702", "703", "704", "705", "706", "707", "708"):
        walk = screen(name)
        if not walk.can_focus(walk.one(start)):
            continue
        walk.point(start)
        for _ in range(4):
            if walk.at in (ARROW, DOTS):
                break
            walk.key("onup")
        assert walk.at in (ARROW, DOTS), start


@pytest.mark.parametrize("name", STATES)
def test_the_ways_to_the_sides(screen, name):
    """No side menu stands beside this page."""
    assert "9000" not in [way.text for one in screen(name).root.iter("control") for way in one.findall("onleft")]
    assert screen(name).point(ARROW).key("onleft").at == ARROW and screen(name).point(ARROW).key("onup").at == ARROW
    assert screen(name).point(CATCHER).key("onleft").at == ARROW
    if name in IDLE:
        assert screen(name).point(ARROW).key("onright").at == ARROW and not screen(name).can_focus(screen(name).one(DOTS))
        return
    assert screen(name).point(ARROW).key("onright").at == screen(name).point(CATCHER).key("onright").at == DOTS
    assert screen(name).point(DOTS).key("onleft").at == ARROW and screen(name).point(DOTS).key("onright").at == DOTS


def test_right_of_repeat_is_nothing(screen):
    assert screen("playing").point("706").key("onright").at == "706"


def test_the_arrow_is_back_and_the_dots_open_the_menu(screen):
    assert screen("playing").click(ARROW).done == ["closed"]
    assert screen("playing").click(DOTS).done == ["NotifyAll(script.lexmedia,music_sheet|now)"]
    assert screen("playing").click(CATCHER).done == []


def test_the_header_lies_over_the_blurred_cover_without_a_strip_or_a_shade(screen):
    screened = control(screen("playing").root, 7001)
    assert not [texture for texture in screened.iter("texture") if texture.text in ("lexmedia/white.png", "lexmedia/fade_down.png") and texture.get("colordiffuse") == "$VAR[LM_Profile_background]"]


def test_nothing_of_the_song_stands_in_the_header_of_the_video_queue(screen):
    """Kodi draws its video playlist from the same file."""
    walk = screen("a film")
    screened = control(walk.root, 7001)
    said = [one.findtext("label") for one in screened.iter("control") if number_of(one, "top") + number_of(one, "height") <= 48 and one in list(screened) and one.findtext("label")]
    assert said == ["$LOCALIZE[31944]"]
    assert walk.click(DOTS).done == ["NotifyAll(script.lexmedia,music_sheet|now)"], "as before the header"


# the queue

def test_only_the_pill_stands_outside_what_the_queue_moves(screen):
    root = screen("playing").root
    (room,), (pill,) = pills(root)
    screened = control(root, 7001)
    for number in (CATCHER, ARROW, DOTS):
        assert control(root, number) in list(screened.iter("control")), number
    walk = screen("playing")
    assert not [one for one in walk.above(pill) for moved in one.findall("animation") if moved.get("effect") == "slide"]
    fades = [(moved.get("start"), moved.get("end"), moved.get("time"), moved.get("condition")) for moved in room.findall("animation[@effect='fade']")]
    assert fades == [("0", "0", "0", "true")] and not pill.findall("animation"), "the one in the header only keeps the dots at their place"


def test_the_pill_stands_where_the_header_has_it(screen):
    walk = screen("playing")
    rows = [walk.parents[pill] for pills_there in pills(walk.root) for pill in pills_there]
    assert len(rows) == 2
    for row in rows:
        left, top, wide, high = (number_of(row, side) for side in ("left", "top", "width", "height"))
        assert (left + wide, top, high) == (1232, 8, 40) and row.findtext("align") == "right" and wide >= 188


def test_the_pill_goes_with_the_window_and_under_what_covers_it(screen):
    walk = screen("playing")
    _, (pill,) = pills(walk.root)
    whole = walk.parents[control(walk.root, 7001)]
    assert whole in list(walk.above(pill)) and whole.findall("animation")
    order = list(whole)
    assert order.index(walk.parents[pill]) > order.index(control(walk.root, 7001)), "drawn over the queue"


def test_nothing_lies_under_the_pill_of_the_open_queue(screen):
    """The header has gone up with the screen, so a click there must find nothing."""
    root = screen("playing").root
    queue = control(root, 7100)
    up = {float(moved.get("end").split(",")[1]) / SCALE for moved in control(root, 7001).findall("animation[@effect='slide']")}
    assert up == {-660}
    for one in control(root, 7001).iter("control"):
        if one.get("type") not in ("button", "list", "slider", "scrollbar") or one.get("id") == "5290":
            continue
        top = stands_at(root, one.get("id"))[1] - 660 if one.get("id") != CATCHER else -660
        in_queue = one in list(queue.iter("control"))
        assert top >= 48 if in_queue else top + number_of(one, "height") <= 0, one.get("id")


@pytest.mark.parametrize("start", QUEUE)
@pytest.mark.parametrize("name", ["playing", "radio", "idle"])
def test_no_key_leads_from_the_open_queue_into_the_header(screen, name, start):
    for key in ("onup", "ondown", "onleft", "onright", "onback"):
        walk = screen(name, **{"lm.queue.open": "1"})
        walk.facts |= {SONGS, "Integer.IsGreater(Playlist.Length(music),0)", "Integer.IsGreater(Container(50).NumItems,1)", "Integer.IsEqual(Container(50).Position,0)"}
        one = walk.one(start)
        if walk.can_focus(one):
            assert walk.point(start).key(key).at not in (ARROW, DOTS, CATCHER), key


def test_a_menu_that_loses_its_player_gives_the_focus_to_play(skin_built):
    text = next(node.text for node in ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot().findall("expression") if node.get("name") == "lm_needs_player")
    assert "Control.HasFocus(709)" in text
