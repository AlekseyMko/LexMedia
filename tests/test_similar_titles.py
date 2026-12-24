"""The row "Similar titles" is a list of Kodi made by rules. The rules let through the titles that were found similar and no others, whatever the files are called."""
import json
from urllib.parse import unquote

import pytest

GENRE = {"genre": ["Drama"], "art": {}, "playcount": 0}
FILMS = [{**GENRE, "movieid": number, "title": title, "file": file, "genre": genre} for number, title, file, genre in (
    (1, "Paper Harbor", "/films/Paper Harbor/film.mkv", ["Drama"]),
    (2, "Glass Orchard", "/films/Glass Orchard/Film.mkv", ["Drama"]),
    (3, "Quiet Lantern", "/films/Quiet Lantern/film.mkv", ["Comedy"]),
    (4, "Copper Field", "/films/Copper Field/BDMV/index.bdmv", ["Drama"]),
    (5, "Silver Road", "/films/Silver Road/BDMV/index.bdmv", ["Comedy"]),
    (6, "Amber Tide", "/films/Amber Tide.mkv", ["Drama"]),
    (7, "Winter Pier", "C:\\films\\Winter Pier\\film.mkv", ["Drama"]))]
SHOWS = [{**GENRE, "tvshowid": number, "title": title, "file": file, "genre": genre} for number, title, file, genre in (
    (1, "Paper Harbor", "/shows/Paper Harbor (1990)/", ["Drama"]),
    (2, "Paper Harbor", "/shows/Paper Harbor (2020)/", ["Drama"]),
    (3, "Paper Harbor", "/shows/Paper Harbor (2025)/", ["Comedy"]),
    (4, "Glass Orchard", "/shows/Glass Orchard/", ["Drama"]))]


def split(file):
    at = max(file.rfind("/"), file.rfind("\\")) + 1
    return file[:at], file[at:]


def lets_through(rules, item):
    """What Kodi's smart playlists make of the rules: "is" compares without upper and lower case, and any value will do."""
    if "field" not in rules:
        (how, parts), = rules.items()
        return (all if how == "and" else any)(lets_through(part, item) for part in parts)
    folder, name = split(item["file"])
    assert rules["operator"] == "is"
    return {"filename": name, "path": folder, "title": item["title"]}[rules["field"]].lower() in [value.lower() for value in rules["value"]]


def listed(area, monkeypatch, kind, ident):
    library, key = {"movie": (FILMS, "movies"), "tvshow": (SHOWS, "tvshows")}[kind]
    asked = []
    monkeypatch.setattr(area.module.kodi, "call", lambda method, params: asked.extend(params["properties"]) or {key: [
        {name: value for name, value in one.items() if name in (*params["properties"], f"{kind}id")} for one in library]})
    area.module.describe_similar(next(one for one in library if one[f"{kind}id"] == ident), kind, area.props.__setitem__)
    address = area.props["p.similar"]
    if not address:
        return []
    assert address.startswith(f"videodb://{key}/titles/?xsp=")
    wanted = json.loads(unquote(address.partition("xsp=")[2]))
    assert wanted["type"] == key
    return [one[f"{kind}id"] for one in library if lets_through(wanted["rules"], one)]


@pytest.mark.parametrize(("kind", "ident", "similar"), [
    pytest.param("movie", 1, [2, 4, 6, 7], id="films that share a file name"),
    pytest.param("movie", 4, [1, 2, 6, 7], id="a disc folder"),
    pytest.param("movie", 6, [1, 2, 4, 7], id="a film with a name of its own"),
    pytest.param("movie", 3, [5], id="another genre with the same names"),
    pytest.param("tvshow", 1, [2, 4], id="shows with one title"),
    pytest.param("tvshow", 3, [], id="nothing similar"),
])
def test_only_the_similar_titles_are_listed_and_never_the_open_one(area, monkeypatch, kind, ident, similar):
    assert listed(area, monkeypatch, kind, ident) == similar
