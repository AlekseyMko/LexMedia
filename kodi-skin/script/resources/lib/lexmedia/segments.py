"""What can be skipped in a film, told by the names of its chapters, and the episode that follows."""
import re
import unicodedata

from . import titles
from .chapter_names import CREDITS, INTRO
from .translations import HELPER

INTRO_LONGEST_S = 300
TEXTS = HELPER["segments"]["TEXTS"]
PAGE = HELPER["segments"]["PAGE"]
SHOWN_S = {"intro": 7, "credits": 7, "next": 8}


def kind_of(name, intro="", credits="", placed=lambda kind: True):
    """intro and credits are his own patterns; a broken one gives way to the usual one. placed tells whether what the usual one found stands where it can."""
    if not name:
        return ""
    for kind, own, usual in (("intro", intro, INTRO), ("credits", credits, CREDITS)):
        if own:
            try:
                if re.search(own, name, re.IGNORECASE):
                    return kind
                continue
            except re.error:
                pass
        if re.search(usual, unicodedata.normalize("NFKC", name), re.IGNORECASE) and placed(kind):
            return kind
    return ""


def following(episodes, season, episode, file=""):
    """The next one in the order of the show. A special is never next, and nothing follows a special. Of a file with two episodes both have been seen."""
    later = [one for one in episodes if season and (one["season"], one["episode"]) > (season, episode) and not (file and one.get("file") == file)]
    return min(later, key=lambda one: (one["season"], one["episode"]), default=None)


def counts_down(key, skipped):
    """A segment skipped once in this film is offered again as the plain button, without a count."""
    return key not in skipped


def skip_key(kind, chapter):
    return f"{kind}:{chapter}"


def next_at_credits(mode):
    """The credits chapter offers the next episode unless skipping credits is switched off."""
    return mode != "off"


def text_of(kind, spoken, upcoming=None):
    if kind == "next":
        return f"{titles.episode_code(upcoming['season'], upcoming['episode'], spoken)} · {upcoming['title']}"
    return TEXTS.get(spoken, TEXTS["en"])[kind]


def wait_of(kind, modes, delay, next_after, plays_on):
    """Seconds until it presses itself, or None when it only offers. modes: the settings for intro and credits. The next episode skips the credits."""
    if kind == "next":
        return next_after if plays_on and modes["credits"] == "auto" else None
    return delay if modes[kind] == "auto" else None


def left_of_film(count, remaining):
    """The number of a countdown that ends with the film, from count to 1. Kodi names no seconds any more when less than one is left."""
    return max(1, min(count, remaining or 0))


def start_of(chapter, count, ranges, duration):
    """Second at which a chapter begins. ranges: Player.Chapters, pairs of percents up to the start of each chapter, without one for a chapter at 0."""
    ends = [float(value) for value in ranges.split(",")[1::2]] if ranges else []
    starts = [0.0] * (count - len(ends)) + ends
    return starts[chapter - 1] * duration / 100 if 0 < chapter <= len(starts) else 0.0


def chapter_title(name, number, usual):
    """As Kodi's list of chapters says it: one named by nothing but a number or its time gets the usual words. Before the first chapter Kodi counts 0."""
    if not number.isdigit() or int(number) == 0:
        return ""
    return usual.format(int(number)) if re.match(r"\d*$|\d\d:\d\d:\d\d", name) else name


def in_place(kind, chapter, count, ranges, duration):
    """Credits begin in the last quarter of a film; an intro begins in its first half and is short. Without ranges or a length the name alone decides."""
    if not (ranges and duration):
        return True
    start = start_of(chapter, count, ranges, duration)
    if kind == "credits":
        return start >= duration * 0.75
    end = start_of(chapter + 1, count, ranges, duration) if chapter < count else duration
    return start <= duration / 2 and end - start <= INTRO_LONGEST_S
