#!/usr/bin/env python3
"""usage: frames.py <swap log> [seconds back] - how evenly the frames came while something moved.

A run of frames ends after a quarter of a second without one. Runs of fewer than ten are Kodi refreshing a still picture
(at about 20 a second, so their gaps near 50 ms are not stutter) and are counted apart.
"""
import struct
import sys
import time
from pathlib import Path

REST = 250
MOTION = 10
SLOW = 25
SEVERAL = 45


def read(data):
    return [start / 1e6 for start, _ in struct.iter_unpack("<2q", data[:len(data) // 16 * 16])]


def runs(times):
    out = []
    for at in times:
        if not out or at - out[-1][-1] > REST:
            out.append([])
        out[-1].append(at)
    return out


def summary(times):
    found = runs(times)
    moving = [run for run in found if len(run) >= MOTION]
    gaps = sorted(b - a for run in moving for a, b in zip(run, run[1:]))
    still = sum(len(run) for run in found if len(run) < MOTION)
    if not gaps:
        return {"frames": 0, "still": still}

    def at(share):
        return gaps[min(len(gaps) - 1, int(len(gaps) * share))]
    slow = [gap for gap in gaps if gap > SLOW]
    return {"frames": len(gaps), "still": still, "median": at(.5), "p95": at(.95), "p99": at(.99), "worst": gaps[-1],
            "missed": sum(gap <= SEVERAL for gap in slow), "stops": sum(gap > SEVERAL for gap in slow), "share": len(slow) / len(gaps)}


def main():
    times = read(Path(sys.argv[1]).read_bytes())
    if len(sys.argv) > 2:
        since = time.monotonic() * 1000 - float(sys.argv[2]) * 1000
        times = [at for at in times if at >= since]
    found = summary(times)
    if not found["frames"]:
        sys.exit(f"nothing moved; {found['still']} frames of a still picture")
    print(f"{found['frames']} frames in motion: median {found['median']:.1f} ms, 95 % within {found['p95']:.1f}, 99 % within {found['p99']:.1f}, "
          f"worst {found['worst']:.0f}; one refresh missed {found['missed']} times, longer stops {found['stops']} times, "
          f"together {found['share']:.1%}; {found['still']} frames of a still picture left out")


if __name__ == "__main__":
    main()
