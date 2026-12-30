"""The libraries: what they hold, the filters as rules of a smart playlist, the tiles of the genres."""
import json
from collections import Counter
from urllib.parse import quote

from . import category_paths, libraries
from .text import without_prefix

LIBRARIES = (*libraries.WITH_RULES, *libraries.SLOTS)  # those of videos, also when an own one is not there
KEPT = ("sort", "order", "view", "grouping", "tab")  # what the skin remembers of each library, in a string of its own
METHODS = {"movies": ("VideoLibrary.GetMovies", "movies"), "shows": ("VideoLibrary.GetTVShows", "tvshows")}
CHOICES = {"genre": "genre", "year": "year", "mpaa": "mpaarating", "tag": "tag"}
WATCHED = ("", "yes", "no")
DATES = ("dateadded", "lastplayed")
MATCHES = ("is", "isnot", "contains", "doesnotcontain", "startswith", "endswith")
WINDOWS = ("7", "30", "90", "365")
TABS = ("recommended", "", "folders", "collections", "playlists", "genres")


def tab_for(saved):
    """The tab a library comes back to: one of its tabs, or Browse."""
    return saved if saved in TABS else ""


def saved_filters(text, names=LIBRARIES):
    """The filters kept for these libraries; broken or missing text keeps none."""
    try:
        found = json.loads(text)
    except ValueError:
        return {}
    return {name: chosen for name, chosen in found.items() if name in names and isinstance(chosen, dict)} if isinstance(found, dict) else {}
ACCENTS = (0x91293D, 0x494616, 0x4C561B, 0x883E7D, 0x8B6122, 0x8B4D43, 0x23533C, 0x33486E, 0x846E49, 0x2B717E,
           0x347431, 0x51284C, 0x37397A, 0x7A281A, 0x3B8265, 0x892959, 0x673E8B, 0x57222B, 0x704A23, 0x884624)


def wanted(name, value):
    """Whether a filter of the panel lets anything be decided: Exclude only turns the others, a text or a range may be empty."""
    if name == "exclude":
        return False
    if name == "title":
        return bool(value.get("text"))
    if name == "rating":
        return bool(value.get("from") or value.get("to"))
    return bool(value)


def cleaned(chosen):
    """What is chosen without the empty filters; Exclude keeps only the pages that still have values."""
    out = {name: value for name, value in chosen.items() if wanted(name, value)}
    left = [name for name in chosen.get("exclude", []) if name in out]
    return {**out, "exclude": left} if left else out


def date_rule(field, value):
    """`7` is the last 7 days, `!7` older than 7 days."""
    older = value.startswith("!")
    return {"field": field, "operator": "notinthelast" if older else "inthelast", "value": [f"{without_prefix(value, '!')} days"]}


def rules(chosen):
    """The filters as rules. A field with several values lets any of them through."""
    out = []
    if chosen.get("unwatched"):
        out.append({"field": "playcount", "operator": "is" if chosen["unwatched"] == "yes" else "greaterthan", "value": ["0"]})
    for name, field in CHOICES.items():
        if chosen.get(name):
            out.append({"field": field, "operator": "isnot" if name in chosen.get("exclude", []) else "is", "value": [str(value) for value in chosen[name]]})
    if wanted("title", chosen.get("title", {})):
        out.append({"field": "title", "operator": chosen["title"].get("op") or "contains", "value": [chosen["title"]["text"]]})
    if wanted("rating", chosen.get("rating", {})):
        out.append({"field": "rating", "operator": "between", "value": [chosen["rating"].get("from") or "0", chosen["rating"].get("to") or "10"]})
    out += [date_rule(field, chosen[field]) for field in DATES if chosen.get(field)]
    return out


def fragment(chosen):
    """What the skin puts behind the first rule of its address, escaped for it."""
    return "".join(quote("," + json.dumps(rule, ensure_ascii=False, separators=(",", ":")), safe="") for rule in rules(chosen))


def address(kind, rules, how="and", within="titles"):
    """Kodi's own list of what the rules let through."""
    wanted = json.dumps({"rules": category_paths.xsp_rule({how: rules}), "type": kind}, ensure_ascii=False, separators=(",", ":"))
    return f"videodb://{kind}/{within}/?xsp={quote(wanted, safe='')}"


def exactly(kind, field, wanted, everything):
    """Kodi's own list of these titles and no others. A title is (its name in that field, its folder). Kodi has no rule for the number of a title,
    so one whose name others in the library have too is told by its folder as well."""
    def same(name):
        return name.casefold()

    times = Counter(same(name) for name, _ in everything)
    alone = [name for name, _ in wanted if times[same(name)] == 1]
    rules = [{"field": field, "operator": "is", "value": alone}] if alone else []
    rules += [{"and": [{"field": field, "operator": "is", "value": [name]}, {"field": "path", "operator": "is", "value": [folder]}]}
              for name, folder in wanted if times[same(name)] > 1]
    return address(kind, rules, "or" if len(rules) > 1 else "and") if rules else ""


def set_rest(name, title):
    """The rules for the other films of a collection."""
    return [{"field": "set", "operator": "is", "value": [name]}, {"field": "title", "operator": "isnot", "value": [title]}]


def count(chosen):
    return sum(wanted(name, value) for name, value in chosen.items())


def toggled(chosen, name, value):
    held = chosen.get(name, [])
    return {**chosen, name: [one for one in held if one != value] if value in held else [*held, value]}


def stepped(chosen, name, step):
    at = WATCHED.index(chosen.get(name, ""))
    return {**chosen, name: WATCHED[(at + step) % len(WATCHED)]}


def question(library, properties, state, folders, chosen=None, also=()):
    """(method, parameters, key of the answer) for everything a library holds. state and folders: as in `libraries`; also: rules besides the chosen filters."""
    method, key = METHODS[libraries.kind(library, state)]
    asked = {"properties": properties}
    held = libraries.rules(library, state, folders)
    if held:
        asked["filter"] = held
    selected = [*rules(chosen or {}), *also]
    if selected:
        if held:
            selected.insert(0, held)
        asked["filter"] = {"and": selected}
    return method, asked, key


def items(call, library, properties, state, folders, chosen=None, also=()):
    """Nothing for a library that is gone."""
    if not libraries.kind(library, state):
        return []
    method, asked, key = question(library, properties, state, folders, chosen, also)
    return call(method, asked).get(key, [])


def placed(call, kind, properties, state, folders, *also):
    """The titles in the visible libraries of a kind that keep to the rules of `also`, each with the first library that holds it."""
    names = libraries.visible_of(kind, state)
    if len(names) < 2:
        return [{**item, "lexmedia_library": name} for name in names for item in items(call, name, properties, state, folders, also=also)]
    (method, key), places = METHODS[kind], {}
    asked = {"properties": properties, **({"filter": category_paths.group("and", also)} if also else {})}
    everything, number = call(method, asked).get(key, []), f"{key[:-1]}id"
    for name in names:
        for item in items(call, name, [], state, folders, also=also):
            places.setdefault(item[number], name)
    return [{**item, "lexmedia_library": places[item[number]]} for item in everything if item[number] in places]


def together(call, names, asked, state, folders, *also):
    """What several libraries of one kind hold together, {} for none of them. asked: what to ask Kodi besides; also: rules of its own."""
    if not names:
        return {}
    (method, _), held = METHODS[libraries.kind(names[0], state)], libraries.any_of(names, state, folders)
    rule = category_paths.group("and", [*also, *([held] if held else [])])
    return call(method, {**asked, **({"filter": rule} if rule else {})})


def ids(call, kind, names, state, folders, *also):
    """The titles of these libraries, which are all of this kind, None for all there are. also: as in `together`."""
    if libraries.any_of(names, state, folders) == {}:
        return None
    _, key = METHODS[kind]
    return {item[f"{key[:-1]}id"] for item in together(call, names, {"properties": []}, state, folders, *also).get(key, [])}


def cut(call, state, folders):
    """(the folders chosen for Shows, the shows they do not cut down): a show has only its episodes in these folders, but one in an own library has them all."""
    roots, own = category_paths.roots(folders.get("shows", [])), [name for name in libraries.of_kind("shows", state) if name in state["own"]]
    return roots, ids(call, "shows", own, state, folders) if roots and own else set()


def on_page(episode, cut):
    """Whether the page of its show has this episode. cut: see there."""
    roots, whole = cut
    return not roots or bool(whole and episode["tvshowid"] in whole) or any(category_paths.contains(root, episode["file"]) for root in roots)


def scoped_episodes(call, asked, cut, shows=None):
    """cut: see there. shows: the ones that count, None for all."""
    roots, whole = cut
    properties = asked["properties"]
    extra = [name for name, needed in (("tvshowid", shows is not None or whole), ("file", roots)) if needed and name not in properties]
    if extra:
        asked = {**asked, "properties": [*properties, *extra]}
    found = call("VideoLibrary.GetEpisodes", asked).get("episodes", [])
    if shows is not None:
        found = [item for item in found if item["tvshowid"] in shows]
    return [item for item in found if on_page(item, cut)]


def episodes(call, library, properties, state, folders):
    """All of a library of shows."""
    return scoped_episodes(call, {"properties": properties}, cut(call, state, folders), ids(call, "shows", [library], state, folders))


def rating(text):
    return without_prefix(text, "Rated ").strip()


def values(found, name):
    """Every value of a field the library has, in the order of the filter's page."""
    if name == "year":
        return [str(year) for year in sorted({item["year"] for item in found if item.get("year")}, reverse=True)]
    if name == "mpaa":
        return sorted({item["mpaa"] for item in found if item.get("mpaa")})
    return sorted({value for item in found for value in item.get(name, [])}, key=str.casefold)


def accent(title):
    number = 0
    for unit in title:
        number = (number * 31 + ord(unit)) & 0x3FFFFFFF
    return f"FF{ACCENTS[number % len(ACCENTS)]:06X}"


def genre_tiles(found):
    """A tile shows a picture of its own genre that no earlier tile has taken, when there is one."""
    taken, out = set(), []
    for genre in values(found, "genre"):
        pictures = [item["art"]["fanart"] for item in found if genre in item.get("genre", []) and item.get("art", {}).get("fanart")]
        picture = next((one for one in pictures if one not in taken), pictures[0] if pictures else "")
        taken.add(picture)
        out.append({"label": genre, "colour": accent(genre), "picture": picture})
    return out
