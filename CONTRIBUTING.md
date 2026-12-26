# Contributing

LexMedia is designed for television use with a remote, with keyboard and mouse support. Contributions should preserve predictable focus, scrolling, playback, and Back navigation.

Open an issue before making a substantial interface or architectural change. For a bug fix, include reproducible steps and the expected result.

## Build and test

Install Python 3.12 or later and uv. The first build needs an internet connection to download pinned Noto fonts. The builder checks their SHA-256 hashes and caches them in `kodi-skin/build/.cache/fonts/` or `$LEXMEDIA_CACHE/fonts/` if configured. A linked worktree uses the cache of its main checkout. Merging the fonts takes a few minutes and is done again only when their sources, `fonts.py` or fontTools change.

From the repository root, run:

```sh
uv sync --locked
uv run pytest
uv run python kodi-skin/build.py
uv run python package.py
```

The whole suite runs in several processes that share one built skin. Files named on the command line run in one process. `-n 0` runs everything in one process, for example with a debugger, and `-n 4` sets the number. No test may depend on what another one left behind.

The helper in `kodi-skin/script` also has to run on Python 3.8, which Kodi 21 for Windows embeds. Its tests run there too, without the ones that need the build tools:

```sh
uv run --no-project --python 3.8 --with pytest --with pytest-xdist --with pillow pytest -q
```

Edit the source and build inputs in `kodi-skin/`. The builder produces the Kodi skin and its companion script add-on.

`package.py` writes both add-on ZIPs and `SHA256SUMS` to `dist/`. Install the helper ZIP first and the skin ZIP second in a Kodi test profile. For interface changes, walk through the affected task using the relevant input devices. Check focus, scrolling, Back navigation, and playback where applicable. Follow the [translation guide](TRANSLATIONS.md) to add a label or correct a translation.

## Nightly builds

Every merge to `main` publishes a build numbered `X.Y.Z+N`, once its check has passed, to a separate Kodi repository, [repository.lexmedia.nightly.zip](https://alekseymko.github.io/LexMedia/kodi-nightly/repository.lexmedia.nightly.zip). Installing this repository does not change your version. Kodi updates an add-on only from the repository it was installed from, so choose the nightly for both add-ons once:

1. Install the repository ZIP, then switch to **Estuary**. Kodi can crash if you reinstall the skin you are using.
2. In **Add-ons > My add-ons**, open **Services > LexMedia helper > Versions** and choose **LexMedia Nightly Repository**.
3. Do the same in **Look and feel > Skin > LexMedia > Versions**, then switch back to LexMedia.

With automatic updates on, Kodi checks for a new nightly once a day. It does not switch to a release by itself. To return to releases, repeat the steps and choose **LexMedia Repository** for both add-ons, even if its version number is lower. Uninstall the nightly repository only after that.

## Pull requests

Keep changes focused. Explain the affected user scenario and provide the verification results. Describe each user-visible change in a new file in [changelog.d](changelog.d/README.md) rather than editing CHANGELOG.md, so pull requests do not conflict. Include the origin and license information for any third-party code or assets you add.

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report vulnerabilities through the process in [SECURITY.md](SECURITY.md).
