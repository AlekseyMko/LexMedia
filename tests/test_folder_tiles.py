"""The tab of folders: the list of tiles that the plugin gives, and the steps between its levels in the service."""
import json
import re
from collections import Counter
from types import SimpleNamespace
from urllib.parse import parse_qsl, quote

from urllib.parse import quote

import pytest
from fake_kodi_library import libraries_are

from lexmedia import libraries

FILMS, OLD = "/films/", "/films/Old ones/"
IN_PANEL, IN_HEAD = "Control.HasFocus(50)", "ControlGroup(5310).HasFocus"
PLACE = ("at", "name", "source", "page")


class Tag:
    def __init__(self):
        self.held = {}

    def __getattr__(self, name):
        return lambda *values: self.held.__setitem__(name[3:], values if len(values) > 1 else values[0])


class Item:
    def __init__(self, label, label2="", path=""):
        self.label, self.path, self.properties, self.art, self.tag, self.info = label, path, {}, {}, None, {}

    def setProperty(self, name, value):
        assert isinstance(value, str), "Kodi takes nothing else"
        self.properties[name] = value

    def setProperties(self, values):
        for name, value in values.items():
            self.setProperty(name, value)

    def setArt(self, art):
        self.art.update(art)

    def setInfo(self, kind, values):
        self.info.update(values)

    def getVideoInfoTag(self):
        self.tag = self.tag or Tag()
        return self.tag


def film(number, file, name="", **more):
    return {"movieid": number, "title": name or f"Film {number}", "file": file, "year": 2000 + number, "playcount": 0, "resume": {"position": 0, "total": 0},
            "art": {"poster": f"{number}.jpg", "fanart": f"{number}-wide.jpg"}, **more}


class Kodi:
    """A library, its skin and the panel 50 of the page: it reads the list whenever its address has changed, as Kodi does between two looks of the helper."""

    def __init__(self, module, props, films=(), shows=(), episodes=(), sources=((FILMS, "Films"),)):
        self.module, self.props = module, props
        self.films, self.shows, self.episodes, self.sources = list(films), list(shows), list(episodes), sources
        self.skin, self.flags, self.on, self.by_label = {}, set(), {IN_PANEL}, []
        self.asked, self.each, self.builtins, self.rows, self.read, self.at, self.reads, self.stuck = [], Counter(), [], [], None, 0, 0, False

    def call(self, method, params):
        self.asked.append((method, params))
        name = method.partition(".")[2]
        if name == "GetSources":
            return {"sources": [{"file": file, "label": label} for file, label in self.sources]}
        key, held = {"GetMovies": ("movies", self.films), "GetTVShows": ("tvshows", self.shows), "GetEpisodes": ("episodes", self.episodes)}[name]
        return {key: [{field: item[field] for field in item if field in params["properties"] or field.endswith("id")} for item in held]}

    def call_each(self, method, many):
        many = list(many)
        self.each[method] += len(many)
        key, held = {"GetMovieDetails": ("movie", self.films), "GetTVShowDetails": ("tvshow", self.shows)}[method.partition(".")[2]]
        found = {item[f"{key}id"]: item for item in held}
        return [{f"{key}details": {field: found[one[f"{key}id"]][field] for field in one["properties"]}} if one[f"{key}id"] in found else {} for one in many]

    def address(self):
        values = [("library", self.library()), *((name, self.props.get(f"folder.{name}")) for name in ("at", "page", "stamp"))]
        return "&".join(f"{name}={value}" for name, value in values if value)

    def library(self):
        return self.skin.get("library") or "movies"

    def load(self):
        for _ in range(3):
            if self.stuck or self.read == self.address():
                return
            self.read = self.address()
            self.reads += 1
            self.rows = [item for _, item, _ in self.module.PAGES["folders"](dict(parse_qsl(self.read)))]

    def label(self, name):
        found = re.fullmatch(r"Container\(50\)\.ListItem\.(?:Property\((\w+)\)|(Label))", name)
        if not found:
            return "50" if name == "System.CurrentControlID" else ""
        row = self.rows[self.at]
        return row.label if found[2] else row.properties.get(found[1], "")

    def sees(self, condition):
        if condition.startswith("Skin.HasSetting("):
            return condition[16:-1] in self.flags
        assert condition != "Control.HasFocus(50)", "the panel alone is not enough"
        return any(one in condition for one in self.on)

    def builtin(self, command, wait=False):
        self.builtins.append(command)
        name, _, values = command.rstrip(")").partition("(")
        first, _, second = values.partition(",")
        if name == "Skin.SetString":
            self.skin[first] = second
        if name == "Skin.SetBool":
            self.flags.add(first)
        if name == "Skin.Reset":
            self.skin.pop(first, None)
            self.flags.discard(first)

    def names(self):
        self.load()
        return [row.label for row in self.rows]

    def press(self, name):
        """OK on the tile of this name; what the focus went to."""
        self.at = self.names().index(name)
        return self.does("folder_ok")

    def does(self, *command):
        self.builtins.clear()
        self.module.COMMANDS[command[0]](*(command[1:] or [""]))
        found = [re.fullmatch(r"SetFocus\(50,(\d+),absolute\)", one) for one in self.builtins]
        return next((self.names()[int(one[1])] for one in found if one), None)

    def place(self):
        return tuple(self.props.get(f"folder.{name}", "") for name in PLACE)


@pytest.fixture
def opened(area, monkeypatch):
    module = area.module

    def start(*films, **more):
        kodi = Kodi(module, area.props, films, **more)
        area.props.clear()
        for name in ("call", "call_each"):
            monkeypatch.setattr(module.kodi, name, getattr(kodi, name))
        monkeypatch.setattr(module, "skin_string", lambda name: kodi.by_label.append(name) or kodi.skin.get(name, ""))
        monkeypatch.setattr(module.kodi, "skin_strings", lambda names: {f"Skin.String({name})": kodi.skin.get(name, "") for name in names}, raising=False)
        monkeypatch.setattr(module, "flag", kodi.flags.__contains__)
        monkeypatch.setattr(module, "once", lambda act: act())
        monkeypatch.setattr(module.xbmc, "getInfoLabel", kodi.label, raising=False)
        monkeypatch.setattr(module.xbmc, "getCondVisibility", kodi.sees)
        monkeypatch.setattr(module.xbmc, "executebuiltin", kodi.builtin)
        monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: kodi.load()))
        monkeypatch.setattr(module.xbmcgui, "ListItem", Item, raising=False)
        kodi.played = []
        monkeypatch.setattr(module, "start_playlist", lambda files, music, at=0, shuffled=False: kodi.played.append((files, shuffled)))
        return kodi

    return start


@pytest.fixture
def two_levels(opened):
    return opened(film(1, OLD + "a.mkv"), film(2, OLD + "b.mkv"), film(3, OLD + "Best/c.mkv"), film(4, OLD + "Best/d.mkv"), film(5, "/films/e.mkv"))


def test_a_folder_is_cut_in_four_and_knows_its_address(two_levels):
    two_levels.films[1]["art"] = {}
    folder, title = two_levels.module.PAGES["folders"]({"library": "movies"})
    path, item, opens = folder
    assert item.label == "Old ones" and opens is True and path.startswith("plugin://script.lexmedia/folders?")
    assert [item.properties[f"q{at}"] for at in range(1, 5)] == ["1.jpg", "movie", "3.jpg", "4.jpg"]
    assert item.properties["folder"] == "1" and item.properties["at"] == quote(OLD, safe="") and item.tag is None
    assert item.art["thumb"], "Kodi would look for a picture of its own"
    assert title[1].label == "Film 5" and "folder" not in title[1].properties


def test_a_folder_with_fewer_titles_ends_with_the_icon_of_a_folder(two_levels):
    two_levels.press("Old ones")
    best = two_levels.rows[0]
    assert best.label == "Best" and [best.properties[f"q{at}"] for at in range(1, 5)] == ["3.jpg", "4.jpg", "", "folder"]


@pytest.mark.parametrize("seen, position", [(0, 0), (1, 0), (0, 600)])
def test_a_film_is_an_item_of_kodis_library(opened, seen, position):
    kodi = opened(film(7, "/films/a.mkv", "Harbour", playcount=seen, resume={"position": position, "total": 6000 if position else 0}))
    (path, item, opens), = kodi.module.PAGES["folders"]({"library": "movies"})
    held = item.tag.held
    assert (path, opens, item.label, item.art["poster"]) == ("videodb://movies/titles/7", False, "Harbour", "7.jpg")
    assert {name: held[name] for name in ("MediaType", "DbId", "Title", "Year", "Playcount", "FilenameAndPath")} == {
        "MediaType": "movie", "DbId": 7, "Title": "Harbour", "Year": 2007, "Playcount": seen, "FilenameAndPath": "/films/a.mkv"}
    assert held.get("ResumePoint") == ((600, 6000) if position else None)
    assert item.info == {"overlay": "5" if seen else "4"}


def show(number, episodes, watched, name=""):
    return {"tvshowid": number, "title": name or f"Show {number}", "year": 1990, "playcount": int(episodes <= watched), "episode": episodes, "watchedepisodes": watched,
            "art": {"poster": f"show{number}.jpg"}}


def episode(number, show, file):
    return {"episodeid": number, "tvshowid": show, "showtitle": f"Show {show}", "file": file, "season": 1, "episode": number}


def test_a_show_is_one_title_with_the_number_of_its_episodes(opened):
    kodi = opened(shows=[show(1, 3, 1), show(2, 1, 1), show(3, 1, 0)], sources=[("/tv/", "TV")],
                  episodes=[*(episode(n, 1, f"/tv/Pier/S{n}/{n}.mkv") for n in (1, 2, 3)), episode(4, 2, "/tv/Kids/Mole/1.mkv"), episode(5, 3, "/tv/Kids/Fox/1.mkv")])
    kids, pier = kodi.module.PAGES["folders"]({"library": "shows"})
    assert kids[1].label == "Kids" and [kids[1].properties[f"q{at}"] for at in range(1, 5)] == ["show2.jpg", "show3.jpg", "", "folder"]
    path, item, opens = pier
    assert (path, opens, item.label, item.tag.held["MediaType"], item.tag.held["DbId"]) == ("videodb://tvshows/titles/1/", True, "Show 1", "tvshow", 1)
    assert item.properties["unwatchedepisodes"] == "2" and item.tag.held["Playcount"] == 0 and item.info == {"overlay": "4"}


def test_a_large_library_asks_once_for_its_files_and_for_few_pictures_only_of_one_page(opened):
    kodi = opened(*(film(n, f"/films/Group {n % 300:03}/{n}.mkv") for n in range(4900)), *(film(n, f"/films/{n}.mkv") for n in range(4900, 5000)))
    assert len(kodi.names()) == 121
    assert [(method, sorted(params.get("properties", []))) for method, params in kodi.asked] == [
        ("VideoLibrary.GetMovies", ["file", "title"]), ("Files.GetSources", []), ("VideoLibrary.GetMovies", ["art"])]
    assert not sum(kodi.each.values()), "480 questions of their own take a weak box twice as long as one for all"
    kodi.asked.clear()
    kodi.props["folder.page"] = "3"
    assert len(kodi.names()) == 1 + 120 + 1 and kodi.each == {"VideoLibrary.GetMovieDetails": 60 * 4 + 60}
    assert Counter(method for method, _ in kodi.asked) == {"VideoLibrary.GetMovies": 1, "Files.GetSources": 1}


def test_a_film_that_leaves_the_library_meanwhile_has_no_picture(two_levels, monkeypatch):
    ask = two_levels.call
    monkeypatch.setattr(two_levels, "call", lambda method, params: {"movies": []} if params.get("properties") == ["art"] else ask(method, params))
    monkeypatch.setattr(two_levels.module.kodi, "call", two_levels.call)
    assert two_levels.names() == ["Old ones", "Film 5"] and two_levels.rows[0].properties["q1"] == "movie"


def test_pages_have_the_steps_of_music(opened):
    kodi = opened(*(film(n, f"/films/{n}.mkv") for n in range(250)))
    first = kodi.names()
    assert len(first) == 121 and first[-1] == "Load more" and kodi.rows[-1].properties["turn"] == "2"
    assert kodi.press("Load more") == "Film 120" and kodi.names()[0] == "Back" and kodi.place()[3] == "2"
    assert kodi.press("Load more") == "Film 240" and len(kodi.names()) == 11
    assert kodi.press("Back") == "Load more" and kodi.rows[0].properties["turn"] == "1"
    assert kodi.press("Back") == "Load more" and kodi.names() == first and kodi.place()[3] == ""


def test_a_page_that_is_no_longer_there_gives_the_last_one(opened):
    kodi = opened(*(film(n, f"/films/{n}.mkv") for n in range(130)))
    kodi.props["folder.page"] = "9"
    assert kodi.names()[:2] == ["Back", "Film 120"] and kodi.rows[0].properties["turn"] == "1"


def test_ok_opens_a_folder_and_the_arrow_leads_back_to_it(two_levels):
    assert two_levels.names() == ["Old ones", "Film 5"]
    assert two_levels.press("Old ones") == "Best"
    assert two_levels.place() == (quote(OLD, safe=""), "Old ones", FILMS, "")
    assert two_levels.names() == ["Best", "Film 1", "Film 2"]
    assert two_levels.press("Best") == "Film 3"
    assert two_levels.does("folder_up") == "Best" and two_levels.place()[:2] == (quote(OLD, safe=""), "Old ones")
    assert two_levels.does("folder_up") == "Old ones" and two_levels.place() == ("", "", "", "")
    reads = two_levels.reads
    assert two_levels.does("folder_up") is None and two_levels.reads == reads, "the first level has nothing above it"


def test_the_way_up_asks_kodi_nothing_but_the_list(two_levels):
    two_levels.press("Old ones")
    two_levels.asked.clear()
    two_levels.does("folder_up")
    assert [method for method, _ in two_levels.asked] == ["VideoLibrary.GetMovies", "Files.GetSources", "VideoLibrary.GetMovies"], "its files, the sources, its pictures"


def test_the_way_up_leads_to_the_page_of_the_folder(opened):
    kodi = opened(*(film(n, f"/films/Group {n // 2:03}/{n}.mkv") for n in range(400)))
    kodi.press("Load more")
    kodi.press("Group 150")
    assert kodi.place()[3] == "", "a folder opens on its first page"
    assert kodi.does("folder_up") == "Group 150" and kodi.place()[3] == "2"


def test_ok_on_a_title_is_left_to_its_own_command(two_levels):
    assert two_levels.press("Film 5") is None and two_levels.place() == ("", "", "", "")


@pytest.mark.parametrize("on, wanted", [({IN_PANEL}, "Best"), ({IN_HEAD}, "Best"), ({"ControlGroup(9000).HasFocus"}, None), ({IN_PANEL, "Container(50).IsUpdating"}, None)])
def test_the_focus_is_given_only_where_it_still_is_and_once_the_list_is_there(two_levels, on, wanted):
    two_levels.names()
    two_levels.on = on
    assert two_levels.press("Old ones") == wanted and two_levels.place()[1] == "Old ones"


def test_a_way_up_before_the_list_is_there_waits_for_it(two_levels):
    two_levels.press("Old ones")
    two_levels.at = two_levels.names().index("Best")
    two_levels.stuck = True
    two_levels.does("folder_ok")
    two_levels.stuck = False
    assert two_levels.does("folder_up") == "Best" and two_levels.place()[1] == "Old ones"


def test_a_list_that_never_comes_does_not_hold_the_arrow(two_levels):
    two_levels.press("Old ones")
    two_levels.press("Best")
    two_levels.props["folder.stamp"] = "new"
    two_levels.stuck = True
    for name in ("Old ones", ""):
        two_levels.does("folder_up")
        assert two_levels.place()[1] == name, "one folder up, not all the way"


@pytest.mark.parametrize("gone, wanted, left", [([3, 4], (quote(OLD, safe=""), "Old ones", FILMS, ""), ["Film 1", "Film 2"]), ([1, 2, 3, 4], ("", "", "", ""), ["Film 5"])])
def test_a_folder_that_is_gone_gives_the_nearest_one_above_it(two_levels, gone, wanted, left):
    two_levels.press("Old ones")
    two_levels.press("Best")
    two_levels.films = [one for one in two_levels.films if one["movieid"] not in gone]
    assert two_levels.names() == ["Film 3", "Film 4"], "nothing has told of it yet"
    two_levels.module.invalidate_trees()
    two_levels.module.stamp_tiles()
    assert two_levels.names() == left and two_levels.place() == wanted


def test_a_folder_that_has_become_the_first_level_gets_the_header_of_the_tab(two_levels):
    two_levels.press("Old ones")
    two_levels.films = two_levels.films[:4]
    two_levels.module.invalidate_trees()
    two_levels.module.stamp_tiles()
    assert two_levels.names() == ["Best", "Film 1", "Film 2"] and two_levels.place() == ("", "", "", "")


@pytest.mark.parametrize("way, back", [(["Best"], ["Best"]), (["All", "Old ones"], ["Old ones", "All"])])
def test_a_folder_that_is_also_a_source_leads_back_the_way_it_was_opened(opened, way, back):
    kodi = opened(film(1, OLD + "a.mkv"), film(2, OLD + "b.mkv"), film(3, "/films/c.mkv"), sources=[(FILMS, "All"), (OLD, "Best")])
    for name in way:
        kodi.press(name)
    assert kodi.names() == ["Film 1", "Film 2"] and [kodi.does("folder_up") for _ in back] == back
    assert kodi.names() == ["All", "Best"]


def test_the_password_of_a_source_of_several_folders_stays_out_too(opened):
    one, two = "smb://me:secret@nas/films/", "smb://me:secret@nas/more/"
    both = "multipath://" + "".join(f"{quote(part, safe='')}/" for part in (one, two))
    kodi = opened(*(film(n, f"{one}Old/{n}.mkv") for n in (1, 2)), *(film(n, f"{two}{n}.mkv") for n in (3, 4)), film(9, "/films/a.mkv"), film(10, "/films/b.mkv"), sources=[(both, "NAS"), ("/films/", "Disk")])
    assert kodi.press("NAS") == "Old" and kodi.press("Old") == "Film 1"
    assert kodi.does("folder_up") == "Old" and kodi.does("folder_up") == "NAS"
    kodi.press("NAS")
    assert "secret" not in str([kodi.props, [row.properties for row in kodi.rows], [row.path for row in kodi.rows]])


def test_the_password_of_a_source_stays_out_of_what_the_skin_reads(opened):
    place = "smb://me:secret@nas/films/"
    kodi = opened(*(film(n, f"{place}Old/{n}.mkv") for n in (1, 2)), film(3, f"{place}c.mkv"), sources=[(place, "NAS")])
    assert kodi.press("Old") == "Film 1" and kodi.place()[2] == "smb://nas/films/"
    assert kodi.does("folder_up") == "Old"
    assert "secret" not in str([kodi.props, [row.properties for row in kodi.rows], [row.path for row in kodi.rows]])


def test_a_list_read_for_a_place_already_left_tells_nothing(two_levels):
    two_levels.press("Old ones")
    held = dict(two_levels.props)
    two_levels.module.PAGES["folders"]({"library": "movies", "at": "/films/gone/", "stamp": "old"})
    assert two_levels.props == held


@pytest.mark.parametrize("how", ["ordered", "shuffled"])
def test_play_takes_all_that_is_below_the_open_folder(opened, monkeypatch, how):
    names = ["Old/Part 10.mkv", "Old/Part 2.mkv", "Old/Best/Part 1.mkv", "New/x.mkv", "New/y.mkv"]
    kodi = opened(*(film(n, FILMS + name) for n, name in enumerate(names)))
    monkeypatch.setattr(kodi.module, "TREES", {})
    kodi.press("Old")
    kodi.module.COMMANDS["folder_play"](how)
    (files, shuffled), = kodi.played
    wanted = [FILMS + name for name in ("Old/Best/Part 1.mkv", "Old/Part 2.mkv", "Old/Part 10.mkv")]
    assert shuffled is (how == "shuffled") and (sorted(files) == sorted(wanted) if shuffled else files == wanted)


def test_play_of_a_folder_of_shows_goes_by_season_and_episode(opened):
    kodi = opened(shows=[show(1, 2, 0), show(2, 1, 0), show(3, 1, 0)], sources=[("/tv/", "TV")],
                  episodes=[episode(2, 1, "/tv/Kids/a.mkv"), episode(1, 1, "/tv/Kids/z.mkv"), episode(1, 2, "/tv/Kids/2/1.mkv"), episode(1, 3, "/tv/3.mkv")])
    kodi.skin["library"] = "shows"
    kodi.press("Kids")
    kodi.module.COMMANDS["folder_play"]("ordered")
    assert kodi.played == [(["/tv/Kids/z.mkv", "/tv/Kids/a.mkv", "/tv/Kids/2/1.mkv"], False)]


@pytest.mark.parametrize("picked, played", [(-1, []), (0, [False]), (1, [True])])
def test_a_long_press_on_a_folder_offers_play_and_shuffle(two_levels, monkeypatch, picked, played):
    asked = []
    monkeypatch.setattr(two_levels.module.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=lambda entries: asked.append((two_levels.props["menu.title"], entries)) or picked), raising=False)
    two_levels.at = two_levels.names().index("Old ones")
    two_levels.module.COMMANDS["menu"]("")
    assert asked == [("Old ones", ["Play", "Shuffle"])] and not two_levels.props["menu.title"] and [shuffled for _, shuffled in two_levels.played] == played
    assert all(sorted(files) == [OLD + "Best/c.mkv", OLD + "Best/d.mkv", OLD + "a.mkv", OLD + "b.mkv"] for files, _ in two_levels.played)


@pytest.mark.parametrize("left, sources", [
    ([1, 2, 5, 6], None),
    ([5, 6], None),
    ([1, 2, 3, 4, 5, 6], [("/more/", "More")])], ids=["the folder", "the one above it too", "the source"])
def test_a_folder_that_goes_while_its_menu_is_open_plays_nothing_else(opened, monkeypatch, left, sources):
    films = [film(1, OLD + "a.mkv"), film(2, OLD + "b.mkv"), film(3, OLD + "Best/c.mkv"), film(4, OLD + "Best/d.mkv"), film(5, "/more/e.mkv"), film(6, "/more/f.mkv")]
    kodi = opened(*films, sources=[(FILMS, "Films"), ("/more/", "More")])
    kodi.press("Films")
    kodi.press("Old ones")
    kodi.at = kodi.names().index("Best")

    def answered(entries):
        kodi.films = [one for one in films if one["movieid"] in left]
        kodi.sources = sources or kodi.sources
        return 0

    monkeypatch.setattr(kodi.module.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=answered), raising=False)
    kodi.module.COMMANDS["menu"]("")
    assert kodi.played == [([], False)]


def test_play_in_the_header_of_a_folder_that_has_gone_plays_nothing_else(two_levels):
    two_levels.press("Old ones")
    two_levels.press("Best")
    two_levels.films = [one for one in two_levels.films if one["movieid"] not in (3, 4)]
    two_levels.module.COMMANDS["folder_play"]("ordered")
    assert two_levels.played == [([], False)]


def test_a_step_between_the_pages_has_no_menu(opened, monkeypatch):
    kodi = opened(*(film(n, f"/films/{n}.mkv") for n in range(121)))
    monkeypatch.setattr(kodi.module.xbmcgui, "Dialog", None, raising=False)
    kodi.at = kodi.names().index("Load more")
    kodi.module.COMMANDS["menu"]("")
    assert not kodi.builtins


def test_the_folders_chosen_for_a_library_hold(opened, monkeypatch):
    kodi = opened(shows=[show(1, 1, 0), show(2, 1, 0)], sources=[("/tv/", "TV")], episodes=[episode(1, 1, "/tv/a/1.mkv"), episode(2, 2, "/tv/b/1.mkv")])
    libraries_are(monkeypatch, kodi.module, {"shows": ["/tv/a/"], "movies": ["/kids/"]})
    kodi.skin["library"] = "shows"
    assert kodi.names() == ["Show 1"]
    kodi.module.PAGES["folders"]({"library": "movies"})
    assert next(params["filter"] for method, params in kodi.asked if method.endswith("GetMovies")) == {"field": "path", "operator": "startswith", "value": "/kids/"}


def test_an_own_library_of_shows_has_tiles_of_shows(opened, monkeypatch):
    kodi = opened(film(1, "/films/1.mkv"), shows=[show(1, 1, 0)], sources=[("/tv/", "TV")], episodes=[episode(1, 1, "/tv/a/1.mkv")])
    own = libraries.add("shows", "tags", ["Anime"], libraries.sound({}))
    libraries_are(monkeypatch, kodi.module, state=own)
    (address, item, opens), = kodi.module.PAGES["folders"]({"library": "own1"})
    assert (address, item.label, opens) == ("videodb://tvshows/titles/1/", "Show 1", True) and [*kodi.each] == ["VideoLibrary.GetTVShowDetails"]
    libraries_are(monkeypatch, kodi.module)
    assert kodi.module.PAGES["folders"]({"library": "own1"}) == [], "deleted meanwhile"


def test_an_unknown_library_and_one_without_titles_have_no_tiles(opened):
    kodi = opened()
    assert kodi.module.PAGES["folders"]({"library": "movies"}) == [] == kodi.module.PAGES["folders"]({})


# the tab

@pytest.fixture
def tab(two_levels, monkeypatch):
    two_levels.trees = []
    monkeypatch.setattr(two_levels.module, "show_tree", lambda keep="": two_levels.trees.append(keep))
    two_levels.module.COMMANDS["tab"]("folders")
    return two_levels


def test_the_tab_of_folders_is_kept_for_its_library(tab):
    assert tab.skin == {"library_tab": "folders", "tab_movies": "folders"} and tab.trees == []
    tab.module.COMMANDS["opened"]("shows")
    assert "library_tab" not in {name for name, value in tab.skin.items() if value}
    tab.module.COMMANDS["opened"]("movies")
    assert tab.skin["library_tab"] == "folders"


def test_tiles_or_tree_is_one_choice_for_all_libraries(tab):
    tab.module.COMMANDS["folder_view"]("tree")
    assert tab.flags == {"folder_tree"} and tab.trees == ["keep"]
    tab.module.COMMANDS["opened"]("shows")
    assert tab.trees == ["keep"], "another tab"
    tab.module.COMMANDS["tab"]("folders")
    assert tab.trees == ["keep"] * 2
    tab.module.COMMANDS["tab_sync"]()
    assert tab.trees == ["keep"] * 3, "the window opens anew"
    tab.module.COMMANDS["folder_view"]("tiles")
    tab.module.COMMANDS["tab"]("folders")
    assert not tab.flags and len(tab.trees) == 3


@pytest.mark.parametrize("leave", [("tab", ""), ("tab", "folders"), ("opened", "shows"), ("genre", "Drama")])
def test_the_place_is_forgotten_with_the_tab_and_with_the_library(tab, leave):
    tab.press("Old ones")
    tab.module.COMMANDS[leave[0]](leave[1])
    assert tab.place() == ("", "", "", "")


@pytest.mark.parametrize("back", [("opened", "movies"), ("opened", ""), ("tab_sync", "")])
def test_the_place_is_kept_while_the_library_and_the_tab_stay(tab, back):
    tab.press("Old ones")
    tab.module.COMMANDS[back[0]](back[1])
    assert tab.place()[1] == "Old ones"


def test_a_library_that_came_another_way_forgets_the_place(tab):
    tab.press("Old ones")
    tab.skin["library"] = "shows"
    tab.module.COMMANDS["tab_sync"]()
    assert tab.place() == ("", "", "", "")


@pytest.mark.parametrize("library", ["", "shows"])
@pytest.mark.parametrize("owner", ["", "movies", "shows"])
def test_the_old_view_of_folders_becomes_the_tab_with_the_tree_once(two_levels, monkeypatch, library, owner):
    trees, kodi = [], two_levels
    monkeypatch.setattr(kodi.module, "show_tree", lambda keep="": trees.append(keep))
    kodi.skin = {name: value for name, value in {"library": library, "grouping_movies": "folders", "grouping_shows": "folders", "grouping_own1": "x", "tab_shows": "genres"}.items() if value}
    kodi.props["tab.owner"] = owner
    kodi.module.COMMANDS["tab_sync"]()
    assert kodi.skin == {**({"library": library} if library else {}), "library_tab": "folders", "tab_movies": "folders", "tab_shows": "folders", "grouping_own1": "x"}
    assert kodi.flags == {"folder_tree"} and trees == ["keep"]
    kodi.module.COMMANDS["folder_view"]("tiles")
    kodi.module.COMMANDS["tab"]("genres")
    kodi.module.COMMANDS["tab_sync"]()
    assert not kodi.flags and kodi.skin["library_tab"] == "genres"


def test_a_library_that_opens_asks_no_label_for_each_library_there_can_be(two_levels):
    """Kodi loads the page at that moment, see kodi.skin_strings."""
    two_levels.module.COMMANDS["tab_sync"]()
    assert two_levels.by_label and not [name for name in two_levels.by_label if name.startswith("grouping_")]


def test_the_grouping_no_longer_knows_folders(two_levels):
    two_levels.module.COMMANDS["grouping"]("folders")
    assert not two_levels.skin and "tree.library" not in two_levels.props


def test_the_way_up_is_told_together_with_the_list_it_belongs_to(two_levels):
    two_levels.press("Old ones")
    told = json.loads(two_levels.props["folder.shown"])
    assert told["above"] == {"at": "", "name": "", "source": "", "page": 1, "tile": 0}


def test_many_changes_at_once_make_the_tiles_anew_once(two_levels):
    """Every change of the address starts a Python of its own. A show of 60 episodes that is marked as watched tells of each of them."""
    before = two_levels.props.get("folder.stamp")
    for _ in range(60):
        two_levels.module.invalidate_trees(items=False)
    assert two_levels.props.get("folder.stamp") == before
    two_levels.module.stamp_tiles()
    stamp = two_levels.props["folder.stamp"]
    two_levels.module.stamp_tiles()
    assert stamp and stamp != before and two_levels.props["folder.stamp"] == stamp
