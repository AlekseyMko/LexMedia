import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/lab"))

import frames  # noqa: E402
import places  # noqa: E402


def steady(count, start=0.0, gap=16.7):
    return [start + n * gap for n in range(count)]


def test_log_of_two_times_a_frame_and_a_cut_last_entry():
    assert frames.read(struct.pack("<4q", 1_000_000, 2_000_000, 17_000_000, 18_000_000) + b"cut") == [1, 17]


def test_still_picture_at_twenty_a_second_is_not_stutter():
    found = frames.summary(steady(4, gap=52) + steady(4, 300_000, gap=52))
    assert found == {"frames": 0, "still": 8}


def test_missed_refresh_and_stop_are_told_apart():
    motion = steady(50)
    motion += steady(50, motion[-1] + 33)
    motion += steady(50, motion[-1] + 120)
    found = frames.summary(motion)
    assert (found["frames"], found["missed"], found["stops"]) == (149, 1, 1)
    assert found["share"] == pytest.approx(2 / 149)
    assert found["median"] == pytest.approx(16.7)


def test_a_wait_between_two_moves_does_not_count():
    assert frames.summary(steady(20) + steady(20, 5000))["frames"] == 38


def test_no_two_homes_share_a_port():
    ports = [places.port(home, lab) for lab in places.FIRST for home in places.STEP]
    taken = [port + extra for port in ports for extra in (0, 1)]
    assert len(set(taken)) == len(taken)
