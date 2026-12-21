# Changelog

## Unreleased

- Search finds artists, albums and tracks in Kodi's music library, including music a media server add-on syncs into it. An Artists chip joins the result chips. An artist opens its albums, an album opens its tracks and a track plays. Search no longer reads music folders by file name.

- Search loads the names of movies, shows and episodes once when it opens and filters them as you type. Shown rows load their details. Each further search takes milliseconds instead of loading the whole video library again.

- Search also runs for text typed right after results appear. Before, that text stayed unsearched until it matched the previous search again.

- Browsing music by artist, album, genre or track includes library songs outside the configured music sources, such as music from a media server. Radio recordings and hidden folders inside the sources stay out.

- Music lists by artist, album, genre and track load faster in large libraries. They show up to 500 cards or tracks at a time. Load more at the end opens the next ones, and Back returns to the previous page. Counts, order and Play cover the whole list. Songs take their album artist from their album.

- With the libraries in the side menu, the side menu no longer shows Libraries as well. Each library appears once. Up and Down move between Home and the first library that is shown. With the libraries switched off in Appearance, the side menu shows Libraries. The radio entry labelled Live TV is gone: Radio opens through Libraries, which is then the current entry.

- Notifications sit centered at the bottom of the screen at every text length. Short messages no longer drift to the left.

- Install LexMedia through the LexMedia Repository to receive published updates through Kodi. Existing ZIP users can switch both add-ons to the repository once.

- The interface uses independent LexMedia translations in 24 languages. Code and catalogs use GPL-2.0-only. Settings overrides use the English label keys in the new catalog.

- The website and README show Blender films and independent music with credited artwork. Demo screenshots hide the unused Cartoons shortcut so the sidebar shows one movie icon.

- Translators can correct individual labels, settings and helper messages without editing the base catalogs. Invalid keys and changed placeholder sets fail the build.

- Both add-ons include the LexMedia icon, landscape artwork and previews of Home, Movies and Albums in the Kodi add-on browser.

- Browse indexed movies and shows using Kodi library sources. A Kodi tag named `Cartoons` separates animation from Movies.
- Choose Grid or List independently per video library. Folders use a tree.
- Open the menu on an episode thumbnail. On keyboards that send repeats, holding Enter opens the menu while the key is down. Releasing it leaves the menu open.
- Browse music by artist, album, genre, track or folder. Track rows scroll below a fixed toolbar.

### Differences from Plezy

- Radio List shows the current station's description and artwork beside the list.
- The mini player shares space with the current page. Lists keep their type size and give up visible rows during playback.
- Advanced settings use Kodi's native categories and navigation.
