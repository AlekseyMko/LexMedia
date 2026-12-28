"""A press in the folder tree of films and series is about the row that is seen. Kodi has the new rows at once and draws them up to a second later."""
from types import SimpleNamespace

import pytest
from drawn_tree import stamp

SHOWS = {"/a/": "A show", "/b/": "B show", "/c/": "C show"}
PLACES = [*SHOWS.values()]


def seasons(show):
    return [{"label": name, "file": f"{show}{name}/", "filetype": "directory"} for name in ("Season 1", "Season 2")]


@pytest.fixture
def tree(area, monkeypatch):
    module = area.module
    area.labels, area.screen, area.played, area.menus = {"Container(55).Position": "0"}, {}, [], []
    monkeypatch.setattr(module, "once", lambda act: act())
    monkeypatch.setattr(module, "current_library", lambda: "shows")
    monkeypatch.setattr(module, "TREES", {})
    monkeypatch.setitem(module.DRAWN, "tree", module.DrawnRows("tree"))
    monkeypatch.setattr(module, "read_folder", seasons)
    monkeypatch.setattr(module, "scoped_folder", lambda entries, indexed: entries)
    monkeypatch.setattr(module, "play_folder", lambda path, shuffled: area.played.append(path))
    monkeypatch.setattr(module.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=lambda _: area.menus.append(area.props["menu.title"]) or -1), raising=False)
    monkeypatch.setattr(module.xbmc, "getInfoLabel", lambda label: stamp(label, "tree", area.screen) or area.labels.get(label, ""), raising=False)
    module.tree_state("shows").update(indexed=set(), children={module.VIDEO_ROOT: [{"label": name, "file": path, "filetype": "directory"} for path, name in SHOWS.items()]})
    area.names = lambda: [area.props[f"tree.{at}.name"] for at in range(int(area.props["tree.count"]))]

    def draw():
        area.screen = dict(area.props)
        module.COMMANDS["tree_drawn"]("tree", area.props["tree.0.stamp"])

    def press(way, at):
        area.labels["Container(55).CurrentItem"] = str(at + 1 if way == "menu" else 1)
        {"ok": lambda: module.COMMANDS["tree_ok"](str(at)), "play": lambda: module.COMMANDS["tree_play"](str(at), "play"), "menu": module.tree_menu}[way]()

    def met(way):
        """The rows that presses this way have met so far."""
        return {"ok": [path for path in ("/a/", "/b/", "/c/", "/a/Season 1/", "/a/Season 2/") if path in module.tree_state("shows")["expanded"]], "play": area.played, "menu": area.menus}[way]

    area.draw, area.press, area.met = draw, press, met
    module.write_tree("shows")
    draw()
    monkeypatch.setattr(module, "TREE_REST", 0)
    return area


WAYS = pytest.mark.parametrize("way", ["ok", "play", "menu"])


@WAYS
def test_a_press_before_kodi_draws_the_new_rows_is_about_the_old_one(tree, way):
    tree.press("ok", 0)
    assert tree.names() == ["A show", "Season 1", "Season 2", "B show", "C show"]
    tree.press(way, 1)
    assert tree.met(way) == {"ok": ["/a/", "/b/"], "play": ["/b/"], "menu": ["B show"]}[way]


@WAYS
def test_a_press_on_a_row_that_has_just_come_there_does_nothing(tree, monkeypatch, way):
    """The hand was on its way to the row that stood there."""
    tree.press("ok", 0)
    tree.draw()
    monkeypatch.setattr(tree.module, "TREE_REST", 60)
    before = list(tree.met(way))
    tree.press(way, 1)
    assert tree.met(way) == before
    tree.press(way, 0)
    assert len(tree.met(way)) != len(before), "a row that has not moved"


@WAYS
def test_a_press_a_moment_later_is_about_the_new_row(tree, way):
    tree.press("ok", 0)
    tree.draw()
    tree.press(way, 1)
    assert tree.met(way) == {"ok": ["/a/", "/a/Season 1/"], "play": ["/a/Season 1/"], "menu": ["Season 1"]}[way]


def test_a_press_that_comes_before_the_drawing_is_noticed_does_nothing(tree):
    tree.press("ok", 0)
    tree.screen = dict(tree.props)
    tree.press("play", 1)
    assert not tree.played
    tree.press("play", 0)
    assert tree.played == ["/a/"]


@pytest.mark.parametrize("way, at", [("ok", 3), ("play", 3), ("menu", 3), ("menu", -1)])
def test_a_press_beside_the_rows_does_nothing(tree, way, at):
    tree.press(way, at)
    assert not tree.met(way)


def test_rows_of_one_name_are_told_apart(tree):
    for at in (2, 0):
        tree.press("ok", at)
        tree.draw()
    assert tree.names() == ["A show", "Season 1", "Season 2", "B show", "C show", "Season 1", "Season 2"]
    tree.press("ok", 0)
    tree.press("play", 5)
    assert tree.played == ["/c/Season 1/"]


def test_the_focus_goes_to_the_pressed_folder_where_it_is_now(tree):
    tree.press("ok", 0)
    tree.press("ok", 1)
    assert tree.names()[3] == "B show" and tree.builtins[-1] == "SetFocus(55,3,absolute)"


def test_rows_that_were_never_drawn_do_not_count_as_the_ones_before(tree, monkeypatch):
    """Two folders opened within a second: Kodi draws the second writing only."""
    tree.press("ok", 0)
    first = tree.props["tree.0.stamp"]
    tree.press("ok", 2)
    tree.screen = dict(tree.props)
    for writing in (first, tree.props["tree.0.stamp"]):
        tree.module.COMMANDS["tree_drawn"]("tree", writing)
    monkeypatch.setattr(tree.module, "TREE_REST", 60)
    tree.press("play", 1)
    assert not tree.played


def test_a_second_press_on_load_more_goes_no_page_further(tree, monkeypatch):
    monkeypatch.setattr(tree.module, "read_folder", lambda path: [{"label": f"Film {number}", "file": f"/{number}.mkv", "filetype": "file"} for number in range(1000)])
    tree.press("ok", 0)
    tree.draw()
    tree.press("ok", 300)
    second = tree.names()
    done = len(tree.builtins)
    tree.press("ok", 300)
    assert tree.names() == second and second[0] == "Back" and len(tree.builtins) == done
