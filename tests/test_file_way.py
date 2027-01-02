"""The name of a folder in Files: the way to it from its source, made by the helper and written with the folder it belongs to."""
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
WORDS = {744: "Files", 3: "Video", 2: "Music"}
FILMS, WORK, SHARE = "/media/films/", "/media/work/", "smb://box/video/"
SOURCES = [{"label": "Films", "file": FILMS}, {"label": "New", "file": "/media/films/New/"}, {"label": "Box", "file": SHARE}]


@pytest.fixture
def way(monkeypatch):
    monkeypatch.syspath_prepend(str(LIB))
    from lexmedia import file_way
    return file_way


@pytest.mark.parametrize("path, names", [
    (FILMS, ["Films"]), (FILMS[:-1], ["Films"]), (f"{FILMS}2019/", ["Films", "2019"]), (f"{FILMS}2019", ["Films", "2019"]),
    (f"{FILMS}a/b/c/d/e/", ["Films", "a", "b", "c", "d", "e"]),
    (f"{FILMS}C# & C++/100%25/50% [HD]/", ["Films", "C# & C++", "100%25", "50% [HD]"]),
    (f"{SHARE}C# + F?/", ["Box", "C# + F?"]),
    ("/media/films/New/2020/", ["New", "2020"]),
    ("/media/filmsandmore/", []), ("/media/", []), ("/other/", []), ("", []),
    ("videodb://movies/titles/", []), ("plugin://plugin.video.x/?page=2", []), ("special://videoplaylists/", [])])
def test_the_way_begins_with_the_source(way, path, names):
    assert way.names(path, SOURCES) == names


@pytest.mark.parametrize("source, path", [
    ("smb://ann:secret@box/video/", "smb://box/video/Films/"), ("smb://HOME;ann:secret@box/video", "smb://box/video/Films/"),
    ("sftp://ann:p%40ss@box:22/video/", "sftp://box:22/video/Films/"), ("davs://ann@box/video/", "davs://box/video/Films/"),
    ("smb://box/video/", "smb://ann:secret@box/video/Films/")])
def test_a_source_is_known_without_its_user_and_password(way, source, path):
    found = way.names(path, [{"label": "Video", "file": source}])
    assert found == ["Video", "Films"]
    assert "secret" not in str(found)


def test_an_at_sign_in_a_folder_is_a_letter(way):
    assert way.names("smb://box/video/me@home/", [{"label": "Box", "file": SHARE}]) == ["Box", "me@home"]
    assert way.names("/media/me@home/x/", [{"label": "Mine", "file": "/media/me@home/"}]) == ["Mine", "x"]


def test_an_address_of_the_net_is_read_like_one(way):
    """There a name is written with signs that stand for others; a plus sign is a letter."""
    source = [{"label": "Cloud", "file": "davs://box/dav/"}]
    assert way.names("davs://box/dav/My%20Films/C%23%20+%201/", source) == ["Cloud", "My Films", "C# + 1"]


@pytest.mark.parametrize("scheme", ["ftp", "ftps"])
def test_the_names_of_an_ftp_server_are_taken_as_they_are(way, scheme):
    """Kodi puts them into the address as the server says them."""
    source = [{"label": "Box", "file": f"{scheme}://ann:secret@box/films/"}]
    assert way.names(f"{scheme}://box/films/100%25 C#/a+b/", source) == ["Box", "100%25 C#", "a+b"]


@pytest.mark.parametrize("path", ["https://box/dav/x/?token=secret", "https://box/dav/x/|auth=secret", "https://box/dav/#secret/", "https://box/dav/x/;token=secret",
                                  "ftp://box/dav/x/;type=secret", "ftp://box/dav/x/|auth=secret", "ftp://box/dav/x/?token=secret"])
def test_a_key_in_an_address_is_never_shown(way, path):
    assert way.names(path, [{"label": "Cloud", "file": path[:path.index("dav/") + 4]}]) == []


def test_numbers_of_a_media_server_are_no_names(way):
    assert way.names("upnp://1234/0$2$7/", [{"label": "Server", "file": "upnp://1234/"}]) == []


def test_a_source_of_several_folders_has_its_one_name(way):
    several = "multipath://%2fone%2ffilms%2f/smb%3a%2f%2fann%3asecret%40box%2ffilms%2f/"
    sources = [{"label": "All films", "file": several}]
    assert way.names(several, sources) == ["All films"]
    assert way.names("/one/films/2019/", sources) == way.names("smb://box/films/2019/", sources) == ["All films", "2019"]
    assert way.names("multipath://%2fone%2ffilms%2f2019%2f/smb%3a%2f%2fbox%2ffilms%2f2019%2f/", sources) == ["All films", "2019"]


@pytest.mark.parametrize("source, path, names", [
    ("C:\\Films\\", "C:\\Films\\New\\2020\\", ["Films", "New", "2020"]), ("\\\\box\\films\\", "\\\\box\\films\\New\\", ["Films", "New"]), ("/", "/home/ann/", ["Films", "home", "ann"])])
def test_the_paths_of_windows_and_the_whole_disk(way, source, path, names):
    assert way.names(path, [{"label": "Films", "file": source}]) == names


def test_a_name_with_a_slash_at_its_end_has_none_in_the_way(way):
    assert way.names(f"{FILMS}2019/", [{"label": "films/", "file": FILMS}]) == ["films", "2019"]


class Even:
    """A face whose letters are all one wide."""

    @staticmethod
    def width(text, size, stretch=1.0):
        return len(text)


@pytest.mark.parametrize("width, said", [
    (99, "Files / Video / Films / 2019 / Extras"), (37, "Files / Video / Films / 2019 / Extras"), (36, "Files / Video / … / 2019 / Extras"),
    (33, "Files / Video / … / 2019 / Extras"), (32, "Files / … / 2019 / Extras"), (24, "Files / … / Extras"), (18, "Files / … / Extras"), (5, "Files / … / Extras")])
def test_a_long_way_loses_folders_from_the_middle(way, width, said):
    assert way.fitted(["Files", "Video", "Films", "2019", "Extras"], Even, width) == said


@pytest.mark.parametrize("parts", [["Files", "Video", "Films"], ["Files", "Video", "Films", "x"]])
def test_an_ellipsis_never_stands_for_nothing(way, parts):
    for width in range(1, 40):
        said = way.fitted(parts, Even, width)
        assert said.split(" / ")[0] == "Files" and said.split(" / ")[-1] == parts[-1]
        assert said == " / ".join(parts) or "…" in said and len(said) < len(" / ".join(parts))


@pytest.mark.parametrize("folder", ["日本映画", "ひらがな", "한국영화", "全角，。"])
def test_letters_the_font_does_not_know_are_as_wide_as_kodi_draws_them(way, folder):
    """Kodi takes those of these languages from another font, where each fills a whole square."""
    from lexmedia import wrap
    face = wrap.Face(dict.fromkeys("Files/Vdo… ", 0.5))
    assert face.width(folder, 10) == 40 and face.width("Ϣ", 10) == 6
    parts = ["Files", "Video", folder, folder, folder]
    whole = " / ".join(parts)
    room = sum(1 if letter in folder else 0.5 for letter in whole)
    assert way.fitted(parts, face, room) == whole
    said = way.fitted(parts, face, room - 1)
    assert said == f"Files / Video / … / {folder} / {folder}" and said.endswith(folder)


# in Kodi

@pytest.fixture
def files(monkeypatch):
    """The page Files with a folder open; what is written on Home, in its order, and what Kodi is asked."""
    monkeypatch.syspath_prepend(str(LIB))
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules["xbmcgui"].WindowXMLDialog = object
    from lexmedia import area_shared

    class Files:
        area = area_shared
        path, window, sources = f"{FILMS}2019/", "videos", {"video": SOURCES, "music": [{"label": "Songs", "file": "/media/songs/"}]}
        held, written, asked, builtins = {}, [], [], []

        def getProperty(self, name):
            return self.held.get(name, "")

        def setProperty(self, name, value):
            self.held[name] = value
            self.written.append((name, value))

        def clearProperty(self, name):
            self.held.pop(name, None)
            self.written.append((name, ""))

        def call(self, method, params):
            self.asked.append((method, params))
            return {"sources": self.sources[params["media"]]}

    here = Files()
    here.held, here.written, here.asked, here.builtins = {}, [], [], []
    engine = sys.modules["xbmc"]
    engine.getInfoLabel = lambda name: {"Container.FolderPath": here.path}[name]
    engine.getCondVisibility = lambda name: name.lower() == f"window.isactive({here.window})"
    engine.getLocalizedString = WORDS.__getitem__
    engine.executebuiltin = lambda action, *_: here.builtins.append(action)
    monkeypatch.setattr(area_shared, "xbmc", engine)
    monkeypatch.setattr(area_shared.kodi, "home", lambda: here)
    monkeypatch.setattr(area_shared.kodi, "call", here.call)

    monkeypatch.setattr(area_shared.wrap, "faces", lambda: {"Bold": Even, "Regular": Even})
    return here


def test_the_way_is_written_with_its_folder(files):
    files.area.COMMANDS["file_way"]("")
    assert files.held == {"lm.files.way": "Files / Video / Films / 2019", "lm.files.media": "video", "lm.files.path": f"{FILMS}2019/"}
    assert files.asked == [("Files.GetSources", {"media": "video"})], "one call for a folder"
    assert files.builtins == ["Skin.TimerStop(lm_file_way)"], "it starts again for a folder opened meanwhile"


def test_the_music_window_has_the_music_sources(files):
    files.window, files.path = "music", "/media/songs/Jazz/"
    files.area.COMMANDS["file_way"]("")
    assert (files.held["lm.files.way"], files.held["lm.files.media"]) == ("Files / Music / Songs / Jazz", "music")


def test_the_way_of_the_folder_before_never_stands_with_the_new_folder(files):
    files.area.COMMANDS["file_way"]("")
    files.written.clear()
    files.path = f"{FILMS}2020/"
    files.area.COMMANDS["file_way"]("")
    assert files.written == [("lm.files.path", ""), ("lm.files.way", "Files / Video / Films / 2020"), ("lm.files.media", "video"), ("lm.files.path", f"{FILMS}2020/")]


@pytest.mark.parametrize("path", ["/elsewhere/", "plugin://plugin.video.x/", "videodb://movies/titles/"])
def test_a_folder_without_a_way_is_asked_for_once(files, path):
    files.path = path
    files.area.COMMANDS["file_way"]("")
    assert files.held == {"lm.files.way": "", "lm.files.media": "video", "lm.files.path": path}


def test_a_folder_that_changes_while_kodi_answers_is_left_to_the_next_call(files):
    ask = files.call

    def slow(method, params):
        files.path = f"{FILMS}2020/"
        return ask(method, params)

    files.area.kodi.call = slow
    files.area.COMMANDS["file_way"]("")
    assert not files.held.get("lm.files.path") and files.builtins == ["Skin.TimerStop(lm_file_way)"]


def test_the_helper_knows_the_room_of_the_header(skin_out, files):
    from kodi_walk import Walk
    from test_page_header import number_of
    for file in ("MyVideoNav.xml", "MyMusicNav.xml"):
        walk = Walk(skin_out / "skin.lexmedia", file)
        rooms = {number_of(one, "width") for one in walk.root.iter("control") if one.findtext("font") == "lm_page_name" and one.findtext("label") == "$VAR[LM_FilesHeading]" and number_of(one, "left") > 88 and walk.holds(one.findtext("visible"))}
        assert len(rooms) == 1
        assert 0 <= rooms.pop() - files.area.WAY_WIDTH <= 16, "Kodi rounds the letters up to whole pixels, so a little room is left"
    from builder.areas.shared import FONTS
    from builder.tokens import tokens
    role, stretch = FONTS["lm_page_name"]
    _, (size, *_), _, _, drawn, *_ = next(one for one in tokens()["type"]["roles"] if one[0] == role)
    assert (size, drawn, stretch) == (files.area.WAY_SIZE, "Bold", 1)
    assert "Bold" in json.loads((skin_out / "script.lexmedia/resources/lib/lexmedia/widths.json").read_text())
