# Changelog entries

Describe each user-visible change in its own file here instead of editing CHANGELOG.md. Two pull requests then never touch the same line.

Name the file after the change, for example `music-back-climbs-folders.md`, and write one or more list items:

```md
- When you return to Music on a folder you left, Back still climbs through its parent folders.
```

Before a release, `uv run python changelog.py` moves the entries into the Unreleased section of [CHANGELOG.md](../CHANGELOG.md) in file name order and deletes the files.
