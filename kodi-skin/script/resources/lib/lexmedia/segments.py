"""What can be skipped in a film, told by the names of its chapters, and the episode that follows."""
import re

from . import titles
from .translations import HELPER

INTRO = r"(?:^|\b)(?:intro(?:duction)?|opening)(?:\b|$)|^op(?:\s?\d+)?$"
CREDITS = r"(?:^|\b)(?:outro|credits?|ending)(?:\b|$)|^ed(?:\s?\d+)?$"
TEXTS = HELPER["segments"]["TEXTS"]
PAGE = HELPER["segments"]["PAGE"]
SHOWN_S = {"intro": 7, "credits": 7, "next": 8}
EARLY_S = 2


def matches(pattern, usual, name):
    try:
        return re.search(pattern or usual, name, re.IGNORECASE) is not None
    except re.error:
        return re.search(usual, name, re.IGNORECASE) is not None


def kind_of(name, intro="", credits=""):
    """intro and credits are his own patterns; a broken one gives way to the usual one."""
    if not name:
        return ""
    return "intro" if matches(intro, INTRO, name) else "credits" if matches(credits, CREDITS, name) else ""


def following(episodes, season, episode):
    """The next one in the order of the show. A special is never next, and nothing follows a special."""
    later = [one for one in episodes if season and (one["season"], one["episode"]) > (season, episode)]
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
        if not upcoming:
            return ""
        if upcoming.get("season", -1) < 0 or upcoming.get("episode", -1) < 0:
            return upcoming["title"]
        return f"{titles.episode_code(upcoming['season'], upcoming['episode'], spoken)} · {upcoming['title']}"
    return TEXTS.get(spoken, TEXTS["en"])[kind]


def wait_of(kind, modes, delay, next_after, plays_on):
    """Seconds until it presses itself, or None when it only offers. modes: the settings for intro and credits."""
    if kind == "next":
        return next_after if plays_on and next_after >= 0 else None
    return delay if modes[kind] == "auto" else None


def before_the_end(left, remaining):
    """The next episode has to start while this one still plays: with its last picture the player closes and takes the button along."""
    return max(1, min(left, int(remaining) - EARLY_S)) if remaining.isdigit() else left


def start_of(chapter, count, ranges, duration):
    """Second at which a chapter begins. ranges: Player.Chapters, pairs of percents up to the start of each chapter, without one for a chapter at 0."""
    ends = [float(value) for value in ranges.split(",")[1::2]] if ranges else []
    starts = [0.0] * (count - len(ends)) + ends
    return starts[chapter - 1] * duration / 100 if 0 < chapter <= len(starts) else 0.0
