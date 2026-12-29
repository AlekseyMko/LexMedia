"""The mixed "Continue Watching" row: films and episodes left half way, then the next episode of every show in progress."""
from . import libraries, library, titles

LIMIT = 20
PLAYED = 50  # pictures played_1 to played_50 of builder/areas/shared.py
MOVIE = ["title", "year", "file", "art", "resume", "lastplayed", "runtime"]
EPISODE = ["title", "showtitle", "season", "episode", "file", "art", "resume", "lastplayed", "runtime", "tvshowid"]
IN_PROGRESS = {"field": "inprogress", "operator": "true", "value": ""}


def entry(kind, item, lastplayed=None, language="en"):
    base = {"dbtype": kind, "dbid": item[f"{kind}id"], "file": item["file"], "art": item.get("art", {}),
            "played": played(item),
            "lastplayed": lastplayed or item.get("lastplayed", "")}
    if kind == "movie":
        return {**base, "label": item["title"], "subtitle": str(item.get("year") or "")}
    return {**base, "label": item["showtitle"], "subtitle": f"{titles.episode_code(item['season'], item['episode'], language)} · {item['title']}"}


def played(item):
    """The step of the bar, of PLAYED, nothing for a film that has not begun."""
    resume = item.get("resume", {})
    total = resume.get("total", 0) or item.get("runtime", 0)
    share = resume.get("position", 0) / total if total else 0
    return max(1, min(PLAYED, round(share * PLAYED))) if share else ""


def row(item):
    return {"label": item["label"], "subtitle": item["subtitle"], "thumb": art(item)["thumb"], "dbtype": item["dbtype"], "dbid": item["dbid"],
            "played": item["played"]}


def art(item):
    given = item["art"]
    fanart = given.get("fanart") or given.get("tvshow.fanart", "")
    picture = (given.get("thumb") if item["dbtype"] == "episode" else "") or fanart or given.get("landscape") or given.get("poster", "")
    return {"landscape": picture, "fanart": fanart, "thumb": picture, "poster": given.get("poster") or given.get("tvshow.poster", "")}


def merge(movies, episodes, following, limit=LIMIT, language="en"):
    """Newest first; a show with an episode left half way does not also offer its next one.
    A show with several episodes left half way offers only the one played last."""
    episodes = list({item["tvshowid"]: item for item in sorted(episodes, key=lambda item: item.get("lastplayed", ""))}.values())
    started = {item["tvshowid"] for item in episodes}
    entries = [entry("movie", item) for item in movies] + [entry("episode", item, language=language) for item in episodes]
    entries += [entry("episode", item, lastplayed, language) for item, lastplayed in following if item["tvshowid"] not in started]
    return sorted(entries, key=lambda item: item["lastplayed"], reverse=True)[:limit]


def begun_films(call, state, folders):
    held = libraries.any_of(libraries.visible_of("movies", state), state, folders)
    if held is None:
        return []
    return call("VideoLibrary.GetMovies", {"filter": {"and": [IN_PROGRESS, held]} if held else IN_PROGRESS, "properties": MOVIE}).get("movies", [])


def begun_shows(call, state, folders):
    """(the episodes left half way, the next episode of every show in progress). Watched episodes are not among the first, so their show offers the next unwatched one."""
    shows = library.show_ids(call, libraries.visible_of("shows", state), state, folders)
    if shows == set():
        return [], []
    cut = library.cut(call, state, folders)
    episodes = library.scoped_episodes(call, {"filter": IN_PROGRESS, "properties": EPISODE + ["playcount"]}, cut, shows)
    following = []
    for show in call("VideoLibrary.GetInProgressTVShows", {"properties": ["lastplayed"]}).get("tvshows", []):
        if shows is not None and show["tvshowid"] not in shows:
            continue
        upcoming = titles.next_episode(library.scoped_episodes(call, {"tvshowid": show["tvshowid"], "properties": EPISODE + ["playcount"]}, cut))
        if upcoming and not upcoming.get("playcount"):
            following.append((upcoming, show["lastplayed"]))
    return [item for item in episodes if not item.get("playcount")], following


def collect(call, state, folders, language="en"):
    """What the visible libraries hold of it. state and folders: as in `libraries`."""
    return merge(begun_films(call, state, folders), *begun_shows(call, state, folders), language=language)
