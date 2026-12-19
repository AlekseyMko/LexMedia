"""The folder tree of a library: the rows that show, from the folders read so far and the ones that are open."""


def parent_of(folder):
    return folder.rstrip("/").rsplit("/", 1)[0] + "/"


def rows(root, expanded, children, loading=frozenset()):
    out = []

    def walk(folder, depth):
        for entry in children.get(folder, []):
            if entry["label"] == ".." or entry["file"] == parent_of(folder):
                continue
            path = entry["file"]
            is_folder = entry.get("filetype") == "directory"
            is_open = is_folder and path in expanded
            out.append({"path": path, "name": entry["label"], "depth": depth, "folder": is_folder, "open": is_open,
                        "loading": is_open and path in loading and path not in children, "item": entry})
            if is_open:
                walk(path, depth + 1)

    walk(root, 0)
    return out


def toggled(expanded, path):
    return set(expanded) - {path} if path in expanded else set(expanded) | {path}
