"""The lists of the whole music library: Kodi sorts and cuts them, so a page does not read every song."""
import json

import pytest

from fake_kodi_library import FakeKodi
from test_kodi_skin_queue_edits import Row, music_area

class NumberedRow(Row):
    number = ""

    def getMusicInfoTag(self):
        tags = super().getMusicInfoTag()
        tags.setDbId = lambda number, kind: setattr(self, "number", str(number))
        return tags


SOURCES = ("/music/", "/audiobooks/", "/lectures/")
SERVER = "http://server/Audio/{0:04}/stream.mp3?static=true"


def songs(count, places=(SERVER,), **more):
    """Two songs an album, two albums an artist, the last title first."""
    return [{"songid": n + 1, "file": places[n % len(places)].format(n), "title": f"Song {count - n:04}", "artist": [f"Artist {n // 4:04}"], "artistid": [n // 4 + 1],
             "album": f"Album {n // 2:04}", "albumid": n // 2 + 1, "genre": [f"Genre {n % 3}"], "genreid": [n % 3 + 1], "duration": 10, "thumbnail": f"song{n + 1}.jpg",
             "cover": f"album{n // 2 + 1}.jpg", "dateadded": f"2026-01-01 10:00:{n % 60:02}", **more} for n in range(count)]


@pytest.fixture
def lists(music_area, monkeypatch):
    """Opens a list over a library; pages of 8."""
    area, player = music_area
    shown, chosen = {}, {}
    monkeypatch.setattr(area, "library_folders", type("Folders", (), {"selected": staticmethod(lambda name: chosen.get(name, ()))}))
    monkeypatch.setattr(area.tag_music, "PAGE", 8)
    monkeypatch.setattr(area, "label", lambda name: shown.get(name, ""))
    monkeypatch.setattr(area.xbmcgui, "ListItem", NumberedRow, raising=False)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda face, text, *rest: ([text], 0), raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back", "music": "Music"})
    monkeypatch.setattr(area.music, "counted", lambda number, words, key: f"{number} tracks")

    class Lists:
        def __init__(self):
            self.area, self.player, self.shown = area, player, shown

        def library(self, songs, music=(), **more):
            chosen["music"] = music
            self.kodi = FakeKodi(songs=songs, sources=SOURCES, **more)
            monkeypatch.setattr(area.kodi, "call", self.kodi.call)
            monkeypatch.setattr(area.kodi, "call_each", self.kodi.call_each, raising=False)
            return self

        def order(self, order):
            shown["Skin.String(music_sort)"] = order
            return self

        def opened(self, group, page=1, **filters):
            options = {"group": group, **filters}
            shown["Container.FolderPath"] = area.tag_music.address(**options)
            area.tell(music_pages=json.dumps({area.tag_music.list_key(options): page}))
            self.kodi.asked.clear()
            return (area.tagged_tracks if group == "tracks" else area.tagged_grid)(options)

        def rows(self, group, **filters):
            """The rows of all pages without "Load more" and "Back"."""
            found, page = [], 1
            while True:
                opened = self.opened(group, page, **filters)
                found += [row for _, row, _ in opened if "more" not in row.properties]
                if opened[-1][1].label != "Load more":
                    return found
                page += 1

        def names(self, group, **filters):
            return [row.label for row in self.rows(group, **filters)]

        def answered(self):
            """How many songs Kodi handed over for the last list."""
            rows = 0
            for method, params in self.kodi.asked[:]:
                if method == "AudioLibrary.GetSongs":
                    rows += len(FakeKodi.call(self.kodi, method, params)["songs"])
            return rows

    return Lists()


@pytest.mark.parametrize("group, count", [("artists", 100), ("albums", 200), ("tracks", 400)])
def test_a_page_of_a_large_library_does_not_read_every_song(lists, group, count):
    lists.library(songs(400), artist_pictures={n: f"artist{n}.jpg" for n in range(1, 101)})
    rows = lists.opened(group)
    assert len(rows) == 9 and rows[-1][1].label == "Load more"
    assert lists.answered() <= 9
    assert not [method for method, _ in lists.kodi.asked if method == "AudioLibrary.GetSongDetails"]
    names = lists.names(group)
    assert len(names) == len(set(names)) == count and names == sorted(names)


@pytest.mark.parametrize("group, order, chosen", [("genres", "name,asc", ("/music/",)), ("artists", "date,desc", ())])
def test_a_list_that_needs_every_song_reads_only_what_its_cards_show(lists, group, order, chosen):
    lists.library(songs(400), chosen).order(order).opened(group)
    asked = [params["properties"] for method, params in lists.kodi.asked if method == "AudioLibrary.GetSongs" and params["properties"]]
    assert asked and not any({"file", "title", "track", "duration", "thumbnail"} & set(properties) for properties in asked)


@pytest.mark.parametrize("order", ["name,desc", "date,asc", "date,desc"])
@pytest.mark.parametrize("group", ["artists", "albums", "tracks", "genres"])
def test_the_pages_follow_the_chosen_order(lists, group, order):
    library = songs(40)
    names = lists.library(library).order(order).names(group)
    key = {"artists": lambda song: song["artist"][0], "albums": lambda song: song["album"], "tracks": lambda song: song["title"], "genres": lambda song: song["genre"][0]}[group]
    newest = {}
    for song in library:
        newest[key(song)] = max(newest.get(key(song), ""), song["dateadded"])
    assert sorted(names) == sorted(newest)
    ranks = names if order.startswith("name") else [newest[name] for name in names]
    assert ranks == sorted(ranks, reverse=order.endswith("desc"))


def test_genres_ask_for_a_song_or_two_of_each(lists):
    lists.library(songs(400)).opened("genres")
    assert lists.answered() <= 6 and [row.art["thumb"] for row in lists.rows("genres")] == ["song358.jpg", "song359.jpg", "song360.jpg"]


def test_a_track_row_has_its_own_picture_its_number_and_the_size_of_the_list(lists):
    rows = lists.library(songs(20)).opened("tracks", 2)
    assert rows[0][1].label == "Back" and rows[1][1].label == "Song 0009"
    assert rows[1][1].art["thumb"] == "song12.jpg" and rows[1][1].properties["total"] == "20"
    assert "seconds" not in rows[1][1].properties, "the length of the whole library needs every song"
    assert lists.library(songs(8)).opened("tracks")[0][1].properties["seconds"] == "80", "all songs are on the page"


@pytest.mark.parametrize("filters, facts", [({}, "20 tracks"), ({"genres": "1"}, "7 tracks · 1 minutes")])
def test_the_head_never_gives_the_length_of_one_page_for_the_whole_list(lists, monkeypatch, filters, facts):
    area = lists.area
    monkeypatch.setattr(area, "wait_for", lambda ready: ready())
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back", "minutes": "{} minutes", "hours": "{} h {} min"})
    first = lists.library(songs(20)).opened("tracks", **filters)[0][1]
    row = "Container(51).ListItemAbsolute(0)."
    lists.shown.update({"Container(51).NumItems": "9", "Container.TotalTime": "1:20", **{f"{row}Property({name})": value for name, value in first.properties.items()}})
    area.page()
    assert lists.player.getProperty("lm.page.facts") == facts


def test_an_artist_has_no_number_of_tracks_and_an_album_names_its_artist(lists):
    lists.library(songs(20))
    assert {row.properties["subtitle"] for row in lists.rows("artists")} == {""}
    assert {row.properties["subtitle"] for row in lists.rows("artists", genres="1")} == {""}
    assert [row.properties["subtitle"] for row in lists.rows("albums")][:3] == ["Artist 0000", "Artist 0000", "Artist 0001"]
    assert [row.properties["subtitle"] for row in lists.rows("genres")] == ["7 tracks", "7 tracks", "6 tracks"]


PLACES = ("/music/{:04}.mp3", "/audiobooks/{:04}.mp3", "/lectures/{:04}.mp3", SERVER)


@pytest.mark.parametrize("group", ["artists", "albums", "tracks", "genres"])
@pytest.mark.parametrize("chosen", [(), ("/music/",), ("/music/", "/audiobooks/"), ("/audiobooks/chosen/",)])
def test_only_the_chosen_sources_and_the_media_server_are_listed(lists, group, chosen):
    """Each song has an artist, an album and a genre of its own, so every card belongs to one source."""
    library = [{**song, "artist": [f"Artist {n:04}"], "artistid": [n + 1], "album": f"Album {n:04}", "albumid": n + 1, "genre": [f"Genre {n:04}"], "genreid": [n + 1]}
               for n, song in enumerate(songs(36, (*PLACES, "/audiobooks/chosen/{:04}.mp3")))]
    wanted = {"artists": lambda song: song["artist"][0], "albums": lambda song: song["album"], "genres": lambda song: song["genre"][0], "tracks": lambda song: song["title"]}[group]
    lists.library(library, chosen)
    left_out = [source for source in SOURCES if chosen and not any(root.startswith(source) and root == source for root in chosen)]
    kept = [song for song in library if not song["file"].startswith(tuple(left_out)) or chosen and song["file"].startswith(chosen)]
    assert 0 < len(kept) and sorted(lists.names(group)) == sorted(map(wanted, kept))


def test_an_artist_with_songs_in_two_sources_left_out_is_not_listed(lists):
    library = songs(8, ("/audiobooks/{:04}.mp3", "/lectures/{:04}.mp3")) + [{**song, "songid": 100 + song["songid"], "artistid": [50], "artist": ["Kept"], "albumid": 50, "album": "Kept"}
                                                                          for song in songs(1, ("/music/{:04}.mp3",))]
    lists.library(library, ("/music/",))
    assert lists.names("artists") == lists.names("albums") == ["Kept"]


@pytest.mark.parametrize("group", ["artists", "albums", "tracks", "genres"])
def test_songs_in_hidden_folders_stay_out(lists, group):
    library = songs(8, ("/music/{:04}.mp3",)) + [{**song, "songid": 100, "artistid": [100], "artist": ["Hidden"], "albumid": 100, "album": "Hidden", "title": "Hidden", "genreid": [100], "genre": ["Hidden"]}
                                               for song in songs(1, ("/music/.trash/{:04}.mp3",))]
    assert "Hidden" not in lists.library(library).names(group)


def test_a_music_folder_inside_a_hidden_one_shows_its_songs(lists):
    lists.library(songs(8, ("/music/.own/{:04}.mp3",)), ("/music/.own/",))
    assert lists.names("tracks") == [f"Song {n:04}" for n in range(1, 9)]


@pytest.mark.parametrize("role", ["Artist", "Composer"])
def test_only_artists_with_songs_are_listed_whatever_the_library_calls_their_role(lists, role):
    lists.library(songs(8), credited=[(90, "Only on the cover", 1)], role=role)
    assert lists.names("artists") == ["Artist 0000", "Artist 0001"]


@pytest.mark.parametrize("order", ["name,asc", "date,asc"])
def test_an_artist_without_a_picture_takes_the_cover_of_an_album_and_then_that_of_a_song(lists, order):
    library = songs(16)
    for song in library[8:12]:
        song["cover"] = ""
    library.append({**library[0], "songid": 90, "file": SERVER.format(90), "artist": ["Guest"], "artistid": [90]})
    lists.library(library, artist_pictures={1: "own.jpg"}).order(order)
    pictures = {row.label: row.art["thumb"] for row in lists.rows("artists")}
    assert pictures == {"Artist 0000": "own.jpg", "Artist 0001": "album3.jpg", "Artist 0002": "song9.jpg", "Artist 0003": "album7.jpg", "Guest": "album1.jpg"}


def test_an_album_without_a_cover_takes_the_picture_of_any_of_its_songs(lists):
    library = songs(8)
    library[2]["cover"] = library[3]["cover"] = library[2]["thumbnail"] = ""
    lists.library(library)
    assert [row.art["thumb"] for row in lists.rows("albums")] == ["album1.jpg", "song4.jpg", "album3.jpg", "album4.jpg"]


@pytest.mark.parametrize("cover, pictures, shown", [
    ("album.jpg", ["1.jpg", "2.jpg", "3.jpg", "4.jpg"], "album.jpg"), ("", ["1.jpg", "2.jpg", "3.jpg", "4.jpg"], "1.jpg"),
    ("", ["", "2.jpg", "", "4.jpg"], "2.jpg"), ("", ["", "", "3.jpg", "4.jpg"], "3.jpg"), ("", ["", "", "", ""], "")])
def test_an_album_has_the_same_picture_on_its_cards_and_on_its_page(lists, monkeypatch, cover, pictures, shown):
    """The songs stand on the page by their track and in the folder by their file, both in another order than in the library. The last ones, which are
    alone on the first page and by an artist of their own, have a picture of their own."""
    area = lists.area
    pictures = [*pictures, *["last.jpg" if any(pictures) else ""] * 8]
    monkeypatch.setattr(area, "wait_for", lambda ready: ready())
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: False)
    monkeypatch.setattr(area, "say", lambda: area.music.texts("en"))
    artists = [{"artistid": [1], "artist": ["Band"]}, {"artistid": [2], "artist": ["Guest"]}]
    lists.library([{**song, **artists[n > 3], "album": "Album", "albumid": 1, "cover": cover, "thumbnail": picture, "track": 12 - n, "file": f"/music/{99 - n}.mp3"}
                   for n, (song, picture) in enumerate(zip(songs(12), pictures))])
    found = {"albums": lists.opened("albums")[0][1].art["thumb"], "home": area.newest(1)[0]["thumb"],
             **{f"artist {number}": lists.opened("albums", artists=number)[1][1].art["thumb"] for number in "12"}}
    for page in (1, 2):
        rows = lists.opened("tracks", page, albums="1")
        lists.shown["Container(51).NumItems"] = str(len(rows))
        for at, (_, item, _) in enumerate(rows):
            row = f"Container(51).ListItemAbsolute({at})."
            lists.shown.update({f"{row}Art(thumb)": item.art.get("thumb", ""), **{f"{row}Property({name})": item.properties.get(name, "") for name in ("back", "cover", "total")}})
        area.page()
        found[f"page {page}"] = lists.player.getProperty("lm.page.cover")
    assert found == dict.fromkeys(found, shown)


@pytest.mark.parametrize("options, blank", [({"group": "albums"}, 8), ({"group": "albums", "genres": "1"}, 8), ({"group": "tracks", "albums": "1"}, 1)])
def test_only_albums_without_a_cover_cost_a_question_each(lists, options, blank):
    library = songs(400)
    asked = []
    for cover in ("cover.jpg", ""):
        lists.library([{**song, "cover": cover} for song in library]).opened(**options)
        asked.append(len(lists.kodi.asked))
    assert asked[1] - asked[0] == blank


def test_a_genre_whose_newest_songs_have_no_picture_takes_that_of_another(lists):
    library = songs(30)
    for song in library[6:]:
        song["thumbnail"] = song["cover"] = ""
    lists.library(library)
    assert all(row.art["thumb"] for row in lists.rows("genres"))


def test_an_artist_card_never_shows_a_cover_from_a_source_left_out(lists):
    library = [{**song, "artist": ["Both"], "artistid": [7]} for song in songs(4, ("/audiobooks/{:04}.mp3", "/audiobooks/{:04}.mp3", "/music/{:04}.mp3", "/music/{:04}.mp3"))]
    lists.library(library, ("/music/", "/lectures/"))
    assert [row.art["thumb"] for row in lists.rows("artists")] == ["album2.jpg"]


def test_songs_without_an_artist_tag_make_no_artist(lists):
    untagged = {**songs(1)[0], "songid": 90, "title": "Untagged", "artistid": [1], "artist": [""], "file": SERVER.format(90)}
    lists.library([{**song, "artistid": [song["artistid"][0] + 1]} for song in songs(8)] + [untagged])
    assert lists.names("artists") == ["Artist 0000", "Artist 0001"] and "Untagged" in lists.names("tracks")


def test_a_composer_in_scope_who_performs_only_in_a_source_left_out_is_not_listed(lists):
    library = songs(4, ("/music/{:04}.mp3",)) + [{**songs(1)[0], "songid": 90, "artist": ["Elsewhere"], "artistid": [90], "file": "/audiobooks/90.mp3"}]
    lists.library(library, ("/music/", "/lectures/"), composed=[(1, 90, "Elsewhere")])
    assert lists.names("artists") == ["Artist 0000"]


def test_a_chosen_folder_with_an_underscore_does_not_bring_its_neighbour(lists):
    """Kodi compares the start of a path with LIKE, in which "_" stands for any character."""
    library = songs(4, ("/audiobooks/my_own/{:04}.mp3", "/audiobooks/my-own/{:04}.mp3"))
    lists.library(library, ("/audiobooks/my_own/",))
    assert sorted(lists.names("tracks")) == ["Song 0002", "Song 0004"]


def test_numbers_in_names_are_ordered_by_their_value(lists):
    lists.library([{**song, "title": f"Part {n}"} for n, song in enumerate(songs(12), 1)])
    assert lists.names("tracks") == [f"Part {n}" for n in range(1, 13)]


def test_a_question_that_fails_leaves_the_list_to_the_songs(lists, monkeypatch):
    lists.library(songs(20))
    whole = lists.kodi.call
    monkeypatch.setattr(lists.area.kodi, "call", lambda method, params: {} if method == "AudioLibrary.GetAlbums" and "sort" in params else whole(method, params))
    assert lists.names("albums") == [f"Album {n:04}" for n in range(10)]


def test_a_list_that_has_become_shorter_shows_its_last_page(lists):
    rows = lists.library(songs(20)).opened("tracks", 9)
    assert [rows[0][1].label, rows[1][1].label, rows[-1][1].label] == ["Back", "Song 0017", "Song 0020"]


def test_an_empty_library_shows_nothing(lists):
    lists.library([])
    assert [lists.opened(group) for group in ("artists", "albums", "tracks", "genres")] == [[]] * 4


@pytest.fixture
def queue(lists, monkeypatch):
    """The list of tracks on screen, its second page, and what goes into the queue."""
    queued = []
    monkeypatch.setattr(lists.area, "queue_up", lambda files, **how: queued.append((files, how)))

    def show(songs, order="", page=2, **more):
        lists.library(songs, **more).order(order)
        rows = lists.opened("tracks", page)
        view = "Container(51)."
        lists.shown.update({view + "NumItems": str(len(rows))})
        for at, (path, row, _) in enumerate(rows):
            lists.shown.update({f"{view}ListItemAbsolute({at}).FileNameAndPath": path, f"{view}ListItemAbsolute({at}).DBID": row.number,
                                f"{view}ListItemAbsolute({at}).Property(more)": row.properties.get("more", "")})
        lists.kodi.asked.clear()
        return lists.area, rows

    show.queued, show.kodi, show.shown = queued, lambda: lists.kodi, lists.shown
    return show


@pytest.mark.parametrize("order", ["", "name,desc", "date,desc"])
def test_a_track_starts_the_whole_list_in_its_order(queue, order):
    library = songs(20)
    area, rows = queue(library, order)
    path = rows[3][0]
    assert area.tagged_selection(next(song["songid"] for song in library if song["file"] == path))
    (files, how), = queue.queued
    by_number = {song["songid"]: song for song in library}
    listed = [by_number[number] for number in how["song_ids"]]
    assert len(listed) == 20 and listed[how["first"]]["file"] == path and listed[8 + 2]["file"] == path
    assert files[0] == listed[0]["file"], "the first song names the source of the queue"
    assert not [params for method, params in queue.kodi().asked if method == "AudioLibrary.GetSongs" and {"file", "title"} & set(params["properties"])]


def test_shuffling_a_later_page_takes_the_whole_list_in_scope(queue):
    library = songs(40, ("/music/{:04}.mp3", "/audiobooks/{:04}.mp3"))
    area, _ = queue(library, music=("/music/",))
    assert area.tagged_selection(shuffled=True)
    (_, how), = queue.queued
    assert how["shuffled"] and sorted(how["song_ids"]) == [song["songid"] for song in library[::2]]


def test_a_song_that_has_left_the_library_starts_nothing(queue):
    area, _ = queue(songs(20))
    assert not area.tagged_selection(999) and not queue.queued


@pytest.mark.parametrize("count, page", [(6, 1), (20, 2)])
def test_each_song_of_one_long_file_starts_itself(queue, count, page):
    """An album in one file with a cue sheet: Kodi keeps a song for each part, all with one path."""
    library = [{**song, "file": "/music/album.flac"} for song in songs(count)]
    area, rows = queue(library, page=page)
    chosen = library[2]["songid"]
    assert area.tagged_selection(chosen)
    (_, how), = queue.queued
    assert len(how["song_ids"]) == count and how["song_ids"][how["first"]] == chosen


@pytest.mark.parametrize("filters", [{}, {"albums": "1"}, {"genres": "1"}])
def test_every_list_shows_each_song_of_one_long_file(lists, filters):
    lists.library([{**song, "file": "/music/album.flac", "track": n, "albumid": 1, "album": "Album", "genre": ["Jazz"], "genreid": [1]} for n, song in enumerate(songs(6), 1)])
    assert len(lists.names("tracks", **filters)) == 6


@pytest.mark.parametrize("position, method", [(None, "Playlist.Add"), (4, "Playlist.Insert")])
@pytest.mark.parametrize("numbers", [[3], [2, 3]])
def test_songs_of_one_long_file_go_into_the_queue_by_their_numbers(area, monkeypatch, position, method, numbers):
    asked = []
    monkeypatch.setattr(area.music.kodi, "call", lambda name, params: asked.append((name, params)))
    area.music.put([{"songid": number, "file": "/music/album.flac", "title": str(number)} for number in numbers], position)
    (name, params), = asked
    assert name == method and params["item"] == [{"songid": number} for number in numbers] and params.get("position") == position


def on_screen(queue, row):
    """The labels Kodi has for the row in focus."""
    for name in ("DBID", "FileNameAndPath"):
        queue.shown[f"Container(51).ListItem.{name}"] = queue.shown[f"Container(51).ListItemAbsolute({row}).{name}"]
    queue.shown["System.CurrentControlID"] = "51"


def test_ok_on_a_row_starts_its_song(queue, monkeypatch):
    area, _ = queue([{**song, "file": "/music/album.flac"} for song in songs(20)])
    on_screen(queue, 3)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: False)
    area.select_row()
    (_, how), = queue.queued
    assert str(how["song_ids"][how["first"]]) == queue.shown["Container(51).ListItem.DBID"]


def test_play_in_the_menu_of_a_row_starts_its_song_and_the_queue_gets_that_song(queue, monkeypatch):
    area, _ = queue([{**song, "file": "/music/album.flac"} for song in songs(20)])
    on_screen(queue, 3)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: False)
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *_, **more: None, raising=False)
    monkeypatch.setattr(area.music, "sheet", lambda *_: ("", []))
    area.open_menu()
    number = int(queue.shown["Container(51).ListItem.DBID"])
    assert [song["songid"] for song in area.menu_songs()] == [number]
    area.play_row()
    (_, how), = queue.queued
    assert how["song_ids"][how["first"]] == number


def test_shuffling_the_albums_of_an_artist_stays_with_the_artist(queue):
    area, _ = queue(songs(40))
    queue.shown["Container.FolderPath"] = area.tag_music.address("albums", artists=2)
    area.play_all()
    (_, how), = queue.queued
    assert sorted(how["song_ids"]) == [5, 6, 7, 8]


def test_a_song_in_a_source_left_out_lends_no_picture(lists):
    library = [{**song, "cover": "", "artist": ["Both"], "artistid": [7]} for song in songs(2, ("/audiobooks/{:04}.mp3", "/music/{:04}.mp3"))]
    library[1]["albumid"], library[1]["album"] = 9, "Other"
    lists.library(library, ("/music/", "/lectures/"))
    assert [row.art["thumb"] for row in lists.rows("artists")] == ["song2.jpg"]


def test_the_menu_of_the_page_takes_the_whole_list_in_the_order_of_the_rows(queue):
    library = [{**song, "title": f"Part {n}"} for n, song in enumerate(songs(20), 1)]
    area, _ = queue(library)
    menu = area.page_songs()
    assert [song["title"] for song in menu] == [f"Part {n}" for n in range(1, 21)]
    assert (menu[0]["artist"], menu[0]["cover"]) == ("Artist 0000", "album1.jpg")


def test_shuffling_the_library_reads_only_numbers(queue):
    area, _ = queue(songs(40, ("/music/{:04}.mp3", "/audiobooks/{:04}.mp3")), music=("/music/", "/lectures/"))
    area.play_all()
    (_, how), = queue.queued
    assert how["shuffled"] and sorted(how["song_ids"]) == list(range(1, 40, 2))
    assert not [params for method, params in queue.kodi().asked if method == "AudioLibrary.GetSongs" and "title" in params["properties"]]
