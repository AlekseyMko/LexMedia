"""The picture behind the rows of Home: films, shows and new albums have a baked one, radio has none, and none of them shows bands."""
import io
import json
import threading
import time
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from fake_kodi_library import FakeKodi, libraries_are
from lexmedia import backdrops
from test_helper_python_3_8 import Properties
from test_home_refresh import home, music_area  # noqa: F401

NOT_BAKED, ALBUMS_NOT_BAKED = "String.IsEmpty(Window(home).Property(lm.baked))", "String.IsEmpty(Window(home).Property(lm.baked.albums))"
FOLDER = "special://profile/addon_data/script.lexmedia/backdrops/"
BLOCK = 4


def shown(skin_built, row, *true):
    from test_home_focus_after_menu import value
    return value(skin_built, "Home", "LM_Backdrop", f"String.IsEqual(Window(home).Property(lm.row),{row})", *true)


def picture(size, colour):
    image_module = pytest.importorskip("PIL.Image")
    image = image_module.new("RGB", size)
    image.putdata([colour(x / size[0], y / size[1]) for y in range(size[1]) for x in range(size[0])])
    raw = io.BytesIO()
    image.save(raw, "PNG")
    return raw.getvalue()


def on_screen(baked, background):
    """The levels a screen shows, by row: the baked picture over one colour, rounded to whole levels."""
    image = pytest.importorskip("PIL.Image").open(io.BytesIO(baked))

    def level(x, y):
        _, _, blue, alpha = image.getpixel((x, y))
        return round((blue * alpha + background * (255 - alpha)) / 255)

    return [[level(x, y) for x in range(image.width)] for y in range(image.height)]


@pytest.mark.parametrize("background", [0, 18])
def test_a_smooth_dark_picture_has_no_bands(background):
    """Blue goes from 10 to 50, which is 12 levels on the screen, each 27 pixels wide."""
    raw = picture((480, 270), lambda x, y: (0, 0, round(10 + 40 * x)))
    rows = on_screen(backdrops.render(raw, *backdrops.mask(pytest.importorskip("PIL.Image"))), background)
    for left in range(int(backdrops.WIDTH * backdrops.LEFT_TO), backdrops.WIDTH, BLOCK):
        for top in range(0, int(backdrops.HEIGHT * backdrops.BOTTOM_FROM) - BLOCK, BLOCK):
            block = [level for row in rows[top:top + BLOCK] for level in row[left:left + BLOCK]]
            assert len(set(block)) > 1, "one level is a wide flat band"
            wanted = backdrops.OPACITY * (10 + 40 * (left + BLOCK / 2) / backdrops.WIDTH) + (1 - backdrops.OPACITY) * background
            assert abs(sum(block) / len(block) - wanted) < .5, "the grain keeps the brightness"


def test_radio_has_no_picture_and_albums_have_their_baked_one(skin_built):
    assert not shown(skin_built, 105)
    assert shown(skin_built, 104) == f"{FOLDER}albums/$INFO[Container(104).ListItem.Property(dbid)].{backdrops.VERSION}.png"
    assert shown(skin_built, 104, NOT_BAKED) == shown(skin_built, 104), "the albums do not wait for the films"
    assert not shown(skin_built, 104, ALBUMS_NOT_BAKED) and not shown(skin_built, 103, NOT_BAKED)
    assert ET.parse(skin_built / "xml/Home.xml").find(".//control[@id='5090']") is None
    assert "LM_BackdropArt" not in (skin_built / "xml/Includes_LexMedia_Home.xml").read_text()


def test_a_new_kind_of_picture_has_a_new_address(skin_built):
    """Kodi keeps showing its copy of an address for a day after the file has changed."""
    assert shown(skin_built, 103).endswith(f"ListItem.DBID].{backdrops.VERSION}.png")


def test_pictures_of_an_older_version_go(tmp_path):
    (tmp_path / "movie-1.png").write_bytes(b"old")
    (tmp_path / "index.json").write_text(json.dumps({"movie-1": [1, "a"]}))
    raw = picture((48, 27), lambda x, y: (40, 40, 40))
    assert backdrops.bake([("movie-1", "a")], tmp_path, lambda picture: raw, lambda: False, str) == (1, 0, [])
    assert sorted(file.name for file in tmp_path.iterdir()) == ["index.json", f"movie-1.{backdrops.VERSION}.png"]


@pytest.fixture
def shelf(home, monkeypatch, tmp_path):  # noqa: F811
    """Home with these albums in its row. `albums` are their numbers, `fanart` the pictures of their artists, `baked` what was baked, by list."""
    props = Properties()
    state = SimpleNamespace(albums=[], fanart={}, baked=[], asked=[], props=props, home=home, area=home.area)

    def newest(limit):
        return [{"label": f"Album {number}", "thumb": f"cover{number}", "path": "", "dbid": number} for number in state.albums[:limit]]

    def call_each(method, many):
        state.asked.append((method, many))
        return [{"albumdetails": {"albumid": one["albumid"], "fanart": state.fanart.get(one["albumid"], "")}} for one in many]

    def show_row(name, rows):
        props[f"lm.{name}"] = str(len(rows) or "")
        props.update({f"lm.{name}.{at}.{field}": str(row.get(field) or "") for at, row in enumerate(rows) for field in home.area.FIELDS})

    def bake(pictures, folder, *_, **__):
        state.baked.append((folder.name, list(pictures)))
        return 0, 0, []

    monkeypatch.setattr(home.area.kodi, "home", lambda: props)
    call = home.area.kodi.call
    monkeypatch.setattr(home.area.kodi, "call", lambda method, params: {} if method.startswith("VideoLibrary.") else call(method, params))
    monkeypatch.setattr(home.area.kodi, "call_each", call_each)
    monkeypatch.setattr(home.area, "show_row", show_row)
    monkeypatch.setattr(home.area.area_music, "newest", newest)
    monkeypatch.setattr(home.area.xbmcvfs, "translatePath", str)
    monkeypatch.setattr(home.area.backdrops, "bake", bake)
    return state


def test_an_album_has_the_fanart_of_its_artist_or_its_cover(shelf):
    shelf.albums, shelf.fanart = [7, 9], {7: "image://band/"}
    shelf.area.refresh("scanned")
    assert dict(shelf.baked)["albums"] == [("7", "image://band/", "cover7"), ("9", "cover9")]
    assert shelf.asked == [("AudioLibrary.GetAlbumDetails", [{"albumid": 7, "properties": ["fanart"]}, {"albumid": 9, "properties": ["fanart"]}])]
    assert shelf.props["lm.baked.albums"] == "1"


def test_new_albums_are_baked_after_a_music_scan_without_the_films(shelf):
    shelf.albums = [7]
    shelf.home.scans.append("music")
    shelf.home.scan_ends()
    assert shelf.baked == [("albums", [("7", "cover7")])]


def test_only_the_albums_of_the_row_are_baked(shelf):
    shelf.albums = list(range(1, 500))
    shelf.area.refresh()
    (method, many), = shelf.asked
    assert len(many) == shelf.area.continue_watching.LIMIT == len(dict(shelf.baked)["albums"])


def test_home_opened_again_asks_nothing_about_albums(shelf):
    shelf.albums = [7]
    shelf.area.refresh()
    shelf.asked.clear()
    shelf.baked.clear()
    shelf.area.refresh()
    assert not shelf.asked and [name for name, _ in shelf.baked] == ["backdrops"]


@pytest.fixture
def oven(shelf, monkeypatch, tmp_path):
    """The shelf with real pictures. `read` has the addresses asked for, `dead` those that cannot be read, `slow` those that wait for `go`.
    `films` are numbers from the oldest to the newest, `own` those of them that own1 holds."""
    raw = picture((48, 27), lambda x, y: (40, 40, 40))
    shelf.read, shelf.dead, shelf.slow, shelf.go = [], set(), set(), threading.Event()
    shelf.films, shelf.own, shelf.sleeps = [], [], []
    shelf.folder = tmp_path / "backdrops"
    area = shelf.area

    def call(method, params):
        if method == "VideoLibrary.GetMovies":
            films = shelf.own if shelf.own and params.get("filter") == area.libraries.rules("own1", *area.library_list.now()) else shelf.films
            if "sort" in params:
                assert params["sort"] == {"method": "dateadded", "order": "descending"}
                films = films[::-1][:params["limits"]["end"]]
            return {"movies": [{"movieid": number, "art": {"fanart": f"film{number}"}} for number in films]}
        return {}

    def read(address):
        shelf.read.append(address)
        if address in shelf.slow:
            assert shelf.go.wait(10)
        if address in shelf.dead:
            raise OSError
        return raw

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "read", read)
    monkeypatch.setattr(area, "tell_titles", lambda: None)
    monkeypatch.setattr(area.continue_watching, "collect", lambda *_: [])
    monkeypatch.setattr(area.xbmc, "sleep", shelf.sleeps.append, raising=False)
    monkeypatch.setattr(area.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(area.xbmc, "LOGINFO", 1, raising=False)
    monkeypatch.setattr(area.xbmcvfs, "translatePath", lambda path: path.replace(FOLDER, f"{shelf.folder}/"))
    monkeypatch.setattr(area.backdrops, "bake", backdrops.bake)
    shelf.exists = lambda name: (shelf.folder / backdrops.file_of(name)).exists()
    yield shelf
    shelf.go.set()


def soon(ready):
    until = time.monotonic() + 5
    while not ready() and time.monotonic() < until:
        time.sleep(.01)
    return ready()


def test_pictures_are_shown_while_others_are_still_read_and_albums_are_baked_once(oven):
    oven.films, oven.albums, oven.slow = [1, 2], [7], {"film1", "cover7"}
    home = threading.Thread(target=oven.area.refresh)
    home.start()
    assert soon(lambda: oven.exists("movie-2") and "cover7" in oven.read and "film1" in oven.read), "a slow album does not hold the films"
    assert oven.props.get("lm.baked") == oven.props.get("lm.baked.albums") == "1"
    oven.albums = [8, 7]
    scan = threading.Thread(target=oven.area.music_scanned)
    scan.start()
    assert soon(lambda: oven.props.get("lm.albums.0.dbid") == "8")
    time.sleep(.1)
    assert "cover8" not in oven.read, "one call bakes the albums at a time"
    oven.go.set()
    home.join(5)
    scan.join(5)
    assert sorted(oven.read) == ["cover7", "cover8", "film1", "film2"]
    assert all(map(oven.exists, ("movie-1", "movie-2", "albums/7", "albums/8")))


def test_only_what_the_rows_show_is_baked_from_the_top(oven, monkeypatch):
    oven.films, oven.own = list(range(1, 101)), [3, 5]
    libraries_are(monkeypatch, oven.area, state=oven.area.libraries.add("movies", "tags", ["Kids"], oven.area.libraries.sound({})))
    monkeypatch.setattr(oven.area.xbmc, "getInfoLabel", lambda asked: {"Skin.String(home_place_1)": "own1", "Skin.String(home_place_2)": "movies"}.get(asked, ""))
    oven.home.flags.clear()
    monkeypatch.setattr(oven.area.continue_watching, "collect", lambda *_: [{"dbtype": "movie", "dbid": number, "art": {"fanart": f"film{number}"}, "label": "", "subtitle": "", "played": ""} for number in (50, 40)])
    oven.area.refresh()
    limit = oven.area.continue_watching.LIMIT
    assert oven.read == [f"film{number}" for number in (50, 40, 5, 3, *range(100, 100 - limit, -1))]
    oven.home.flags.add("Skin.HasSetting(home_per_library)")
    oven.area.refresh()
    assert not oven.exists("movie-50") and oven.exists("movie-5"), "the row Continue watching is not on this Home"


@pytest.mark.parametrize("what", ["list", "marks"])
def test_a_title_that_comes_into_a_row_gets_its_picture(oven, what):
    """A mark, a film deleted or a changed section: the rows take titles that were in none. The caller does not wait for their pictures."""
    asked = []
    oven.area.xbmc.executebuiltin = asked.append
    oven.area.refresh(what)
    assert not asked, "Home is not on the screen and asks for itself as it opens"
    oven.home.flags.add("Window.IsActive(home)")
    oven.area.refresh(what)
    assert asked == ["NotifyAll(script.lexmedia,home_pictures)"] and not oven.read
    oven.films = [1]
    oven.area.COMMANDS["home_pictures"]()
    assert oven.exists("movie-1")


def test_kodi_is_asked_anew_for_the_picture_it_had_looked_for_too_early(oven, monkeypatch):
    """A film begun a moment ago stands in the row before its picture is there, and Kodi asks once for a picture that is missing."""
    seen, focused = [], {"film": 2}
    oven.props["lm.row"] = "102"
    monkeypatch.setattr(oven.area.xbmc, "getInfoLabel", lambda asked: {"Container(102).ListItem.DBTYPE": "movie", "Container(102).ListItem.DBID": str(focused["film"])}.get(asked, ""))
    monkeypatch.setattr(oven.area.xbmc, "sleep", lambda _: seen.append((oven.props.getProperty("lm.baked"), oven.exists("movie-2"))))
    oven.films = [1, 2, 3]
    oven.area.bake_videos()
    assert seen == [("", True)] and oven.props["lm.baked"] == "1"
    oven.films, focused["film"] = [1, 2, 3, 4], 3
    oven.area.bake_videos()
    assert len(seen) == 1 and oven.exists("movie-4"), "a picture that is on the screen does not blink"
    (oven.folder / "index.json").write_text("{}")
    oven.area.bake_videos()
    assert len(seen) == 1 and oven.read.count("film3") == 2, "nor does one that is made anew"


@pytest.mark.parametrize("row, card, name", [("", {"Container(101).ListItem.Property(dbtype)": "episode", "Container(101).ListItem.Property(dbid)": "5"}, "episode-5"),
                                             ("101", {"Container(101).ListItem.Property(dbtype)": "movie", "Container(101).ListItem.Property(dbid)": "6"}, "movie-6"),
                                             ("103", {"Container(103).ListItem.DBTYPE": "tvshow", "Container(103).ListItem.DBID": "7"}, "tvshow-7"),
                                             ("104", {"Container(104).ListItem.Property(dbid)": "8"}, "8"), ("chips", {}, None)])
def test_the_picture_of_the_card_with_the_focus_is_told_apart_in_every_row(oven, monkeypatch, row, card, name):
    """As LM_Backdrop of the skin names it. Kodi may crash when a script is the first to ask for a variable of the skin."""
    asked = []
    oven.props["lm.row"] = row
    monkeypatch.setattr(oven.area.xbmc, "getInfoLabel", lambda label: asked.append(label) or card.get(label, ""))
    for one in ("episode-5", "movie-6", "tvshow-7", "8", "movie-9"):
        assert oven.area.on_the_screen(backdrops.file_of(one)) == (one == name)
    assert not any("$VAR" in label for label in asked)


def test_pictures_from_before_are_shown_while_the_library_is_asked(oven, monkeypatch):
    call = oven.area.kodi.call
    monkeypatch.setattr(oven.area.kodi, "call", lambda *asked: oven.asked.append(oven.props.get("lm.baked")) or call(*asked))
    oven.area.bake_videos()
    assert oven.asked and set(oven.asked) == {"1"}


def test_an_episode_has_the_picture_of_its_show_and_a_title_without_one_is_left_out(oven, monkeypatch):
    entries = [{"dbtype": "episode", "dbid": 5, "art": {"thumb": "still", "tvshow.fanart": "show"}}, {"dbtype": "movie", "dbid": 6, "art": {}}, {"dbtype": "movie", "dbid": 7, "art": {"fanart": "film7"}}]
    monkeypatch.setattr(oven.area.continue_watching, "collect", lambda *_: [{**one, "label": "", "subtitle": "", "played": ""} for one in entries])
    oven.home.flags.clear()
    oven.area.refresh()
    assert oven.read == ["show", "film7"] and oven.exists("episode-5") and oven.exists("movie-7")


def test_one_call_at_most_waits_for_the_pictures(oven):
    """An address that cannot be read may take a whole timeout, and Home is opened again and again meanwhile."""
    oven.films, oven.slow, oven.dead = [1], {"film1"}, {"film1"}
    calls = [threading.Thread(target=oven.area.bake_videos) for _ in range(8)]
    calls[0].start()
    assert soon(lambda: oven.read)
    for call in calls[1:]:
        call.start()
    assert soon(lambda: sum(call.is_alive() for call in calls) == 2)
    oven.go.set()
    for call in calls:
        call.join(5)
    assert oven.read == ["film1"] * 2


def test_a_change_while_pictures_are_baked_is_not_lost(oven):
    oven.films, oven.slow = [1], {"film1"}
    first = threading.Thread(target=oven.area.bake_videos)
    first.start()
    assert soon(lambda: "film1" in oven.read)
    oven.films = [1, 2]
    second = threading.Thread(target=oven.area.bake_videos)
    second.start()
    oven.go.set()
    first.join(5)
    second.join(5)
    assert oven.exists("movie-1") and oven.exists("movie-2") and oven.read == ["film1", "film2"]


@pytest.mark.parametrize("stored, first", [
    ({}, [5, 3, 2, "show"]), ({"home_place_1": "shows", "home_place_4": "none", "home_place_5": "own1", "home_place_6": "movies"}, ["show", 4, 5, 3, 2]),
    ({"home_place_1": "movies_own1", "home_place_2": "none"}, [5, 4, 3, 2, "show"]),
    ({"home_place_1": "none", "home_place_2": "podcasts"}, ["show"]), ({"home_place_1": "own1", "home_place_2": "none"}, [4, "show"]), ({"home_place_1": "movies_own2", "home_place_2": "none"}, [5, 3, 2, "show"])])
def test_the_pictures_of_the_rows_come_in_the_order_of_the_places(home, monkeypatch, stored, first):  # noqa: F811
    """A row begins with its newest titles, and own2 is hidden."""
    films = [{"movieid": number, "tag": tag, "art": {"fanart": f"film{number}"}} for number, tag in enumerate((["Late"], [], ["Fun"], ["Kids"], []), 1)]
    area, libraries = home.area, home.area.libraries
    state = libraries.add("movies", "tags", ["Late"], libraries.add("movies", "tags", ["Kids"], libraries.sound({})))
    libraries_are(monkeypatch, area, state=libraries.set_hidden("own2", state, True))
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda asked: stored.get(asked[len("Skin.String("):-1], ""))
    monkeypatch.setattr(area, "row_fields", lambda *_: [])

    def call(method, asked):
        assert asked["sort"] == {"method": "dateadded", "order": "descending"} and asked["limits"]["end"] == area.continue_watching.LIMIT
        return FakeKodi(films[::-1], [{"tvshowid": "show", "art": {"fanart": "filmshow"}}]).call(method, {"filter": asked.get("filter"), "properties": asked["properties"]})
    monkeypatch.setattr(area.kodi, "call", call)
    assert list(area.videos_of_rows()) == [(f"{'tvshow' if one == 'show' else 'movie'}-{one}", f"film{one}") for one in first]


def test_an_unreadable_picture_of_an_artist_gives_the_cover_and_is_not_read_again(oven):
    oven.albums, oven.fanart, oven.dead = [7, 8], {7: "band"}, {"band", "cover8"}
    oven.area.refresh()
    assert oven.exists("albums/7") and not oven.exists("albums/8")
    assert sorted(oven.read) == ["band", "cover7", "cover8"]
    for _ in range(2):
        oven.area.refresh("scanned")
    assert oven.read.count("band") == oven.read.count("cover7") == 1 and oven.exists("albums/7")


def test_an_album_without_a_readable_picture_is_tried_again_at_the_next_scan(oven):
    """The share with the music may come up after Home."""
    oven.albums, oven.fanart, oven.dead = [7, 8], {7: "band"}, {"band", "cover7", "cover8"}
    oven.area.refresh()
    assert not oven.exists("albums/7") and not oven.exists("albums/8")
    oven.dead = set()
    oven.area.refresh("scanned")
    assert oven.exists("albums/7") and oven.exists("albums/8")
    assert oven.read[3:].count("band") == 1 and "cover7" not in oven.read[3:], "the picture of the artist comes first again"


def test_kodi_killed_in_the_middle_goes_on_where_it_was(tmp_path):
    raw, films = picture((48, 27), lambda x, y: (40, 40, 40)), [(f"movie-{number}", f"film{number}") for number in range(120)]

    class Killed(BaseException):
        pass

    def read(address):
        if address == "film110":
            raise Killed
        return raw

    with pytest.raises(Killed):
        backdrops.bake(films, tmp_path, read, lambda: False, str)
    again = []
    backdrops.bake(films, tmp_path, lambda address: again.append(address) or raw, lambda: False, str)
    assert again == [address for _, address in films[100:]]
    assert not [file.name for file in tmp_path.iterdir() if file.suffix not in (".png", ".json")]


def test_an_album_with_nothing_but_the_unreadable_picture_of_its_artist_keeps_it():
    """Another album of the same artist has shown its cover instead."""
    asked = lambda method, many: [{"albumdetails": {"fanart": "band"}} for _ in many]
    albums = [{"dbid": "7", "thumb": "cover7"}, {"dbid": "8", "thumb": ""}]
    assert list(backdrops.of_albums(asked, albums, {"band"})) == [("7", "cover7"), ("8", "band")]
