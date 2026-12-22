import os
import re
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import music  # noqa: E402

EN, RU = music.texts("en"), music.texts("ru")


def access(roots):
    return music.LocalAccess(roots, lambda: True)


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "Music"
    for path in ("Jazz/a.mp3", "Liked Music/b.m4a", "Liked Music/c.mp3", "Radio/Groove Salad/d.mp3", "Radio/folder.jpg", "Album (2001)/01.mp3",
                 "Album (2001)/folder.jpg", "Box/CD1/1.mp3", "Box/CD2/2.mp3", "Box/Covers/front.jpg", "Empty/readme.txt", ".stfolder/x.mp3", "loose.mp3"):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"")
    return root


def test_folders_and_recordings_are_sorted_by_name_with_loose_music_accessible(library):
    tiles = music.root_tiles(EN, root=str(library), access=access(str(library)))
    assert [tile["label"] for tile in tiles] == ["Album (2001)", "Box", "Jazz", "Liked Music", "Music", "Recording: Groove Salad"]


def test_a_folder_of_tracks_is_kodis_own_listing_and_a_folder_of_folders_a_grid(library):
    tiles = {tile["label"]: tile for tile in music.root_tiles(EN, root=str(library), access=access(str(library)))}
    assert tiles["Jazz"]["path"] == f"{library}/Jazz/"
    assert tiles["Box"]["path"].startswith(music.ALBUMS + "?path=")
    assert tiles["Box"]["subtitle"] == "2 folders"
    assert tiles["Liked Music"]["subtitle"] == "2 songs"


class Tagged:
    """Every track has a picture inside and the same artist."""
    artist = staticmethod(lambda files: "Frank Sinatra")
    picture = staticmethod(lambda files: music.embedded(files[0]))


def test_cover_is_the_folders_picture_else_the_one_in_a_track(library):
    tiles = {tile["label"]: tile for tile in music.root_tiles(EN, Tagged, root=str(library), access=access(str(library)))}
    assert tiles["Album (2001)"]["cover"] == f"{library}/Album (2001)/folder.jpg"
    assert tiles["Jazz"]["cover"].startswith("image://music@%2F") and tiles["Jazz"]["cover"].endswith("a.mp3/")
    assert tiles["Box"]["cover"].endswith("CD1%2F1.mp3/")
    assert {tile["label"]: tile for tile in music.root_tiles(EN, root=str(library), access=access(str(library)))}["Jazz"]["cover"] == ""


def test_an_album_names_its_artist_and_a_collection_counts_its_tracks(library):
    class Mixed(Tagged):
        artist = staticmethod(lambda files: "" if len(files) > 1 else "Frank Sinatra")

    tiles = {tile["label"]: tile for tile in music.root_tiles(EN, Mixed, root=str(library), access=access(str(library)))}
    assert tiles["Album (2001)"]["subtitle"] == "Frank Sinatra"
    assert tiles["Liked Music"]["subtitle"] == "2 songs"


def test_artist_and_picture_of_an_album_come_from_a_few_tracks():
    read = {"1": ("A", False), "2": ("A", True), "3": ("A", True)}.get
    assert music.album(["1", "2", "3"], read) == ("A", music.embedded("2"))
    assert music.album(["1"], read) == ("A", "")
    assert music.album(["1", "2"], {"1": ("A", False), "2": ("B", False)}.get) == ("", "")


def test_sort_by_date_and_both_ways():
    tiles = [{"label": "b", "added": 3}, {"label": "a", "added": 1}, {"label": "c", "added": 2}]
    assert [tile["label"] for tile in music.arranged(tiles, "name", False)] == ["b", "a", "c"]
    assert [tile["label"] for tile in music.arranged(tiles, "date", True)] == ["b", "c", "a"]
    assert music.sort_of("") == ("name", False)
    assert music.sort_of("date,desc") == ("date", True)
    assert music.sort_of("size,asc") == ("name", False)


@pytest.mark.parametrize("number, words", [(1, "1 песня"), (2, "2 песни"), (5, "5 песен"), (11, "11 песен"), (21, "21 песня"), (112, "112 песен"), (266, "266 песен")])
def test_russian_counts(number, words):
    assert music.counted(number, RU, "tracks") == words


def test_facts_count_songs_and_show_the_duration():
    assert music.facts("", 266, "18:36:48", RU) == "266 песен · 18 ч 37 мин"
    assert music.facts("2001", 9, "36:51", RU) == "2001 · 9 песен · 37 мин"
    assert music.facts("0", 1, "", EN) == "1 song"
    assert music.facts("", 1, "", music.texts("de")) == "1 Lied"
    assert music.facts("", 12, "", music.texts("de")) == "12 Lieder"
    assert music.facts("", 0, "", EN) == ""


def test_a_stations_songs_folder_is_found_by_its_name_or_chosen(tmp_path):
    root = "/fixtures/Music/Radio/"
    assert music.songs_folder("RP Rock", {}, root) == "/fixtures/Music/Radio/RP Rock/"
    assert music.songs_folder("RP Rock", {"RP Rock": "/x/y"}, root) == "/x/y/"
    assert music.station_of("/x/y/", {"RP Rock": "/x/y/"}, root) == "RP Rock"
    assert music.station_of("/fixtures/Music/Radio/RP Rock/", {}, root) == "RP Rock"
    assert music.station_of("/fixtures/Music/Jazz/", {}, root) == ""
    assert music.station_of(music.station_page("Boot & Liquor", {}, "/nowhere/"), {}, "/nowhere/") == "Boot & Liquor"


def test_the_stations_folder_is_looked_for_in_both_places_the_recorder_cuts_into(tmp_path):
    music_radio, cuts = tmp_path / "Music/Radio", tmp_path / "Radio"
    (music_radio / "Groove Salad").mkdir(parents=True)
    (music_radio / "Groove Salad/d.mp3").write_bytes(b"")
    (cuts / "BAGeL Radio").mkdir(parents=True)
    (cuts / "BAGeL Radio/x.m4a").write_bytes(b"")
    (cuts / "Drone Zone").mkdir(parents=True)
    roots = (f"{music_radio}/", f"{cuts}/")
    assert music.station_page("Groove Salad", {}, roots, access(roots)) == f"{music_radio}/Groove Salad/"
    assert music.station_page("BAGeL Radio", {}, roots, access(roots)) == f"{cuts}/BAGeL Radio/"
    assert music.station_page("Drone Zone", {}, roots, access(roots)).startswith(music.STATION)
    assert music.station_page("Nothing", {}, roots, access(roots)).startswith(music.STATION)
    assert music.station_page("Groove Salad", {"Groove Salad": str(cuts / "BAGeL Radio")}, roots, access(roots)) == f"{cuts}/BAGeL Radio/"
    assert music.roots_of("", (str(music_radio.parent),)) == (f"{music_radio}/",)
    assert music.roots_of("/a/b") == ("/a/b/",)


def test_a_station_page_is_the_real_songs_folder(tmp_path):
    cuts = tmp_path / "Radio"
    (cuts / "BAGeL Radio").mkdir(parents=True)
    (cuts / "BAGeL Radio/x.m4a").write_bytes(b"")
    page = music.station_page("BAGeL Radio", {}, (f"{cuts}/",), access(str(cuts)))
    assert page == f"{cuts}/BAGeL Radio/"
    assert music.station_of(page, {}, (f"{cuts}/",)) == "BAGeL Radio"


def test_a_replaced_picture_is_the_one_whose_time_changed():
    known = {"/a/folder.jpg": 1.0, "/b/folder.jpg": 2.0}
    stamps = {"/a/folder.jpg": 5.0, "/b/folder.jpg": 2.0, "/c/folder.jpg": 9.0}
    assert music.changed_covers(known, list(stamps), stamps.get) == ["/a/folder.jpg"]


def test_a_stations_sheet_offers_automatic_only_with_a_chosen_folder():
    assert [row["choice"] for row in music.sheet("station", EN, station="RP Rock")[1]] == ["station:folder"]
    title, rows = music.sheet("station", EN, station="RP Rock", override=True)
    assert title == "RP Rock" and [row["choice"] for row in rows] == ["station:folder", "station:auto"]


def test_shuffle_of_everything_leaves_the_radio_out_and_takes_a_song_once(library):
    (library / "Jazz/B.mp3").write_bytes(b"")
    songs = music.own_songs(str(library), access(str(library)))
    assert not [song for song in songs if "/Radio/" in song]
    assert len([song for song in songs if Path(song).stem.lower() == "b"]) == 1


def test_list_address_cannot_lead_out_of_the_music(library):
    allowed = access(str(library)).allowed
    assert allowed(f"{library}/Box")
    assert not allowed(f"{library}/../x")
    assert not allowed("/etc")


def test_sheets_mark_what_is_chosen():
    title, rows = music.sheet("sort", EN, sort="date,desc")
    assert title == "Sort by"
    assert [row["choice"] for row in rows if row["chosen"]] == ["way:desc", "sort:date"]
    assert [row["label"] for row in music.sheet("library", RU)[1] if row["chosen"]] == ["Музыка"]
    assert [row["label"] for row in music.sheet("library", RU)[1]] == ["Мультфильмы", "Фильмы", "Музыка", "Радио", "Сериалы"]
    assert [row["label"] for row in music.sheet("library", EN, current="radio")[1] if row["chosen"]] == ["Radio"]
    assert [row["label"] for row in music.sheet("library", EN, hidden=lambda flag: flag in ("hide_movies", "hide_cartoons"))[1]] == ["Music", "Radio", "TV shows"]
    assert [row["choice"] for row in music.sheet("now", EN, station="X")[1]] == ["page", "open:sleep"]
    assert music.sheet("now", EN)[1][0]["choice"] == "folder"


def test_music_more_offers_refresh_then_localized_manage_libraries():
    _, rows = music.sheet("more", RU, manage="Управление библиотеками")
    assert [row["label"] for row in rows] == ["Обновить", "Управление библиотеками"]
    assert [row["choice"] for row in rows] == ["refresh", "run:NotifyAll(script.lexmedia,manage_libraries)"]


def test_every_text_exists_in_both_languages():
    assert music.TEXT["en"].keys() == music.TEXT["ru"].keys()


def test_backdrop_is_small_and_translucent():
    image_module = pytest.importorskip("PIL.Image")
    import io
    raw = io.BytesIO()
    image_module.new("RGB", (640, 360), (200, 30, 30)).save(raw, "PNG")
    made = image_module.open(io.BytesIO(music.blurred(raw.getvalue())))
    assert made.size == (512, 288)
    assert made.getpixel((256, 144))[3] == 56


def test_files_of_the_script_name_their_encoding():
    """Kodi 22 from the flatpak runs Python with ASCII as the default."""
    import re
    lost = [f"{file.name}: {call}" for file in sorted((LIB / "lexmedia").glob("*.py"))
            for call in re.findall(r"\.(?:read_text|write_text)\((?:[^()]|\([^()]*\))*\)", file.read_text()) if "encoding=" not in call]
    assert [name for name in lost if name.startswith(("area_music", "music", "wrap"))] == []


def test_the_station_head_has_no_record_button_and_the_logo_is_fitted(skin_built):
    built = skin_built
    everything = "".join(path.read_text() for path in (built / "uhd").glob("*.xml"))
    assert "music_hours" not in everything and "lm.page.hours" not in everything and "Record.png" not in everything
    assert 'id="5391"' in (built / "uhd/MyMusicNav.xml").read_text()
    fitted = re.findall(r'<aspectratio scalediffuse="false">keep</aspectratio>\s*<texture[^>]*>\$VAR\[LM_NowCover\]', (built / "uhd/MyPlaylist.xml").read_text())
    assert len(fitted) >= 2
