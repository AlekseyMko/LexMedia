"""lm.pages.kept says which destinations were left on a page. A place of the side menu knows its destination only by a string of the skin, and Kodi cannot ask for a
property by a name that a string says."""
import pytest
from test_page_asked_last import pages  # noqa: F401 - the fixture


def kept(pages):  # noqa: F811
    held = {name.partition(".")[2] for name, value in pages.area.props.items() if name.startswith("pages.") and name != "pages.kept" and value}
    said = pages.area.props.get("pages.kept", "").split()
    assert len(said) == len({*said}) and {*said} == held
    return held


@pytest.fixture
def left_on(pages, monkeypatch):  # noqa: F811
    """A page that is opened out of a destination."""
    def opened(owner, kind="movie", ident=1):
        pages.open = False
        monkeypatch.setattr(pages.module, "page_owner", lambda: owner)
        pages.module.open_page(kind, ident)
    return opened


def test_every_destination_with_a_page_is_named(pages, left_on):  # noqa: F811
    for number, owner in enumerate(("movies", "own1", "search", "home", "movies"), 1):
        left_on(owner)
        assert owner in kept(pages) and len(kept(pages)) == min(number, 4)


def test_the_last_back_and_the_entry_of_the_section_itself_forget_only_theirs(pages, left_on):  # noqa: F811
    for owner in ("shows", "own8", "movies"):
        left_on(owner)
    pages.module.back()
    assert kept(pages) == {"shows", "own8"}
    pages.module.COMMANDS["page_forget"]("own8")
    assert kept(pages) == {"shows"}
    left_on("shows", "tvshow", 7)
    pages.module.page_done()
    assert kept(pages) == set()


@pytest.mark.parametrize("owner", ["cartoons", "own3"])
def test_a_kept_page_comes_back_in_its_own_library(pages, left_on, owner):  # noqa: F811
    left_on(owner)
    left_on("movies")
    pages.area.builtins.clear()
    pages.module.page_restore(owner)
    assert f"Skin.SetString(library,{owner})" in pages.area.builtins
