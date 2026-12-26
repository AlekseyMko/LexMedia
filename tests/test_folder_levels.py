"""The folders of a library, worked out from the paths of its files alone."""
import pytest

from lexmedia import folders

NAS = ("NAS", "smb://nas/films/")


def film(number, file, name=""):
    return "movie", number, name or f"Film {number}", file


def films(*files):
    return [film(number, file) for number, file in enumerate(files, 1)]


def level(held, address=""):
    """The names of a level; a folder ends with a slash."""
    return [tile.name + ("" if tile.kind else "/") for tile in held.tiles(held.nearest(held.node(address)))]


def names(files, *sources, at=""):
    return level(folders.Folders(files, sources), at)


@pytest.mark.parametrize("source, folder, name, address", [
    ("/media/films/", "/media/films/Old ones/", "Old ones", "/media/films/Old ones/"),
    ("/media/films", "/media/films/100% true?/", "100% true?", "/media/films/100% true?/"),
    ("/media/films/", "/media/films/AC\\DC/", "AC\\DC", "/media/films/AC\\DC/"),
    ("smb://nas/films/", "smb://nas/films/What? #1 | 50%25/", "What? #1 | 50%25", "smb://nas/films/What? #1 | 50%25/"),
    ("smb://me:secret@nas/films/", "smb://me:secret@nas/films/Old/", "Old", "smb://nas/films/Old/"),
    ("nfs://nas/films/", "nfs://nas/films/Old/", "Old", "nfs://nas/films/Old/"),
    ("https://nas/dav/films/", "https://nas/dav/films/Old%20ones/", "Old ones", "https://nas/dav/films/Old%20ones/"),
    ("dav://nas/films/", "dav://nas/films/%D0%A1%D1%82%D0%B0%D1%80%D0%BE%D0%B5/", "\u0421\u0442\u0430\u0440\u043e\u0435", "dav://nas/films/%D0%A1%D1%82%D0%B0%D1%80%D0%BE%D0%B5/"),
    ("ftp://nas/films/", "ftp://nas/films/50%25/", "50%25", "ftp://nas/films/50%25/"),
    ("D:\\Films\\", "D:\\Films\\Old ones\\", "Old ones", "D:\\Films\\Old ones\\"),
    ("D:\\Films\\", "d:\\films\\Old\\", "Old", "D:\\Films\\Old\\"),
    ("\\\\nas\\films\\", "\\\\nas\\films\\Old\\", "Old", "\\\\nas\\films\\Old\\"),
])
def test_a_folder_has_the_last_part_of_its_path_for_a_name(source, folder, name, address):
    files = films(folder + "a.mkv", folder + "b.mkv", source.rstrip("/\\") + folder[-1] + "c.mkv")
    held = folders.Folders(files, [("Source", source)])
    old, single = held.tiles(held.first)
    assert (old.name, old.kind, held.address(old.node), single.name) == (name, "", address, "Film 3")
    assert held.node(address) == old.node and level(held, address) == ["Film 1", "Film 2"]
    assert held.files(old.node) == [folder + "a.mkv", folder + "b.mkv"]


@pytest.mark.parametrize("file", [
    "smb://nas/films/Trilogy/a.mkv",
    "stack://smb://nas/films/Trilogy/a-cd1.mkv , smb://nas/films/Trilogy/a-cd2.mkv",
    "smb://nas/films/Trilogy/a/VIDEO_TS/VIDEO_TS.IFO",
    "smb://nas/films/Trilogy/a/BDMV/index.bdmv",
    "smb://nas/films/Trilogy/a.iso",
    "zip://smb%3a%2f%2fnas%2ffilms%2fTrilogy%2fa.zip/inside/a.mkv",
    "bluray://udf%3a%2f%2fsmb%253a%252f%252fnas%252ffilms%252fTrilogy%252fa.iso%2f/BDMV/PLAYLIST/00800.mpls",
])
def test_a_film_stands_in_its_folder_whatever_it_is_stored_as(file):
    held = folders.Folders(films(file, "smb://nas/films/Trilogy/b.mkv", "smb://nas/films/c.mkv"), [NAS])
    assert level(held) == ["Trilogy/", "Film 3"] and level(held, "smb://nas/films/Trilogy/") == ["Film 1", "Film 2"]
    assert held.files(held.node("smb://nas/films/Trilogy/"))[0] == file, "it plays as Kodi keeps it"


@pytest.mark.parametrize("source, file", [
    ("http://server:8096/", "http://server:8096/Videos/{0}/stream.mkv?static=true&path=/a/b/{0}/c|User-Agent=x"),
    ("plugin://plugin.video.server/", "plugin://plugin.video.server/{0}/?filename=a/b.mkv&id={0}"),
])
def test_titles_of_a_media_server_stand_without_folders_of_their_own(source, file):
    assert names(films(*map(file.format, range(3))), ("Server", source)) == ["Film 1", "Film 2", "Film 3"]


def test_titles_outside_every_source_are_left_out_as_in_the_tree():
    files = films("smb://nas/films/a.mkv", "smb://nas/films2/b.mkv", "plugin://plugin.video.server/7/?id=7", "a.mkv")
    assert names(files, NAS) == ["Film 1"] and names(files) == []


def test_a_source_that_puts_folders_together_is_one_and_joins_those_of_one_name():
    source = "Films", "multipath://%2fone%2f/smb%3a%2f%2fnas%2ftwo%2f/"
    held = folders.Folders(films("/one/Old/a.mkv", "smb://nas/two/Old/b.mkv", "/one/c.mkv"), [source, ("More", "/more/")])
    assert level(held) == ["Old/", "Film 3"]
    old = held.node("/one/Old/")
    assert old == held.node("smb://nas/two/Old/") and held.address(old) == "/one/Old/"
    both = folders.Folders([*films("/one/Old/a.mkv", "/one/Old/b.mkv"), film(3, "/more/a.mkv"), film(4, "/more/b.mkv")], [source, ("More", "/more/")])
    assert level(both) == ["Films/", "More/"] and level(both, source[1]) == ["Old/"]


def test_the_first_level_has_the_sources_with_titles_under_their_own_names():
    files = films("/a/1.mkv", "/a/2.mkv", "/b/3.mkv", "/b/4.mkv", "/c/5.mkv")
    held = folders.Folders(files, [("Films 10", "/b/"), ("Films 9", "/a/"), ("Empty", "/d/"), ("One", "/c/")])
    assert level(held) == ["Films 9/", "Films 10/", "Film 5"]
    assert [held.address(tile.node) for tile in held.tiles(held.first)[:2]] == ["/a/", "/b/"]


def test_two_sources_of_one_name_stay_two():
    held = folders.Folders(films("/a/1.mkv", "/a/2.mkv", "/b/3.mkv", "/b/4.mkv"), [("Films", "/a/"), ("Films", "/b/")])
    assert level(held) == ["Films/", "Films/"] and level(held, "/b/") == ["Film 3", "Film 4"]


def test_a_source_inside_another_one_leads_back_to_where_one_came_from():
    held = folders.Folders(films("/a/b/1.mkv", "/a/b/2.mkv", "/a/3.mkv"), [("All", "/a/"), ("Best", "/a/b/")])
    assert level(held) == ["All/", "Best/"]
    assert held.above(held.node("/a/b/", "/a/b/")) == (held.first, 1)
    assert held.above(held.node("/a/b/", "/a/")) == (held.node("/a/"), 0)
    assert held.name(held.node("/a/b/", "/a/b/")) == "Best" and held.name(held.node("/a/b/", "/a/")) == "b"


@pytest.mark.parametrize("files, wanted", [
    (["/f/Alien (1979)/Alien.mkv", "/f/Heat/Heat.mkv"], ["Film 1", "Film 2"]),
    (["/f/Old/Alien/a.mkv", "/f/Heat.mkv"], ["Film 1", "Film 2"]),
    (["/f/Old/Alien/a.mkv", "/f/Old/Brazil/b.mkv", "/f/Heat/h.mkv"], ["Old/", "Film 3"]),
])
def test_a_folder_of_one_film_is_that_film(files, wanted):
    assert names(films(*files), ("F", "/f/")) == wanted


def episodes(show, *files):
    return [("tvshow", show, f"Show {show}", file) for file in files]


def test_a_folder_of_one_show_is_that_show():
    shows = [*episodes(1, "/tv/Pier/S1/1.mkv", "/tv/Pier/S1/2.mkv", "/tv/Pier/S2/1.mkv"), *episodes(2, "/tv/Kids/Mole/1.mkv"), *episodes(3, "/tv/Kids/Fox/1.mkv", "/tv/Kids/Fox/2.mkv")]
    held = folders.Folders(shows, [("TV", "/tv/")])
    assert level(held) == ["Kids/", "Show 1"] and level(held, "/tv/Kids/") == ["Show 2", "Show 3"]
    kids = held.tiles(held.first)[0]
    assert [(title.kind, title.number) for title in kids.titles] == [("tvshow", 2), ("tvshow", 3)], "a show counts once"


def test_a_show_in_two_folders_stands_once():
    shows = [*episodes(1, "/tv/Pier 1/1.mkv", "/tv/Pier 2/1.mkv", "/tv/0.mkv"), *episodes(2, "/tv/Mole/1.mkv")]
    assert names(shows, ("TV", "/tv/")) == ["Show 1", "Show 2"]


def test_folders_stand_before_titles_and_both_go_by_the_numbers_in_their_names():
    files = [film(1, "/f/a.mkv", "Part 10"), film(2, "/f/b.mkv", "part 2"), *(film(10 * year + n, f"/f/{year}s/{n}.mkv") for year in (100, 9, 20) for n in (1, 2))]
    assert names(files, ("F", "/f/")) == ["9s/", "20s/", "100s/", "part 2", "Part 10"]


@pytest.mark.parametrize("files, wanted, first", [
    (["/f/a/b/1.mkv", "/f/a/b/2.mkv", "/f/a/c/3.mkv", "/f/a/c/4.mkv"], ["b/", "c/"], "/f/a/"),
    (["/f/a/b/1.mkv", "/f/a/b/2.mkv"], ["Film 1", "Film 2"], "/f/a/b/"),
    (["/f/a/b/1.mkv"], ["Film 1"], ""),
    (["/f/a/1.mkv", "/f/a/2.mkv", "/f/3.mkv"], ["a/", "Film 3"], "/f/"),
])
def test_a_first_level_of_one_folder_is_opened_at_once(files, wanted, first):
    held = folders.Folders(films(*files), [("F", "/f/")])
    assert level(held) == wanted and (held.address(held.first) if held.first else "") == first


def test_a_single_folder_further_down_is_not_opened_by_itself():
    files = films("/f/a/b/1.mkv", "/f/a/b/2.mkv", "/f/3.mkv")
    assert names(files, ("F", "/f/"), at="/f/a/") == ["b/"]


@pytest.mark.parametrize("address, wanted", [
    ("/f/a/b/", "/f/a/b/"), ("/f/a/b/gone/deep/", "/f/a/b/"), ("/f/a/gone/", "/f/a/"), ("/f/gone/x/", ""), ("/f/", ""), ("/other/a/", ""), ("", ""),
])
def test_a_folder_that_is_gone_gives_the_nearest_one_above_it(address, wanted):
    held = folders.Folders(films("/f/a/b/1.mkv", "/f/a/b/2.mkv", "/f/a/3.mkv", "/f/4.mkv"), [("F", "/f/")])
    node = held.nearest(held.node(address))
    assert (held.address(node) if node != held.first else "") == wanted


def test_the_level_above_knows_the_place_of_the_folder():
    held = folders.Folders(films("/f/a/1.mkv", "/f/a/2.mkv", "/f/b/x/3.mkv", "/f/b/x/4.mkv", "/f/b/5.mkv", "/f/c/6.mkv", "/f/c/7.mkv"), [("F", "/f/")])
    assert held.above(held.node("/f/c/")) == (held.first, 2)
    assert held.above(held.node("/f/b/x/")) == (held.node("/f/b/"), 0)


def test_a_folder_left_with_one_film_is_found_as_that_film_on_the_level_above():
    held = folders.Folders(films("/f/a/1.mkv", "/f/b/2.mkv", "/f/c/3.mkv", "/f/c/4.mkv"), [("F", "/f/")])
    assert level(held) == ["c/", "Film 1", "Film 2"] and held.above(held.node("/f/b/")) == (held.first, 2)


@pytest.mark.parametrize("count, wanted", [
    (0, ["", "", "", "folder"]), (1, ["1.jpg", "", "", "folder"]), (2, ["1.jpg", "movie", "", "folder"]), (3, ["1.jpg", "movie", "3.jpg", "folder"]),
    (4, ["1.jpg", "movie", "3.jpg", "movie"]), (5, ["1.jpg", "movie", "3.jpg", "movie"]),
])
def test_the_quarters_of_a_folder(count, wanted):
    titles = [folders.Title("movie", number, f"Film {number}") for number in range(1, count + 1)]
    assert folders.quarters(titles, {title: f"{title.number}.jpg" for title in titles if title.number % 2}) == wanted


def test_a_folder_shows_the_first_four_titles_below_it_at_any_depth():
    files = [film(number, f"/f/a/{number % 3}/{number}.mkv") for number in (12, 11, 3, 2, 1, 10)] + films("/f/x.mkv")
    folder = folders.Folders(files, [("F", "/f/")]).tiles(())[0]
    assert [title.number for title in folder.titles] == [1, 2, 3, 10]
