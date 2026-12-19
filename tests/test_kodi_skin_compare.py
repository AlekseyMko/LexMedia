import json
import sys
from pathlib import Path

import numpy as np
import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN / "compare"))

import measure  # noqa: E402


def picture(box=None, colour=255, ground=0):
    out = np.full((300, 600, 3), ground, np.uint8)
    if box:
        out[box[1]:box[3], box[0]:box[2]] = colour
    return out


CHECK = {"name": "card", "box": [0, 0, 200, 100]}


def test_box_is_found_by_its_edges():
    assert measure.found_box(picture((30, 60, 90, 120)), [0, 0, 200, 100]) == (30, 60, 90, 120)


def test_single_bright_pixels_are_noise():
    noisy = picture((30, 60, 90, 120))
    noisy[5, 500] = 255
    assert measure.found_box(noisy, [0, 0, 200, 100]) == (30, 60, 90, 120)


@pytest.mark.parametrize("offset, good", [(0, True), (3, True), (4, False)])
def test_three_pixels_are_allowed(offset, good):
    result = measure.compare(picture((30, 60, 90, 120)), picture((30 + offset, 60, 90 + offset, 120)), [CHECK])
    assert result[0]["ok"] is good


def test_watched_sides_only():
    check = CHECK | {"sides": ["width", "top"]}
    assert measure.compare(picture((30, 60, 90, 120)), picture((80, 60, 140, 120)), [check])[0]["ok"]


def test_expected_shift_is_taken_out():
    assert measure.compare(picture((30, 60, 90, 120)), picture((60, 60, 120, 120)), [CHECK | {"shift": [10, 0]}])[0]["ok"]


def test_nothing_found_is_a_failure_not_a_pass():
    assert not measure.compare(picture(), picture(), [CHECK])[0]["ok"]


@pytest.mark.parametrize("value, good", [(102, True), (103, False)])
def test_flat_colour(value, good):
    check = {"name": "ground", "flat": [10, 10, 50, 50]}
    assert measure.compare(picture(ground=100), picture(ground=value), [check])[0]["ok"] is good


def test_pictures_of_different_size_are_refused():
    with pytest.raises(ValueError):
        measure.compare(picture(), picture()[:200], [CHECK])


def test_masked_parts_do_not_count():
    other = picture((0, 0, 30, 30))
    assert measure.picture_difference(picture(), other, [[0, 0, 10, 10]]) == 0
    assert measure.picture_difference(picture(), other, []) > 0


TABLE = "ms\tevent\n0\tframe 0\n200\tkey right\n216\tframe 1\n232\tframe 2\n340\tframe 3\n600\tframe 4\n700\tkey right\n716\tframe 5\n"


def test_motion_lasts_until_the_screen_rests():
    assert measure.motion_ms(TABLE) == 124
    assert measure.motion_ms(TABLE, key=1) == 0


def test_motion_without_a_new_frame():
    assert measure.motion_ms("ms\tevent\n200\tkey right\n") is None


@pytest.mark.skipif(not (SKIN / "reference/screens-live/home-01-start.jpg").exists(),
                    reason="optional upstream reference captures are not redistributed")
def test_scenes_name_existing_references():
    live, seen = SKIN / "reference/screens-live", []
    for file in (SKIN / "compare/scenes").glob("*.json"):
        scenes = json.loads(file.read_text())
        assert all((live / scene["plezy"]).exists() for scene in scenes["pictures"].values())
        assert all((live / "motion" / scene["plezy"]).exists() for scene in scenes["motion"].values())
        seen += [*scenes["pictures"], *scenes["motion"]]
    assert len(seen) >= 16


def test_edge_of_the_region_is_not_a_measurement():
    whole = picture((0, 0, 600, 300))
    assert not measure.compare(whole, whole, [CHECK])[0]["ok"]
    half = picture((90, 0, 600, 300))
    assert measure.compare(half, half, [CHECK | {"sides": ["left"]}])[0]["ok"]


SIGN = {"centre": [100, 50], "height": 20, "shade": 0.6}


@pytest.mark.parametrize("top, shade, good", [(120, 0.6, True), (126, 0.6, False), (120, 0.3, False)])
def test_sign_over_a_still_film(top, shade, good):
    rest = picture(ground=200)
    shown = rest.copy()
    shown[top:top + 60, 240:360] = round(200 * (1 - shade))
    assert measure.sign_result(rest, shown, SIGN)["ok"] is good


def test_missing_sign_fails():
    assert not measure.sign_result(picture(ground=200), picture(ground=200), SIGN)["ok"]


def test_whole_picture_tolerance():
    assert measure.picture_result(picture(ground=100), picture(ground=102), [])["ok"]
    assert not measure.picture_result(picture(ground=100), picture(ground=103), [])["ok"]


def test_slow_fade_is_not_motion():
    frames = np.zeros((4, 100, 100), np.uint8)
    frames[1:] += 10
    frames[2:, :20, :20] = 200
    frames[3] = frames[2]
    assert measure.moving_frames(frames) == {2}
    assert measure.motion_ms(TABLE, moving={5, 15, 18, 21, 40}) == 100
