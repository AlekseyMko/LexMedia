import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import segments  # noqa: E402


def episode(season, number):
    return {"season": season, "episode": number, "title": f"Part {number}", "file": f"/{season}-{number}.mkv"}


@pytest.mark.parametrize("name, kind", [("Intro", "intro"), ("Introduction", "intro"), ("OP", "intro"), ("op 2", "intro"), ("Opening Credits", "intro"), ("Credits", "credits"),
                                        ("ED", "credits"), ("Ending", "credits"), ("Outro", "credits"), ("Chapter 1", ""), ("Edward", ""), ("Introspection", ""), ("", "")])
def test_chapter_names(name, kind):
    assert segments.kind_of(name) == kind


INTROS = [
    "Intro Credits", "Intro Song", "Intro Sequence", "Intro/Opening", "Intro", "INTRO", "Intro:", "Intro Start", "01 Intro", "Introduction", "Series Intro", "NF Intro",
    "OP", "OP1", "OP 2", "OP1a", "OP 1v2", "ＯＰ", "[OP]", "♪ OP", "01. OP", "NCOP", "NCOP1", "NC OP", "Creditless Opening", "OP - 1", "OP: Black & White",
    "Opening", "Opening 2", "Opening Start", "Opening Credits", "Opening Titles", "Opening Theme", "Opening Song", "Opening Sequence", "Opening - Koi Kaze",
    "Opening (Song)", "Opening Credits/Skyfall", 'Opening Credits ("Twas a Long Time Ago...")', "Chapter 2: Opening", "Main Title", "Main Titles", "1. Main Titles",
    "Title Sequence", "Theme Song", "OP/Opening",
    "Заставка", "Опенинг", "Опенинг 1", "Интро", "Начальные титры", "Вступительные титры",
    "Опенінг", "Інтро",
    "Vorspann",
    "Générique de début", "Générique d'ouverture", "Générique début",
    "Cabecera", "Apertura", "Créditos iniciales", "Créditos de apertura",
    "Abertura", "Créditos iniciais", "Créditos de abertura",
    "Sigla", "Sigla iniziale", "Titoli di testa",
    "Czołówka", "Napisy początkowe",
    "Úvodní znělka",
    "Begintune", "Begingeneriek",
    "Giriş jeneriği", "Açılış jeneriği", "GİRİŞ JENERİĞİ",
    "オープニング", "オープニングテーマ", "ｵｰﾌﾟﾆﾝｸﾞ", "Ōpuningu (オープニング) - Opening", "オーぺニング // Opening",
    "片头", "片頭", "片头曲",
    "오프닝", "오프닝 크레딧",
]
CREDIT_NAMES = [
    "Outro Credits", "Outro Song", "Ending Sequence", "ED", "ED1", "ED 2", "ED2v2", "♪ ED", "NCED", "ED - Song", "ED - Insert", "ED / Nyaa Shougi Ondo 1",
    "Ending", "Ending 2", "Ending Start", "Ending Theme", "Ending Song", "Ending - Futari Dakara", "Ending Credits", "Ending Titles",
    "Credits", "CREDITS", "Credit", "Credits:", "Credits Start", "The Credits", "End Credits", "End credits", "28. End Credits / Конец", "Closing Credits", "Final Credits",
    "NF Credits", "End Titles", "End Title", "Closing Titles", "Closing", "Outro", "Staff Roll", "Staff Credits", "Credits Roll", "05: Credits",
    "Титры", "ТИТРЫ", "Финальные титры", "Конечные титры", "Заключительные титры", "Эндинг", "Эндинг 2", "Аутро",
    "Титри", "Фінальні титри",
    "Abspann", "Nachspann",
    "Générique", "Générique de fin", "Générique fin",
    "Créditos", "Créditos finales",
    "Créditos finais", "Encerramento",
    "Titoli di coda", "Sigla finale",
    "Napisy końcowe",
    "Závěrečné titulky",
    "Aftiteling", "Eindgeneriek",
    "Jenerik", "Kapanış jeneriği", "Son jenerik",
    "エンディング", "エンディング // Ending", "エンドロール", "スタッフロール", "Sutaffu Kurejitto (スタッフ・クレジット) - Staff Credits",
    "片尾", "片尾曲",
    "엔딩", "엔딩 크레딧",
]
NEITHER = [
    "", "Chapter 01", "Chapter 1", "Part A", "Part B", "Episode", "Story", "Prologue", "Prolog", "Пролог", "Avant", "アバン", "Cold Open", "Teaser", "Recap",
    "Previously on Lost", "Ранее в сериале", "Preview", "Next", "Next Episode Preview", "PV", "Epilogue", "Epilog", "Эпилог", "Eyecatch", "Title", "Title Card", "Theme",
    "The End", "End", "Конец", "Fin", "End Card", "Studio Logo", "Opening End", "Opening: End", "Intro End", "Ending End", "Credits End", "Credits: End",
    "Post-Credits Scene", "Post-Credit", "Post Credits", "Mid-Credits Scene", "After Credits", "After the Credits", "Credits Scene", "End Credits Scene", "Stinger", "片尾彩蛋",
    "Opening Night", "The Opening", "Grand Opening", "Opening Scene", "Opening the Vault", "Opening & Welcome", "Opening - Part A", "Opening/Ending",
    "Proclamation of a meeting opening", "Photo Op", "Tokyo OP", "Opera", "Operation Overlord", "Intro Scene", "Intro - What Is the Drama About?", "Introduction to Tosca",
    "Introdução", "An Introduction", "The Ending", "Happy Ending", "Bad Ending", "Alternate Ending", "Ending the War for Good", "Never Ending Story", "Reunion - Ending",
    "2024 - Ending", "Extra Credit", "Credit Card", "Credit Where It's Due", "The Credits Union Heist", "Closing Day", "Closing Time", "Ed Gein", "Meet Ed", "ED-209",
    "Ed Sheeran", "Edge", "Edward", "Wedding", "Part B + ED", "Part B (ED)", "Chapter 60 & ED", "ED & Preview", "Finale & Credits", "Epilogue/End Credits", "Субтитры",
    "Вступление", "Концовка", "Заставка на телефоне", "Без титров", "Сцена после титров", "Sigla misteriosa", "グランドオープニング", "オープニングナイト",
    "ハッピーエンディング", "エンディングノート", "开片头的人", "00:01:30.000",
]


@pytest.mark.parametrize("kind, name", [(kind, name) for kind, names in (("intro", INTROS), ("credits", CREDIT_NAMES), ("", NEITHER)) for name in names])
def test_the_whole_title_has_to_match(kind, name):
    assert segments.kind_of(name) == kind


def test_his_own_pattern_replaces_the_usual_one_and_a_broken_one_does_not():
    assert segments.kind_of("Titles", intro="^titles$") == "intro"
    assert segments.kind_of("Intro", intro="^titles$") == ""
    assert segments.kind_of("Intro", intro="(") == "intro"


def test_his_own_pattern_reads_the_name_as_it_is():
    assert segments.kind_of("ＯＰ", intro="^ＯＰ$") == "intro"
    assert segments.kind_of("ＯＰ", intro="^OP$") == ""


def test_his_own_pattern_is_not_asked_where_the_chapter_stands():
    nowhere = lambda kind: False
    assert segments.kind_of("Intro", placed=nowhere) == segments.kind_of("Credits", placed=nowhere) == ""
    assert segments.kind_of("Titles", intro="^titles$", placed=nowhere) == "intro"
    assert segments.kind_of("Titles", credits="^titles$", placed=nowhere) == "credits"
    assert segments.kind_of("Intro", intro="(", placed=nowhere) == ""


def ranges_of(*starts):
    """Player.Chapters for chapters that begin at these percents, the first of them at 0."""
    return ",".join(f"{before},{after}" for before, after in zip(starts, starts[1:]))


@pytest.mark.parametrize("name, number, title", [
    ("Part A", "02", "Part A"), ("", "02", "Chapter 2"), ("7", "02", "Chapter 2"), ("00:00:10.000", "2", "Chapter 2"), ("24 Hours", "3", "24 Hours"),
    ("Prologue", "00", ""), ("", "00", ""), ("", "", "")])
def test_a_chapter_is_called_as_in_the_list_of_kodi(name, number, title):
    assert segments.chapter_title(name, number, "Chapter {0:d}") == title


@pytest.mark.parametrize("start, placed", [(10, False), (74.9, False), (75, True), (99, True)])
def test_credits_stand_in_the_last_quarter(start, placed):
    assert segments.in_place("credits", 2, 2, ranges_of(0, start), 1000) is placed


@pytest.mark.parametrize("start, placed", [(0.1, True), (50, True), (50.1, False), (90, False)])
def test_an_intro_begins_in_the_first_half(start, placed):
    assert segments.in_place("intro", 2, 3, ranges_of(0, start, start + 5), 1000) is placed


@pytest.mark.parametrize("end, placed", [(28, True), (28.1, False)])
def test_an_intro_is_three_minutes_at_most(end, placed):
    assert segments.in_place("intro", 2, 3, ranges_of(0, 10, end), 1000) is placed


@pytest.mark.parametrize("duration, placed", [(360, True), (362, False)])
def test_the_last_chapter_ends_with_the_film(duration, placed):
    assert segments.in_place("intro", 2, 2, ranges_of(0, 50), duration) is placed


@pytest.mark.parametrize("ranges, duration", [("", 1000), (ranges_of(0, 10), 0)])
def test_without_ranges_or_a_length_the_name_alone_decides(ranges, duration):
    assert segments.in_place("credits", 2, 2, ranges, duration)
    assert segments.in_place("intro", 2, 2, ranges, duration)


def test_the_next_episode_crosses_the_season_and_leaves_specials_out():
    show = [episode(0, 1), episode(2, 1), episode(1, 2), episode(1, 1)]
    assert segments.following(show, 1, 1)["episode"] == 2
    assert segments.following(show, 1, 2) == episode(2, 1)
    assert segments.following(show, 2, 1) is None
    assert segments.following(show, 0, 1) is None


def test_it_waits_only_when_it_may_act_by_itself():
    modes = {"intro": "auto", "credits": ""}
    assert segments.wait_of("intro", modes, 7, 5, True) == 7
    assert segments.wait_of("credits", modes, 7, 5, True) is None
    assert segments.wait_of("next", modes, 7, 5, True) is None, "the credits are only offered to be skipped"
    modes["credits"] = "auto"
    assert segments.wait_of("next", modes, 7, 5, True) == 5
    assert segments.wait_of("next", modes, 7, 5, False) is None
    assert segments.wait_of("next", modes, 7, 0, True) == 0


def test_the_button_names_the_episode():
    assert segments.text_of("next", "en", episode(2, 3)) == "S2 E3 · Part 3"
    assert segments.text_of("intro", "ru") == "Пропустить заставку"


def test_the_countdown_shows_the_seconds_the_film_still_has():
    assert [segments.left_of_film(5, left) for left in (40, 5, 4, 1, 0)] == [5, 5, 4, 1, 1], "Kodi says 1 until the last picture"
    assert segments.left_of_film(5, None) == 1, "Kodi says nothing once no second is left"


def test_where_a_chapter_begins():
    ranges = "0.00000,6.66667,6.66667,44.44444,44.44444,83.33333"
    assert [round(segments.start_of(number, 4, ranges, 90)) for number in (1, 2, 3, 4, 5)] == [0, 6, 40, 75, 0]
    assert segments.start_of(2, 2, "", 90) == 0
