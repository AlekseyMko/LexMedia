"""A video that is left ends: nothing outside the full screen shows it, and Kodi keeps a position only when a video stops."""
import re

import pytest
from test_ready_signal import built_timers

PATH, SEEN = "Player.FilenameAndPath", "Window(home).Property(lm.film.seen)"
FILM, NEXT = "/films/Paper Harbor.mkv", "/films/Glass Orchard.mkv"


class Kodi:
    """Runs one skin timer the way Kodi 21 does: a step starts it or stops it, never both."""

    def __init__(self, timer):
        self.timer, self.running, self.seen, self.stopped = timer, False, "", False

    def holds(self, condition, film, full_screen):
        known = {"Player.HasVideo": bool(film), "Window.IsActive(fullscreenvideo)": full_screen,
                 f"String.IsEmpty({PATH})": not film, f"String.IsEqual({PATH},{SEEN})": film == self.seen}
        for text, value in known.items():
            condition = condition.replace(text, str(value))
        written = re.sub(r"!", " not ", condition).replace("+", " and ").replace("|", " or ").replace("[", "(").replace("]", ")")
        assert not re.sub(r"True|False|not|and|or|[() ]", "", written), written
        return eval(written)  # noqa: S307 - only the words checked above

    def step(self, film, full_screen):
        edge = "onstop" if self.running else "onstart"
        if not self.holds(self.timer.findtext("stop" if self.running else "start"), film, full_screen):
            return
        self.running = not self.running
        for action in self.timer.findall(edge):
            if action.get("condition") and not self.holds(action.get("condition"), film, full_screen):
                continue
            if action.text == f"SetProperty(lm.film.seen,$ESCINFO[{PATH}],home)":
                self.seen = film
            else:
                assert action.text == "PlayerControl(Stop)"
                self.stopped = True


@pytest.mark.parametrize(("steps", "stopped"), [
    pytest.param([(FILM, True), (FILM, True), (FILM, False)], True, id="back leaves a film that plays on"),
    pytest.param([(FILM, True), (NEXT, True), (NEXT, True), (NEXT, False)], True, id="back leaves the second film of a queue"),
    pytest.param([(FILM, True), (FILM, True), (FILM, True)], False, id="the film stays on the screen"),
    pytest.param([(FILM, True), ("", False)], False, id="the film ends"),
    pytest.param([(FILM, True), ("", True), (NEXT, True), (NEXT, True)], False, id="the next film follows on the screen"),
    pytest.param([(FILM, True), (NEXT, False), (NEXT, False), (NEXT, True), (NEXT, True)], False, id="the next film starts before it has the screen"),
    pytest.param([(FILM, False), (FILM, False)], False, id="a film that never had the screen"),
])
def test_only_a_video_that_is_left_is_stopped(skin_built, steps, stopped):
    kodi = Kodi(built_timers(skin_built)["lm_film_left"])
    for film, full_screen in steps:
        kodi.step(film, full_screen)
    assert kodi.stopped is stopped
