# Changelog

## Unreleased

- Live TV (beta) opens Kodi's TV channels from the side menu instead of the radio. The channel list shows what is on with its progress, and the guide shows the programmes of every channel in a grid. The chip of the page switches between Channels and Guide, and the group chip opens Kodi's choice of channel groups. Without TV channels, the page explains that Live TV needs a PVR add-on and opens Kodi's PVR add-ons. During playback, Up and Down show the channel they choose with its number, logo and programme, and OK switches to it. Hide the entry alongside the other side menu options under Appearance → Display. Radio stays a library and opens from Libraries.
- Open favorites first applies to the TV channels and the radio. The startup option Live TV opens the TV channels, and Home when there are none.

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
- Live TV opens on the channel list. Plezy opens it on the guide. Live TV is in the side menu even without TV channels, unless it is hidden in Appearance; Plezy shows it only when a server has Live TV.
- The mini player shares space with the current page. Lists keep their type size and give up visible rows during playback.
- Advanced settings use Kodi's native categories and navigation.
