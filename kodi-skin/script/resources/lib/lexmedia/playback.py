"""Resume rewind, sleep choices and the music session, without Kodi."""
import json
import math
from typing import NamedTuple

FIRST_S = 10
SLEEP_MINUTES = (5, 10, 15, 30, 45, 60)
QUEUE_MAX = 2000
SESSION_INTERVAL = 5


def rewound(position, seconds):
    """Where a film that resumes at `position` starts instead, or None when it stays."""
    if seconds <= 0 or position <= FIRST_S:
        return None
    return max(position - seconds, 0)


def sleep_choices(minutes):
    return sorted({*SLEEP_MINUTES, minutes})


def left(until, now):
    """Whole minutes of a sleep timer that ends at `until`, rounded up, at least 1."""
    return max(1, -int(-(until - now) // 60))


def window(length, at):
    """The first place of the queue that is kept: of a long one the part around the song."""
    return max(0, min(at - QUEUE_MAX // 2, length - QUEUE_MAX))


class Kept(NamedTuple):
    """`at` counts from the start of `files`, `first` + `at` is the place of the song in the queue. `numbers`: the library's, for the songs of a cue sheet share a file.
    `queue` names this state of the queue, so that a place kept later is taken only for the queue it belongs to."""
    files: list
    at: int
    seconds: float
    numbers: list = []
    first: int = 0
    queue: str = ""


def only(kept, stays):
    """The queue without the files that must go, None when that is all of them. The next song stands in for the current one, after the last the one before it."""
    places = [place for place, name in enumerate(kept.files) if stays(name)]
    if not places:
        return None
    here = next((place for place in places if place >= kept.at), places[-1])
    at = places.index(here)
    numbers = [kept.numbers[place] if place < len(kept.numbers) else 0 for place in places] if kept.numbers else []
    return Kept([kept.files[place] for place in places], at, kept.seconds if here == kept.at else 0, numbers, kept.first + here - at, kept.queue)


def others_in_file(kept):
    """The library's numbers of the other songs of the queue in the file of the kept one: those of a cue sheet share it. Any other number may be the
    song itself, for a library built anew gives new ones."""
    own = kept.numbers[kept.at] if kept.at < len(kept.numbers) else 0
    return {number for file, number in zip(kept.files, kept.numbers) if file == kept.files[kept.at]} - {own, 0}


def session(kept):
    return json.dumps({**kept._asdict(), "files": kept.files[:QUEUE_MAX]}, ensure_ascii=False)


def place(kept):
    return json.dumps({"queue": kept.queue, "at": kept.at, "seconds": kept.seconds})


def place_in(kept, text):
    """The kept session with the place that was written after it, or as it is when the text belongs to another queue or is broken."""
    try:
        later = json.loads(text)
        at, seconds = int(later["at"]), float(later["seconds"])
        same = later["queue"] == kept.queue != ""
    except (ValueError, KeyError, TypeError):
        return kept
    return kept._replace(at=at, seconds=seconds) if same and 0 <= at < len(kept.files) and math.isfinite(seconds) else kept


def restored(text, later=""):
    """The kept session, None when there is nothing to bring back."""
    try:
        found = json.loads(text)
        files, at, seconds = found["files"], int(found["at"]), float(found["seconds"])
    except (ValueError, KeyError, TypeError):
        return None
    if not files or not all(isinstance(name, str) for name in files) or not 0 <= at < len(files):
        return None
    kept = Kept(files, at, seconds if math.isfinite(seconds) and seconds >= 0 else 0, found.get("numbers", []), found.get("first", 0), found.get("queue", ""))
    return place_in(kept, later)


def clock_seconds(clock):
    whole = clock.get("hours", 0) * 3600 + clock.get("minutes", 0) * 60 + clock.get("seconds", 0)
    return whole + (clock.get("milliseconds", 0) >= 500)


def clock_text(seconds):
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60}:{rest % 60:02}"


def bookmark(seconds, duration=0):
    return seconds if seconds >= 0 and (not duration or seconds < duration) else 0


def shuffle_options(from_start):
    return {"resume": not from_start}
