"""The mixed "Continue Watching" row: films and episodes left half way, then the next episode of every show in progress."""
from . import category_paths, library, titles

LIMIT = 20
PLAYED = 50  # pictures played_1 to played_50 of builder/areas/shared.py
MOVIE = ["title", "year", "file", "art", "resume", "lastplayed", "runtime", "tag"]
EPISODE = ["title", "showtitle", "season", "episode", "file", "art", "resume", "lastplayed", "runtime", "tvshowid"]
IN_PROGRESS = {"field": "inprogress", "operator": "true", "value": ""}


def entry(kind, item, lastplayed=None, language="en"):
    position = item.get("resume", {})
    base = {"dbtype": kind, "dbid": item[f"{kind}id"], "file": item["file"], "art": item.get("art", {}),
            "position": position.get("position", 0), "total": position.get("total", 0) or item.get("runtime", 0),
            "lastplayed": lastplayed or item.get("lastplayed", "")}
    if kind == "movie":
        return {**base, "label": item["title"], "subtitle": str(item.get("year") or ""), "tag": item.get("tag", [])}
    return {**base, "label": item["showtitle"], "subtitle": f"{titles.episode_code(item['season'], item['episode'], language)} · {item['title']}"}


def played(position, total):
    """The step of the bar, of PLAYED, nothing for a film that has not begun."""
    share = position / total if position and total else 0
    return max(1, min(PLAYED, round(share * PLAYED))) if share else ""


def row(item):
    return {"label": item["label"], "subtitle": item["subtitle"], "thumb": art(item)["thumb"], "dbtype": item["dbtype"], "dbid": item["dbid"],
            "played": played(item["position"], item["total"])}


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


def library_of(item, selections=None):
    if item["dbtype"] == "episode":
        return "series"
    return library.movie_library(item, selections)


def shown(entries, hidden, selections=None):
    """What is left of the entries when the libraries in hidden (movies, cartoons, series) are hidden."""
    omitted = set(hidden) | {""}
    return [item for item in entries if library_of(item, selections) not in omitted]


def collect(call, language="en", selections=None):
    """Watched episodes are left out of the in-progress ones, so their show offers the next unwatched episode."""
    selections = selections or {}
    movies = call("VideoLibrary.GetMovies", {"filter": IN_PROGRESS, "properties": MOVIE}).get("movies", [])
    if selections.get("movies") or selections.get("cartoons"):
        prepared = category_paths.movie_roots(selections)
        movies = [item for item in movies if category_paths.classify(item, prepared)]
    shows = library.selected_show_ids(call, selections)
    episodes = library.scoped_episodes(call, {"filter": IN_PROGRESS, "properties": EPISODE + ["playcount"]}, shows, selections)
    episodes = [item for item in episodes if not item.get("playcount")]
    following = []
    for show in call("VideoLibrary.GetInProgressTVShows", {"properties": ["lastplayed"]}).get("tvshows", []):
        if shows is not None and show["tvshowid"] not in shows:
            continue
        season = library.scoped_episodes(call, {"tvshowid": show["tvshowid"], "properties": EPISODE + ["playcount"]}, selections=selections)
        upcoming = titles.next_episode(season)
        if upcoming and not upcoming.get("playcount"):
            following.append((upcoming, show["lastplayed"]))
    return merge(movies, episodes, following, language=language)
