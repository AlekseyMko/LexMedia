"""The menu that the weather and the time in the header open: a side sheet like the others, with the clock and the weather each under its heading."""
import re
import xml.etree.ElementTree as ET

import pytest
from builder.assemble import all_strings, text_width
from builder.areas import settings
from kodi_walk import Walk
from lexmedia import languages
from test_header_pill import MENU, PILL
from test_labels_fit import width
from test_page_header import number_of

SHEET = "Custom_1142_LexMediaSheet.xml"
CLOCK, HOURS, ZONE, WEATHER, UNIT, CITY, ADD, ADD_FIRST = "871", "872", "873", "874", "875", "876", "877", "878"
ROWS = (CLOCK, HOURS, ZONE, WEATHER, UNIT, CITY, ADD, ADD_FIRST)
FULL = {"lm.clock.hours": "24", "lm.clock.zone": "Europe/Sofia", "lm.clock.weather": "1", "lm.clock.city": "1", "lm.clock.addons": "1"}
HELPER = "NotifyAll(script.lexmedia,{})"
CLOSED = "Dialog.Close(1142)"
CELSIUS = "String.IsEqual(System.TemperatureUnits,$LOCALIZE[20029])"
BUSY = "String.StartsWith(Weather.Temperature,$LOCALIZE[503])"
OFF = {"clock": "Skin.HasSetting(no_clock)", "weather": "Skin.HasSetting(no_weather)"}


@pytest.fixture
def sheet(skin_built):
    def opened(*facts, **changed):
        held = {**FULL, **{f"lm.clock.{name}": value for name, value in changed.items()}, "lm.sheet": "clock"}
        walk = Walk(skin_built, SHEET, {name: value for name, value in held.items() if value}, facts)
        walk.run([(one.get("condition"), one.text) for one in walk.root.findall("onload")])
        return walk
    return opened


def rows(walk):
    return [number for number in ROWS if walk.shown(walk.one(number))]


def value(walk, number):
    """The text at the right end of a row."""
    said = {walk.value(one.findtext("label")) for one in walk.parents[walk.one(number)].findall("control") if one.get("type") == "label" and walk.shown(one)}
    return said.pop() if said else None


def switch(walk, number):
    drawn = {one.findtext("texture").rpartition("_")[2].removesuffix(".png") for one in walk.parents[walk.one(number)].findall("control")
             if (one.findtext("texture") or "").startswith("lexmedia/xml/dialogs/switch_") and walk.shown(one)}
    return drawn.pop() if drawn else None


def test_the_sheet_is_that_of_the_others_with_its_title_and_the_focus_on_the_first_row(sheet):
    walk = sheet()
    title, = (one for one in walk.root.iter("control") if one.findtext("font") == "lm_header" and walk.shown(one))
    assert walk.value(title.findtext("label")) == "$LOCALIZE[31190]" and walk.at == CLOCK
    lists = [one for one in walk.one(5000).findall("control") if one.get("type") == "grouplist" and walk.shown(one)]
    assert [one.get("id") for one in lists] == ["870"]


def test_two_headings_in_words_that_the_settings_have(sheet):
    walk = sheet()
    said = [one.findtext("label") for one in walk.one(870).iter("control") if one.findtext("font") == "lm_strong" and walk.shown(one)]
    assert said == [settings.text_label(settings.own(name)) for name in ("clock", "weather")]
    lines = [one for one in walk.one(870).iter("control") if one.findtext("texture") == "lexmedia/white.png" and walk.shown(one)]
    assert len(lines) == 1, "none above the first"
    order = [one.get("id") or one.findtext("font") for one in walk.one(870).iter("control") if one.get("id") in ROWS or one.findtext("font") == "lm_strong"]
    assert order == ["lm_strong", CLOCK, HOURS, ZONE, "lm_strong", WEATHER, UNIT, CITY, ADD, ADD_FIRST]


def test_every_heading_of_the_sheets_is_drawn_by_one_include(skin_built):
    text = (skin_built / "xml" / SHEET).read_text()
    assert text.count('content="LM_SheetHeading"') == 4 and "lm_strong" not in re.sub(r'<control type="button".*?</control>', "", text, flags=re.S)


@pytest.mark.parametrize("changed, there", [
    ({}, [CLOCK, HOURS, ZONE, WEATHER, UNIT, CITY]), ({"zone": ""}, [CLOCK, HOURS, WEATHER, UNIT, CITY]), ({"city": ""}, [CLOCK, HOURS, ZONE, WEATHER, UNIT]),
    ({"weather": "", "city": ""}, [CLOCK, HOURS, ZONE, ADD]), ({"weather": "", "city": "", "zone": ""}, [CLOCK, HOURS, ADD]),
    ({"weather": "", "city": "", "addons": ""}, [CLOCK, HOURS, ZONE, ADD_FIRST])])
def test_the_rows_that_are_there_and_the_ways_between_them(sheet, changed, there):
    walk = sheet(**changed)
    assert rows(walk) == there
    for tag, order in (("ondown", there), ("onup", there[::-1])):
        walk.point(order[0])
        passed = [walk.at]
        for _ in order:
            passed.append(walk.key(tag).at)
        assert passed == [*order, order[-1]], tag
    for number in there:
        assert walk.point(number).key("onleft").at == walk.key("onright").at == number and not walk.refused


def test_the_rows_stay_with_a_switch_that_is_off(sheet):
    assert rows(sheet(*OFF.values())) == rows(sheet())


@pytest.mark.parametrize("number, name", [(CLOCK, "clock"), (WEATHER, "weather")])
def test_a_switch_is_that_of_the_settings_and_the_sheet_stays(sheet, number, name):
    row = next(one for one in settings.rows_for("appearance") if one["id"] == name)
    assert switch(sheet(), number) == "on" and switch(sheet(OFF[name]), number) == "off"
    walk = sheet().click(number)
    assert walk.done == [row["click"]] == [f"Skin.ToggleSetting(no_{name})"]
    assert value(walk, number) is None


@pytest.mark.parametrize("hours, said", [("24", "$LOCALIZE[31193]"), ("12", "$LOCALIZE[31194]")])
def test_the_time_format(sheet, hours, said):
    walk = sheet(hours=hours)
    assert value(walk, HOURS) == said and walk.one(HOURS).findtext("label") == "$LOCALIZE[14107]"
    assert walk.click(HOURS).done == [HELPER.format("clock_hours")], "and the sheet stays"


def test_the_time_zone_opens_kodis_page(sheet):
    walk = sheet()
    assert value(walk, ZONE) == "Europe/Sofia" and walk.one(ZONE).findtext("label") == "$LOCALIZE[31192]"
    assert walk.click(ZONE).done == [CLOSED, HELPER.format("clock_zone")]


def test_the_temperature_unit_is_what_kodi_shows(sheet):
    walk = sheet()
    assert value(walk, UNIT) == "$INFO[System.TemperatureUnits]" and walk.one(UNIT).findtext("label") == "$LOCALIZE[14105]"
    assert walk.click(UNIT).done == [HELPER.format("clock_unit")]


def test_the_settings_of_the_weather_and_the_way_to_one(sheet):
    """Kodi itself lets choose an add-on, installs it and takes it. It opens nothing while none is installed: then its own page does. The weather is switched on with
    it, and that is last because Kodi writes its settings to the disk then."""
    assert sheet().click(CITY).done == [CLOSED, HELPER.format("weather_settings")]
    assert sheet(weather="", city="").click(ADD).done == [CLOSED, "Addon.Default.Set(xbmc.python.weather)", "Skin.Reset(no_weather)"]
    assert sheet(weather="", city="", addons="").click(ADD_FIRST).done == [CLOSED, HELPER.format("weather_add"), "Skin.Reset(no_weather)"]
    assert sheet().one(ADD).findtext("label") == sheet().one(ADD_FIRST).findtext("label") == "$LOCALIZE[31197]"


def test_a_row_that_leads_out_of_the_editor_asks_first(sheet):
    """The others open a dialog above it at most."""
    changed = {"lm.ed.dirty": "1"}
    question = [HELPER.format("edit_leave|sheet")]
    for given in ({}, {"weather": "", "city": ""}, {"weather": "", "city": "", "addons": ""}):
        for number in rows(sheet(**given)):
            usual, walk = sheet(**given).click(number).done, sheet("Window.IsActive(1144)", **given)
            walk.properties.update(changed)
            assert walk.click(number).done == (question if number in (ZONE, ADD_FIRST) else usual), number
            walk = sheet(**given)
            walk.properties.update(changed)
            assert walk.click(number).done == usual, "an editor that is not open asks nothing"


def test_kodis_choice_of_an_add_on_leads_to_more_of_them(skin_built):
    """Add-ons with their descriptions, then Get more. The pointer and a finger reach the button by itself."""
    walk = Walk(skin_built, "DialogSelect.xml", facts=("Control.IsVisible(6)",))
    more = walk.one(5)
    walk.at = "6"
    assert more.findtext("visible") == "true" and not walk.can_focus(walk.one(9010))
    assert walk.key("ondown").at in ("5", "8") and walk.point("5").key("onup").at == "6"


def test_a_value_is_drawn_once_in_the_ink_of_its_row(sheet):
    walk = sheet()
    for number, ink in ((HOURS, "$VAR[LM_Profile_textMuted]"), (HOURS, "$VAR[LM_RowMuted]")):
        walk.at = number if ink == "$VAR[LM_RowMuted]" else CLOCK
        drawn = [one for one in walk.parents[walk.one(number)].findall("control") if one.get("type") == "label" and walk.shown(one)]
        assert [one.findtext("textcolor") for one in drawn] == [ink]


# the words

OURS = {31190: ("Clock and weather", "Часы и погода"), 31191: ("Show clock", "Показывать часы"), 31192: ("Time zone", "Часовой пояс"), 31193: ("24 hours", "24 часа"),
        31194: ("12 hours", "12 часов"), 31195: ("Show weather", "Показывать погоду"), 31196: ("City and weather settings", "Город и настройки погоды"), 31197: ("Add weather", "Добавить погоду")}


@pytest.mark.parametrize("number", OURS)
def test_the_words(number):
    texts = all_strings()[str(number)]
    assert (texts["en"], texts["ru"]) == OURS[number] and set(texts) == set(languages.CODES)


# Kodi's own words for the two other rows, at their longest in the languages of its add-ons (branch omega of xbmc/repo-resources)
KODIS = {"14107": ("Időformátum(12/24)", "Formato para Horário", "Format de l'heure"), "14105": ("Единица измерения температуры", "Hőmérséklet mértékegysége", "Unité de température")}
LONGEST_ZONE = "America/Argentina/ComodRivadavia"


def room(walk, number):
    """(where the label begins, where the value ends)"""
    row = walk.one(number)
    end = next(number_of(one, "left") + number_of(one, "width") for one in walk.parents[row].findall("control") if one.get("type") == "label")
    return number_of(row, "textoffsetx"), end


@pytest.mark.parametrize("code", languages.CODES)
def test_every_row_and_its_value_fit(sheet, code):
    walk = sheet()
    plain = lambda text: text_width(text, 14) * 1.032  # lm_plain
    for number in ROWS:
        label = walk.one(number).findtext("label")[10:-1]
        long = width(label, code, "lm_body") if label in all_strings() else max(text_width(text, 16) * 1.045 for text in KODIS[label])
        beside = {HOURS: max(width("31193", code, "lm_plain"), width("31194", code, "lm_plain")), ZONE: plain("America/Argentina/Buenos_Aires"), UNIT: plain("°Ré")}.get(number)
        if number in (CLOCK, WEATHER):
            left = min(number_of(one, "left") for one in walk.parents[walk.one(number)].findall("control") if "switch_" in (one.findtext("texture") or ""))
            assert 16 + long + 12 <= left, number
        elif beside:
            start, end = room(walk, number)
            assert start + long + 12 + beside <= end == 416, number
        else:
            assert 16 + long <= 416, number
    assert width("31190", code, "lm_header") <= 432


def test_a_zone_that_is_too_long_is_cut_and_does_not_run_into_its_name(sheet):
    walk = sheet()
    held = next(one for one in walk.parents[walk.one(ZONE)].findall("control") if one.get("type") == "label")
    assert number_of(held, "left") >= 16 + max(width("31192", code, "lm_body") for code in languages.CODES)
    assert text_width(LONGEST_ZONE, 14) * 1.032 <= number_of(held, "width")


# the pill beside it

@pytest.mark.parametrize("facts, said", [
    ((CELSIUS,), "21°   18:57"), ((), "70°F   18:57"), ((BUSY,), "18:57"), ((CELSIUS, BUSY), "21°   18:57"),
    ((CELSIUS, OFF["clock"]), "21°"), ((OFF["clock"],), "70°F"), ((OFF["clock"], BUSY), "")])
def test_the_pill_shows_the_unit_that_was_chosen(skin_built, facts, said):
    """A weather add-on writes °C. Kodi changes that only for Weather.Temperature, which says "Busy" while the add-on runs."""
    walk = Walk(skin_built, "Home.xml", {}, ("Weather.IsFetched", *facts))
    text = walk.variable("LM_HeaderStatusText")
    for name, held in (("Window(Weather).Property(Current.Temperature)", "21"), ("Weather.Temperature", "70°F"), ("System.Time", "18:57")):
        text = text.replace(f"$INFO[{name}]", held)
    assert text == said


def test_the_menu_is_no_timer_and_opens_by_the_pill_and_the_menu_of_home_alone(skin_built):
    timers = (skin_built / "xml/Timers.xml").read_text()
    assert "Weather." not in timers and "clock" not in timers
    calls = {file.name for file in (skin_built / "xml").glob("*.xml") if MENU in file.read_text()}
    assert calls == {"Includes_LexMedia_Shared.xml", SHEET} and PILL
    assert ET.parse(skin_built / "xml" / SHEET).getroot().get("type") == "dialog"
