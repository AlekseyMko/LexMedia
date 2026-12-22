# LexMedia contributor instructions

Read CONTRIBUTING.md for the build and verification commands. Keep CLAUDE.md as a relative symlink to this file.

- Work on a topic branch and submit a pull request. Never commit or push directly to `main`. Use Squash and merge for one commit per pull request.
- Edit templates in kodi-skin/src/areas, build logic in kodi-skin/builder and runtime logic in kodi-skin/script. Regenerate settings with `cd kodi-skin && uv run python -m builder.areas.settings` when their inputs change.
- Use Kodi sources, profile paths and APIs. Do not assume a particular home directory, drive, network, language or media collection. Keep generated output and local profiles out of Git.
- Keep user-facing text in the translation tables. Document third-party sources and redistribution terms in NOTICE.md.
- Reproduce a bug before fixing it. Run the entire suite and build both packages. Preserve regression coverage when behavior changes.
- For UI changes, compare the reference interaction when one exists. Test in Kodi with the intended input device. Check focus, Back, scrolling, playback transitions and empty libraries. Observe holds before and after release. Report what you could not verify.
- Record user-visible changes and intentional differences from the reference as a new file in changelog.d (see its README), not in CHANGELOG.md.
