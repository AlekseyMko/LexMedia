"""Kodi 21 for Windows runs the helper on Python 3.8. CI runs these tests, and all others that do not need the build tools, on that version."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "kodi-skin/script"
sys.path.insert(0, str(SCRIPT / "resources/lib"))

from lexmedia import edit, library  # noqa: E402


def newer_than_3_8(tree):
    """The lines a reader can tell without running them; a merge of two names shows only when a test runs it."""
    for node in ast.walk(tree):
        merged = [node.left, node.right] if isinstance(node, ast.BinOp) else [node.value] if isinstance(node, ast.AugAssign) else []
        if merged and isinstance(node.op, ast.BitOr) and any(isinstance(side, (ast.Dict, ast.DictComp)) for side in merged):
            yield node.lineno
        if isinstance(node, ast.Attribute) and node.attr in ("removeprefix", "removesuffix"):
            yield node.lineno


def test_the_helper_merges_dictionaries_and_cuts_prefixes_the_old_way():
    found = [f"{file.name}:{line}" for file in sorted(SCRIPT.rglob("*.py")) for line in newer_than_3_8(ast.parse(file.read_text(encoding="utf-8")))]
    assert found == []


class Properties(dict):
    def getProperty(self, name):
        return self.get(name, "")

    def setProperty(self, name, value):
        self[name] = value

    def clearProperty(self, name):
        self.pop(name, None)


@pytest.fixture
def areas():
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_library, area_music, area_player, area_settings, filter_sheet
        yield SimpleNamespace(library=area_library, music=area_music, player=area_player, settings=area_settings, filters=filter_sheet)


def test_a_film_started_from_a_page_keeps_the_focus_of_the_page(areas, monkeypatch):
    kept = []
    monkeypatch.setattr(areas.library, "stack", lambda: [{"kind": "set", "id": 1}, {"kind": "movie", "id": 2}])
    monkeypatch.setattr(areas.library, "page_is_open", lambda: True)
    monkeypatch.setattr(areas.library, "focused", lambda: "860")
    monkeypatch.setattr(areas.library, "keep_pages", kept.append)
    areas.library.remember_focus()
    assert kept == ['[{"kind": "set", "id": 1}, {"kind": "movie", "id": 2, "focus": "860"}]']


def test_a_show_page_counts_only_the_episodes_of_the_chosen_folders(areas, monkeypatch):
    home, described = Properties(), []
    episodes = [{"season": season, "episode": number, "file": f"/shows/{season}-{number}.mkv", "playcount": number == 1, "resume": {}, "tvshowid": 7}
                for season in (1, 2) for number in (1, 2)]
    answers = {"VideoLibrary.GetSeasons": {"seasons": [{"season": season, "seasonid": season, "title": "", "episode": 9, "watchedepisodes": 9} for season in (1, 2, 3)]}}
    monkeypatch.setattr(areas.library.kodi, "home", lambda: home)
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: answers.get(method, {}))
    monkeypatch.setattr(areas.library.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(areas.library.library_folders, "load", lambda: {"shows": ["/shows/"]})
    monkeypatch.setattr(areas.library.library, "scoped_episodes", lambda *args, **more: episodes)
    monkeypatch.setattr(areas.library, "fetch", lambda *args: {"title": "Show", "episode": 9, "watchedepisodes": 9})
    monkeypatch.setattr(areas.library, "describe_title", lambda item, say, faces: described.append(item))
    monkeypatch.setattr(areas.library, "describe_similar", Mock())
    monkeypatch.setattr(areas.library, "describe_streams", Mock())
    monkeypatch.setattr(areas.library, "skin_string", lambda name: "")
    areas.library.describe_show({"kind": "tvshow", "id": 7}, areas.library.titles.texts("en"), None)
    assert (described[0]["episode"], described[0]["watchedepisodes"]) == (4, 2)
    assert home["lm.season.0.state"] == "10" and "lm.season.2.id" not in home


def test_a_collection_is_asked_for_by_its_number(areas, monkeypatch):
    asked = []
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: asked.append(params) or {"setdetails": {"title": "Set"}})
    assert areas.library.set_details(4) == {"title": "Set"}
    monkeypatch.setattr(areas.library, "fetch", lambda method, params, *more: asked.append(params))
    areas.library.describe_set({"kind": "set", "id": 5}, {}, None)
    assert [params["setid"] for params in asked] == [4, 5]
    assert "setid" not in areas.library.SET_QUESTION


def test_playlist_rows_carry_their_stamp(areas, monkeypatch):
    rows = []
    monkeypatch.setattr(areas.library.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(areas.library.kodi, "home", Properties)
    monkeypatch.setattr(areas.library, "playlist_items", lambda path, music: [{"title": "Film", "file": "/film.mkv"}])
    monkeypatch.setattr(areas.library, "put_rows", lambda name, found, limit: rows.extend(found))
    stamp, count = areas.library.playlist_read_rows()
    assert count == 1 and rows[0]["name"] == "Film" and rows[0]["stamp"] == stamp


def test_replaced_covers_keep_the_record_of_the_others(areas, monkeypatch):
    kept = []
    monkeypatch.setattr(areas.music, "local_music_access", lambda: SimpleNamespace(allowed=lambda file: True, verify=lambda: True))
    monkeypatch.setattr(areas.music.music, "file_stamp", lambda file, access: 5)
    monkeypatch.setattr(areas.music, "read_json", lambda name: {"/a.jpg": 1})
    monkeypatch.setattr(areas.music, "write_json", lambda name, value: kept.append(value))
    assert not areas.music.drop_replaced_textures(["/b.jpg"])
    assert kept == [{"/a.jpg": 1, "/b.jpg": 5}]


def test_an_artist_leads_to_the_albums_of_the_same_choice(areas, monkeypatch):
    cards = []
    song = {"file": "/a.mp3", "artist": ["A"], "artistid": [3], "genre": ["Jazz"], "genreid": [2]}
    monkeypatch.setattr(areas.music, "label", lambda name: "")
    monkeypatch.setattr(areas.music, "say", lambda: areas.music.music.texts("en"))
    monkeypatch.setattr(areas.music, "tagged_songs", lambda options: [song])
    monkeypatch.setattr(areas.music, "album_card", lambda tile, *more: cards.append(tile))
    monkeypatch.setattr(areas.music.wrap, "faces", lambda: {"Regular": None})
    areas.music.tagged_grid({"group": "artists", "genres": "2"})
    assert areas.music.tag_music.options(cards[0]["path"]) == {"group": "albums", "genres": "2", "artists": "3", "title": "A"}


def test_only_songs_of_the_library_are_listed_with_their_number(areas, monkeypatch):
    monkeypatch.setattr(areas.music, "label", lambda name: "x")
    monkeypatch.setattr(areas.music, "audio_rows", lambda: [("0", "/a.mp3", 9), ("1", "/b.mp3", None)])
    assert [(song["file"], song.get("songid")) for song in areas.music.listed_songs()] == [("/a.mp3", 9), ("/b.mp3", None)]


def test_a_station_folder_is_added_to_the_others(areas, monkeypatch):
    kept = []
    monkeypatch.setattr(areas.music, "say", lambda: areas.music.music.texts("en"))
    monkeypatch.setattr(areas.music, "station_overrides", lambda: {"One": "/one/", "Two": "/two/"})
    monkeypatch.setattr(areas.music, "browse", lambda title, current: "/new/")
    monkeypatch.setattr(areas.music, "write_json", lambda name, value: kept.append(value))
    monkeypatch.setattr(areas.music, "reopen_station", Mock())
    areas.music.choose_station_folder("Two")
    assert kept == [{"One": "/one/", "Two": "/new/"}]


@pytest.mark.parametrize("kind, allowed", [("folder", True), ("folder", False), ("tagged", False)])
def test_the_item_menu_queues_songs_with_their_tags(areas, monkeypatch, kind, allowed):
    song = {"file": "/music/a.mp3", "title": "Song", "artist": ["A", "B"], "thumbnail": "t"}
    home = Properties({"lm.menu.kind": kind, "lm.menu.file": "/music/"})
    monkeypatch.setattr(areas.music.kodi, "home", lambda: home)
    monkeypatch.setattr(areas.music, "local_music_access", lambda: SimpleNamespace(allowed=lambda file: allowed, active=lambda: True))
    monkeypatch.setattr(areas.music.music, "folder_songs", lambda folder, access: ["/music/a.mp3"])
    monkeypatch.setattr(areas.music, "tagged_songs", lambda options: [song])
    monkeypatch.setitem(sys.modules, "mutagen", SimpleNamespace(File=lambda file, easy: {"title": ["Song"], "artist": ["A, B"]}, MutagenError=ValueError))
    queued, = areas.music.menu_songs()
    assert (queued["file"], queued["title"], queued["artist"]) == ("/music/a.mp3", "Song", "A, B")
    assert queued["cover"]


def test_a_track_of_the_player_panel_is_set_for_the_playing_video(areas, monkeypatch):
    call = Mock()
    monkeypatch.setattr(areas.player.kodi, "call", call)
    monkeypatch.setattr(areas.player.kodi, "home", Properties)
    monkeypatch.setattr(areas.player, "xbmc_player", lambda: 1)
    areas.player.choose("audio:2")
    call.assert_called_once_with("Player.SetAudioStream", {"playerid": 1, "stream": 2})


def test_one_colour_of_the_custom_theme_changes_alone(areas, monkeypatch):
    six = dict.fromkeys(areas.settings.palette.SIX, "FF101010")
    apply = Mock()
    monkeypatch.setattr(areas.settings, "saved_six", lambda: six)
    monkeypatch.setattr(areas.settings, "apply_custom", apply)
    areas.settings.custom_colour("text", "FFABCDEF")
    assert apply.call_args.args[0] == {**six, "text": "FFABCDEF"}


def test_the_filter_panel_offers_values_and_the_pages_without_values(areas, monkeypatch):
    monkeypatch.setattr(areas.filters.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(areas.filters.library_folders, "load", lambda: {})
    monkeypatch.setattr(areas.filters.library, "items", lambda *args: [{"genre": ["Drama"]}])
    sheet = areas.filters.Sheet()
    sheet.start("movies", {})
    assert sheet.offered["genre"] == ["Drama"] and sheet.offered["title"] == ["title"]


def test_the_editor_has_its_words_and_those_of_the_artwork():
    assert edit.TEXT["en"].items() <= edit.texts("en").items()
    assert edit.artwork.TEXT["en"].items() <= edit.texts("en").items()


@pytest.mark.parametrize("value, rule", [("7", ("inthelast", "7 days")), ("!30", ("notinthelast", "30 days"))])
def test_a_date_filter_counts_days_both_ways(value, rule):
    made = library.date_rule("dateadded", value)
    assert (made["operator"], made["value"][0]) == rule
