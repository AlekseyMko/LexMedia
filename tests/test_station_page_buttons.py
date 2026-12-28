"""The buttons of a station's page stand side by side in every language. What takes the press on Listen is as wide as what is drawn."""
import re

import pytest
from builder.assemble import LANGUAGES, said, text_width
from kodi_walk import decided, drawn

LISTEN, RUNS, SONGS, DOTS = 604, "$EXP[lm_page_runs]", 610, 608
WORDS = {False: 31404, True: 31416}


@pytest.fixture
def page(skin_built):
    root = drawn(skin_built, "MyMusicNav.xml")
    return root, {child: parent for parent in root.iter() for child in parent}


def control(root, number):
    return next(one for one in root.iter("control") if one.get("id") == str(number))


def left(page, one, facts):
    """Where a control begins, with the slides that hold now."""
    _, parents = page
    found = 0
    while one is not None:
        found += float(one.findtext("left", "0")) if one.tag == "control" else 0
        for slide in one.findall("animation[@effect='slide']"):
            if decided(slide.get("condition").replace(RUNS, "runs"), facts.__contains__):
                found += float(slide.get("end").split(",")[0])
        one = parents.get(one)
    return found


def width_of_listen(root, language, runs, scale):
    """As Kodi sets it: a button with a width of its own keeps it, one with <width min> is as wide as its text and the room at both sides."""
    button = control(root, LISTEN)
    width = button.find("width")
    if width.text != "auto":
        return float(width.text)
    word = text_width(said(WORDS[runs], language), 14, 0.1, bold=True) * scale + 2 * float(button.findtext("textoffsetx"))
    return min(max(word, float(width.get("min"))), float(width.get("max")))


@pytest.mark.parametrize("songs", [False, True])
@pytest.mark.parametrize("runs", [False, True])
@pytest.mark.parametrize("language", [language for language, _ in LANGUAGES])
def test_listen_does_not_reach_the_button_after_it(page, scale, monkeypatch, language, runs, songs):
    root, _ = page
    facts = {"true", *(["runs"] if runs else []), *([] if songs else ["String.IsEmpty(Window(home).Property(lm.page.songs))"])}
    after = control(root, f"{SONGS if songs else DOTS}{language}")
    begins = left(page, after, facts) - left(page, control(root, LISTEN), facts)
    width = width_of_listen(root, language, runs, scale)
    assert 0 < width <= begins
    drawn_to = text_width(said(WORDS[runs], language), 14, 0.1, bold=True) * scale + 64 * scale
    assert width == pytest.approx(drawn_to, abs=1), "a press on the whole of the button that is drawn"


def test_what_stands_after_listen_is_asked_first(page):
    """Kodi asks the controls from the last one drawn, so nothing of Listen may lie over its neighbours, however a font is measured."""
    order = [one.get("id") or "" for one in page[0].iter("control")]
    assert order.index(str(LISTEN)) < min(place for place, number in enumerate(order) if re.fullmatch(r"60[58]\d+|610\d+", number))


def test_the_word_that_gives_the_width_is_not_seen_twice(page):
    button = control(page[0], LISTEN)
    assert {button.findtext("textcolor"), button.findtext("focusedcolor")} == {"00FFFFFF"} and button.findtext("font") == "lm_music_row"
