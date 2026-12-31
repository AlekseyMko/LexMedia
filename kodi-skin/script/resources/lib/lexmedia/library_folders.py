import json
from collections import Counter
from pathlib import Path

from . import category_paths, music
from .profile_files import replace_contents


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


def selected(name):
    return tuple(load().get(name, ()))


def save(name, paths):
    data = load()
    if paths:
        data[name] = category_paths.roots(paths)
    else:
        data.pop(name, None)
    replace_contents(profile(), json.dumps(data, ensure_ascii=False).encode())


def of_stations():
    """{name of a station: the folder of its songs} for those that have one of their own."""
    try:
        return json.loads(profile().with_name("stations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def publish(put):
    """Those of the radio have a row on the page General. The page Manage libraries tells the others, see library_list.tell. Whoever has either has the page of a station
    in the menu of Kodi, see addon.xml."""
    put("lm.folders.radio", str(len(selected("radio")) or ""))
    put("lm.folders.stations", "1" if of_stations() else "")


def named(sources, chosen):
    """{address of a folder: its name} of the sources and of what was chosen beside them. Folders of one name go by their addresses."""
    paths = {}
    for source in sources:
        for path in category_paths.roots([source.get("file", "")]):
            if music.session_safe(path):
                paths[path] = source.get("label") or music.path_title(path) or path
    for path in chosen:
        paths.setdefault(path, music.path_title(path) or path)
    counts = Counter(paths.values())
    return {path: label if counts[label] == 1 else path for path, label in paths.items()}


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
    pending, offered = previous, []
    while True:
        offered = list(dict.fromkeys([*offered, *pending]))
        names = named(sources, offered)
        options, labels = list(names), list(names.values())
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
