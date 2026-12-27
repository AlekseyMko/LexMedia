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

    def opened(rows, picture="", late=(), parent=False, reading=0, gap=0, old="0"):
        """`late`: the covers that Kodi has read only after a while. `reading`: for how many waits Kodi reads the tags under its progress window,
        `gap`: for how many more the list stays as it was, `old`: how many rows of the page before it has until then."""
        rows = [*([song("..")] if parent else []), *rows]
        page = {"Container.FolderPath": FOLDER, "Container.Art(thumb)": picture, "Container(51).NumItems": str(len(rows) - parent), "Container.TotalTime": "10:00"}
        waited = []

        def label(name):
            found = re.fullmatch(r"Container\(51\)\.ListItemAbsolute\((\d+)\)\.(.+)", name)
            if len(waited) < reading + gap and name == "Container(51).NumItems":
                return old
            text = rows[int(found[1])].get(found[2], "") if found else page.get(name, "")
            return "" if text in late and not waited else text

        def wait_for(ready):
            if ready():
                return True
            waited.append(True)
            return len(waited) >= reading + gap and ready()

        monkeypatch.setattr(area, "label", label)
        monkeypatch.setattr(area, "wait_for", wait_for)
        monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsVisible(progressdialog)" and len(waited) < reading)
        monkeypatch.setattr(area, "say", lambda: {"minutes": "{} min"})
        monkeypatch.setattr(area.music, "counted", lambda number, words, key: f"{number} tracks")
        monkeypatch.setattr(area.xbmcvfs, "exists", lambda file: False, raising=False)
        monkeypatch.setattr(area, "folder_covers", lambda places: {})
        monkeypatch.setattr(area, "covers_stamp", lambda: "")
        area.page()
        return SimpleNamespace(**{name: home.getProperty(f"lm.page.{name}") for name in ("cover", "covers", "facts")}, waits=len(waited))

    return opened


MIXED = [song("One", "First Album", cover="one.jpg", year="2002"), song("Two", "Second Album", cover="two.jpg", year="1987"), song("Three")]


@pytest.mark.parametrize("rows", [MIXED, album(3)], ids=["many albums", "one album"])
def test_the_head_shows_the_picture_of_the_folder_and_not_of_a_song(page, rows):
    assert page(rows, "folder.jpg").cover == "folder.jpg"


def test_a_folder_of_many_albums_without_a_picture_never_shows_the_cover_of_one_song_as_its_own(page):
    assert page(MIXED).cover == ""


def test_an_album_without_a_picture_shows_the_cover_of_its_first_song_even_when_kodi_reads_it_late(page):
    assert page(album(3)).cover == "song1.jpg"
    assert page(album(3), late=["song1.jpg"]).cover == "song1.jpg"
    assert page([*without(album(1), "Art(thumb)"), *album(3)[1:]]).cover == "song2.jpg"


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
    assert page(rows, "folder.jpg", parent=parent).covers == covers


def test_the_year_is_named_only_for_one_album(page):
    assert page(MIXED).facts == "3 tracks · 10 min"
    assert page(album(3)).facts == "1999 · 3 tracks · 10 min"
    assert page(without(album(3), "TrackNumber")).facts.startswith("1999")


@pytest.mark.parametrize("gap, old", [(0, "0"), (1, "0"), (0, "7")], ids=["empty", "the list comes after the window has closed", "rows of the page before"])
def test_a_folder_that_kodi_reads_for_long_has_its_facts_and_covers_in_the_end(page, gap, old):
    head = page(album(2) + album(2, "Second Album"), "folder.jpg", reading=3, gap=gap, old=old)
    assert head.waits >= 3 + gap
    assert (head.facts, head.covers, head.cover) == ("4 tracks · 10 min", "1", "folder.jpg")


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
