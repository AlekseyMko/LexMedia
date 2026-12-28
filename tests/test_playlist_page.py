"""The page of a playlist, of films or of music: the header with its name, the cover with facts and buttons, and Edit and Delete behind the dots."""
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from builder.template import SCALE
from test_kodi_skin_next_episode import window
from test_long_lists import PLAYLIST
from test_music_pages import LIST, State, chain, control, controls, place, said, shown, ways

BAR, SCREEN = 720 - 66, 720
ROW = 100
KINDS = {"films": {}, "music": dict(pl_music="1")}


@pytest.fixture(scope="module")
def page(skin_built):
    return window(skin_built, "Custom_1143_LexMediaPlaylist.xml")


@pytest.fixture(scope="module")
def library(skin_built):
    return ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()


def drawn(page, number, state):
    """Where the row of a button begins as it is drawn: the big button has 8 around it."""
    row = next(part for part in chain(page, control(page, number)) if part.get("type") == "grouplist")
    return tuple(side + 8 for side in place(page, row, state))


@pytest.mark.parametrize("kind", KINDS)
def test_the_header_has_the_arrow_and_the_name(page, kind):
    state = State(page, **KINDS[kind])
    label, = (one for one in page.iter("control") if one.findtext("font") == "lm_page_name")
    assert label.findtext("label") == "$INFO[Window(home).Property(lm.pl.name)]"
    assert place(page, control(page, 9980), state) == (88, 8)
    assert ET.tostring(page, encoding="unicode").count("lm.pl.name") == 1, "not repeated below"
    order = [one.get("id") for one in page.iter("control")]
    assert min(order.index("5291"), order.index("9980")) > max(order.index("1301"), order.index("1350"))


@pytest.mark.parametrize("kind", KINDS)
def test_the_block_stands_as_on_the_pages_of_music(page, kind):
    state = State(page, **KINDS[kind])
    boxes = [one for one in page.iter("control") if one.get("type") == "image" and float(one.findtext("width") or 0) / SCALE == 150]
    assert [place(page, one, state) for one in boxes] == [(88, 64)]
    icon, = (one for one in page.iter("control") if one.findtext("texture") == "lexmedia/icons/PlaylistPlay.png")
    assert place(page, icon, state) == (133, 109)
    facts, = (one for one in page.iter("control") if one.findtext("label") == "$INFO[Window(home).Property(lm.pl.facts)]")
    assert place(page, facts, state) == (262, 98)
    assert [drawn(page, number, state) for number in (1301, 1302, 1305)] == [(262, 132)] * 3, "Done takes the place of Play"


def test_the_buttons_and_their_ways(page, library):
    state = State(page)
    assert {number: shown(page, control(page, number), state) for number in (1301, 1302, 1303, 1305)} == {1301: True, 1302: True, 1303: True, 1305: False}
    assert control(page, 1301).findtext("label") == "$LOCALIZE[31268]"
    clicks = {1301: ["NotifyAll(script.lexmedia,playlist_play)"], 1302: ["NotifyAll(script.lexmedia,playlist_shuffle)"], 1303: ["SetProperty(lm.sheet,playlist,home)", "ActivateWindow(1142)"]}
    for number, click in clicks.items():
        button = control(page, number)
        assert ways(button, "onclick", state) == click
        assert ways(button, "onup", state) == ["9980"]
        assert ways(button, "ondown", state)[-1] == "SetFocus($VAR[LM_PlaylistBelow])"
    assert [ways(control(page, number), "onright", state) for number in clicks] == [["1302"], ["1303"], []]
    assert [ways(control(page, number), "onleft", state)[-1] for number in clicks] == ["9000", "1301", "1302"]
    assert controls(page, 1304) == [], "Delete stands in the sheet"
    for facts, below in ((dict(items=3), "1350"), (dict(items=0, true=("Player.HasAudio",)), "8000"), (dict(items=0), "$INFO[System.CurrentControlID]")):
        assert said(library, "LM_PlaylistBelow", State(page, **facts)) == below


def test_a_smart_playlist_has_no_dots_and_keeps_play_and_shuffle(page):
    state = State(page, pl_smart="1")
    assert [shown(page, control(page, number), state) for number in (1301, 1302, 1303, 1305)] == [True, True, False, False]


def test_while_editing_the_one_button_is_done(page, library):
    state = State(page, pl_edit="1")
    assert [shown(page, control(page, number), state) for number in (1301, 1302, 1303, 1305)] == [False, False, False, True]
    done = control(page, 1305)
    assert done.findtext("label") == "$LOCALIZE[31272]" and ways(done, "onclick", state) == ["NotifyAll(script.lexmedia,playlist_edit)"]
    assert (ways(done, "onup", state), ways(done, "onleft", state), ways(done, "onright", state)) == (["9980"], ["9000"], [])
    assert ways(control(page, 9980), "ondown", state) == ["SetFocus($VAR[LM_PlaylistButton])"]
    assert said(library, "LM_PlaylistButton", state) == "1305" and said(library, "LM_PlaylistButton", State(page)) == "1301"
    rows = control(page, 1350)
    assert ways(rows, "onup", state)[0] == "1305" and ways(rows, "onup", State(page)) == ["1301"]


@pytest.mark.parametrize("number", ["9980", "1305", "1350", "1351"])
def test_back_and_the_arrow_leave_the_editing_first(page, number):
    state = State(page, pl_edit="1", true=("Window.IsActive(1143)",))
    step = control(page, 9990)
    assert ways(step, "onfocus", state) == ["NotifyAll(script.lexmedia,playlist_edit|back)"]
    assert ways(control(page, 9980), "onclick", state) == ["SetFocus(9990)"]
    assert ways(control(page, number), "onback", state) == ["9990"]
    assert ways(step, "onfocus", State(page)) == ["Action(Back)"]


# the sheet behind the dots

@pytest.fixture(scope="module")
def sheet(skin_built):
    return window(skin_built, "Custom_1142_LexMediaSheet.xml")


def test_the_sheet_has_edit_and_delete_in_this_order(sheet):
    state = State(sheet, sheet="playlist")
    rows = [control(sheet, number) for number in (846, 847)]
    assert [row.findtext("label") for row in rows] == ["$LOCALIZE[31270]", "$LOCALIZE[31271]"]
    assert [ways(row, "onclick", state) for row in rows] == [["Dialog.Close(1142)", f"NotifyAll(script.lexmedia,playlist_{what})"] for what in ("edit", "delete")]
    assert (ways(rows[0], "ondown", state), ways(rows[1], "onup", state)) == (["847"], ["846"])
    assert all(shown(sheet, row, state) for row in rows)
    assert not any(shown(sheet, row, State(sheet, sheet="home")) for row in rows)
    assert ways(sheet, "onload", state) == ["SetFocus(846)"]


@pytest.fixture
def playlist(area, monkeypatch):
    """The page of a playlist of three items, and what the helper asks of Kodi."""
    module = area.module
    files = [{"file": f"/films/{number}.mkv", "title": f"Film {number}", "type": "movie", "id": number} for number in range(3)]
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"files": files})
    monkeypatch.setattr(module, "PLAYLIST_READ", ("", [], []))
    area.files, area.props["pl.file"] = files, PLAYLIST
    return area


@pytest.mark.parametrize("music, smart, count, facts", [
    ("", "", 3, "3 items"), ("", "", 1, "1 item"), ("1", "", 3, "3 tracks"), ("1", "", 1, "1 track"), ("", "1", 3, "3 items · Smart playlist"), ("1", "1", 3, "3 tracks · Smart playlist"),
    ("", "", 0, ""), ("", "1", 0, "Smart playlist")])
def test_the_facts_say_how_many_and_that_it_is_smart(playlist, music, smart, count, facts):
    playlist.props.update({"pl.music": music, "pl.smart": smart})
    del playlist.files[count:]
    playlist.module.playlist_read_rows()
    assert playlist.props["pl.facts"] == facts


def test_the_facts_are_there_before_the_page_opens(playlist, monkeypatch):
    seen = []
    monkeypatch.setattr(playlist.module.xbmc, "executebuiltin", lambda call, *_: seen.append((call, playlist.props.get("pl.name"), playlist.props.get("pl.facts"))))
    playlist.props.update({"plist.0.name": 'Rock & "Roll"', "plist.0.file": "one.m3u"})
    playlist.module.open_playlist(0, True)
    assert seen == [("ActivateWindow(1143)", 'Rock & "Roll"', "3 tracks")]


@pytest.mark.parametrize("how, target", [("", "1301"), ("back", "1303")])
def test_after_the_editing_the_focus_is_on_play_or_on_the_dots(playlist, how, target):
    playlist.props["pl.edit"] = "1"
    playlist.module.playlist_edit(how)
    assert not playlist.props["pl.edit"] and playlist.builtins[-1] == f"SetFocus({target})"


@pytest.mark.parametrize("act", ["playlist_edit", "playlist_delete"])
def test_what_the_sheet_asks_for_waits_until_it_is_closed(playlist, monkeypatch, act):
    """Its question and the way back would otherwise go to the sheet."""
    done = []
    monkeypatch.setattr(playlist.module, "wait_for", lambda condition, *_: done.append(condition) or True)
    monkeypatch.setattr(playlist.module, "playlist_target", lambda path: done.append("asked"))
    monkeypatch.setattr(playlist.module, "playlist_notice", lambda *_: None)
    monkeypatch.setattr(playlist.module.xbmc, "getLocalizedString", str, raising=False)
    playlist.module.COMMANDS[act]()
    assert done[:2] == ["!Window.IsVisible(1142)", "asked"]


# the list

def test_the_list_begins_below_the_cover_and_its_last_row_is_clear_of_the_bar(page):
    """The fourth row ends at 230 + 4 * 100 - 4 = 626, above the bar at 654, so nothing has to slide for it. The edge of the screen cuts the fifth one. It belongs to
    the list all the same, because a press on a row that does not fit goes to the one before it, and the page slides up for it."""
    rows = control(page, 1350)
    top, height = place(page, rows, State(page))[1], float(rows.findtext("height")) / SCALE
    row = float(rows.find("itemlayout").get("height")) / SCALE
    assert (top, height, row) == (LIST, 5 * ROW, ROW)
    assert (place(page, rows, State(page))[0], float(rows.findtext("width")) / SCALE) == (88, 1144), "below the cover and as wide as the header"
    for position in range(4):
        assert place(page, rows, State(page, position=position, true=("Player.HasAudio",)))[1] == LIST
    assert place(page, rows, State(page, position=4))[1] + 5 * row == SCREEN
    assert place(page, rows, State(page, position=4, true=("Player.HasAudio",)))[1] + 5 * row == BAR


def test_the_buttons_of_the_pointer_stand_on_the_rows(page):
    for k in range(5):
        assert [place(page, control(page, base + k), State(page)) for base in (1360, 1370, 1380)] == [(88 + x, LIST + 24 + ROW * k) for x in (980, 1038, 1096)]
    assert not controls(page, 1365), "it would stand below the screen"


def test_an_empty_playlist_says_so_below_the_buttons(page):
    text = control(page, 1390)
    assert place(page, text, State(page))[1] >= LIST and shown(page, text, State(page, items=0)) and not shown(page, text, State(page, items=3))
