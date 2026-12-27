import json
import ntpath
from urllib.parse import quote, unquote

from .text import without_prefix


CARTOON_TAG = "Cartoons"


def separator(path):
    """Kodi for Windows names a folder on a drive C:\\Films\\ and one on another computer \\\\server\\films\\; every other path has slashes."""
    return "\\" if "\\" in path and ntpath.splitdrive(path)[0] else "/"


def file_name(path):
    """Kodi ends the folder at the last slash of either kind on every system, and its file name filter compares with the rest."""
    return path[max(path.rfind("/"), path.rfind("\\")) + 1:]


def file_folder(path):
    """The rest of the path before its file name, with the last slash."""
    return path[:len(path) - len(file_name(path))]


def roots(paths):
    out = []
    for path in paths:
        if path.startswith("multipath://"):
            out.extend(roots(unquote(part) for part in without_prefix(path, "multipath://").split("/") if part))
        elif path:
            out.append(path.rstrip("/\\") + separator(path))
    return list(dict.fromkeys(out))


def joined(folders):
    """One address for several folders, which `roots` and Kodi take apart."""
    return folders[0] if len(folders) == 1 else "multipath://" + "".join(f"{quote(folder, safe='')}/" for folder in folders)


def normalized_path(path):
    normalized = path.replace("\\", "/").rstrip("/")
    return normalized.casefold() if len(normalized) > 1 and normalized[1] == ":" else normalized


def files_of(path):
    """The files of a film in several parts, which Kodi writes as one path with every comma of a name doubled; else the path itself."""
    return [part.replace(",,", ",") for part in without_prefix(path, "stack://").split(" , ")] if path.startswith("stack://") else [path]


def first_file(path):
    return files_of(path)[0]


def contains(root, path):
    return has_prefix(normalized_path(root), normalized_path(first_file(path)))


def has_prefix(parent, child):
    return child == parent or child.startswith(parent + "/")


def overlaps(first, second):
    return contains(first, second) or contains(second, first)


def path_rule(operator, path):
    return {"field": "path", "operator": operator, "value": path}


def group(how, rules):
    if not rules:
        return {}
    return rules[0] if len(rules) == 1 else {how: rules}


def included(paths):
    return group("or", [path_rule("startswith", path) for path in paths])


def excluded(paths):
    # Kodi has no negative startswith. Directory paths end in a separator, so
    # none can equal the first string after that prefix ("/" becomes "0").
    rules = []
    for path in paths:
        upper = path[:-1] + chr(ord(path[-1]) + 1)
        rules.append({"or": [path_rule("lessthan", path), path_rule("greaterthan", upper)]})
    return rules


def scope(selected, sources):
    """The selected folders and the sources left out. A path in neither belongs to no source, such as a media server's."""
    selected = tuple(roots(selected))
    return selected, tuple(source for source in roots(sources) if not any(contains(root, source) for root in selected))


def in_scope(path, scope):
    selected, left_out = scope
    return not any(contains(root, path) for root in left_out) or any(contains(root, path) for root in selected)


def selected_inside(scope):
    """The selected folders inside a source left out."""
    selected, left_out = scope
    return [root for root in selected if any(contains(source, root) for source in left_out)]


def scope_rule(scope):
    """The rule for paths in scope: none in a source left out, but those in a selected folder inside one."""
    return group("or", [rule for rule in (included(selected_inside(scope)), group("and", excluded(scope[1]))) if rule])


def tag_rule(name):
    return {"field": "tag", "operator": "is" if name == "cartoons" else "isnot", "value": CARTOON_TAG}


def rules(name, selections):
    if name == "shows":
        return included(roots(selections.get("shows", [])))
    movies = roots(selections.get("movies", []))
    cartoons = roots(selections.get("cartoons", []))
    if name == "movies":
        if movies:
            conflicting = [cartoon for cartoon in cartoons if any(overlaps(movie, cartoon) for movie in movies)]
            return group("and", [included(movies), *excluded(conflicting)])
        return group("and", excluded(cartoons)) if cartoons else tag_rule(name)
    if cartoons:
        return included(cartoons)
    return group("and", [tag_rule(name), *excluded(movies)])


def category(item, selections):
    return classify(item, movie_roots(selections))


def movie_roots(selections):
    return tuple(tuple(normalized_path(root) for root in roots(selections.get(name, []))) for name in ("movies", "cartoons"))


def classify(item, prepared):
    path = normalized_path(first_file(item.get("file", "")))
    movies, cartoons = prepared
    if any(has_prefix(root, path) for root in cartoons):
        return "cartoons"
    if any(has_prefix(root, path) for root in movies):
        return "movies"
    tagged = any(tag.casefold() == CARTOON_TAG.casefold() for tag in item.get("tag", []))
    if not cartoons and tagged:
        return "cartoons"
    if not movies:
        return "movies"
    return ""


def xsp_rule(rule):
    if "field" in rule:
        values = rule["value"]
        return {**rule, "value": values if isinstance(values, list) else [values]}
    return {how: [xsp_rule(part) for part in parts] for how, parts in rule.items()}


def as_xsp(rule):
    return json.dumps(xsp_rule(rule), ensure_ascii=False, separators=(",", ":")) if rule else ""
