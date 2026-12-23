import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import segments  # noqa: E402


def episode(season, number):
    return {"season": season, "episode": number, "title": f"Part {number}", "file": f"/{season}-{number}.mkv"}


@pytest.mark.parametrize("name, kind", [("Intro", "intro"), ("Introduction", "intro"), ("OP", "intro"), ("op 2", "intro"), ("Opening Credits", "intro"), ("Credits", "credits"),
                                        ("ED", "credits"), ("Ending", "credits"), ("Outro", "credits"), ("Chapter 1", ""), ("Edward", ""), ("Introspection", ""), ("", "")])
def test_chapter_names(name, kind):
    assert segments.kind_of(name) == kind


def test_his_own_pattern_replaces_the_usual_one_and_a_broken_one_does_not():
    assert segments.kind_of("Titles", intro="^titles$") == "intro"
    assert segments.kind_of("Intro", intro="^titles$") == ""
    assert segments.kind_of("Intro", intro="(") == "intro"


def test_the_next_episode_crosses_the_season_and_leaves_specials_out():
    show = [episode(0, 1), episode(2, 1), episode(1, 2), episode(1, 1)]
    assert segments.following(show, 1, 1)["episode"] == 2
    assert segments.following(show, 1, 2) == episode(2, 1)
    assert segments.following(show, 2, 1) is None
    assert segments.following(show, 0, 1) is None


def test_it_waits_only_when_it_may_act_by_itself():
    modes = {"intro": "auto", "credits": ""}
    assert segments.wait_of("intro", modes, 7, 5, True) == 7
    assert segments.wait_of("credits", modes, 7, 5, True) is None
    assert segments.wait_of("next", modes, 7, 5, True) is None, "the credits are only offered to be skipped"
    modes["credits"] = "auto"
    assert segments.wait_of("next", modes, 7, 5, True) == 5
    assert segments.wait_of("next", modes, 7, 5, False) is None
    assert segments.wait_of("next", modes, 7, 0, True) == 0


def test_the_button_names_the_episode():
    assert segments.text_of("next", "en", episode(2, 3)) == "S2 E3 · Part 3"
    assert segments.text_of("intro", "ru") == "Пропустить заставку"


def test_the_countdown_shows_the_seconds_the_film_still_has():
    assert [segments.left_of_film(5, left) for left in (40, 5, 4, 1, 0)] == [5, 5, 4, 1, 1], "Kodi says 1 until the last picture"
    assert segments.left_of_film(5, None) == 1, "Kodi says nothing once no second is left"


def test_where_a_chapter_begins():
    ranges = "0.00000,6.66667,6.66667,44.44444,44.44444,83.33333"
    assert [round(segments.start_of(number, 4, ranges, 90)) for number in (1, 2, 3, 4, 5)] == [0, 6, 40, 75, 0]
    assert segments.start_of(2, 2, "", 90) == 0
