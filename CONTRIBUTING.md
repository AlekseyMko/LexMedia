# Contributing

LexMedia is designed for television use with a remote, with keyboard and mouse support. Contributions should preserve predictable focus, scrolling, playback, and Back navigation.

Open an issue before making a substantial interface or architectural change. For a bug fix, include reproducible steps and the expected result.

## Build and test

Install Python 3.12 or later and uv. The first build needs an internet connection to download pinned Noto fonts. The builder checks their SHA-256 hashes and caches them in `kodi-skin/build/.cache/fonts/` or `$LEXMEDIA_CACHE/fonts/` if configured.

From the repository root, run:

```sh
uv sync --locked
uv run pytest
uv run python kodi-skin/build.py
uv run python package.py
```

Edit the source and build inputs in `kodi-skin/`. The builder produces the Kodi skin and its companion script add-on.

`package.py` writes both add-on ZIPs, the optional keyboard map and `SHA256SUMS` to `dist/`. Install the helper ZIP first and the skin ZIP second in a Kodi test profile. For interface changes, walk through the affected task using the relevant input devices. Check focus, scrolling, Back navigation, and playback where applicable. Follow the [translation guide](TRANSLATIONS.md) to add a label or correct a translation.

## Nightly builds

Every merge to `main` publishes a build numbered `X.Y.Z+N` to a separate Kodi repository, [repository.lexmedia.nightly.zip](https://alekseymko.github.io/LexMedia/kodi-nightly/repository.lexmedia.nightly.zip). Install it like the release repository if you want to follow `main`; Kodi moves on to the next release when it is published.

## Pull requests

Keep changes focused. Explain the affected user scenario and provide the verification results. Describe each user-visible change in a new file in [changelog.d](changelog.d/README.md) rather than editing CHANGELOG.md, so pull requests do not conflict. Include the origin and license information for any third-party code or assets you add.

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report vulnerabilities through the process in [SECURITY.md](SECURITY.md).
