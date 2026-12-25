"""The pages with chips have one header: the chips at the left, the buttons of the page and then the weather and the time at the right."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from builder.assemble import text_width
from builder.template import SCALE
from lexmedia import languages
from test_listening_bar_skin import holds

PAGES = ("video", "music", "radio", "channels", "guide")
BEFORE = json.loads((Path(__file__).parent / "fixtures/header_heads.json").read_text())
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


def test_the_old_heads_are_gone(skin_built):
    text = "".join(file.read_text() for file in (skin_built / "xml").glob("*.xml"))
    assert "LM_LibraryHead_" not in text and "LM_TvHead_" not in text


@pytest.mark.parametrize("page", PAGES)
def test_the_right_part_stands_at_the_same_place(built, page):
    head, _, right = parts(built, page)
    x, y, width, height = box(right)
    assert (x + width, y, height) == (1232, 8, 40)
    assert right.findtext("align") == "right" and right.findtext("orientation") == "horizontal" and right.findtext("itemgap") == f"{8 * SCALE:g}"
    uses = right.findall("include")
    assert [name_of(use) for use in uses] == ["LM_RoundButton"] * (len(uses) - 1) + ["LM_HeaderStatus"]
    assert not head.findall("include"), "a button outside the right part would not move with the pill"


def widest_pill():
    return 16 + 26 + text_width("-88°C   88:88 PM", 14) * 1.015 + 16


@pytest.mark.parametrize("page", PAGES)
def test_the_left_row_starts_at_88_and_ends_before_the_right_part(built, page):
    head, left, right = parts(built, page)
    x, y, width, height = box(left)
    assert (x, y, height) == (88, 8, 40)
    buttons = len(right.findall("include")) - 1
    assert x + width <= box(right)[0] and x + width + 16 <= 1232 - buttons * 48 - widest_pill()
    assert x + width > 1232 - buttons * 48 - widest_pill() - 16 - 12, "no more room is taken from the chips than the right part needs"
    group = left.get("id")
    fades = {image.findtext("visible"): image for image in head.findall("control[@type='image']")}
    before, after = fades[f"Container({group}).HasPrevious"], fades[f"Container({group}).HasNext"]
    assert box(before)[0] == 88 and box(before)[2] == box(after)[2] == 48
    assert box(after)[0] + 48 == pytest.approx(x + width, abs=0.5)
    assert after.find("texture").get("flipx") == "true" and before.find("texture").get("flipx") is None


def test_the_chips_of_live_tv_start_where_all_chips_start(built):
    """The tab chip is a plain one, whose first 16 dp are clear: at the start of a row it needs a whole pill."""
    _, left, _ = parts(built, "channels")
    first = left.find("include")
    given = {param.get("name"): param.text for param in first.findall("param")}
    assert given["id"] == "541"
    assert (given["face"], given["face_on"]) == ("lexmedia/xml/pill40.png", "lexmedia/xml/chip_focus.png")
    for page in ("video", "music", "radio"):
        assert parts(built, page)[1].find("include").get("content") == "LM_HeaderChip"


def status(built):
    row = include(built, "LM_HeaderStatus").find(".//control[@type='grouplist']")
    groups = row.findall("control[@type='group']")
    return row, groups, row.find("control[@type='button']")


@pytest.mark.parametrize("facts, shown, weather", [
    ((*WEATHER,), True, True), ((), True, False), ((*WEATHER, NO_ADDON), True, False), ((*WEATHER, "Skin.HasSetting(no_weather)"), True, False),
    ((*WEATHER, *NO_CLOCK), True, True), (NO_CLOCK, False, False), ((*WEATHER, *NO_CLOCK, "Skin.HasSetting(no_weather)"), False, False)])
def test_the_pill_holds_what_is_wanted_and_there(built, facts, shown, weather):
    row, (with_weather, without), _ = status(built)
    stands = lambda control: holds(control.findtext("visible"), *facts)
    assert stands(row) is shown
    if shown:
        assert (stands(with_weather), stands(without)) == (weather, not weather)
    assert all(holds(image.findtext("visible") or "true", "true", *facts) for image in with_weather.findall("control"))


def test_the_pill_says_the_temperature_and_then_the_time(built):
    variable = next(node for node in built["Shared"].findall("variable") if node.get("name") == "LM_HeaderStatusText")

    def said(*facts):
        return next((value.text for value in variable.findall("value") if holds(value.get("condition") or "true", "true", *facts)), "")

    temperature, time = "$INFO[Window(Weather).Property(Current.Temperature)]$INFO[System.TemperatureUnits]", "$INFO[System.Time]"
    assert said(*WEATHER) == f"{temperature}   {time}"
    assert said() == time
    assert said(*WEATHER, *NO_CLOCK) == temperature
    assert status(built)[2].findtext("label") == "$VAR[LM_HeaderStatusText]"
    icon = next(node for node in status(built)[1][0].iter("texture") if "FanartCode" in (node.text or ""))
    assert icon.text == "$INFO[Weather.FanartCode,weather/small/,.png]"


def test_the_pill_is_no_button_for_anybody(built):
    """Kodi asks CanFocus for the remote, the mouse and the finger alike, and a disabled control has none."""
    row, groups, button = status(built)
    assert button.findtext("enable") == "false"
    assert not [node.tag for node in button if node.tag.startswith("on") and node.tag != "onback"]
    assert button.findtext("disabledcolor") == button.findtext("textcolor") == "$VAR[LM_Profile_text]"
    assert button.find("texturefocus").text == button.find("texturenofocus").text
    assert not [node for node in row.iter("control") if node.get("type") == "button" and node is not button]
    assert not [node for node in row.iter("animation")]


@pytest.mark.parametrize("facts, inset", [(WEATHER, 26), ((), 0)])
def test_the_pill_is_as_wide_as_its_content(built, facts, inset):
    row, groups, button = status(built)
    assert button.find("width").text == "auto"
    assert float(button.findtext("textoffsetx")) / SCALE == 16
    group = next(group for group in groups if holds(group.findtext("visible"), *facts))
    assert (float(group.findtext("width")) + float(row.findtext("itemgap"))) / SCALE == inset
    cap = group.find("control/texture[.='lexmedia/xml/chip_start.png']/..")
    assert float(cap.findtext("width")) / SCALE == inset + 32, "the fill reaches the part of the button that is drawn"


def effective(built, use):
    name = use.get("content")
    values = {param.get("name"): param.text or "" for param in include(built, name).findall("param")}
    return values | {param.get("name"): param.text or "" for param in use.findall("param")}


@pytest.mark.parametrize("page", PAGES)
def test_every_control_and_action_of_the_old_head_is_there(built, page):
    was = BEFORE[page]
    _, left, right = parts(built, page)
    assert (left.get("id"), left.findtext("defaultcontrol")) == (was["row"], was["default"])
    assert [[node.tag, node.get("condition"), node.text] for node in left if node.tag.startswith("on")] == was["ways"]
    uses = [*left.findall("include"), *right.findall("include")[:-1]]
    assert [use.get("content") for use in uses] == [name for name, _ in was["parts"]]
    for use, (_, values) in zip(uses, was["parts"]):
        now = effective(built, use)
        assert {key: now.get(key) for key in values} == values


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
