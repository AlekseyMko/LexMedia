"""The page of a music folder: its picture is the one of the grid, and its songs show covers unless they are one album with its numbers."""
import re
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area  # noqa: F401 - a fixture
from test_music_parent import includes

FOLDER = "/music/Station One/"


def song(title, album="", number="", cover="", year=""):
    return {"Title": title, "Label": title, "Album": album, "TrackNumber": number, "Art(thumb)": cover, "Year": year, "FileNameAndPath": f"{FOLDER}{title}.mp3"}


def album(count, name="First Album"):
    return [song(f"Song {n}", name, f"{n:02}", f"song{n}.jpg", "1999") for n in range(1, count + 1)]


def without(rows, field):
    return [{**row, field: ""} for row in rows]


@pytest.fixture
def page(music_area, monkeypatch):  # noqa: F811
    area, home = music_area

    def opened(rows, files=(), thumbs=("folder.jpg", "cover.jpg"), late=(), parent=False, path=FOLDER):
        """`late`: the covers that Kodi has read only after a while."""
        rows = [*([song("..")] if parent else []), *rows]
        page = {"Container.FolderPath": path, "Container(51).NumItems": str(len(rows) - parent), "Container.TotalTime": "10:00"}
        waited = []

        def label(name):
            found = re.fullmatch(r"Container\(51\)\.ListItemAbsolute\((\d+)\)\.(.+)", name)
            text = rows[int(found[1])].get(found[2], "") if found else page.get(name, "")
            return "" if text in late and not waited else text

        def wait_for(ready):
            if not ready():
                waited.append(True)
            return ready()

        monkeypatch.setattr(area, "label", label)
        monkeypatch.setattr(area, "wait_for", wait_for)
        monkeypatch.setattr(area, "say", lambda: {"minutes": "{} min"})
        monkeypatch.setattr(area.music, "counted", lambda number, words, key: f"{number} tracks")
        monkeypatch.setattr(area.kodi, "call", lambda method, params: {"value": list(thumbs)} if params == {"setting": "musiclibrary.musicthumbs"} else {})
        monkeypatch.setattr(area.xbmcvfs, "listdir", lambda folder: ([], list(files)), raising=False)
        area.page()
        return SimpleNamespace(**{name: home.getProperty(f"lm.page.{name}") for name in ("cover", "covers", "facts")})

    return opened


MIXED = [song("One", "First Album", cover="one.jpg", year="2002"), song("Two", "Second Album", cover="two.jpg", year="1987"), song("Three")]


@pytest.mark.parametrize("rows", [MIXED, album(3)], ids=["many albums", "one album"])
def test_the_head_shows_the_picture_of_the_folder_as_the_grid_does(page, rows):
    assert page(rows, ["folder.jpg", "One.mp3"]).cover == FOLDER + "folder.jpg"


@pytest.mark.parametrize("files, thumbs, picture", [
    (["Folder.JPG"], ("folder.jpg",), "Folder.JPG"),
    (["cover.jpg", "folder.jpg"], ("folder.jpg", "cover.jpg"), "folder.jpg"),
    (["folder.jpg", "front.png"], ("front.png", "folder.jpg"), "front.png"),
])
def test_the_picture_goes_by_the_names_in_kodis_setting(page, files, thumbs, picture):
    assert page(MIXED, files, thumbs=thumbs).cover == FOLDER + picture


def test_a_folder_of_many_albums_without_a_picture_shows_no_cover_of_a_song(page):
    assert page(MIXED, []).cover == ""


def test_an_album_without_a_picture_shows_the_cover_of_its_first_song_even_when_kodi_reads_it_late(page):
    assert page(album(3), []).cover == "song1.jpg"
    assert page(album(3), [], late=["song1.jpg"]).cover == "song1.jpg"
    assert page([*without(album(1), "Art(thumb)"), *album(3)[1:]], []).cover == "song2.jpg"


@pytest.mark.parametrize("rows, covers", [
    (album(3), ""),
    (MIXED, "1"),
    (album(2) + album(2, "Second Album"), "1"),
    (without(album(3), "TrackNumber"), "1"),
    ([*album(2), *without(album(3)[2:], "TrackNumber")], "1"),
    (without(album(3), "Album"), "1"),
], ids=["an album", "recordings", "two albums with numbers", "an album without numbers", "one song without a number", "no album named"])
@pytest.mark.parametrize("parent", [False, True])
def test_the_rows_show_numbers_only_for_one_album_that_has_them_all(page, rows, covers, parent):
    assert page(rows, ["folder.jpg"], parent=parent).covers == covers


@pytest.mark.parametrize("filters, rows, covers", [("albums=7", album(3), ""), ("albums=7", [*album(2), *without(album(3)[2:], "TrackNumber")], "1"), ("genres=7", MIXED, "")])
def test_an_album_of_the_library_goes_by_the_same_rule(page, filters, rows, covers):
    """Other lists of the library have covers anyway."""
    rows = [{**row, "DBID": str(at + 1)} for at, row in enumerate(rows)]
    assert page(rows, path=f"plugin://script.lexmedia/tagtracks?group=tracks&{filters}&title=First").covers == covers


def test_the_year_is_named_only_for_one_album(page):
    assert page(MIXED, []).facts == "3 tracks · 10 min"
    assert page(album(3), []).facts == "1999 · 3 tracks · 10 min"
    assert page(without(album(3), "TrackNumber"), []).facts.startswith("1999")


def holds(condition, facts):
    expressions = {found.get("name"): found.text for found in includes("music").findall("expression")}
    while "$EXP[" in condition:
        condition = re.sub(r"\$EXP\[(\w+)\]", lambda asked: f"[{expressions[asked[1]]}]", condition)
    condition = re.sub(r"[A-Z][A-Za-z]+(?:\(\w+\))?\.\w+(?:\((?:[^()]|\([^()]*\))*\))?", lambda asked: str(facts.get(asked[0], False)), condition)
    words = condition.replace("!", " not ").replace("+", " and ").replace("|", " or ").replace("[", "(").replace("]", ")")
    assert not re.sub(r"True|False|not|and|or|[() ]", "", words), words
    return eval(words)  # noqa: S307 - only the words checked above


NUMBER, COVERS = "Integer.IsGreater(ListItem.TrackNumber,0)", "String.IsEmpty(Window(home).Property(lm.page.covers))"
READY = "String.IsEqual(Container(51).FolderPath,Window(home).Property(lm.page.path))"


@pytest.mark.parametrize("facts, cover", [
    ({NUMBER: True, COVERS: True, READY: True}, False),
    ({NUMBER: True, COVERS: False, READY: True}, True),
    ({NUMBER: True, COVERS: False, READY: False}, False),
    ({NUMBER: False, COVERS: True, READY: False}, True),
], ids=["an album", "many albums", "the answer is that of the page before", "no number, nothing known yet"])
def test_a_row_has_either_its_number_or_its_cover(facts, cover):
    row = includes("music").find("include[@name='LM_MusicRow']/definition/control[visible='!ListItem.IsParentFolder']")
    kinds = {"cover": row.find("control[control]/control/texture[.='$VAR[LM_RowCover]']/../.."), "number": row.find("control/control[label='$VAR[LM_RowNumber]']/..")}
    assert {kind: holds(group.findtext("visible"), facts) for kind, group in kinds.items()} == {"cover": cover, "number": not cover}
