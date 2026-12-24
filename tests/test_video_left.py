"""A video that is left ends: nothing outside the full screen shows it, and Kodi keeps a position only when a video stops."""
import re

import pytest
from test_ready_signal import built_timers

PATH, SEEN = "Player.FilenameAndPath", "Window(home).Property(lm.film.seen)"
FILM, NEXT = "/films/Paper Harbor.mkv", "/films/Glass Orchard.mkv"
SCREEN = "fullscreenvideo"
CHANNEL, RECORDING = "pvr://channels/tv/All channels/pvr.fixture_1.pvr", "pvr://recordings/tv/active/Silver Road.pvr"
BESIDE = ("videoplaylist", "musicplaylist", "screensaver", "screencalibration", "tvchannels", "tvguide", "radiochannels", "radioguide")
LISTS = [f"{kind}{page}" for kind in ("tv", "radio") for page in ("search", "recordings", "timers", "timerrules")]


class Kodi:
    """Runs the skin timers the way Kodi 21 does: a step starts a timer or stops it, never both. What they do is seen from the next step on."""

    def __init__(self, timers):
        self.timers, self.running, self.seen, self.away, self.stopped = timers, set(), "", False, False

    def holds(self, condition, film, window):
        condition = re.sub(r"Window\.IsActive\((\w+)\)", lambda asked: str(asked[1] == window), condition)
        for text, value in {"Player.HasVideo": bool(film), "String.IsEmpty(Window(home).Property(lm.film.away))": not self.away, f"String.IsEqual({PATH},{SEEN})": film == self.seen, f"String.IsEmpty({PATH})": not film,
                            f"String.StartsWith({PATH},pvr://recordings)": film.startswith("pvr://recordings")}.items():
            condition = condition.replace(text, str(value))
        written = condition.replace("!", " not ").replace("+", " and ").replace("|", " or ").replace("[", "(").replace("]", ")")
        assert not re.sub(r"True|False|not|and|or|[() ]", "", written), written
        return eval(written)  # noqa: S307 - only the words checked above

    def step(self, film, window):
        done = []
        for name, timer in self.timers.items():
            edge = "stop" if name in self.running else "start"
            if self.holds(timer.findtext(edge), film, window):
                self.running ^= {name}
                done += [action.text for action in timer.findall(f"on{edge}")
                         if not action.get("condition") or self.holds(action.get("condition"), film, window)]
        for action in done:
            if action == "PlayerControl(Stop)":
                self.stopped = True
            elif action in ("SetProperty(lm.film.away,1,home)", "ClearProperty(lm.film.away,home)"):
                self.away = action.startswith("Set")
            else:
                assert action == f"SetProperty(lm.film.seen,$ESCINFO[{PATH}],home)"
                self.seen = film


@pytest.mark.parametrize(("steps", "stopped"), [
    pytest.param([(FILM, SCREEN), (FILM, SCREEN), (FILM, "videos")], True, id="back leaves a film that plays on"),
    pytest.param([(FILM, SCREEN), (NEXT, SCREEN), (NEXT, "videos")], True, id="back right after the next film came"),
    pytest.param([(FILM, SCREEN), (NEXT, SCREEN), (FILM, SCREEN), (FILM, "home")], True, id="back right after two changes"),
    pytest.param([(FILM, SCREEN), (FILM, "tvguide"), (FILM, "home")], True, id="the guide is left for a screen that shows nothing"),
    pytest.param([(FILM, SCREEN), (FILM, "home"), (FILM, "tvguide"), (FILM, "tvguide"), (FILM, "home")], True, id="the guide opened at once after back"),
    pytest.param([(FILM, SCREEN), (NEXT, "tvguide"), (NEXT, "home")], False, id="a film that only the guide has shown"),
    pytest.param([(FILM, SCREEN), (FILM, SCREEN), (FILM, SCREEN)], False, id="the film stays on the screen"),
    pytest.param([(FILM, SCREEN), ("", "videos")], False, id="the film ends"),
    pytest.param([(FILM, SCREEN), ("", SCREEN), (NEXT, SCREEN), (NEXT, SCREEN)], False, id="the next film follows on the screen"),
    pytest.param([(FILM, SCREEN), (NEXT, "home"), (NEXT, "home"), (NEXT, SCREEN), (NEXT, SCREEN)], False, id="the next film starts before it has the screen"),
    pytest.param([(FILM, "home"), (FILM, "home")], False, id="a film that never had the screen"),
    pytest.param([(FILM, SCREEN), (FILM, "home"), (NEXT, "home"), (NEXT, SCREEN), (NEXT, SCREEN)], False, id="the next film still bears the name of the last one"),
    pytest.param([(FILM, SCREEN), (FILM, "home"), (NEXT, SCREEN), (NEXT, SCREEN), (NEXT, "home"), (NEXT, "home"), (NEXT, "home")], True, id="and is left later"),
    *(pytest.param([(plays, SCREEN), (plays, window), (plays, window), (plays, SCREEN)], False, id=f"{window} over {what}")
      for what, plays, windows in (("a film", FILM, (*BESIDE, *LISTS)), ("live TV", CHANNEL, (*BESIDE, *LISTS)), ("a recording", RECORDING, BESIDE)) for window in windows),
    *(pytest.param([(RECORDING, window), (RECORDING, SCREEN), (RECORDING, window)], True, id=f"back from a recording to {window}") for window in LISTS),
    *(pytest.param([(FILM, SCREEN), (FILM, window), (FILM, "home")], True, id=f"{window} is left for a screen that shows nothing") for window in (*BESIDE, *LISTS)),
])
def test_only_a_video_that_is_left_is_stopped(skin_built, steps, stopped):
    timers = built_timers(skin_built)
    kodi = Kodi({name: timers[name] for name in ("lm_film_away", "lm_film_left", "lm_film_seen")})
    for film, window in [*steps, *[steps[-1]] * 2]:
        kodi.step(film, window)
    assert kodi.stopped is stopped
