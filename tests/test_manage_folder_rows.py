import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder.areas import settings, shared  # noqa: E402

LIFTED = "Window(home).Property(lm.settings.lifted)"
ORDER = "Skin.String(library_order)"
WAY = "SetProperty(lm.settings.way,{},home)"  # the level that a key leads to


@pytest.fixture(scope="module", params=["xml", "uhd"])
def drawn(request):
    return ET.fromstring(f"<controls>{settings.surface_xml(request.param)}</controls>")


def holds(condition, values):
    for kind, place, key, meaning in re.findall(r'<expression name="lm_(library|order)_(\d)_(\w+)">(.*?)</expression>', settings.place_expressions()):
        condition = condition.replace(f"$EXP[lm_{kind}_{place}_{key}]", f"[{meaning}]")
    text = re.sub(r"String\.IsEqual\(((?:Skin\.String|Window\(home\)\.Property)\([\w.]+\)),([^)]*)\)", lambda found: str(values.get(found[1], "") == found[2]), condition)
    text = re.sub(r"String\.IsEmpty\(((?:Skin\.String|Window\(home\)\.Property)\([\w.]+\))\)", lambda found: str(not values.get(found[1])), text)
    text = re.sub(r"Skin\.HasSetting\((\w+)\)", lambda found: str(bool(values.get(found[1]))), text).replace("Player.HasAudio", "False")
    for sign, word in (("!", " not "), ("[", "("), ("]", ")"), ("|", " or "), ("+", " and "), ("true", "True")):
        text = text.replace(sign, word)
    return eval(text.strip(), {"__builtins__": {}})


def pressed(root, number, tag, values):
    button = root.find(f".//control[@id='{number}']")
    return [node.text for node in button.findall(tag) if holds(node.get("condition", "true"), values)]


@pytest.mark.parametrize("digits", ["", *shared.orders()])
def test_ok_on_a_library_shows_and_hides_the_one_that_stands_there(drawn, digits):
    rows = [row for row in settings.page_rows("manage_libraries") if row["id"].startswith("library_") and row["shape"] == "switch"]
    wanted = settings.places(digits or shared.ORDER_DEFAULT, True)
    assert wanted.index("cartoons") == wanted.index("movies") + 1
    for row, key in zip(rows, wanted, strict=True):
        assert pressed(drawn, row["control"], "onclick", {ORDER: digits}) == [f"Skin.ToggleSetting(hide_{key})"]
        assert holds(row["state"], {ORDER: digits}) and not holds(row["state"], {ORDER: digits, f"hide_{key}": True})
        assert pressed(drawn, row["control"], "onright", {}) == ["noop"]


def test_ok_takes_a_library_up_and_puts_it_down(drawn):
    first = settings.first_control("library_order")
    assert pressed(drawn, first, "onclick", {}) == ["Skin.SetString(library_order,1342)", "SetProperty(lm.settings.lifted,1342,home)"]
    assert pressed(drawn, first, "onclick", {ORDER: "4213"}) == ["SetProperty(lm.settings.lifted,$INFO[Skin.String(library_order)],home)"]
    assert pressed(drawn, first, "onclick", {ORDER: "4213", LIFTED: "1342"}) == ["LexMedia(put_down)"]


def test_up_and_down_carry_only_a_library_that_is_up(drawn):
    first = settings.first_control("library_order")
    assert pressed(drawn, first + 1, "onup", {ORDER: "4213"}) == [WAY.format(2), str(first)]
    assert pressed(drawn, first + 1, "onup", {ORDER: "4213", LIFTED: "4213"}) == [WAY.format(2), "Skin.SetString(library_order,2413)", str(first)]
    assert pressed(drawn, first + 1, "ondown", {ORDER: "4213", LIFTED: "4213"}) == [WAY.format(2), "Skin.SetString(library_order,4123)", str(first + 2)]
    assert pressed(drawn, first, "onup", {ORDER: "4213", LIFTED: "4213"}) == pressed(drawn, first + 3, "ondown", {ORDER: "4213", LIFTED: "4213"}) == [WAY.format(2), "noop"]


def test_left_and_back_put_a_library_down_and_stay(drawn):
    first = settings.first_control("library_order")
    for number in range(first, first + 4):
        for tag in ("onleft", "onback"):
            assert pressed(drawn, number, tag, {LIFTED: "1342"}) == ["LexMedia(put_down)", str(settings.list_of("library_order"))]
            assert pressed(drawn, number, tag, {}) == [WAY.format(1), str(settings.above("library_order"))]


def test_the_folders_of_every_library_have_a_row(drawn):
    clicks = {pressed(drawn, row["control"], "onclick", {})[0] for row in settings.page_rows("library_folders")}
    assert clicks == {f"LexMedia(library_folders,{key})" for key in ("movies", "cartoons", "series", "music")}
    radio = next(row for row in settings.page_rows("general") if row["id"] == "station_songs")
    assert radio["click"] == "LexMedia(library_folders,radio)"
