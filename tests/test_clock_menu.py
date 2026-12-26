"""What the menu of the clock and the weather asks of Kodi and changes in it. All of it is Kodi's own: the skin keeps no copy."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
SHEET, BROWSER, DIALOG = "Window.IsVisible(1142) | Window.IsVisible(1152)", "Window.IsActive(addonbrowser)", "Window.IsActive(addonsettings)"
NO_WEATHER = "Skin.HasSetting(no_weather)"
HOURS, ZONE, UNIT, WEATHER = "locale.use24hourclock", "locale.timezone", "locale.temperatureunit", "weather.addon"
UNITS = {"f": "°F", "c": "°C", "k": "K"}
SAVES = "Skin.Reset(parent_items)"
REPOSITORIES = "addons://all/xbmc.python.weather"
MULTI, METEO = {"addonid": "weather.multi", "name": "Multi Weather"}, {"addonid": "weather.openmeteo", "name": "Open-Meteo"}


class Kodi:
    """Kodi with its settings, its region and its weather add-ons. `later` holds what happens in the seconds that the helper waits."""

    def __init__(self):
        self.settings = {HOURS: "regional", ZONE: "Europe/Sofia", UNIT: "regional", WEATHER: ""}
        self.region = {"hours": "24hours", "unit": "c"}
        self.addons, self.plain, self.true = [], set(), set()
        self.properties, self.builtins, self.asked, self.later = {}, [], [], []
        self.choice, self.offered, self.waited = 0, None, 0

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
            assert params["setting"] in self.settings
            self.settings[params["setting"]] = params["value"]
        elif method == "Addons.GetAddons":
            assert params == {"type": "xbmc.python.weather", "enabled": True, "properties": ["name"]}
            result = {"addons": self.addons} if self.addons else {"limits": {"total": 0}}
        elif method == "Settings.GetSettings":
            assert params["filter"] == {"section": "services", "category": "weather"}
            used = self.settings[WEATHER]
            enabled = used in [one["addonid"] for one in self.addons] and used not in self.plain
            result = {"settings": [{"id": WEATHER, "enabled": True}, {"id": "weather.addonsettings", "enabled": enabled}]}
        else:
            raise AssertionError(method)
        return json.dumps({"id": 1, "result": result})

    def get_region(self, name):
        hours, unit = (self.region[key] if self.settings[setting] == "regional" else self.settings[setting] for key, setting in (("hours", HOURS), ("unit", UNIT)))
        return {"time": "%H:%M:%S" if hours == "24hours" else "%I:%M:%S %p", "tempunit": UNITS[unit]}[name]

    def builtin(self, action, *wait):
        assert not wait, "a call that waits for Kodi keeps Python's lock, which the weather add-on needs"
        self.builtins.append(action)
        if action.startswith("Addon.OpenSettings("):
            self.true.add(DIALOG)
            self.later.append(lambda: None)
            self.later.append(lambda: self.true.discard(DIALOG))
        if action.startswith("ActivateWindow(AddonBrowser,"):
            self.true.add(BROWSER)

    def wait(self, seconds):
        self.waited += seconds
        assert self.waited < 60, "it waits for ever"
        if self.later:
            self.later.pop(0)()
        return False

    def select(self, title, names):
        self.offered = title, names
        return self.choice


@pytest.fixture
def kodi(monkeypatch):
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    made, engine, gui = Kodi(), sys.modules["xbmc"], sys.modules["xbmcgui"]
    gui.WindowXMLDialog = object
    gui.Window = lambda _: Mock(setProperty=made.properties.__setitem__, getProperty=lambda name: made.properties.get(name, ""), clearProperty=lambda name: made.properties.pop(name, None))
    gui.Dialog = lambda: Mock(select=made.select)
    engine.executeJSONRPC, engine.executebuiltin, engine.getRegion = made.json_rpc, made.builtin, made.get_region
    engine.getCondVisibility = made.true.__contains__
    engine.getInfoLabel = lambda name: name
    engine.getLocalizedString = {20029: "°C", 14222: "Regional"}.__getitem__
    engine.Monitor = lambda: Mock(waitForAbort=made.wait)
    from lexmedia import area_shared
    made.run = lambda name: area_shared.COMMANDS[name]("")
    return made


def told(kodi):
    return {name[len("lm.clock."):]: value for name, value in kodi.properties.items() if name.startswith("lm.clock.")}


def test_the_menu_opens_with_what_kodi_has(kodi):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], "weather.multi"
    kodi.run("clock_menu")
    assert told(kodi) == {"hours": "24", "zone": "Europe/Sofia", "weather": "1", "city": "1"}
    assert kodi.properties["lm.sheet"] == "clock" and kodi.builtins == ["ActivateWindow(1142)"]


def test_a_system_without_a_time_zone_and_an_add_on_without_settings(kodi):
    del kodi.settings[ZONE]
    kodi.addons, kodi.plain, kodi.settings[WEATHER] = [MULTI], {"weather.multi"}, "weather.multi"
    kodi.run("clock_menu")
    assert (told(kodi)["zone"], told(kodi)["weather"], told(kodi)["city"]) == ("", "1", "")


@pytest.mark.parametrize("addons, chosen", [([], ""), ([MULTI], ""), ([], "weather.gone"), ([MULTI], "weather.gone")])
def test_without_a_weather_add_on_in_use_there_is_none(kodi, addons, chosen):
    """Kodi can keep the name of one whose files are gone."""
    kodi.addons, kodi.settings[WEATHER] = addons, chosen
    kodi.run("clock_menu")
    assert (told(kodi)["weather"], told(kodi)["city"]) == ("", "")


@pytest.mark.parametrize("region, before, after", [("24hours", "regional", "12hours"), ("12hours", "regional", "24hours"), ("24hours", "12hours", "24hours"), ("12hours", "24hours", "12hours")])
def test_ok_changes_between_24_and_12_hours_from_what_the_clock_shows(kodi, region, before, after):
    kodi.region["hours"], kodi.settings[HOURS] = region, before
    kodi.run("clock_hours")
    assert kodi.settings[HOURS] == after and told(kodi) == {"hours": after[:2]}
    assert kodi.builtins == [SAVES], "Kodi writes its settings to the disk"
    kodi.run("clock_hours")
    assert told(kodi)["hours"] != after[:2]


@pytest.mark.parametrize("region, before, after", [("c", "regional", "f"), ("f", "regional", "c"), ("c", "f", "c"), ("f", "c", "f"), ("c", "k", "c"), ("k", "regional", "c")])
def test_ok_changes_between_the_two_units_and_from_any_other_to_celsius(kodi, region, before, after):
    kodi.region["unit"], kodi.settings[UNIT] = region, before
    kodi.run("clock_unit")
    assert kodi.settings[UNIT] == after and kodi.builtins == [SAVES]


def test_the_time_zone_opens_kodis_page_as_the_settings_do(kodi):
    kodi.true.add(SHEET)
    kodi.later.append(lambda: kodi.true.discard(SHEET))
    kodi.run("clock_zone")
    assert kodi.builtins == ["ClearProperty(lm.settings.through,home)", 'SetProperty(lm.settings.category,"Regional",home)', "SetProperty(lm.settings.inside,1,home)",
                             "ActivateWindow(InterfaceSettings,locale.timezone)"]
    assert kodi.waited, "once the sheet has gone"


def test_the_weather_is_asked_anew_after_the_settings_of_its_add_on(kodi):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], "weather.multi"
    kodi.run("weather_settings")
    assert kodi.builtins == ["Addon.OpenSettings(weather.multi)", "Weather.Refresh"] and not kodi.later


# adding one

@pytest.mark.parametrize("before", ["", "weather.gone"])
def test_the_only_weather_add_on_is_taken_and_opens_its_settings(kodi, before):
    kodi.addons, kodi.settings[WEATHER] = [MULTI], before
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "weather.multi" and kodi.offered is None
    assert kodi.builtins == [SAVES, "Addon.OpenSettings(weather.multi)", "Weather.Refresh"]


def test_an_add_on_without_settings_is_only_taken(kodi):
    """Kodi would say in a dialog that it has none."""
    kodi.addons, kodi.plain = [MULTI], {"weather.multi"}
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "weather.multi" and kodi.builtins == [SAVES]


def test_the_switch_for_the_weather_goes_on_with_it(kodi):
    kodi.addons, kodi.plain = [MULTI], {"weather.multi"}
    kodi.true.add(NO_WEATHER)
    kodi.run("weather_add")
    assert "Skin.Reset(no_weather)" in kodi.builtins


def test_of_several_the_viewer_chooses(kodi):
    kodi.addons, kodi.choice = [MULTI, METEO], 1
    kodi.run("weather_add")
    assert kodi.offered == ("$LOCALIZE[31197]", ["Multi Weather", "Open-Meteo"]) and kodi.settings[WEATHER] == "weather.openmeteo"
    assert "Addon.OpenSettings(weather.openmeteo)" in kodi.builtins


def test_back_from_the_choice_changes_nothing(kodi):
    kodi.addons, kodi.choice = [MULTI, METEO], -1
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "" and kodi.builtins == []


def install(kodi, *addons):
    return lambda: kodi.addons.extend(addons)


def test_without_any_the_add_on_browser_opens_and_the_one_that_comes_is_taken(kodi):
    kodi.later = [lambda: None, lambda: None, install(kodi, MULTI)]
    kodi.run("weather_add")
    assert kodi.builtins == [f"ActivateWindow(AddonBrowser,{REPOSITORIES},return)", SAVES], "no dialog over the browser"
    assert kodi.settings[WEATHER] == "weather.multi" and BROWSER in kodi.true


def test_the_browser_that_is_open_already_goes_there(kodi):
    kodi.true.add(BROWSER)
    kodi.later = [install(kodi, MULTI)]
    kodi.run("weather_add")
    assert kodi.builtins[0] == f"Container.Update({REPOSITORIES})"


def test_nothing_is_asked_once_the_browser_has_gone(kodi):
    kodi.later = [lambda: None, lambda: kodi.true.discard(BROWSER), lambda: pytest.fail("nobody waits any more")]
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "" and len(kodi.later) == 1
    assert kodi.asked.count("Addons.GetAddons") <= 3, "once a second"


def test_one_that_came_as_the_browser_closed_is_taken_too(kodi):
    def both():
        install(kodi, MULTI)()
        kodi.true.discard(BROWSER)
    kodi.later = [both]
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "weather.multi"


def test_the_choice_that_was_made_in_the_browser_stays(kodi):
    def there():
        install(kodi, MULTI, METEO)()
        kodi.settings[WEATHER] = "weather.openmeteo"
    kodi.later = [there]
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == "weather.openmeteo" and SAVES not in kodi.builtins


def test_two_presses_wait_once(kodi):
    from lexmedia import clock_menu
    assert clock_menu.WATCHING.acquire(blocking=False)
    kodi.run("weather_add")
    assert kodi.builtins and not kodi.waited


def test_the_end_of_kodi_ends_the_wait(kodi, monkeypatch):
    monkeypatch.setattr(sys.modules["xbmc"], "Monitor", lambda: Mock(waitForAbort=lambda _: True))
    kodi.run("weather_add")
    assert kodi.settings[WEATHER] == ""


def test_the_loop_of_the_service_knows_nothing_of_the_menu():
    """Nothing is asked of Kodi in a quiet second."""
    text = (LIB / "lexmedia/listener.py").read_text(encoding="utf-8")
    assert "clock" not in text and "weather" not in text.lower()
