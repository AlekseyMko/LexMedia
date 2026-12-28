"""The pages with chips have one header: the chips at the left, the buttons of the page and then the weather and the time at the right."""
import json
import xml.etree.ElementTree as ET
from copy import deepcopy
from pathlib import Path

import pytest
from builder.template import SCALE
from lexmedia import languages
from test_empty_library import given
from test_kodi_skin_appearance import TITLE
from test_kodi_skin_appearance import width as width_of_text
from test_listening_bar_skin import holds

PAGES = ("video", "music", "radio", "channels", "guide")
MENU = "SetProperty(lm.menu.from,$INFO[System.CurrentControlID],home)"
VIDEO, MUSIC, RADIO = (f"SetFocus($VAR[{name}])" for name in ("LM_BelowHeader", "LM_MusicBelow", "LM_RadioBelow"))
SHEET, TV_TAB, TV_GROUP = "ActivateWindow(1142)", "NotifyAll(script.lexmedia,live_tv_sheet)", "SendClick(28)"
MUSIC_SHEET = "NotifyAll(script.lexmedia,music_sheet|{})"
TV_CHIPS = [("541", TV_TAB, "noop"), ("543", TV_GROUP, "noop")]
# (row, default, way down, whether it comes back from the bar, chips as (id, click, then), buttons as (id, click, then, left, right)), as in the build of main but for
# the way from the last button to the pill
MAIN = {
    "video": ("310", "302", VIDEO, "$EXP[lm_header_to_bar]",
              [("301", "SetProperty(lm.sheet,library,home)", SHEET), ("302", "SetProperty(lm.sheet,tab,home)", SHEET),
               ("303", "NotifyAll(script.lexmedia,filters)", "noop"), ("304", "SetProperty(lm.sheet,sort,home)", SHEET),
               ("305", "SetProperty(lm.sheet,grouping,home)", SHEET)],
              [("311", "NotifyAll(script.lexmedia,folder_view|tiles)", "noop", "310", "312"),
               ("312", "NotifyAll(script.lexmedia,folder_view|tree)", "noop", "311", "306"),
               ("306", "NotifyAll(script.lexmedia,shuffle|library)", "noop", "312", "317"),
               ("317", "NotifyAll(script.lexmedia,library_refresh)", "noop", "306", "307"),
               ("307", "SetProperty(lm.sheet,more,home)", SHEET, "317", "5290")]),
    "music": ("519", "512", MUSIC, "$EXP[lm_bar] + $EXP[lm_music_tree_bare]",
              [("511", MUSIC_SHEET.format("library"), "noop"), ("512", MUSIC_SHEET.format("tab"), "noop"),
               ("513", MUSIC_SHEET.format("sort"), "noop"), ("510", MUSIC_SHEET.format("sort"), "noop")],
              [("516", "NotifyAll(script.lexmedia,music_view|tiles)", "noop", "519", "517"),
               ("517", "NotifyAll(script.lexmedia,music_view|tree)", "noop", "516", "514"),
               ("514", "NotifyAll(script.lexmedia,music_all)", "noop", "517", "518"),
               ("518", "NotifyAll(script.lexmedia,music_refresh)", "noop", "514", "515"),
               ("515", MUSIC_SHEET.format("more"), "noop", "518", "5290")]),
    "radio": ("529", "521", RADIO, "false",
              [("521", MUSIC_SHEET.format("library"), "noop"), ("522", MUSIC_SHEET.format("radio_sort"), "noop")],
              [("523", "NotifyAll(script.lexmedia,radio_view|50)", "noop", "529", "520"),
               ("520", "NotifyAll(script.lexmedia,radio_view|51)", "noop", "523", "5290")]),
    "channels": ("549", "541", "SetFocus(56)", "false", TV_CHIPS, []),
    "guide": ("549", "541", "SetFocus(50)", "false", TV_CHIPS, [("544", "ActivateWindow(PVRGuideControls)", "noop", "549", "5290")])}
AREAS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas"
CLOCK, NO_CLOCK = (), ("Skin.HasSetting(no_clock)",)
WEATHER = ("Weather.IsFetched",)
NO_ADDON = "String.IsEmpty(Weather.Plugin)"


@pytest.fixture(scope="module")
def built(skin_built):
    return {name: ET.parse(skin_built / f"xml/Includes_LexMedia_{name}.xml").getroot() for name in ("Shared", "Library", "Livetv")}


def include(built, name):
    return next(node for root in built.values() for node in root.findall("include") if node.get("name") == name)


def box(control):
    return tuple(float(control.findtext(side)) / SCALE for side in ("left", "top", "width", "height"))


def parts(built, page):
    """(the header, its chips, its buttons or a list with nothing in it). The pill is an include of its own."""
    head = include(built, f"LM_Header_{page}")
    left, *right = head.findall("control[@type='grouplist']")
    return head, left, right[0] if right else ET.Element("control")


def name_of(use):
    return use.get("content") or use.text.strip()


@pytest.mark.parametrize("window, inside", [
    ("Custom_1140_LexMediaLibrary.xml", "LM_Header_video"), ("MyMusicNav.xml", "LM_Header_music"), ("MyPVRChannels.xml", "LM_Header_radio"),
    ("MyPVRChannels.xml", "LM_TvChannels"), ("MyPVRGuide.xml", "LM_TvGuide")])
def test_the_pages_with_chips_draw_the_one_header(skin_built, built, window, inside):
    tree = ET.parse(skin_built / "xml" / window).getroot()
    assert inside in [name_of(use) for use in tree.iter("include") if not use.get("file")]
    if not inside.startswith("LM_Header"):
        page = {"LM_TvChannels": "channels", "LM_TvGuide": "guide"}[inside]
        assert f"LM_Header_{page}" in [name_of(use) for use in include(built, inside).iter("include")]


@pytest.mark.parametrize("page", PAGES)
def test_the_right_part_stands_at_the_same_place(built, page):
    head, _, right = parts(built, page)
    assert [name_of(use) for use in head.findall("include")] == [f"LM_HeaderPill_{page}"], "a button outside the right part would not move with the pill"
    if not MAIN[page][-1]:
        assert not len(right)
        return
    x, y, width, height = box(right)
    assert (x + width, y, height) == (1232, 8, 40)
    assert right.findtext("align") == "right" and right.findtext("orientation") == "horizontal" and right.findtext("itemgap") == f"{8 * SCALE:g}"
    uses = right.findall("include")
    assert [name_of(use) for use in uses] == ["LM_RoundButton"] * (len(uses) - 1) + ["LM_HeaderStatusRoom"]


@pytest.mark.parametrize("page", PAGES)
def test_the_left_row_starts_at_88_and_ends_before_the_right_part(built, page):
    head, left, right = parts(built, page)
    x, y, width, height = box(left)
    start = 72 if page in ("channels", "guide") else 88
    assert (x, y, height) == (start, 8, 40)
    alone = 2 if page == "video" else 0  # the two views stand beside two chips only: test_folder_views.py holds that these end before them
    buttons = len(MAIN[page][-1]) - alone
    assert not buttons or x + width <= box(right)[0] + alone * 48 + 0.5
    beside = buttons * 48 + 16 if buttons else 0
    assert x + width + 16 <= 1232 - beside - width_of_text("188°   88:88 PM", TITLE) - 60, "the widest pill and the buttons fit beside the chips"
    group = left.get("id")
    fades = {image.findtext("visible"): image for image in head.findall("control[@type='image']")}
    before, after = fades[f"Container({group}).HasPrevious"], fades[f"Container({group}).HasNext"]
    assert box(before)[0] == x and box(before)[2] == box(after)[2] == 48
    assert box(after)[0] + 48 == pytest.approx(x + width, abs=0.5)
    assert after.find("texture").get("flipx") == "true" and before.find("texture").get("flipx") is None


@pytest.mark.parametrize("page", ("channels", "guide"))
def test_the_chips_of_live_tv_start_where_all_chips_start(built, page):
    """The tab chip is a plain one, whose first 16 dp are clear, so its row starts that much earlier."""
    _, left, _ = parts(built, page)
    assert box(left)[0] == 88 - 16
    assert left.find("include").get("content") == "LM_PlainChip"
    plain = include(built, "LM_PlainChip")
    assert not {param.get("name") for param in plain.findall("param")} & {"face", "face_on", "face_border", "ink_at"}
    button = plain.find("definition/control[@type='button']")
    assert button.findtext("texturenofocus") == "lexmedia/xml/chip_plain.png"
    for other in ("video", "music", "radio"):
        assert parts(built, other)[1].find("include").get("content") == "LM_HeaderChip"


@pytest.mark.parametrize("page", PAGES)
def test_a_click_in_the_header_reaches_nothing_below_it(built, page):
    """Kodi gives the pointer to what stands there: without a control of its own the header passes a click to the card under it."""
    head, left, right = parts(built, page)
    catcher = head.find("control")
    assert (catcher.get("type"), catcher.get("id")) == ("button", "5291")
    assert box(catcher) == (72, 0, 1280 - 72, 56)
    assert not catcher.findtext("texturefocus") and not catcher.findtext("texturenofocus") and not catcher.findtext("label")
    assert catcher.findtext("onclick") == "noop" and catcher.findtext("onup") == "noop"
    assert catcher.findtext("onleft") == left.get("id")
    buttons = right.findall("include[@content='LM_RoundButton']")
    assert catcher.findtext("onright") == (given(buttons[0])["id"] if buttons else left.get("id"))
    assert [use.text for use in catcher.findall("include")] == [None] and catcher.find("include").get("content") == "LM_PageBack"
    assert catcher.findtext("ondown") == effective(built, left.find("include"))["below"]


def test_the_painted_strip_over_the_tracks_catches_nothing_itself(skin_built):
    music = ET.parse(skin_built / "xml/MyMusicNav.xml").getroot()
    assert not [node for node in music.iter("control") if node.get("id") == "5199"]
    used, = (one for one in music.iter("include") if one.get("content") == "LM_HeaderStrip")
    assert used.findtext("param").startswith("$EXP[lm_page_of_songs] | [$EXP[lm_music_tree]] | ")
    made, = (one for file in (skin_built / "xml").glob("*.xml") for one in ET.parse(file).getroot().iter("include") if one.get("name") == "LM_HeaderStrip")
    strip, = made.iter("control")
    assert strip.get("type") == "image" and strip.get("id") is None and strip.findtext("texture") == "lexmedia/white.png"
    assert [float(strip.findtext(side)) / SCALE for side in ("left", "width", "height")] == [72, 1280 - 72, 56]


def test_no_default_of_an_include_holds_a_parameter(skin_built):
    """Kodi does not resolve a parameter inside the default of another: the value stays as written."""
    broken = [(include.get("name"), param.get("name")) for file in (skin_built / "xml").glob("*.xml")
              for include in ET.parse(file).getroot().iter("include") if include.get("name")
              for param in include.findall("param") if "$PARAM[" in (param.text or "") + (param.get("default") or "")]
    assert not broken


@pytest.mark.parametrize("page", PAGES)
def test_the_round_buttons_of_the_header_are_as_wide_as_they_are_drawn(built, page):
    for use in parts(built, page)[2].findall("include[@content='LM_RoundButton']"):
        values = effective(built, use)
        assert values["width"] == values["size"] == f"{40 * SCALE:g}"


def test_a_round_button_in_a_row_takes_its_width(skin_built, built):
    seen = 0
    for file in (skin_built / "xml").glob("*.xml"):
        for row in ET.parse(file).getroot().iter("control"):
            if row.get("type") == "grouplist" and row.findtext("orientation") == "horizontal":
                for use in row.findall("include[@content='LM_RoundButton']"):
                    values = effective(built, use)
                    assert float(values["width"]) >= float(values["size"]), (file.name, values["id"])
                    seen += 1
    assert seen


@pytest.mark.parametrize("page", PAGES)
def test_the_fades_lie_over_the_chips_in_the_colour_of_the_page(built, page):
    head, left, _ = parts(built, page)
    order = list(head)
    assert left.findtext("itemgap") == f"{-20 * SCALE:g}"
    fades = head.findall("control[@type='image']")
    assert len(fades) == 2
    for image in fades:
        assert order.index(image) > order.index(left), "drawn after the chips"
        assert image.find("texture").get("colordiffuse") == "$VAR[LM_Profile_background]"


def test_the_pill_is_filled_like_the_buttons(built):
    row, groups, button = status(built)
    fills = [texture.get("colordiffuse") for group in groups for texture in group.iter("texture") if texture.text == "lexmedia/xml/chip_start.png"]
    assert [*fills, button.find("texturenofocus").get("colordiffuse")] == ["$VAR[LM_Profile_surfaceHigh]"] * 3


def status(built):
    """The pill, its two starts, and its button with what makes that as wide as its text."""
    row = include(built, "LM_HeaderPill").find("definition/control[@type='grouplist']")
    button = deepcopy(row.find("control[@type='button']"))
    button.extend(include(built, "LM_HeaderStatusWidth"))
    return row, row.findall("control[@type='group']"), button


CODE = "Window(Weather).Property(Current.FanartCode)"


@pytest.mark.parametrize("facts, shown, weather", [
    ((*WEATHER,), True, True), ((), True, False), ((*WEATHER, NO_ADDON), True, False), ((*WEATHER, "Skin.HasSetting(no_weather)"), True, False),
    ((*WEATHER, f"String.IsEmpty({CODE})"), True, False), ((*WEATHER, f"String.IsEqual({CODE},na)"), True, False),
    ((*WEATHER, *NO_CLOCK), True, True), (NO_CLOCK, False, False), ((*WEATHER, *NO_CLOCK, "Skin.HasSetting(no_weather)"), False, False)])
def test_the_pill_holds_what_is_wanted_and_there(built, facts, shown, weather):
    row, (with_weather, without), _ = status(built)
    stands = lambda control: holds(control.findtext("visible"), *facts)
    assert stands(row) is shown
    assert (stands(with_weather), stands(without)) == (weather, shown and not weather)
    assert [stands(image) for image in with_weather.findall("control")] == [True, True, False, False], "at rest and lit"


def test_the_weather_is_asked_for_only_when_it_is_wanted(built):
    """Asking Weather.IsFetched starts the weather add-on, and Kodi reads an AND from the left up to the first false."""
    condition = next(node for node in built["Shared"].findall("expression") if node.get("name") == "lm_header_weather").text
    assert condition.index("Skin.HasSetting(no_weather)") < condition.index("String.IsEmpty(Weather.Plugin)") < condition.index("Weather.IsFetched")
    assert "|" not in condition and "[" not in condition


def test_the_pill_says_the_temperature_and_then_the_time(built):
    variable = next(node for node in built["Shared"].findall("variable") if node.get("name") == "LM_HeaderStatusText")

    def said(*facts):
        return next((value.text for value in variable.findall("value") if holds(value.get("condition") or "true", "true", *facts)), "")

    temperature, time, celsius = "$INFO[Window(Weather).Property(Current.Temperature)]°", "$INFO[System.Time]", "String.IsEqual(System.TemperatureUnits,$LOCALIZE[20029])"
    assert said(*WEATHER, celsius) == f"{temperature}   {time}"
    assert said() == time
    assert said(*WEATHER, celsius, *NO_CLOCK) == temperature
    assert status(built)[2].findtext("label") == "$VAR[LM_HeaderStatusText]"


def test_the_weather_icon_is_drawn_in_the_ink_of_the_theme(built):
    """The pictures are 100 x 100 with the drawing in the middle half."""
    group = status(built)[1][0]
    image = next(image for image in group.findall("control[@type='image']") if "FanartCode" in (image.findtext("texture") or ""))
    assert image.findtext("texture") == f"$INFO[{CODE},weather/small/,.png]"
    assert image.find("texture").get("colordiffuse") == "$VAR[LM_Profile_text]"
    assert box(image) == (6, 0, 40, 40)


def test_the_room_of_the_pill_is_no_button_for_anybody(built):
    """Kodi asks CanFocus for the remote, the mouse and the finger alike, and a disabled or hidden control has none."""
    room = include(built, "LM_HeaderStatusRoom")
    icon, text = (one for one in room.iter("control") if one.get("type") == "button")
    assert text.findtext("enable") == "false" and not [node.tag for node in text if node.tag.startswith("on")]
    assert text.findtext("disabledcolor") == "00FFFFFF" and not text.findtext("texturefocus") and not text.findtext("texturenofocus")
    assert icon.findtext("visible") == "$PARAM[touch]" and room.findtext("param[@name='touch']") == "false"


@pytest.mark.parametrize("facts, inset", [(WEATHER, 28), ((), 0)])
def test_the_pill_is_as_wide_as_its_content(built, facts, inset):
    row, groups, button = status(built)
    assert button.find("width").text == "auto"
    assert float(button.findtext("textoffsetx")) / SCALE == 16
    group = next(group for group in groups if holds(group.findtext("visible"), *facts))
    assert (float(group.findtext("width")) + float(row.findtext("itemgap"))) / SCALE == inset
    assert inset + float(button.findtext("textoffsetx")) / SCALE == (44 if inset else 16), "where the text starts"
    cap = group.find("control/texture[.='lexmedia/xml/chip_start.png']/..")
    assert float(cap.findtext("width")) / SCALE == inset + 32, "the fill reaches the part of the button that is drawn"


def effective(built, use):
    name = use.get("content")
    return {key: value or "" for key, value in (given(include(built, name)) | given(use)).items()}


@pytest.mark.parametrize("page", PAGES)
def test_every_control_and_action_of_the_old_head_is_there(built, page):
    row, default, below, remember, chips, buttons = MAIN[page]
    _, left, right = parts(built, page)
    assert (left.get("id"), left.findtext("defaultcontrol")) == (row, default)
    assert [(way.tag, way.text) for way in left if way.tag.startswith("on")] == [
        ("onup", "noop"), ("onleft", MENU), ("onleft", "9000"), ("onright", buttons[0][0] if buttons else "5290")], "the children have their own way down"
    found = [effective(built, use) for use in left.findall("include")]
    assert [(one["id"], one["click"], one["then"]) for one in found] == chips
    assert {(one["below"], one["remember_bar"]) for one in found} == {(below, remember)}
    found = [effective(built, use) for use in right.findall("include[@content='LM_RoundButton']")]
    assert [(one["id"], one["click"], one["then"], one["prev"], one["next"]) for one in found] == buttons
    assert {(one["down"], one["remember_bar"], one["up"]) for one in found} <= {(below, remember, "noop")}


@pytest.mark.parametrize("name, below", [("LM_HeaderChip", "below"), ("LM_PlainChip", "below"), ("LM_RoundButton", "down")])
def test_down_from_a_control_of_the_header_is_one_way(built, name, below):
    definition = include(built, name).find("definition")
    before = [] if name == "LM_PlainChip" else [(None, "$PARAM[leave]")]
    assert [(way.get("condition"), way.text) for way in definition.iter("ondown")] == [
        ("$PARAM[remember_bar]", "SetProperty(lm.before.bar,$INFO[System.CurrentControlID],home)"), *before, (None, f"$PARAM[{below}]")]
    assert not [way for way in definition.iter("include") if way.get("content") == "LM_DownToMiniPlayer"]


@pytest.mark.parametrize("name", ["LM_HeaderChip", "LM_PlainChip"])
def test_the_row_of_chips_gives_the_ways_to_the_sides(built, name):
    button = include(built, name).find("definition/control[@type='button']")
    assert [button.findtext(way) for way in ("onup", "onleft", "onright")] == ["noop"] * 3


@pytest.mark.parametrize("area, variable, when", [
    ("Library", "LM_BelowHeader", "$EXP[lm_tab_playlists]"), ("Library", "LM_BelowHeader", "$EXP[lm_folder_tree]"),
    ("Library", "LM_BelowHeader", "$EXP[lm_tiles_empty]"),
    ("Music", "LM_MusicBelow", "$EXP[lm_music_plist]")])
def test_with_nothing_below_the_header_the_focus_stays_where_it_is(skin_built, area, variable, when):
    found = ET.parse(skin_built / f"xml/Includes_LexMedia_{area}.xml").find(f"variable[@name='{variable}']")
    values = {value.get("condition"): value.text for value in found.findall("value")}
    assert values[when] == "$INFO[System.CurrentControlID]"
    assert not [condition for condition in values if "Player.HasAudio" in (condition or "")]
    if area == "Library":
        assert values[f"$EXP[lm_bar] + {when}"] == "8000", "the bar, also while it waits without a player"


@pytest.mark.parametrize("page", PAGES)
def test_the_room_before_a_plain_chip_is_wider(built, page):
    uses = parts(built, page)[1].findall("include")
    for use, after in zip(uses, [*uses[1:], None]):
        if use.get("content") == "LM_HeaderChip":
            assert float(effective(built, use)["step"]) / SCALE == pytest.approx(32 if after is not None and after.get("content") == "LM_PlainChip" else 47.67, abs=0.01)


def test_every_area_says_which_headers_it_has():
    from builder import areas, assemble
    assert all(isinstance(areas.module(area).HEADS, dict) for area in areas.AREAS)
    heads = assemble.names()["HEADS"]
    assert tuple(page for page, head in heads.items() if head.sets) == ("home", *PAGES)
    assert tuple(page for page, head in heads.items() if head.name) == (
        "files", "files_folder", "favourites", "video_folder", "page", "editor", "playlist", "video_info", "music_page", "playing", "live_tv", "settings", "settings_page", "kodi_settings", "profiles", "systeminfo", "eventlog", "skinsettings", "addonbrowser", "filemanager")
    assert [page for page, head in heads.items() if head.name and not head.back] == ["files", "favourites", "live_tv", "settings"], "only a first page has a name without the arrow"
    assert [page for page, head in heads.items() if not head.name and not head.sets] == ["search"], "it has its field there"
    assert [page for page, head in heads.items() if not head.pill] == ["playing"], "its pill stays over the queue"


def test_the_right_edge_follows_the_width_of_the_content():
    from builder import layout
    from builder.areas.shared import HeaderPlace
    assert HeaderPlace(left=100).right == 100 + layout.CONTENT and HeaderPlace().right == 1232


def test_the_controls_of_a_header_know_nothing_of_the_library(built):
    names = {node.get("name") for node in built["Shared"].findall("include")}
    assert {"LM_HeaderChip", "LM_PlainChip", "LM_ChipArrow", "LM_RoundButton"} <= names


def test_clock_and_weather_have_their_switches_after_fast_navigation(skin_built):
    from builder.areas import settings
    rows = settings.rows_for("appearance")
    ids = [row["id"] for row in rows]
    assert ids[ids.index("quick_jumps"):][:3] == ["quick_jumps", "clock", "weather"]
    clock, weather = (next(row for row in rows if row["id"] == name) for name in ("clock", "weather"))
    for row, name in ((clock, "clock"), (weather, "weather")):
        assert (row["shape"], row["state"], row["click"]) == ("switch", f"!Skin.HasSetting(no_{name})", f"Skin.ToggleSetting(no_{name})")
    assert "visible" not in clock and weather["visible"] == f"!{NO_ADDON}"
    drawn = (skin_built / "xml/Includes_LexMedia_Settings.xml").read_text()
    assert "Skin.ToggleSetting(no_clock)" in drawn and "Skin.ToggleSetting(no_weather)" in drawn


@pytest.mark.parametrize("name, russian", [("clock", "Часы"), ("weather", "Погода")])
def test_the_switches_are_named_in_every_language(name, russian):
    texts = json.loads((AREAS / "settings/captions.json").read_text())["OWN"][name]
    assert set(texts) == set(languages.CODES) and texts["ru"] == russian
    assert all(text and len(text.split()) <= 2 for text in texts.values())


def home_window(skin_built):
    return ET.parse(skin_built / "xml/Home.xml").getroot()


HOME_LIBRARIES = {"111": ("31951", "Movie", "hide_cartoons", "Skin.SetString(library,cartoons)", "ActivateWindow(1140)"),
                  "112": ("31956", "Movie", "hide_movies", "Skin.SetString(library,movies)", "ActivateWindow(1140)"),
                  "113": ("31957", "MusicNote", "hide_music", "ClearProperty(lm.from,home)", "ActivateWindow(Music,plugin://script.lexmedia/albums,return)"),
                  "114": ("31958", "Radio", "hide_radio", "ClearProperty(lm.from,home)", "NotifyAll(script.lexmedia,radio)"),
                  "115": ("31959", "Tv", "hide_series", "Skin.SetString(library,shows)", "ActivateWindow(1140)")}
ORDERED = {"movies": ("111", "112"), "music": ("113",), "radio": ("114",), "series": ("115",)}


def home_parts(built):
    head = include(built, "LM_Header_home")
    left, right = head.findall("control[@type='grouplist']")
    return head, left, right


def test_home_has_the_same_right_part_as_the_other_pages(built):
    head, _, right = home_parts(built)
    x, y, width, height = box(right)
    assert (x + width, y, height) == (1232, 8, 40)
    assert right.findtext("align") == "right"
    uses = right.findall("include")
    assert [name_of(use) for use in uses] == ["LM_RoundButton", "LM_RoundButton", "LM_HeaderStatusRoom"]
    assert [(effective(built, use)["id"], effective(built, use)["icon"]) for use in uses[:-1]] == [
        ("116", "lexmedia/icons/Refresh.png"), ("117", "lexmedia/icons/MoreVert.png")]
    assert head.find("control").get("id") == "5291"


def test_the_header_of_home_stands_over_the_rows_and_outside_them(skin_built):
    home = home_window(skin_built)
    assert home.findtext("defaultcontrol") == "5000", "Up and Down without a focus, as the wheel over a gap, begin at the rows that are on the screen"
    wrapper = home.find(".//control[@id='5200']")
    assert wrapper.findtext("defaultcontrol") == "5000"
    rows, shade, header = [child for child in wrapper if child.tag in ("control", "include")]
    assert rows.get("id") == "5000" and name_of(shade) == "LM_HeaderShade" and header.get("id") == "5110"
    assert [name_of(use) for use in header.findall("include")] == ["LM_HideWhenCovered", "LM_Header_home"]
    assert not rows.find(".//control[@id='110']") and not rows.find(".//control[@id='5110']")
    assert (float(rows.findtext("top")) / SCALE, float(rows.findtext("height")) / SCALE) == (48, 672)
    menu = home.find(".//include[@content='LM_SideMenu']")
    assert {param.get("name"): param.text for param in menu.findall("param")} == {"content": "5200", "home": "SetFocus(5200)"}


def test_the_shade_shows_only_over_scrolled_rows(skin_built, built):
    use = home_window(skin_built).find(".//include[@content='LM_HeaderShade']")
    assert use.findtext("param[@name='when']") == "Container(5000).HasPrevious"
    group = include(built, "LM_HeaderShade").find("definition/control[@type='group']")
    assert group.findtext("visible") == "$PARAM[when]"
    assert {(node.text, node.get("time")) for node in group.findall("animation")} == {("Visible", "180"), ("Hidden", "180")}
    solid, fade = group.findall("control[@type='image']")
    assert [(float(image.findtext("top") or 0) / SCALE, float(image.findtext("height")) / SCALE) for image in (solid, fade)] == [(0, 48), (48, 24)]
    assert [image.findtext("texture") for image in (solid, fade)] == ["lexmedia/white.png", "lexmedia/fade_down.png"]
    for image in (solid, fade):
        assert image.find("texture").get("colordiffuse") == "$VAR[LM_Profile_background]" and float(image.findtext("width")) / SCALE == 1280
        assert not image.findall("animation") and image.find("visible") is None, "both come and go with the group"


def test_the_empty_home_goes_16_lower(skin_built):
    empty = home_window(skin_built).find(".//control[@id='140']")
    assert float(empty.findtext("height")) / SCALE == 328
    assert [float(label.findtext("top")) / SCALE for label in empty.findall("control[@type='label']")] == [204, 244]
    assert float(empty.findtext("include[@content='LM_FilesPill']/param[@name='top']")) / SCALE == 288


@pytest.mark.parametrize("digits", [a + b + c + d for a, b, c, d in __import__("itertools").permutations("1234")])
def test_the_chips_of_home_follow_every_order_of_the_libraries(built, digits):
    from builder.areas.shared import order_of, order_when
    _, left, _ = home_parts(built)
    mine = [use for use in left.findall("include") if use.get("condition") == order_when(digits)]
    values = [effective(built, use) for use in mine]
    assert [one["id"] for one in values] == [chip for name in order_of(digits) for chip in ORDERED[name]]
    for one in values:
        string, icon, flag, click, then = HOME_LIBRARIES[one["id"]]
        assert (one["label"], one["icon"]) == (f"$LOCALIZE[{string}]", f"lexmedia/icons/{icon}.png")
        assert (one["visible"], one["click"], one["then"]) == (f"!Skin.HasSetting({flag})", click, then)
        assert (one["arrow"], one["end"]) == ("", "clear"), "it only leads somewhere"
        assert float(one["step"]) / SCALE == 32, "8 between the pills"
        assert (one["below"], one["focus"]) == ("SetFocus($VAR[LM_HomeBelow_110])", "SetProperty(lm.home.row,110,home)")


def test_one_set_of_chips_is_there_for_each_order(built):
    _, left, _ = home_parts(built)
    conditions = [use.get("condition") for use in left.findall("include")]
    assert len(set(conditions)) == 24 and len(conditions) == 24 * 5 and None not in conditions
    assert left.find("defaultcontrol") is None, "the first chip that is shown takes the focus, whatever the order"


def test_the_chips_of_home_reach_the_side_menu_and_the_buttons(built):
    _, left, right = home_parts(built)
    assert left.get("id") == "110"
    assert [(way.tag, way.text) for way in left if way.tag.startswith("on")] == [
        ("onup", "noop"), ("onleft", MENU), ("onleft", "9000"), ("onright", "116")]
    refresh, dots = [effective(built, use) for use in right.findall("include[@content='LM_RoundButton']")]
    assert (refresh["prev"], refresh["next"], dots["prev"], dots["next"]) == ("110", "117", "116", "5290")
    assert {(one["up"], one["down"], one["focus"]) for one in (refresh, dots)} == {
        ("noop", "SetFocus($VAR[LM_HomeBelow_110])", "SetProperty(lm.home.row,110,home)")}


def test_the_refresh_button_turns_while_the_library_is_scanned(built):
    refresh, dots = [effective(built, use) for use in home_parts(built)[2].findall("include[@content='LM_RoundButton']")]
    assert (refresh["click"], refresh["spinner"], dots["spinner"]) == ("NotifyAll(script.lexmedia,refresh|all)", "Library.IsScanningVideo", "false")
    definition = include(built, "LM_RoundButton").find("definition/control/control")
    spinners = [group for group in definition.findall("control[@type='group']")]
    assert len(spinners) == 2
    for group in spinners:
        assert "$PARAM[spinner]" in group.findtext("visible")
        image = group.find("control[@type='image']")
        assert image.findtext("texture") == "lexmedia/spinner.png" and image.find("animation").get("effect") == "rotate"
    icons = [image for image in definition.findall("control[@type='image']")]
    assert all("![$PARAM[spinner]]" in image.findtext("visible") for image in icons) and len(icons) == 2


def test_the_dots_of_home_lead_to_the_libraries_and_to_the_clock_that_may_be_switched_off(skin_built, built):
    """The menu of the clock goes with the pill when both of its switches are off, so there is a way to it that stays."""
    dots = effective(built, home_parts(built)[2].findall("include[@content='LM_RoundButton']")[1])
    assert (dots["click"], dots["then"]) == ("SetProperty(lm.sheet,home,home)", "ActivateWindow(1142)")
    sheet = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml").getroot()
    assert [way.text for way in sheet.findall("onload") if way.get("condition") == "String.IsEqual(Window(home).Property(lm.sheet),home)"] == ["SetFocus(791)"]
    group = sheet.find(".//control[@id='790']")
    assert group.findtext("visible") == "String.IsEqual(Window(home).Property(lm.sheet),home)"
    rows = [{param.get("name"): param.text for param in row.findall("param")} for row in group.findall("include")]
    assert rows == [{"id": "791", "up": "noop", "down": "792", "label": "$LOCALIZE[31280]", "click": "NotifyAll(script.lexmedia,manage_libraries)"},
                    {"id": "792", "up": "791", "down": "noop", "label": "$LOCALIZE[31190]", "click": "NotifyAll(script.lexmedia,clock_menu)"}]


ROWS_THAT_CAN_BE_FIRST = {101: (), 102: (), 103: (), 104: (), 105: (), 106: ()}


def there(row):
    """Facts with which exactly this row is there."""
    from test_home_focus_after_menu import CONTINUE_EMPTY, NO_ALBUMS, RADIO, filled
    if row == 101:
        return (NO_ALBUMS,)
    if row == 104:
        return (CONTINUE_EMPTY,)
    return (CONTINUE_EMPTY, NO_ALBUMS, filled(row), *((RADIO,) if row == 105 else ()))


@pytest.mark.parametrize("row", ROWS_THAT_CAN_BE_FIRST)
def test_up_from_the_first_row_leads_to_the_chips_and_down_from_them_to_it(skin_built, row):
    from test_home_focus_after_menu import value
    assert value(skin_built, "Home", f"LM_HomeAbove_{row}", *there(row)) == "110"
    assert value(skin_built, "Home", "LM_HomeBelow_110", *there(row)) == str(row)


def test_with_every_library_hidden_up_still_reaches_the_buttons(skin_built):
    from test_home_focus_after_menu import value
    hidden = [f"Skin.HasSetting(hide_{name})" for name in ("cartoons", "movies", "music", "radio", "series")]
    assert value(skin_built, "Home", "LM_HomeAbove_101", *hidden) == "116"
    assert value(skin_built, "Home", "LM_HomeAbove_101", *hidden[1:]) == "110"


def test_the_header_of_home_counts_as_a_place_the_viewer_moved_to():
    from test_ready_signal import source_timers
    assert "ControlGroup(5110).HasFocus" in source_timers()["lm_home_moved"].findtext("start")


@pytest.mark.parametrize("page", PAGES)
def test_the_other_headers_have_nothing_of_home(built, page):
    head, left, right = parts(built, page)
    assert not [use for use in head.iter("include") if use.get("condition")]
    for use in [*left.findall("include"), *right.findall("include[@content='LM_RoundButton']")]:
        assert not {param.get("name") for param in use.findall("param")} & {"focus", "leave", "arrow", "end", "end_border"}


def test_down_from_every_control_of_the_header_of_home_says_the_way_first(built):
    head, left, right = home_parts(built)
    way = "SetProperty(lm.home.way,down,home)"
    assert [action.text for action in head.find("control[@id='5291']").findall("ondown")] == [way, "SetFocus($VAR[LM_HomeBelow_110])"]
    for use in [*left.findall("include"), *right.findall("include[@content='LM_RoundButton']")]:
        assert effective(built, use)["leave"] == way


def test_every_way_of_home_is_used(skin_built):
    drawn = "".join(file.read_text() for file in (skin_built / "xml").glob("*.xml"))
    names = {node.get("name") for node in ET.parse(skin_built / "xml/Includes_LexMedia_Home.xml").getroot().findall("variable")}
    assert not {name for name in names if f"VAR[{name}]" not in drawn}  # $VAR or $ESCVAR


def test_with_every_library_hidden_and_nothing_below_down_stays_in_the_header(skin_built):
    from test_home_focus_after_menu import ALL_HIDDEN, CONTINUE_EMPTY, NO_ALBUMS, value
    assert value(skin_built, "Home", "LM_HomeBelow_110", CONTINUE_EMPTY, NO_ALBUMS, *ALL_HIDDEN) == "116"


@pytest.mark.parametrize("name", ["chip", "chip_on"])
@pytest.mark.parametrize("end", ["end", "clear"])
def test_the_two_pieces_of_a_chip_leave_no_line_between_them(name, end):
    """The start is 32 dp wide. Kodi smooths the edge where a piece begins, so the other one begins a pixel earlier."""
    from builder.areas import library
    pieces = library.shape_textures(lambda dp: round(dp * SCALE))
    start, rest = pieces[f"{name}_start"], pieces[f"{name}_{end}"]
    middle = start.shape[0] // 2
    assert start[middle, -1] == rest[middle, start.shape[1] - 1] == 1 and rest[middle, start.shape[1] - 2] == 0


def test_what_is_nested_in_an_include_stands_where_kodi_puts_it(skin_out):
    """Kodi looks for <nested/> among the controls of an include and right inside them, no deeper."""
    for file in skin_out.rglob("Includes_LexMedia_*.xml"):
        for include in ET.parse(file).getroot().iter("include"):
            for definition in include.findall("definition"):
                filled = {node for one in definition for node in (one, *one) if node.tag == "nested"}
                assert set(definition.iter("nested")) == filled, include.get("name")
