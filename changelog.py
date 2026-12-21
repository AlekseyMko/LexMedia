"""Folds the entries in changelog.d into the Unreleased section of CHANGELOG.md.

Each pull request adds its own file to changelog.d, so two pull requests never edit the same line of CHANGELOG.md.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRAGMENTS = ROOT / "changelog.d"
HEADING = "## Unreleased\n\n"


def entry(path):
    text = path.read_text(encoding="utf-8").strip()
    if not text or not all(line.startswith(("- ", "  ")) for line in text.splitlines() if line):
        raise ValueError(f"{path.name}: write the change as one or more list items starting with '- '")
    return text


def collect(root=ROOT):
    folder = root / "changelog.d"
    paths = sorted(path for path in folder.glob("*.md") if path.name != "README.md")
    entries = [entry(path) for path in paths]
    if not entries:
        return 0
    changelog = root / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8")
    if HEADING not in text:
        raise ValueError("CHANGELOG.md has no Unreleased section")
    changelog.write_text(text.replace(HEADING, HEADING + "".join(f"{entry}\n\n" for entry in entries), 1), encoding="utf-8")
    for path in paths:
        path.unlink()
    return len(entries)


if __name__ == "__main__":
    try:
        print(f"Added {collect()} entries to CHANGELOG.md")
    except ValueError as error:
        sys.exit(str(error))
