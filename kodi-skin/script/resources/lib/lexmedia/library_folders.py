import json
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from . import category_paths, music
from .profile_files import replace_contents
from .text import readable


def profile():
    import xbmcvfs
    return Path(xbmcvfs.translatePath("special://profile/addon_data/script.lexmedia/")) / "library-folders.json"


def load():
    try:
        data = json.loads(profile().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: paths for key, paths in data.items()
            if isinstance(paths, list) and paths and all(isinstance(path, str) and path and music.session_safe(path) for path in paths)}


def key(name):
    return "shows" if name == "series" else name


def selected(name):
    return tuple(load().get(key(name), ()))


def save(name, paths):
    data = load()
    if paths:
        data[key(name)] = category_paths.roots(paths)
    else:
        data.pop(key(name), None)
    replace_contents(profile(), json.dumps(data, ensure_ascii=False).encode())


def publish(put):
    data = load()
    for name in ("movies", "cartoons", "series", "music", "radio"):
        count = len(data.get(key(name), ()))
        put(f"lm.folders.{name}", str(count) if count else "")
    for name in ("movies", "cartoons", "shows"):
        enabled = data.get("shows") if name == "shows" else data.get("movies") or data.get("cartoons")
        rule = category_paths.rules(name, data) if enabled else {}
        put(f"lm.scope.{name}", quote(category_paths.as_xsp(rule), safe=""))


def choose(name, sources, dialog, title, home, legacy="", language="en"):
    previous = selected(name)
    if not previous and legacy:
        if music.session_safe(legacy):
            previous = tuple(category_paths.roots([legacy]))
        else:
            words = music.texts(language)
            action = dialog.select(title, [words["root_choose"], words["root_default"]])
            if action != 0:
                return action == 1
    pending = previous
    paths = {}
    for source in sources:
        for path in category_paths.roots([source.get("file", "")]):
            if music.session_safe(path):
                paths[path] = source.get("label") or music.path_title(path) or path
    while True:
        for path in pending:
            paths.setdefault(path, music.path_title(path) or path)
        options = list(paths)
        counts = Counter(paths.values())
        labels = [label if counts[label] == 1 else readable(path) for path, label in paths.items()]
        if options:
            selected_paths = set(pending)
            preselect = [i for i, path in enumerate(options) if path in selected_paths]
            home.setProperty("lm.folder.picker", "1")
            try:
                checked = dialog.multiselect(title, labels, preselect=preselect)
                browse = home.getProperty("lm.folder.browse")
            finally:
                home.clearProperty("lm.folder.picker")
                home.clearProperty("lm.folder.browse")
            if checked is None:
                return False
            pending = tuple(options[i] for i in checked)
            if not browse:
                if set(previous) == set(pending):
                    return False
                save(name, pending)
                return True
        folder = dialog.browse(0, title, "music" if name in ("music", "radio") else "video")
        if folder and music.session_safe(folder):
            pending = tuple(category_paths.roots([*pending, folder]))
        elif not options:
            return False
