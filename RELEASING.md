# Release checklist

## Before making the repository public

1. Check catalog provenance in [NOTICE.md](NOTICE.md). Verify new translations against the interface and document their origin. Review attribution for fonts, icons, artwork and settings data in source and packaged form.
2. Inspect the complete Git history, contributor identities, screenshots, package contents and issue templates for private information. Use a clean checkout with an empty font cache. Follow [CONTRIBUTING.md](CONTRIBUTING.md) and check the package hashes.
3. Use a new Kodi profile. Install the helper and skin via the ZIP installer, switch skins, restart, check empty and populated libraries, then uninstall. Test physical remote repeats and release, pointer controls, Back, focus after playback and the keys, also after a change to another skin and back. Verify recovery with the previous version.
4. Enable Issues and private vulnerability reporting. Run CI for pull requests with read-only permissions. Require a passing check and review before merging. Follow the Pages setup below and validate the gallery and repository links.

## Publish a candidate

1. After clearance, set the project version to match the skin. Use a new version for each release. Bump the helper version in `kodi-skin/script/addon.xml` if the helper changed, the skin's dependency follows it. Run `uv run python changelog.py` to move the entries from changelog.d into the changelog, rename its Unreleased section to the version, and update the [release notes](RELEASE_NOTES.md) with tested versions, limitations, installation order and rollback steps.
2. In Actions, run **Prepare release draft** on main. The workflow tests and packages that commit, verifies hashes and attaches the two ZIPs and SHA256SUMS to an unpublished draft. It refuses an add-on that differs from the latest published release without a higher version.
3. Verify the three files and confirm the release target matches the tested commit. Stop if the tag already exists. After approval, publish a regular release marked latest. Increment the version of every changed package, including the helper, even for compatible fixes.

## Automatic updates

Before the first deployment, publish a regular release marked latest with both versioned ZIPs and SHA256SUMS. An existing prerelease can be promoted by clearing its prerelease label. Select GitHub Actions under Settings > Pages > Source once. Allow the github-pages environment to deploy main and release tags.

The Pages workflow builds the site and the [nightly repository](CONTRIBUTING.md#nightly-builds) from main and the Kodi catalog from the latest regular release. A nightly appears after the check of the merge has passed. If that check failed for a temporary reason, re-run it. A check started by hand does not count. Drafts and prereleases do not enter the release feed. A failed build leaves the previous deployment in place. If the release predates the workflow or a deployment needs a retry, run **Publish website and Kodi repository** manually on main.

Verify the repository ZIP from the installation page in a fresh Kodi 21 profile. Check the installed helper and skin versions and test an update from the previous release. For recovery publish a corrected pair with higher versions. Kodi will not automatically downgrade.

## Kodi distribution

Run [Kodi Addon Checker](https://pypi.org/project/kodi-addon-checker/) on the unpacked add-ons for the target branch. Resolve dependency warnings before requesting inclusion. Verify the bundled icon and fanart, select screenshots and supply source and support links. Check current repository requirements before submission, especially service dependencies and keymap behavior.

For Kodi 21, start with the helper in [repo-scripts](https://github.com/xbmc/repo-scripts/tree/omega). After it is available, submit the skin to [repo-skins](https://github.com/xbmc/repo-skins/tree/omega). Use the version-specific branch and keep each submission limited to one add-on. Confirm installation through Kodi's add-on browser on a fresh profile before advertising that route.

## Discovery and support

Use GitHub topics `kodi`, `kodi-skin`, `kodi-addon`, `htpc` and `media-center`. Put the gallery URL in About. Start one support thread in the Kodi Community Forum's skin development area with screenshots and a request for remote and platform testing. Once installation is repeatable, share the release in r/kodi if its current rules allow it. Keep release notes and fixes in GitHub Releases and use one issue per reproducible problem.
