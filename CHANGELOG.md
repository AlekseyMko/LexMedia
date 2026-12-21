# Changelog

## Unreleased

- Live TV (beta) opens Kodi's TV channels from the side menu. The channel list shows what is on with its progress, and the guide shows the programmes of every channel in a grid. The chip of the page switches between Channels and Guide, and the group chip opens Kodi's choice of channel groups. Without TV channels, two centered buttons let you open Kodi's PVR add-ons or hide Live TV and return Home. During playback, Up and Down show the channel they choose with its number, logo and programme, and OK switches to it. Show or hide the entry under Settings → Appearance → Display → Live TV (beta). Radio opens through Libraries or its own shortcut.
- Open favorites first applies to the TV channels and the radio. The startup option Live TV opens the TV channels, and Home when there are none.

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
- Live TV opens on the channel list. Plezy opens it on the guide. Live TV is in the side menu even without TV channels, unless it is hidden in Appearance; Plezy shows it only when a server has Live TV.
- The mini player shares space with the current page. Lists keep their type size and give up visible rows during playback.
- Advanced settings use Kodi's native categories and navigation.
