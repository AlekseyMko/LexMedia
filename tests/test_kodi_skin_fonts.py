import hashlib
import http.client
import io
import ssl
import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder import fonts  # noqa: E402

SCRIPTS = {
    "Japanese": "日本語ラルク", "Chinese": "中文红豆", "Korean": "한국어", "Thai": "ไทย", "Arabic": "العربية", "Hebrew": "עברית",
    "Devanagari": "हिन्दी", "Armenian": "Հայերեն", "Georgian": "ქართული", "Ethiopic": "አማርኛ", "Khmer": "ខ្មែរ", "Lao": "ລາວ",
    "Myanmar": "မြန်မာ", "Sinhala": "සිංහල", "Tibetan": "བོད་ཡིག", "Tamil": "தமிழ்", "Bengali": "বাংলা", "Symbols": "☀★♥♫✈→∑",
}


@pytest.fixture(scope="module", params=fonts.FACES)
def face(request, skin_out):
    return request.param, TTFont(fonts.merged(request.param)), TTFont(SKIN / f"src/fonts/NotoSans-{request.param}.ttf")


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_script_has_glyphs(face, script):
    cmap = face[1].getBestCmap()
    assert [char for char in SCRIPTS[script] if ord(char) not in cmap] == []


def test_latin_cyrillic_and_greek_are_noto_sans(face):
    _, merged, noto = face
    merged_map, noto_map = merged.getBestCmap(), noto.getBestCmap()
    merged_set, noto_set = merged.getGlyphSet(), noto.getGlyphSet()
    assert all(code in merged_map for code in noto_map)
    different = []
    for code, name in noto_map.items():
        if code == fonts.CURSOR:
            continue
        ours, theirs = DecomposingRecordingPen(merged_set), DecomposingRecordingPen(noto_set)
        merged_set[merged_map[code]].draw(ours)
        noto_set[name].draw(theirs)
        if ours.value != theirs.value or merged["hmtx"][merged_map[code]] != noto["hmtx"][name]:
            different.append(hex(code))
    assert different == []


def test_the_bar_is_drawn_as_a_text_cursor(face):
    """Kodi puts the character | into an input field as its cursor."""
    _, merged, noto = face
    cursor, bar = (font["glyf"][font.getBestCmap()[fonts.CURSOR]] for font in (merged, noto))
    capital = merged["glyf"][merged.getBestCmap()[ord("F")]]
    assert capital.yMin - cursor.yMin == cursor.yMax - capital.yMax > 0
    assert cursor.xMax - cursor.xMin == bar.xMax - bar.xMin
    advance, left = merged["hmtx"][merged.getBestCmap()[fonts.CURSOR]]
    assert left == advance - cursor.xMax == fonts.CURSOR_ROOM
    assert advance < noto["hmtx"][noto.getBestCmap()[fonts.CURSOR]][0] / 2


def test_line_metrics_and_box_are_pinned(face):
    _, merged, noto = face
    for table, fields in (("hhea", ("ascent", "descent", "lineGap")), ("head", ("xMin", "yMin", "xMax", "yMax", "unitsPerEm")),
                          ("OS/2", ("sTypoAscender", "sTypoDescender", "usWinAscent", "usWinDescent"))):
        assert {field: getattr(merged[table], field) for field in fields} == {field: getattr(noto[table], field) for field in fields}


def test_font_has_a_name_of_its_own_and_nothing_above_the_basic_plane(face):
    _, merged, _ = face
    assert merged["name"].getDebugName(1) == "LexMedia Sans"
    assert "Noto Sans" not in merged["name"].getDebugName(4)
    assert merged["maxp"].numGlyphs <= 65535
    assert max(merged.getBestCmap()) <= 0xFFFF


@pytest.fixture
def server(monkeypatch, tmp_path):
    """urlopen answers with the given bytes or errors, in turn; the pauses are recorded, not slept."""
    answers, pauses, asked = [], [], []

    def urlopen(url, timeout):
        asked.append(url)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(fonts, "CACHE", tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr("time.sleep", pauses.append)
    entry = {"url": "https://example.test/font.ttf", "sha256": hashlib.sha256(b"font").hexdigest()}
    return SimpleNamespace(answers=answers, pauses=pauses, asked=asked, fetch=lambda: fonts.fetch(entry))


def status(code):
    return urllib.error.HTTPError("https://example.test/font.ttf", code, "", {}, None)


@pytest.mark.parametrize("error", [urllib.error.URLError("no route"), TimeoutError(), ConnectionResetError(), ssl.SSLError(),
                                   http.client.IncompleteRead(b""), status(429), status(500), status(503)],
                         ids=["url", "timeout", "reset", "ssl", "cut off", "429", "500", "503"])
def test_a_passing_download_fault_is_tried_again(server, error):
    server.answers += [error, error, error, b"font"]
    assert server.fetch().read_bytes() == b"font"
    assert server.pauses == [2, 5, 10]


def test_the_fourth_failure_is_the_last(server):
    server.answers += [TimeoutError()] * 4
    with pytest.raises(TimeoutError):
        server.fetch()
    assert (len(server.asked), server.pauses) == (4, [2, 5, 10])


@pytest.mark.parametrize("answer, error", [(status(404), urllib.error.HTTPError), (status(403), urllib.error.HTTPError),
                                           (b"other", ValueError)], ids=["404", "403", "hash"])
def test_a_lasting_download_fault_fails_at_once(server, answer, error):
    server.answers += [answer, b"font"]
    with pytest.raises(error):
        server.fetch()
    assert (len(server.asked), server.pauses) == (1, [])


def test_a_font_of_another_fonttools_is_built_again(monkeypatch, tmp_path):
    built = []
    monkeypatch.setattr(fonts, "CACHE", tmp_path)
    monkeypatch.setattr(fonts, "build", lambda face, target: (built.append(face), target.touch()))
    fonts.merged("Bold")
    fonts.merged("Bold")
    assert built == ["Bold"]
    monkeypatch.setattr("fontTools.version", "0")
    fonts.merged("Bold")
    assert built == ["Bold", "Bold"]


def test_a_font_that_broke_off_is_not_in_the_cache(monkeypatch, tmp_path):
    def breaks_off(face, target):
        target.write_bytes(b"half")
        raise KeyboardInterrupt
    monkeypatch.setattr(fonts, "CACHE", tmp_path)
    monkeypatch.setattr(fonts, "build", breaks_off)
    with pytest.raises(KeyboardInterrupt):
        fonts.merged("Bold")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("link, shared", [("{}/main/.git/worktrees/tree", True), ("../main/.git/worktrees/tree", True), ("{}/main/.git/modules/tree", False),
                                          ("{}/gone/.git/worktrees/tree", False), ("/srv/lexmedia.git", False), (None, False)])
def test_a_linked_worktree_uses_the_cache_of_its_main_checkout(monkeypatch, tmp_path, link, shared):
    main, tree = tmp_path / "main/kodi-skin", tmp_path / "tree/kodi-skin"
    main.mkdir(parents=True)
    tree.mkdir(parents=True)
    if link:
        (tree.parent / ".git").write_text(f"gitdir: {link.format(tmp_path)}\n")
    monkeypatch.setattr(fonts, "ROOT", tree)
    assert fonts.usual_cache().resolve() == ((main if shared else tree) / "build/.cache").resolve()


CHILD = """import os
from pathlib import Path


def merged(face):
    if face == os.environ.get("FAILS"):
        raise SystemExit(1)
    (Path(os.environ["LEXMEDIA_CACHE"]) / "fonts" / face).touch()
"""


@pytest.fixture
def children(monkeypatch, tmp_path):
    """The cache of a prepare() whose processes import a stand-in: it only puts the face there, or fails for the one in FAILS."""
    cache = tmp_path / "cache/fonts"
    cache.mkdir(parents=True)
    (tmp_path / "builder").mkdir()
    (tmp_path / "builder/__init__.py").touch()
    (tmp_path / "builder/fonts.py").write_text(CHILD)
    monkeypatch.setattr(fonts, "ROOT", tmp_path)
    monkeypatch.setattr(fonts, "CACHE", cache)
    monkeypatch.setattr(fonts, "place", lambda face: cache / face)
    monkeypatch.delenv("FAILS", raising=False)
    return cache


def test_missing_faces_are_made_in_their_processes(children):
    fonts.prepare()
    assert sorted(path.name for path in children.iterdir()) == ["Bold", "Regular"]


def test_a_single_missing_face_is_left_to_merged(children):
    (children / "Bold").touch()
    fonts.prepare()
    assert [path.name for path in children.iterdir()] == ["Bold"]


def test_a_face_that_fails_in_its_process_is_an_error(children, monkeypatch):
    monkeypatch.setenv("FAILS", "Regular")
    with pytest.raises(ChildProcessError):
        fonts.prepare()
    assert [path.name for path in children.iterdir()] == ["Bold"]


@pytest.mark.usefixtures("skin_out")
def test_notice_names_the_licence():
    text = fonts.notice()
    assert "SIL Open Font License" in text and "Adobe" in text and "Noto Project Authors" in text
