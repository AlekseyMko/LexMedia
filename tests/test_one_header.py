"""The pages with chips have one header: the chips at the left, the buttons of the page and then the weather and the time at the right."""
import json
import xml.etree.ElementTree as ET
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
# (row, default, way down, whether it comes back from the bar, chips as (id, click, then), buttons as (id, click, then, left, right)), as in the build of main
MAIN = {
    "video": ("310", "302", VIDEO, "true",
              [("301", "SetProperty(lm.sheet,library,home)", SHEET), ("302", "SetProperty(lm.sheet,tab,home)", SHEET),
               ("303", "NotifyAll(script.lexmedia,filters)", "noop"), ("304", "SetProperty(lm.sheet,sort,home)", SHEET),
               ("305", "SetProperty(lm.sheet,grouping,home)", SHEET)],
              [("306", "NotifyAll(script.lexmedia,shuffle|library)", "noop", "310", "307"),
               ("307", "SetProperty(lm.sheet,more,home)", SHEET, "306", "noop")]),
    "music": ("519", "512", MUSIC, "false",
              [("511", MUSIC_SHEET.format("library"), "noop"), ("512", MUSIC_SHEET.format("tab"), "noop"),
               ("513", MUSIC_SHEET.format("sort"), "noop"), ("510", MUSIC_SHEET.format("sort"), "noop")],
              [("514", "NotifyAll(script.lexmedia,music_all)", "noop", "519", "515"), ("515", MUSIC_SHEET.format("more"), "noop", "514", "noop")]),
    "radio": ("529", "521", RADIO, "false",
              [("521", MUSIC_SHEET.format("library"), "noop"), ("522", MUSIC_SHEET.format("radio_sort"), "noop")],
              [("523", "NotifyAll(script.lexmedia,radio_view|50)", "noop", "529", "520"),
               ("520", "NotifyAll(script.lexmedia,radio_view|51)", "noop", "523", "noop")]),
    "channels": ("549", "541", "SetFocus(56)", "false", TV_CHIPS, []),
    "guide": ("549", "541", "SetFocus(50)", "false", TV_CHIPS, [("544", "ActivateWindow(PVRGuideControls)", "noop", "549", "noop")])}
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
    head = include(built, f"LM_Header_{page}")
    left, right = head.findall("control[@type='grouplist']")
    return head, left, right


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
    x, y, width, height = box(right)
    assert (x + width, y, height) == (1232, 8, 40)
    assert right.findtext("align") == "right" and right.findtext("orientation") == "horizontal" and right.findtext("itemgap") == f"{8 * SCALE:g}"
    uses = right.findall("include")
    assert [name_of(use) for use in uses] == ["LM_RoundButton"] * (len(uses) - 1) + ["LM_HeaderStatus"]
    assert not head.findall("include"), "a button outside the right part would not move with the pill"


@pytest.mark.parametrize("page", PAGES)
def test_the_left_row_starts_at_88_and_ends_before_the_right_part(built, page):
    head, left, right = parts(built, page)
    x, y, width, height = box(left)
    start = 72 if page in ("channels", "guide") else 88
    assert (x, y, height) == (start, 8, 40)
    buttons = len(right.findall("include")) - 1
    assert x + width <= box(right)[0]
    assert x + width + 16 <= 1232 - buttons * 48 - width_of_text("188°   88:88 PM", TITLE) - 60, "the widest pill and the buttons fit beside the chips"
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
    strip, = (image for image in music.iter("control") if image.get("type") == "image" and image.findtext("visible") == "$EXP[lm_tracks_root]"
              and image.findtext("texture") == "lexmedia/white.png")
    assert [float(strip.findtext(side)) / SCALE for side in ("left", "width", "height")] == [72, 1280 - 72, 52]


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
    fills += [button.find(name).get("colordiffuse") for name in ("texturefocus", "texturenofocus")]
    assert fills == ["$VAR[LM_Profile_surfaceHigh]"] * 4


def status(built):
    row = include(built, "LM_HeaderStatus").find(".//control[@type='grouplist']")
    groups = row.findall("control[@type='group']")
    return row, groups, row.find("control[@type='button']")


CODE = "Window(Weather).Property(Current.FanartCode)"


@pytest.mark.parametrize("facts, shown, weather", [
    ((*WEATHER,), True, True), ((), True, False), ((*WEATHER, NO_ADDON), True, False), ((*WEATHER, "Skin.HasSetting(no_weather)"), True, False),
    ((*WEATHER, f"String.IsEmpty({CODE})"), True, False), ((*WEATHER, f"String.IsEqual({CODE},na)"), True, False),
    ((*WEATHER, *NO_CLOCK), True, True), (NO_CLOCK, False, False), ((*WEATHER, *NO_CLOCK, "Skin.HasSetting(no_weather)"), False, False)])
def test_the_pill_holds_what_is_wanted_and_there(built, facts, shown, weather):
    row, (with_weather, without), _ = status(built)
    stands = lambda control: holds(control.findtext("visible"), *facts)
    assert stands(row) is shown
    if shown:
        assert (stands(with_weather), stands(without)) == (weather, not weather)
    assert all(holds(image.findtext("visible") or "true", "true", *facts) for image in with_weather.findall("control"))


def test_the_weather_is_asked_for_only_when_it_is_wanted(built):
    """Asking Weather.IsFetched starts the weather add-on, and Kodi reads an AND from the left up to the first false."""
    condition = next(node for node in built["Shared"].findall("expression") if node.get("name") == "lm_header_weather").text
    assert condition.index("Skin.HasSetting(no_weather)") < condition.index("String.IsEmpty(Weather.Plugin)") < condition.index("Weather.IsFetched")
    assert "|" not in condition and "[" not in condition


def test_the_pill_says_the_temperature_and_then_the_time(built):
    variable = next(node for node in built["Shared"].findall("variable") if node.get("name") == "LM_HeaderStatusText")

    def said(*facts):
        return next((value.text for value in variable.findall("value") if holds(value.get("condition") or "true", "true", *facts)), "")

    temperature, time = "$INFO[Window(Weather).Property(Current.Temperature)]°", "$INFO[System.Time]"
    assert said(*WEATHER) == f"{temperature}   {time}"
    assert said() == time
    assert said(*WEATHER, *NO_CLOCK) == temperature
    assert status(built)[2].findtext("label") == "$VAR[LM_HeaderStatusText]"


def test_the_weather_icon_is_drawn_in_the_ink_of_the_theme(built):
    """The pictures are 100 x 100 with the drawing in the middle half."""
    group = status(built)[1][0]
    image = next(image for image in group.findall("control[@type='image']") if "FanartCode" in (image.findtext("texture") or ""))
    assert image.findtext("texture") == f"$INFO[{CODE},weather/small/,.png]"
    assert image.find("texture").get("colordiffuse") == "$VAR[LM_Profile_text]"
    assert box(image) == (6, 0, 40, 40)


def test_the_pill_is_no_button_for_anybody(built):
    """Kodi asks CanFocus for the remote, the mouse and the finger alike, and a disabled control has none."""
    row, groups, button = status(built)
    assert button.findtext("enable") == "false"
    assert not [node.tag for node in button if node.tag.startswith("on") and node.tag != "onback"]
    assert button.findtext("disabledcolor") == button.findtext("textcolor") == "$VAR[LM_Profile_text]"
    assert button.find("texturefocus").text == button.find("texturenofocus").text
    assert not [node for node in row.iter("control") if node.get("type") == "button" and node is not button]
    assert not [node for node in row.iter("animation")]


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
        ("onup", "noop"), ("onleft", MENU), ("onleft", "9000"), ("onright", buttons[0][0] if buttons else "noop")], "the children have their own way down"
    found = [effective(built, use) for use in left.findall("include")]
    assert [(one["id"], one["click"], one["then"]) for one in found] == chips
    assert {(one["below"], one["remember_bar"]) for one in found} == {(below, remember)}
    found = [effective(built, use) for use in right.findall("include[@content='LM_RoundButton']")]
    assert [(one["id"], one["click"], one["then"], one["prev"], one["next"]) for one in found] == buttons
    assert {(one["down"], one["remember_bar"], one["up"]) for one in found} <= {(below, remember, "noop")}


@pytest.mark.parametrize("name, below", [("LM_HeaderChip", "below"), ("LM_PlainChip", "below"), ("LM_RoundButton", "down")])
def test_down_from_a_control_of_the_header_is_one_way(built, name, below):
    definition = include(built, name).find("definition")
    assert [(way.get("condition"), way.text) for way in definition.iter("ondown")] == [
        ("$PARAM[remember_bar]", "SetProperty(lm.before.bar,$INFO[System.CurrentControlID],home)"), (None, f"$PARAM[{below}]")]
    assert not [way for way in definition.iter("include") if way.get("content") == "LM_DownToMiniPlayer"]


@pytest.mark.parametrize("name", ["LM_HeaderChip", "LM_PlainChip"])
def test_the_row_of_chips_gives_the_ways_to_the_sides(built, name):
    button = include(built, name).find("definition/control[@type='button']")
    assert [button.findtext(way) for way in ("onup", "onleft", "onright")] == ["noop"] * 3


@pytest.mark.parametrize("area, variable, when", [
    ("Library", "LM_BelowHeader", "$EXP[lm_tab_playlists]"), ("Library", "LM_BelowHeader", "$EXP[lm_folders]"),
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
    assert tuple(assemble.names()["HEADS"]) == PAGES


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
