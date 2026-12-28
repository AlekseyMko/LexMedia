"""What the menu of the clock and the weather asks of Kodi and changes in it. All of it is Kodi's own: the skin keeps no copy."""
import json
import sys
from pathlib import Path
from threading import Thread
from unittest.mock import Mock

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
SHEET, DIALOG = "Window.IsVisible(1142) | Window.IsVisible(1152)", "Window.IsActive(addonsettings)"
LANGUAGE, COUNTRY, ZONE = "locale.language", "locale.timezonecountry", "locale.timezone"
HOURS, FORMAT, UNIT, WEATHER = "locale.use24hourclock", "locale.timeformat", "locale.temperatureunit", "weather.addon"
UNITS = {"f": "°F", "c": "°C", "k": "K"}
SAVES = "Skin.Reset(parent_items)"
MULTI = {"addonid": "weather.multi", "name": "Multi Weather"}
USA, UK, RUSSIA, TWO_DIGITS = "h:mm:ss xx", "H:mm:ss", "H:mm:ss", "HH:mm:ss"  # the formats of regions: USA (12h), UK (24h), Russia and Bulgaria, and one that writes 09:05
WORDS = {20029: "°C", 14222: "Regional", 8: "Weather", 12382: "{0:s} xx"}
TOUCHES_THE_GUI = {WEATHER}  # Kodi's callback for it wants the lock of the GUI, whose thread waits for the setting as it draws the pill


class Kodi:
    """Kodi with its settings, its region and its weather add-ons. `later` holds what happens in the seconds that the helper waits. The clock is that of LangInfo.cpp."""

    def __init__(self):
        self.settings = {LANGUAGE: "resource.language.en_gb", COUNTRY: "Bulgaria", ZONE: "Europe/Sofia", HOURS: "regional", FORMAT: "regional", UNIT: "regional", WEATHER: ""}
        self.unit = "c"
        self.zones, self.countries = ["Europe/Sofia"], ["Bulgaria", "United States"]
        self.addons, self.plain, self.true = [], set(), set()
        self.properties, self.builtins, self.asked, self.later = {}, [], [], []
        self.waited, self.meanwhile = 0, lambda setting: None
        self.live_in(RUSSIA)

    def live_in(self, region):
        self.region, self.format = region, region
        self.set_24(self.settings[HOURS])
        self.set_format(self.settings[FORMAT])

    def set_24(self, value):
        self.uses_24 = "h" not in self.region if value == "regional" else value == "24hours"

    def prepared(self, text):
        return (text.replace("h", "H").replace("x", "") if self.uses_24 else text.replace("H", "h")).strip()

    def set_format(self, value):
        self.format = self.prepared(self.region if value == "regional" else value)

    def offered(self):
        return ["regional", *(["H:mm:ss", "HH:mm:ss"] if self.uses_24 else ["h:mm:ss", "hh:mm:ss", "h:mm:ss xx", "hh:mm:ss xx"])]

    def change(self, setting, value):
        """Kodi does nothing when the value is the one it has. Of a format that it does not offer it makes the regional one."""
        if value == self.settings[setting]:
            return
        self.settings[setting] = value
        if setting == FORMAT:
            self.set_format(value)
        if setting == HOURS:
            self.set_24(value)
            self.change(FORMAT, self.prepared(self.format))
            if self.settings[FORMAT] not in self.offered():
                self.change(FORMAT, "regional")

    def clock(self):
        """What System.Time says at 18:57."""
        hour = "18" if self.uses_24 else "06" if self.format.startswith("hh") else "6"
        return f"{hour}:57" + (" PM" if "xx" in self.format else "")

    def json_rpc(self, text):
        call = json.loads(text)
        method, params = call["method"], call["params"]
        self.asked.append(method)
        result = {}
        if method == "Settings.GetSettingValue":
            if params["setting"] not in self.settings:
                return json.dumps({"id": 1, "error": {"message": "Invalid params."}})
            result = {"value": self.settings[params["setting"]]}
        elif method == "Settings.SetSettingValue":
            assert params["setting"] in self.settings and params["setting"] not in TOUCHES_THE_GUI
            self.meanwhile(params["setting"])
            self.change(params["setting"], params["value"])
        elif method == "Addons.GetAddons":
            assert params == {"type": "xbmc.python.weather", "enabled": True, "properties": ["name"]}
            result = {"addons": self.addons} if self.addons else {"limits": {"total": 0}}
        elif method == "Settings.GetSettings":
            result = {"settings": self.page(params["filter"], params["level"])}
        else:
            raise AssertionError(method)
        return json.dumps({"id": 1, "result": result})

    def page(self, category, level):
        if category == {"section": "services", "category": "weather"}:
            used = self.settings[WEATHER]
            enabled = used in [one["addonid"] for one in self.addons] and used not in self.plain
            return [{"id": WEATHER, "enabled": True}, {"id": "weather.addonsettings", "enabled": enabled}]
        assert category == {"section": "interface", "category": "regional"}
        rows = [] if level == "basic" else [{"id": name, "options": [{"label": one, "value": one} for one in names]} for name, names in ((COUNTRY, self.countries), (ZONE, self.zones))]
        return [{"id": LANGUAGE, "value": self.settings[LANGUAGE]}, *(row for row in rows if row["id"] in self.settings)]

    def get_region(self, name):
        if name == "tempunit":
            return UNITS[self.unit if self.settings[UNIT] == "regional" else self.settings[UNIT]]
        assert name == "time"
        text = self.format.replace("HH", "%H") if self.format.startswith("HH") else self.format.replace("H", "%H").replace("hh", "%I").replace("h", "%I")
        return text.replace("mm", "%M").replace("ss", "%S").replace("xx", "%p")

    def builtin(self, action, *wait):
        assert not wait, "a call that waits for Kodi keeps Python's lock, which the weather add-on needs"
        assert SHEET not in self.true or action == SAVES, f"the sheet is still there: {action}"
        self.builtins.append(action)
        if action.startswith("Addon.OpenSettings("):
            self.true.add(DIALOG)
            self.later.append(lambda: None)
            self.later.append(lambda: self.true.discard(DIALOG))

    def wait(self, seconds):
        self.waited += seconds
        assert self.waited < 60, "it waits for ever"
        if self.later:
            self.later.pop(0)()
        return False

    def closing_sheet(self):
        self.true.add(SHEET)
        self.later += [lambda: None, lambda: self.true.discard(SHEET)]


@pytest.fixture
def kodi(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    made, engine, gui = Kodi(), sys.modules["xbmc"], sys.modules["xbmcgui"]
    gui.WindowXMLDialog = object
    gui.Window = lambda _: Mock(setProperty=made.properties.__setitem__, getProperty=lambda name: made.properties.get(name, ""), clearProperty=lambda name: made.properties.pop(name, None))
    sys.modules["xbmcvfs"].translatePath = lambda path: str(tmp_path / path.rpartition("/")[2])
    engine.executeJSONRPC, engine.executebuiltin, engine.getRegion = made.json_rpc, made.builtin, made.get_region
    engine.getCondVisibility = made.true.__contains__
    engine.getInfoLabel = lambda name: name
    engine.getLocalizedString = WORDS.__getitem__
    engine.Monitor = lambda: Mock(waitForAbort=made.wait)
    from lexmedia import area_shared
    made.run = lambda name: area_shared.COMMANDS[name]("")
    made.choose_level = lambda number: (tmp_path / "guisettings.xml").write_text(f"<settings><general><settinglevel>{number}</settinglevel></general></settings>", encoding="utf-8")
    return made


def told(kodi):
    return {name[len("lm.clock."):]: value for name, value in kodi.properties.items() if name.startswith("lm.clock.")}


def test_the_menu_opens_with_what_kodi_has(kodi):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], "weather.multi"
    kodi.run("clock_menu")
    assert told(kodi) == {"hours": "24", "zone": "Europe/Sofia", "weather": "1", "city": "1", "addons": "1"}
    assert kodi.properties["lm.sheet"] == "clock" and kodi.builtins == ["ActivateWindow(1142)"]


def test_the_menu_of_home_goes_before_this_one_comes(kodi):
    """Both are the same window, and Kodi opens none that still closes. What the sheet shows changes only once it is gone."""
    kodi.closing_sheet()
    kodi.properties["lm.sheet"] = "home"
    seen = []
    kodi.later.insert(1, lambda: seen.append(kodi.properties["lm.sheet"]))
    kodi.run("clock_menu")
    assert seen == ["home"] and kodi.properties["lm.sheet"] == "clock" and kodi.builtins == ["ActivateWindow(1142)"]


def test_a_second_quick_press_does_not_bring_back_a_menu_that_was_closed(kodi):
    """The second call finds the menu of the first one open. It must not wait until the viewer closes it."""
    kodi.true.add("Window.IsActive(1142)")
    kodi.closing_sheet()
    kodi.properties["lm.sheet"] = "clock"
    kodi.run("clock_menu")
    assert kodi.builtins == [] and not kodi.waited


def test_a_system_without_a_time_zone_and_an_add_on_without_settings(kodi):
    del kodi.settings[ZONE]
    kodi.addons, kodi.plain, kodi.settings[WEATHER] = [MULTI], {"weather.multi"}, "weather.multi"
    kodi.run("clock_menu")
    assert (told(kodi)["zone"], told(kodi)["weather"], told(kodi)["city"]) == ("", "1", "")


@pytest.mark.parametrize("addons, chosen", [([], ""), ([MULTI], ""), ([], "weather.gone"), ([MULTI], "weather.gone")])
def test_without_a_weather_add_on_in_use_there_is_none(kodi, addons, chosen):
    """Kodi can keep the name of one whose files are gone. Whether any is installed decides how one is added."""
    kodi.addons, kodi.settings[WEATHER] = addons, chosen
    kodi.run("clock_menu")
    assert (told(kodi)["weather"], told(kodi)["city"], told(kodi)["addons"]) == ("", "", "1" if addons else "")


# the time format

def clocks(kodi, presses):
    said = [kodi.clock()]
    for _ in range(presses):
        kodi.run("clock_hours")
        assert told(kodi) == {"hours": "24" if kodi.uses_24 else "12"}
        said.append(kodi.clock())
    return said


@pytest.mark.parametrize("region, twelve, twenty_four", [(USA, "6:57 PM", "18:57"), (UK, "6:57 PM", "18:57"), (RUSSIA, "6:57 PM", "18:57"), (TWO_DIGITS, "6:57 PM", "18:57")])
def test_am_and_pm_come_back_with_12_hours(kodi, region, twelve, twenty_four):
    """Kodi takes them out of its format as it goes to 24 hours."""
    kodi.live_in(region)
    first, second = (twelve, twenty_four) if region == USA else (twenty_four, twelve)
    assert clocks(kodi, 4) == [first, second, first, second, first]
    assert kodi.settings[FORMAT] == "regional", "what followed the region still does"


@pytest.mark.parametrize("region", [USA, RUSSIA])
def test_a_clock_that_lost_am_and_pm_before_gets_them_back(kodi, region):
    """What the menu did to it, or Kodi's own page."""
    kodi.settings.update({HOURS: "12hours", FORMAT: "h:mm:ss"})
    kodi.live_in(region)
    assert clocks(kodi, 2) == ["6:57", "18:57", "6:57 PM"]


@pytest.mark.parametrize("region", [USA, RUSSIA])
@pytest.mark.parametrize("hours, picked, other", [("12hours", "hh:mm:ss xx", "HH:mm:ss"), ("24hours", "HH:mm:ss", "hh:mm:ss xx")])
def test_the_format_that_the_viewer_has_picked_keeps_its_digits(kodi, region, hours, picked, other):
    kodi.settings.update({HOURS: hours, FORMAT: picked})
    kodi.live_in(region)
    kodi.run("clock_hours")
    assert kodi.settings[FORMAT] == other and other in kodi.offered()
    kodi.run("clock_hours")
    assert kodi.settings[FORMAT] == picked


@pytest.mark.parametrize("region, before, after", [(RUSSIA, "regional", "12hours"), (USA, "regional", "24hours"), (RUSSIA, "12hours", "24hours"), (USA, "24hours", "12hours")])
def test_ok_changes_between_24_and_12_hours_from_what_the_clock_shows(kodi, region, before, after):
    kodi.settings[HOURS] = before
    kodi.live_in(region)
    kodi.run("clock_hours")
    assert kodi.settings[HOURS] == after and told(kodi) == {"hours": after[:2]}
    assert kodi.builtins == [SAVES], "Kodi writes its settings to the disk, once and after the last change"


def test_two_quick_presses_are_two_changes(kodi):
    second = Thread(target=lambda: kodi.run("clock_hours"))

    def press_again(setting):
        kodi.meanwhile = lambda _: None
        second.start()
        second.join(0.3)
    kodi.meanwhile = press_again
    kodi.run("clock_hours")
    second.join(5)
    assert not second.is_alive() and kodi.uses_24 and told(kodi) == {"hours": "24"}


@pytest.mark.parametrize("region, before, after", [("c", "regional", "f"), ("f", "regional", "c"), ("c", "f", "c"), ("f", "c", "f"), ("c", "k", "c"), ("k", "regional", "c")])
def test_ok_changes_between_the_two_units_and_from_any_other_to_celsius(kodi, region, before, after):
    kodi.unit, kodi.settings[UNIT] = region, before
    kodi.run("clock_unit")
    assert kodi.settings[UNIT] == after and kodi.builtins == [SAVES]


# what opens something else

def page(category, window, setting):
    return ["ClearProperty(lm.settings.through,home)", f'SetProperty(lm.settings.category,"{category}",home)', "SetProperty(lm.settings.inside,1,home)", f"ActivateWindow({window},{setting})"]


def test_the_time_zone_opens_kodis_page_as_the_settings_do(kodi):
    kodi.closing_sheet()
    kodi.run("clock_zone")
    assert kodi.builtins == page("Regional", "InterfaceSettings", ZONE) and kodi.waited, "once the sheet has gone"


@pytest.mark.parametrize("zones, countries, level, setting", [(["Europe/Sofia"], ["Bulgaria"], 1, ZONE), ([], ["Bulgaria"], 1, COUNTRY), ([], [], 1, LANGUAGE), (["Europe/Sofia"], ["Bulgaria"], 0, LANGUAGE)])
def test_the_page_opens_on_a_row_that_can_have_the_focus(kodi, zones, countries, level, setting):
    """Kodi disables a row without anything to choose: that of the zone as long as no country is chosen, as after an installation in UTC. The focus would go back to
    the categories. The level Basic has neither row."""
    kodi.zones, kodi.countries = zones, countries
    kodi.choose_level(level)
    kodi.run("clock_zone")
    assert kodi.builtins[-1] == f"ActivateWindow(InterfaceSettings,{setting})"


def test_the_weather_is_asked_anew_after_the_settings_of_its_add_on(kodi):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], "weather.multi"
    kodi.run("weather_settings")
    assert kodi.builtins == ["Addon.OpenSettings(weather.multi)", "Weather.Refresh"] and not kodi.later


def test_the_settings_of_the_weather_open_once_the_sheet_has_gone(kodi):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], "weather.multi"
    kodi.closing_sheet()
    kodi.run("weather_settings")
    assert kodi.builtins == ["Addon.OpenSettings(weather.multi)", "Weather.Refresh"]


def test_without_any_weather_add_on_kodis_row_for_it_opens(kodi):
    """Kodi's choice of an add-on does not open when none is installed. That of its own page does, with the way to more of them."""
    kodi.closing_sheet()
    kodi.run("weather_add")
    assert kodi.builtins == page("Weather", "ServiceSettings", WEATHER) and kodi.settings[WEATHER] == ""


@pytest.mark.parametrize("call, opened", [("clock_zone", ("Regional", "InterfaceSettings", ZONE)), ("weather_add", ("Weather", "ServiceSettings", WEATHER))])
def test_kodis_information_about_a_video_closes_first(kodi, call, opened):
    """Kodi opens no window while a dialog like that one is there."""
    kodi.true.add("Window.IsActive(movieinformation)")
    kodi.run(call)
    assert kodi.builtins == ["Dialog.Close(movieinformation,true)", *page(*opened)]


def test_the_helper_leaves_the_weather_add_on_to_kodi():
    """Kodi 21.3 ends when that setting is changed from another thread than its own while the pill is drawn."""
    files = [file for file in (LIB / "lexmedia").iterdir() if file.suffix in (".py", ".json") and WEATHER in file.read_text(encoding="utf-8")]
    assert [file.name for file in files] == ["clock_menu.py"] and "write_kodi(WEATHER" not in files[0].read_text(encoding="utf-8")


def test_the_loop_of_the_service_knows_nothing_of_the_menu():
    """Nothing is asked of Kodi in a quiet second."""
    text = (LIB / "lexmedia/listener.py").read_text(encoding="utf-8")
    assert "clock" not in text and "weather" not in text.lower()
