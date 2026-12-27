"""What the pages of a film, a show, a person and a collection say, and the way back through them."""
from . import languages, music
from .text import without_prefix
from .translations import HELPER

TEXT = HELPER["titles"]["TEXT"]
KINDS = ("movie", "tvshow", "episode", "person", "set")
SCORES = (("imdb", 10), ("themoviedb", 10), ("tmdb", 10), ("default", 10), ("rottentomatoes", 100), ("tomatometerallcritics", 100))
QUALITY = ((2000, "4K"), (1400, "1440p"), (900, "1080p"), (640, "720p"), (440, "480p"))
CODECS = {"h264": "H.264", "avc1": "H.264", "hevc": "HEVC", "hvc1": "HEVC", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4", "xvid": "XviD",
          "mpeg2video": "MPEG-2", "vc1": "VC-1", "wvc1": "VC-1"}
HDR = {"dolbyvision": "Dolby Vision", "hdr10": "HDR10", "hdr10plus": "HDR10+", "hlg": "HLG"}
SIMILAR = 20


def texts(language):
    return languages.said(TEXT, language)


NOT_FOUND = "Invalid params."


def missing(error, say):
    """(text of the page, whether it offers Retry) for an item Kodi did not give: one it does not have is gone, any other error may pass."""
    if not error or error == NOT_FOUND:
        return say["gone"], False
    return say["failed"].replace("{error}", error), True


def counted(number, language, kind="title"):
    return music.counted(number, texts(language), f"{kind}s")


def length(seconds, say):
    minutes = round(seconds / 60)
    if not minutes:
        return ""
    hours, rest = divmod(minutes, 60)
    return " ".join(part for part in (f"{hours} {say['hour']}" if hours else "", f"{rest} {say['minute']}" if rest else "") if part)


def rating(item):
    return without_prefix(item.get("mpaa", ""), "Rated ").strip()


def info_line(item, say):
    seconds = 0 if "tvshowid" in item and "movieid" not in item else item.get("runtime", 0)
    parts = [str(item.get("year") or ""), rating(item), length(seconds, say), *item.get("genre", [])[:3]]
    return " · ".join(part for part in parts if part)


def scores(item):
    """(the viewers' score of ten, the critics' of a hundred), each empty when there is none."""
    given, out = item.get("ratings", {}), {10: "", 100: ""}
    for name, top in SCORES:
        value = given.get(name, {}).get("rating", 0)
        if value and not out[top]:
            out[top] = f"{value:.1f}" if top == 10 else f"{value * (10 if value <= 10 else 1):.0f}%"
    return out[10], out[100]


def quality(details):
    video = (details.get("video") or [{}])[0]
    height = max(video.get("height", 0), round(video.get("width", 0) * 9 / 16))
    return next((name for least, name in QUALITY if height >= least), "SD" if height else "")


def picture_line(details):
    video = (details.get("video") or [{}])[0]
    codec = video.get("codec", "")
    return [part for part in (quality(details), CODECS.get(codec, codec.upper()), HDR.get(video.get("hdrtype", ""), "")) if part]


def sound_line(details, language, codec_name, channel_name):
    audio = (details.get("audio") or [{}])[0]
    if not audio:
        return ""
    parts = (language(audio.get("language", "")), codec_name(audio.get("codec", "")), channel_name(audio.get("channels", 0)))
    return " · ".join(part for part in parts if part)


def facts(item, say):
    directors = item.get("director", [])
    found = ((say["studio"], ", ".join(item.get("studio", [])[:2])), (say["director" if len(directors) < 2 else "directors"], ", ".join(directors[:3])),
             (say["rating"], rating(item)))
    return [(label, value) for label, value in found if value]


def similarity(one, other):
    """Shared genres weigh most, people and the collection break the ties."""
    genres = set(one.get("genre", [])) & set(other.get("genre", []))
    if not genres:
        return 0
    share = len(genres) / len(set(one.get("genre", [])) | set(other.get("genre", [])))
    people = bool(set(one.get("director", [])) & set(other.get("director", [])))
    together = bool(one.get("set")) and one.get("set") == other.get("set")
    years = abs((one.get("year") or 0) - (other.get("year") or 0))
    return len(genres) + 2 * share + 2 * people + 3 * together + max(0, 1 - years / 20)


def similar(item, others, key):
    scored = [(similarity(item, other), other) for other in others if other[key] != item[key]]
    ranked = sorted((pair for pair in scored if pair[0] > 1), key=lambda pair: (-pair[0], pair[1]["title"]))
    return [other for _, other in ranked[:SIMILAR]]


def next_episode(episodes):
    """Half watched first, then the one after the last watched, then the first one. Specials wait until all else is seen.
    A watched episode seen again keeps a resume point, but it is not left half way."""
    ordered = sorted(episodes, key=lambda one: (one["season"] == 0, one["season"], one["episode"]))
    if not ordered:
        return None
    started = [one for one in ordered if one.get("resume", {}).get("position") and not one.get("playcount")]
    if started:
        return max(started, key=lambda one: one.get("lastplayed", ""))
    for part in ([one for one in ordered if one["season"]], [one for one in ordered if not one["season"]]):
        watched = [number for number, one in enumerate(part) if one.get("playcount")]
        following = part[watched[-1] + 1:] if watched else part
        found = next((one for one in [*following, *part] if not one.get("playcount")), None)
        if found:
            return found
    return ordered[0]


def season_order(seasons, specials="", first_aired=None):
    """`last` puts the specials at the end, `air` where they were broadcast, else the order of the numbers."""
    dates = first_aired or {}
    if specials == "air" and all(dates.get(one["season"]) for one in seasons):
        return sorted(seasons, key=lambda one: (dates[one["season"]], one["season"]))
    return sorted(seasons, key=lambda one: (specials == "last" and one["season"] == 0, one["season"]))


def first_aired(episodes):
    out = {}
    for one in episodes:
        if one.get("firstaired"):
            out[one["season"]] = min(one["firstaired"], out.get(one["season"], one["firstaired"]))
    return out


def season_shown(seasons, following, kept, show):
    """The season the user picked stays while it is of this show; else the one of the next episode, else the first."""
    if kept and kept[0] == show and kept[1] in seasons:
        return kept[1]
    if following is not None:
        return following
    return seasons[0] if seasons else None


def flattened(seasons):
    """A show with one season or none has no season chips."""
    return len(seasons) < 2


def episode_code(season, episode, language):
    say = texts(language)
    return f"{say['season_letter']}{season}{say['code_gap']}{say['episode_letter']}{episode}"


def season_card(episodes, following):
    """1-based place in the row of a season's episodes to land on: the next episode of the show when it is of this season, else the first unwatched, else the first."""
    ordered = sorted(episodes, key=lambda one: one["episode"])
    if following is not None and following in ordered:
        return ordered.index(following) + 1
    return next((at + 1 for at, one in enumerate(ordered) if not one.get("playcount")), 1)


def season_name(season, say_season, say_special):
    title = season.get("title") or season.get("label") or ""
    return title or (say_special if season["season"] == 0 else f"{say_season} {season['season']}")


def season_state(season):
    """watched, the share seen of a hundred, or nothing."""
    total, seen = season.get("episode", 0), season.get("watchedepisodes", 0)
    if total and seen >= total:
        return "watched"
    return str(max(1, round(100 * seen / total))) if total and seen else ""


def pushed(stack, page, focus):
    """The page under the new one remembers what had the focus."""
    if stack:
        stack = [*stack[:-1], {**stack[-1], "focus": focus}]
    return [*stack, page]


def page_of(kind, number, name=""):
    """The name goes along where it is known, so that the page says it before Kodi has answered."""
    if kind not in KINDS or not number:
        return None
    return {"kind": kind, "id": number if kind == "person" else int(number), **({"name": name} if name else {})}


def same_page(page, other):
    """Whether they are one page, whatever it is called."""
    return {**page, "name": ""} == {**{key: other.get(key) for key in page}, "name": ""}


def name_of(page):
    return page.get("name") or (page["id"] if page["kind"] == "person" else "")
