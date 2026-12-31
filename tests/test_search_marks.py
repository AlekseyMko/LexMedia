"""The watched mark and the progress on the results of the search, as on the pages of the libraries."""
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

HALF = {"position": 600.0, "total": 1200.0}


def row_of(area, kind):
    return next(row for row in range(area.module.search.ROWS) if area.props.get(f"r.{row}.kind") == kind)


def marks(area, kind):
    row = row_of(area, kind)
    return area.props[f"r.{row}.seen"], area.props[f"r.{row}.played"]


def video(area, kind, **more):
    area.library.video[{"movie": "Movie", "tvshow": "TVShow", "episode": "Episode"}[kind]][0].update(more)


@pytest.mark.parametrize("kind", ["movie", "episode"])
@pytest.mark.parametrize("more, shown", [
    ({"playcount": 0}, ("", "")),
    ({"playcount": 2}, ("1", "")),
    ({"playcount": 0, "resume": HALF}, ("", "25")),
    ({"playcount": 1, "resume": HALF}, ("", "25")),  # seen before and begun again: the bar alone, as in the library
    ({"playcount": 1, "resume": {"position": 0.0, "total": 0.0}}, ("1", "")),
    ({"resume": {"position": 1.0, "total": 9000.0}}, ("", "1"))])
def test_a_film_and_an_episode_have_their_mark_or_their_bar(area, kind, more, shown):
    video(area, kind, **more)
    area.module.show_results("cat")
    assert marks(area, kind) == shown


@pytest.mark.parametrize("seen, shown", [(0, ("", "")), (3, ("", "")), (5, ("1", ""))])
def test_a_show_has_the_mark_once_all_its_episodes_are_watched(area, seen, shown):
    video(area, "tvshow", episode=5, watchedepisodes=seen, playcount=int(seen == 5))
    area.module.show_results("cat")
    assert marks(area, "tvshow") == shown


def test_other_kinds_have_no_mark(area):
    area.module.show_results("cat")
    assert {marks(area, kind) for kind in ("song", "album", "artist", "channel", "person")} == {("", "")}


def test_the_mark_follows_while_a_result_has_the_focus(area, monkeypatch):
    """Back from an episode, or after its menu: the same rows with their new marks, though the results are kept."""
    module = area.module
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition in ("Window.IsActive(1107)", module.ON_A_RESULT))
    module.find()
    names = [area.props[f"r.{row}.name"] for row in range(5)]
    assert marks(area, "episode") == ("", "")
    video(area, "episode", playcount=1)
    module.invalidate_trees(items=False)
    area.calls.clear()
    module.find()
    assert marks(area, "episode") == ("1", "")
    assert [area.props[f"r.{row}.name"] for row in range(5)] == names
    assert not {"VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes"} & set(area.calls)
    assert not area.props["q.stale"]


def test_the_bar_goes_with_a_place_taken_away_in_the_item_menu(area, monkeypatch):
    """Kodi announces a new watched mark, but no change of the place to go on from."""
    module = area.module
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition in ("Window.IsActive(1107)", module.ON_A_RESULT))
    monkeypatch.setattr(module.area_home, "refresh", lambda what: None)
    monkeypatch.setattr(module, "page_is_open", lambda: False)
    video(area, "episode", resume=HALF)
    module.find()
    assert marks(area, "episode") == ("", "25")
    video(area, "episode", resume={"position": 0.0, "total": 0.0})
    module.changed()
    module.find()
    assert marks(area, "episode") == ("", "")


def test_the_marks_wait_for_the_end_of_a_scan(area, monkeypatch):
    """A scan announces every film; the rows are not drawn anew with each of them."""
    module, on = area.module, {"Window.IsActive(1107)"}
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition in on)
    module.find()
    on.add("Library.IsScanningVideo")
    video(area, "movie", playcount=1)
    module.invalidate_trees(items=False)
    area.calls.clear()
    module.find()
    assert not area.calls
    module.invalidate_trees()  # the end of the scan, which Kodi tells while it still counts as running
    module.find()
    assert marks(area, "movie") == ("1", "")


@pytest.mark.parametrize("over", ["System.HasVisibleModalDialog", "another window"])
def test_a_mark_is_not_lost_when_the_rows_are_drawn_under_a_dialog(area, monkeypatch, over):
    """The item menu opens, or a result, while the rows are drawn: they are given up then and drawn once the search is back."""
    module, on = area.module, {"Window.IsActive(1107)", area.module.ON_A_RESULT}
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition in on)
    module.find()
    video(area, "episode", playcount=1)
    module.invalidate_trees(items=False)
    described = module.described

    def interrupted(kind, item):
        on.discard("Window.IsActive(1107)") if over == "another window" else on.add(over)
        return described(kind, item)

    monkeypatch.setattr(module, "described", interrupted)
    module.find()
    assert marks(area, "episode") == ("", "")
    monkeypatch.setattr(module, "described", described)
    on.discard(over)
    on.add("Window.IsActive(1107)")
    module.find()
    assert marks(area, "episode") == ("1", "")


def test_a_change_told_between_two_steps_of_a_row_does_not_end_the_search(area, monkeypatch):
    """Kodi tells of a change in another thread."""
    module = area.module

    class Told(dict):
        def __contains__(self, key):
            found = super().__contains__(key)
            module.search_changed()
            return found

    module.show_results("cat")
    monkeypatch.setattr(module, "SEARCH_DETAILS", Told(module.SEARCH_DETAILS))
    row = module.described("episodes", {"episodeid": 4})
    assert row["showtitle"] == "Cat show"


def test_a_change_told_while_another_text_is_searched_is_not_lost(area, monkeypatch):
    """The new text is taken back before its results are drawn, so the old rows stay, and they are stale."""
    module = area.module
    module.find()
    found_for = module.found_for

    def told(*given):
        video(area, "episode", playcount=1)
        module.invalidate_trees(items=False)
        return found_for(*given)

    monkeypatch.setattr(module, "found_for", told)
    described = module.described
    monkeypatch.setattr(module, "described", lambda kind, item: area.field.__setitem__(0, "cat") or described(kind, item))
    area.field[0] = "cat e"
    assert not module.show_results("cat e")
    monkeypatch.setattr(module, "found_for", found_for)
    module.find()
    assert marks(area, "episode") == ("1", "")


def test_the_search_runs_again_when_a_mark_has_changed():
    timers = ET.parse(LIB.parents[2] / "src/areas/library/timers.xml").getroot()
    timer = next(node for node in timers if node.findtext("name") == "lm_search")
    stale = "String.IsEmpty(Window(home).Property(lm.q.stale))"
    assert f" | !{stale}]" in timer.findtext("start") and f" + {stale}]" in timer.findtext("stop")


def test_the_marks_are_drawn_on_the_posters_and_can_be_hidden():
    from builder.assemble import names
    from builder.template import fill

    root = ET.fromstring(fill((LIB.parents[2] / "src/areas/library/windows/Custom_1107_SearchDialog.xml").read_text(), names()))
    for row in (0, 47):
        result = root.find(f".//control[@id='{7300 + row}']")
        check = next(control for control in result.iter("control") if control.findtext("texture") == "lexmedia/watched.png")
        assert check.findtext("visible") == f"!String.IsEmpty(Window(home).Property(lm.r.{row}.seen)) + !Skin.HasSetting(hide_watched_marks)"
        bar = next(control for control in result.iter("control") if "played_" in control.findtext("texture", ""))
        assert f"$INFO[Window(home).Property(lm.r.{row}.played)" in bar.findtext("texture")


def test_with_very_many_hits_every_kind_still_has_its_rows(area):
    search = area.module.search
    rows = search.grouped({kind: list(range(100)) for kind in search.KINDS})
    assert len(rows) == search.ROWS and Counter(kind for kind, *_ in rows) == dict.fromkeys(search.KINDS, 6)
    assert len(search.grouped({"people": list(range(100))}, "people")) == search.ROWS


@pytest.mark.parametrize("hits, rows", [
    ({"movies": 100}, {"movies": 15}), ({"movies": 100, "shows": 100, "episodes": 100, "people": 100}, {"movies": 15, "shows": 10, "episodes": 8, "people": 6}),
    ({"movies": 3, "shows": 100, "episodes": 100, "artists": 100, "albums": 100, "songs": 100, "people": 100, "stations": 1}, {"movies": 3, "shows": 10, "episodes": 8, "artists": 6, "albums": 6, "songs": 8, "people": 6, "stations": 1})])
def test_what_one_kind_leaves_goes_to_the_others(area, hits, rows):
    search = area.module.search
    found = search.grouped({kind: list(range(count)) for kind, count in hits.items()})
    assert Counter(kind for kind, *_ in found) == rows and [first for _, first, _ in found].count(True) == len(rows)
