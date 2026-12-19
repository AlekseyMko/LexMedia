# Correct a translation

Edit an override file in the source checkout. Keep only the keys you want to replace. Changes apply to the build, across profiles. They do not download data from Plezy or modify Kodi's language packs.

| Text | Find the original under `kodi-skin/` | Edit under `kodi-skin/` |
| --- | --- | --- |
| Home, music, radio and other skin labels | `src/areas/*/strings.json` | [Skin corrections](kodi-skin/src/overrides.json) |
| Settings titles, descriptions and choices | `src/areas/settings/languages.json` | [Settings corrections](kodi-skin/src/areas/settings/languages.overrides.json) |
| Additional settings captions and shortcuts to Kodi windows | `src/areas/settings/captions.json` | [Caption corrections](kodi-skin/src/areas/settings/captions.overrides.json) |
| Player, menus, themes and other helper messages | `script/resources/i18n/helper.json` | [Helper corrections](kodi-skin/script/resources/i18n/overrides.json) |

For example, to change just the English Home label for Continue watching, put this in the skin corrections file.

```json
{"31950": {"en": "Keep watching"}}
```

To change the English sleep timer message in the helper, use the same path as in the catalog.

```json
{"panel": {"TEXT": {"en": {"pause_in": "Pausing in {}"}}}}
```

Copy each key exactly, including any disambiguating suffix in the settings catalog. Keep placeholders such as `{}`, `{min}` and `{max}`. Replace plural arrays as a whole, preserving their length. Remove the individual correction to restore the catalog wording. An empty override file contains `{}`.

## Build and check

From the repository root, regenerate the settings files, run the tests and build the two add-ons.

```sh
(cd kodi-skin && uv run python -m builder.areas.settings)
uv run pytest
uv run python package.py
```

Commit any regenerated files together with the correction. Check the affected screen in Kodi in the changed language and a second language. For a new message, add the key to the base catalog for all supported locales. Keep existing keys stable when refreshing a catalog. Record the source, author and date of changes in the [bundled notice](kodi-skin/src/licenses/lexmedia-notice.txt).

## Terms

Original LexMedia catalogs and overrides use [GPL-2.0-only](LICENSE). The same terms apply to the generated labels in the helper and skin. Retain the original notices for Estuary entries. Document the source and terms of any new third-party translations in [NOTICE.md](NOTICE.md) before including them.
