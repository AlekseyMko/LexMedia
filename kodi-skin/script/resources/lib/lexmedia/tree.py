"""The folder tree of a library: the rows that show, from the folders read so far and the ones that are open."""


def parent_of(folder):
    return folder.rstrip("/").rsplit("/", 1)[0] + "/"


def rows(root, expanded, children, loading=frozenset()):
    """within: the row of the folder this one stands in; place: where it stands there, for the same path can be there twice, and in other folders too."""
    out = []

    def walk(folder, above, within=None):
        for place, entry in enumerate(children.get(folder, [])):
            if entry["label"] == ".." or entry["file"] == parent_of(folder) or entry["file"] in above:
                continue
            path = entry["file"]
            is_folder = entry.get("filetype") == "directory"
            is_open = is_folder and path in expanded
            row = {"path": path, "name": entry["label"], "depth": len(above), "folder": is_folder, "open": is_open,
                   "loading": is_open and path in loading and path not in children, "item": entry, "within": within, "place": place}
            out.append(row)
            if is_open:
                walk(path, (*above, path), row)

    walk(root, ())
    return out


def folders(root, children):
    """The folders below the root as far as they have been read, each once, the upper ones first."""
    found = {root: None}
    level = [root]
    while level:
        level = [entry["file"] for folder in level for entry in children.get(folder, []) if entry.get("filetype") == "directory" and entry["file"] not in found]
        found.update(dict.fromkeys(level))
    return list(found)[1:]


def toggled(expanded, path):
    return set(expanded) - {path} if path in expanded else set(expanded) | {path}


def nearest(rows, path, at):
    """Where the row with this path is now, the nearest to `at` of several."""
    return min((number for number, row in enumerate(rows) if row.get("path") == path), key=lambda number: abs(number - at), default=at)


def shown(row):
    """What every tree says of a row."""
    return {"name": row["name"], "depth": str(row["depth"]), **{field: "1" if row[field] else "" for field in ("folder", "open", "loading")}}
