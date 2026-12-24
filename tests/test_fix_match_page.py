"""Kodi reads a title anew after Fix match and gives it another number. Its page goes on with that number."""
import json
from types import SimpleNamespace

import pytest

KEYS = {"VideoLibrary.GetMovies": ("movies", "movieid"), "VideoLibrary.GetTVShows": ("tvshows", "tvshowid")}
STACK = "stack:///films/Two Parts/Two Parts cd1.mkv , /films/Two Parts/Two Parts cd2.mkv"


def kept_name(file):
    """The file name in Kodi's database (CVideoDatabase::SplitPath): the whole path of a film in several parts, in an archive or of an add-on."""
    return file if file.startswith(("stack://", "zip://", "rar://", "plugin://")) else file[max(file.rfind("/"), file.rfind("\\")) + 1:]


@pytest.fixture
def matched(area, monkeypatch):
    """`fix(kind, file)` on the page of a title that has the number 5 and comes back as 9."""
    module, done = area.module, []
    kind_of = {}

    def call(method, params):
        key, number = KEYS[method]
        field, value = params["filter"]["field"], params["filter"]["value"]
        wanted = [value] if isinstance(value, str) else value
        same = {"filename": lambda file: kept_name(file) in wanted, "path": lambda file: file in wanted}[field]
        titles = [{number: 8, "file": "/films/other/other.mkv"}, {number: 9, "file": kind_of["file"]}]
        return {key: [title for title in titles if kind_of["key"] == key and same(title["file"])]}

    def fix(kind, file, known=True):
        kind_of.update(file=file if known else "/gone", key="movies" if kind == "movie" else "tvshows")
        area.props["pages"] = json.dumps([{"kind": "set", "id": 1}, {"kind": kind, "id": 5}])
        module.fix_match(kind, 5, {"title": "Old", "file": file})
        return json.loads(area.props["pages"])[-1], done

    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module, "details", lambda kind, number: {"title": "New"} if number == 9 else {})
    monkeypatch.setattr(module, "match_watch", lambda state: None)
    monkeypatch.setattr(module, "page_is_open", lambda: True)
    monkeypatch.setattr(module, "playlist_notice", lambda *_: None)
    monkeypatch.setattr(module, "back", lambda: done.append("closed"))
    monkeypatch.setattr(module, "changed", lambda titles: done.append("shown"))
    tag = SimpleNamespace(setDbId=lambda _: None, setMediaType=lambda _: None, setPath=lambda _: None)
    monkeypatch.setattr(module.xbmcgui, "ListItem", lambda *_, **more: SimpleNamespace(getVideoInfoTag=lambda: tag, setIsFolder=lambda _: None), raising=False)
    monkeypatch.setattr(module.xbmcgui, "Dialog", lambda: SimpleNamespace(info=lambda _: None), raising=False)
    return fix


@pytest.mark.parametrize("kind, file", [
    ("movie", "/films/One/One.mkv"), ("movie", "C:\\Films\\One\\One.mkv"), ("movie", STACK), ("movie", "zip://%2ffilms%2fOne.zip/One.mkv"),
    ("movie", "plugin://plugin.video.some/?id=7&mode=play"), ("tvshow", "/tv/Harbour/"), ("tvshow", "smb://nas/tv/Harbour/")])
def test_the_page_stays_with_the_new_number(matched, kind, file):
    assert matched(kind, file) == ({"kind": kind, "id": 9}, ["shown"])


def test_the_page_of_a_title_that_has_gone_closes(matched):
    assert matched("movie", "/films/One/One.mkv", known=False)[1] == ["closed"]
