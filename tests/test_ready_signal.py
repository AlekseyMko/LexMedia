import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

AREAS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas"
SCRIPT = AREAS.parents[1] / "script/resources/lib"
EXEMPT = {
    "lm_home_came_[[row]]": "gives the focus to the control that has it, and runs as long as the row is there",
    "lm_bar_gone":"repairs focus only when the player bar vanishes outside Home and Music",
    "lm_chapters_focus": "the chapter list of the video OSD, not a screen the lab navigates",
    "lm_search_same": "its start stays true after it has placed the focus, so it cannot say pending",
}
SHEET = "!String.IsEmpty(Window(home).Property(lm.sheet.settling))"


def source_timers():
    return {timer.findtext("name"): timer for path in sorted(AREAS.glob("*/timers.xml"))
            for timer in ET.parse(path).findall("timer")}


def built_timers(skin_built):
    return {timer.findtext("name"): timer for timer in ET.parse(skin_built / "xml/Timers.xml").findall("timer")}


def pending_condition(timer):
    start, text = timer.findtext("start"), timer.findtext("pending")
    return start if text == "start" else re.sub(r"^start \|", f"[{start}] |", text)


def test_every_timer_that_moves_focus_says_when_it_is_pending():
    for name, timer in source_timers().items():
        if any("SetFocus" in (action.text or "") for action in timer.findall("onstart")):
            assert timer.findtext("pending") or name in EXEMPT, name


def test_busy_follows_every_pending_condition(skin_built):
    from builder.assemble import without_expressions

    built = built_timers(skin_built)
    sources = source_timers()
    pending = [without_expressions(pending_condition(sources[name])) for name in built if name in sources and sources[name].findtext("pending")]
    pending.append(SHEET)
    cleared = built["lm_busy"]
    assert cleared.findtext("start") == " | ".join(f"[{condition}]" for condition in pending)
    assert cleared.findtext("stop") == " + ".join(f"![{condition}]" for condition in pending)


class Looks:
    """The two timers as Kodi runs them: at every look it goes through the timers by their names, and starts or stops each."""

    def __init__(self, built):
        self.timers = {name: built[name] for name in sorted(("lm_ready", "lm_busy"))}
        self.runs, self.properties = set(), {}

    def look(self, *settling):
        """What lm.ready says after a look. settling: the properties that say that a focus is still to come."""
        from kodi_walk import decided

        def fact(asked):
            if found := re.fullmatch(r"Skin\.TimerIsRunning\((\w+)\)", asked):
                return found[1] in self.runs
            if found := re.fullmatch(r"String\.IsEmpty\(Window\(home\)\.Property\(([\w.]+)\)\)", asked):
                return found[1] not in settling
            return False

        for name, timer in self.timers.items():
            if name in self.runs:
                if decided(timer.findtext("stop"), fact):
                    self.runs.remove(name)
                    assert not timer.findall("onstop"), "Kodi drops the timers without it when the skin loads anew"
            elif decided(timer.findtext("start"), fact):
                self.runs.add(name)
                for action in timer.findall("onstart"):
                    done, name_of, value = re.fullmatch(r"(Set|Clear)Property\(([\w.]+)(?:,(\w+))?,home\)", action.text).groups()
                    self.properties.update({name_of: value}) if done == "Set" else self.properties.pop(name_of, None)
        return self.properties.get("lm.ready")

    def load_anew(self):
        self.runs = set()


def test_the_page_is_ready_from_the_look_at_which_no_focus_is_to_come_until_one_is(skin_built):
    kodi, comes = Looks(built_timers(skin_built)), ("lm.sheet.settling",)
    assert [kodi.look(*comes), kodi.look(*comes)] == [None, None], "Kodi starts with a focus to come"
    assert [kodi.look(), kodi.look()] == ["1", "1"] and kodi.properties["lm.signals"] == "1"
    assert [kodi.look(*comes), kodi.look(*comes), kodi.look()] == [None, None, "1"]
    kodi.load_anew()
    assert [kodi.look(*comes), kodi.look()] == [None, "1"], "the skin was loaded anew with the property still set"


def test_a_page_counts_as_not_ready_as_long_as_home_waits_for_the_row_it_was_left_on():
    from test_listening_bar_skin import holds

    waits = pending_condition(source_timers()["lm_home_back"])
    assert holds(waits, "Window.IsActive(home)")
    assert not holds(waits) and not holds(waits, "Window.IsActive(home)", "String.IsEmpty(Window(home).Property(lm.home.pick))")

def test_pending_markers_do_not_reach_kodi(skin_built):
    assert "<pending>" not in (skin_built / "xml/Timers.xml").read_text()


def test_album_grid_is_pending_until_its_timer_has_run():
    assert source_timers()["lm_albums"].findtext("pending") == (
        "Window.IsActive(music) + String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)"
        " + [String.IsEmpty(Window(home).Property(lm.albums.seen)) | !String.IsEmpty(Window(home).Property(lm.page.path))]")


def test_home_first_focus_waits_for_the_continue_list_and_spares_a_moved_focus():
    timers = source_timers()
    first = timers["lm_first_focus"]
    assert "String.IsEmpty(Window(home).Property(lm.home.moved))" in first.findtext("start")
    assert first.findtext("start") == f"{first.findtext('pending')} + [$EXP[lm_home_first_known]]"
    assert first.findtext("pending") == ("Window.IsActive(home) + String.IsEmpty(Window(home).Property(lm.row))"
                                         " + String.IsEmpty(Window(home).Property(lm.home.moved)) + Control.HasFocus(5291)")
    moved = timers["lm_home_moved"].findtext("start")
    assert moved == ("Window.IsActive(home) + !System.HasActiveModalDialog + String.IsEmpty(Window(home).Property(lm.home.moved))"
                     " + String.IsEmpty(Window(home).Property(lm.row)) + [ControlGroup(5000).HasFocus | ControlGroup(5110).HasFocus]"
                     " + !Control.HasFocus(101) + !Control.HasFocus(5291)")
    assert [action.text for action in timers["lm_home_moved"].findall("onstart")] == ["SetProperty(lm.home.moved,1,home)"]


def test_home_clears_the_continue_flag_before_refresh_lists_again(skin_built):
    loads = [action.text for action in ET.parse(skin_built / "xml/Home.xml").getroot().findall("onload")]
    assert loads.index("ClearProperty(lm.continue.listed,home)") < loads.index("NotifyAll(script.lexmedia,refresh)")


def with_script(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT))
    return patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")})


def test_refresh_marks_the_continue_list_once_it_is_written(monkeypatch):
    with with_script(monkeypatch):
        for name in [module for module in sys.modules if module.startswith("lexmedia")]:
            sys.modules.pop(name)
        from lexmedia import area_home

        events = []
        monkeypatch.setattr(area_home, "show_row", lambda name, rows: events.append(("row", name)))
        monkeypatch.setattr(area_home, "tell_titles", lambda: None)
        window = Mock()
        window.setProperty.side_effect = lambda key, value: events.append((key, value))
        monkeypatch.setattr(area_home.kodi, "home", lambda: window)
        monkeypatch.setattr(area_home.xbmc, "getCondVisibility", lambda condition: True)
        area_home.refresh("list")
        assert events[:2] == [("row", "continue"), ("lm.continue.listed", "1")]


def test_sheet_is_settling_until_its_focus_has_landed(monkeypatch):
    with with_script(monkeypatch):
        for name in [module for module in sys.modules if module.startswith("lexmedia")]:
            sys.modules.pop(name)
        from lexmedia import kodi

        window = Mock()
        events = []
        window.setProperty.side_effect = lambda key, value: events.append((key, value))
        window.clearProperty.side_effect = lambda key: events.append((key, None))
        monkeypatch.setattr(kodi, "home", lambda: window)
        monkeypatch.setattr(kodi, "write_rows", lambda *args: None)
        monkeypatch.setattr(kodi, "wait_for", lambda ready: True)
        kodi.xbmc.getCondVisibility.return_value = True
        kodi.xbmc.executebuiltin.side_effect = lambda action: events.append(("action", action))
        kodi.show_sheet(1142, "rows", [{"label": "One"}])
        assert events[0] == ("lm.sheet.settling", "1")
        assert events[-1] == ("lm.sheet.settling", None)
        assert any(kind == "action" and action.startswith("SetFocus(") for kind, action in events[1:-1])


def test_folder_grid_takes_the_focus_before_its_page_counts_as_open():
    source = (SCRIPT / "lexmedia/area_music.py").read_text()
    block = source[source.index("grid = not station and folder_grid()"):]
    assert block.index("give_focus(GRID)") < block.index("start_page(path")
