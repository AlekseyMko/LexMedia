"""The results of the search in one list, grouped by kind as the chips over them."""
from . import languages

from .translations import HELPER

KINDS = ("movies", "shows", "episodes", "artists", "albums", "songs", "people", "stations")
TEXT = HELPER["search"]["TEXT"]
LIMIT = {"movies": 15, "shows": 10, "episodes": 8, "artists": 6, "albums": 6, "songs": 8, "people": 6, "stations": 6}
ROWS = 48
MUSIC_ROWS = 200
# Songs with a name that starts with a dot somewhere in their path; which of them are hidden depends on the music folders.
DOTTED = {"or": [{"field": "path", "operator": "contains", "value": "/."}, {"field": "path", "operator": "contains", "value": "\\."},
                 {"field": "filename", "operator": "startswith", "value": "."}]}


def texts(language):
    return languages.said(TEXT, language)


def fold(text):
    return text.casefold().replace("ё", "е")


def rank(query, text):
    """Lower is better, None does not match: the whole name, its beginning, the beginning of a word, anywhere in it."""
    query, text = fold(query).strip(), fold(text)
    if not query or query not in text:
        return None
    if text == query:
        return 0
    if text.startswith(query):
        return 1
    return 2 if any(word.startswith(query) for word in text.replace("-", " ").split()) else 3


def best(query, found, names):
    """`names` gives every text of an item that may match."""
    ranked = []
    for order, item in enumerate(found):
        ranks = [score for name in names(item) if name and (score := rank(query, name)) is not None]
        if ranks:
            ranked.append((min(ranks), order, item))
    return [item for _, _, item in sorted(ranked, key=lambda entry: entry[:2])]


def people(query, films):
    """Names of the casts that match, with a portrait, the most filmed first."""
    found = {}
    for film in films:
        for person in film.get("cast", []):
            if rank(query, person["name"]) is not None:
                held = found.setdefault(person["name"], {"name": person["name"], "thumbnail": "", "films": 0})
                held["films"] += 1
                held["thumbnail"] = held["thumbnail"] or person.get("thumbnail", "")
    ordered = sorted(found.values(), key=lambda person: (rank(query, person["name"]), -person["films"], person["name"]))
    return ordered


def grouped(found, only=""):
    """(kind, first of its kind, item) of every row. `only` is the chosen chip."""
    out = []
    for kind in KINDS:
        if only and kind != only:
            continue
        limit = ROWS if only else LIMIT[kind]
        out += [(kind, number == 0, item) for number, item in enumerate(found.get(kind, [])[:limit])]
    return out[:ROWS]


def present(found):
    return [kind for kind in KINDS if found.get(kind)]


def spellings(query):
    """Kodi's filter ignores the case of Latin letters only and tells е from ё, so other text is asked in its usual spellings; `best` ranks what comes back."""
    query = query.strip()
    if query.isascii():
        return [query] if query else []
    cases = (query, query.lower(), query.upper(), query.capitalize(), query.title())
    out = []
    for case in cases:
        for text in (case, case.replace("ё", "е").replace("Ё", "Е"), case.replace("е", "ё").replace("Е", "Ё")):
            if text and text not in out:
                out.append(text)
    return out


def music_filter(field, query, scope=None):
    """AudioLibrary's filter for the items whose `field` contains the query; `scope` is a rule for their folders."""
    named = {"or": [{"field": field, "operator": "contains", "value": text} for text in spellings(query)]}
    return {"and": [scope, named]} if scope else named


def music_question(field, query, properties, scope=None, dropped=0):
    """AudioLibrary parameters for the matching items, enough of them to rank even when `dropped` of them do not count."""
    return {"filter": music_filter(field, query, scope), "properties": properties, "limits": {"start": 0, "end": MUSIC_ROWS + dropped}}
