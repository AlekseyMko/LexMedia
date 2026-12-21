import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import changelog  # noqa: E402

CHANGELOG = "# Changelog\n\n## Unreleased\n\n- Older entry.\n\n## 0.1.0\n\n- First release.\n"


def project(tmp_path, fragments):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG)
    folder = tmp_path / "changelog.d"
    folder.mkdir()
    (folder / "README.md").write_text("How to add an entry.\n")
    for name, text in fragments.items():
        (folder / name).write_text(text)
    return tmp_path


def test_fragments_join_unreleased_in_name_order_and_are_removed(tmp_path):
    root = project(tmp_path, {"b-search.md": "- Search keeps its cursor.\n", "a-home.md": "- Home keeps its focus.\n"})
    assert changelog.collect(root) == 2
    assert (root / "CHANGELOG.md").read_text() == (
        "# Changelog\n\n## Unreleased\n\n- Home keeps its focus.\n\n- Search keeps its cursor.\n\n- Older entry.\n\n"
        "## 0.1.0\n\n- First release.\n")
    assert sorted(path.name for path in (root / "changelog.d").iterdir()) == ["README.md"]


def test_no_fragments_leaves_the_changelog_alone(tmp_path):
    root = project(tmp_path, {})
    assert changelog.collect(root) == 0
    assert (root / "CHANGELOG.md").read_text() == CHANGELOG


def test_a_fragment_must_be_list_items(tmp_path):
    root = project(tmp_path, {"loose.md": "Search keeps its cursor.\n"})
    with pytest.raises(ValueError, match="loose.md"):
        changelog.collect(root)
    assert (root / "CHANGELOG.md").read_text() == CHANGELOG
    assert (root / "changelog.d/loose.md").exists()


def test_repository_fragments_are_valid():
    for path in sorted(changelog.FRAGMENTS.glob("*.md")):
        if path.name != "README.md":
            changelog.entry(path)
