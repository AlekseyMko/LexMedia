# Changelog

## Unreleased

## 0.2.0

Ten of the changes below come from [@Xitee1](https://github.com/Xitee1). Thank you!

### New

- **Live TV (beta).** Watch Kodi's TV channels from the side menu, with a channel list, a programme guide and channel groups. During playback, Up and Down preview a channel and OK switches to it. ([#23](https://github.com/AlekseyMko/LexMedia/pull/23) by @Xitee1)
- **Files.** Open Kodi's video and music sources from the side menu. Play from a connected drive or add a source to your library. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))
- **Music folders.** Folders show their artwork, with Back, Play and Shuffle in a compact header. Going up keeps your place. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))
- **Favourites.** Add Kodi's favourites to the side menu under Settings > Appearance. Off by default. ([#1](https://github.com/AlekseyMko/LexMedia/pull/1) by @Xitee1)
- **Player buttons.** Choose what OK, Up and Down do during video playback: open the menu, pause, change the volume or jump between chapters. ([#26](https://github.com/AlekseyMko/LexMedia/pull/26) by @Xitee1)
- **Library folders.** Pick one or more folders for each library in Manage Libraries. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))
- **Updates through Kodi.** Install from the LexMedia Repository and Kodi keeps the skin and helper up to date.
- **CoreELEC.** Reboot to Android from the power menu and open the CoreELEC settings from Advanced. ([#17](https://github.com/AlekseyMko/LexMedia/pull/17) by @Xitee1)
- **Windows.** LexMedia works in Kodi 21 for Windows. Before, title pages, Continue Watching, search, the player panels, music and the settings did not respond there. For films on another computer, add the folder in Kodi as `smb://server/films`; Kodi for Windows doesn't open `\\server\films`. ([#54](https://github.com/AlekseyMko/LexMedia/pull/54))
- **Nightly builds.** Testers can follow `main` through the LexMedia Nightly Repository. See [Nightly builds](CONTRIBUTING.md#nightly-builds). ([#44](https://github.com/AlekseyMko/LexMedia/pull/44))

### Improved

- Continue Watching leaves out episodes you have already watched and shows each series once. ([#11](https://github.com/AlekseyMko/LexMedia/pull/11) by @Xitee1)
- With the optional keyboard shortcuts, holding Enter opens the menu of the selected item on Home, title pages, library pages, playlists, search and Music. ([#5](https://github.com/AlekseyMko/LexMedia/pull/5) by @Xitee1, [#48](https://github.com/AlekseyMko/LexMedia/pull/48))
- The side menu shows each library once. Radio opens through Libraries. ([#18](https://github.com/AlekseyMko/LexMedia/pull/18) by @Xitee1)
- The audio and subtitle delays sit at the end of their lists and count the way Kodi does. Closing a Kodi dialog returns to Player settings. ([#51](https://github.com/AlekseyMko/LexMedia/pull/51))
- Deleting files follows Kodi's own setting, playlist edits ask first, and LexMedia reads local music folders directly only if you allow it. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))

### Fixed

- The focus stays where you left it on Home, in Search, in Music and after movie details. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))
- A music source that cannot be reached no longer freezes the interface. ([#4](https://github.com/AlekseyMko/LexMedia/pull/4) by @Xitee1)
- After a restart, the music queue stays paused at its saved position. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43))
- Switching back to LexMedia from another skin restores your theme, even if Kodi restarts in between. ([#43](https://github.com/AlekseyMko/LexMedia/pull/43), [#53](https://github.com/AlekseyMko/LexMedia/pull/53))
- Search keeps its results while an item menu is open on them. Before, they were cleared behind the menu, and now and then they did not come back after it closed. ([#56](https://github.com/AlekseyMko/LexMedia/pull/56))
- With Restart shuffled items on, a film whose file name has a comma no longer keeps jumping back to its beginning. ([#54](https://github.com/AlekseyMko/LexMedia/pull/54))
- Left from the buttons beside the on-screen keyboard reaches the keys. ([#19](https://github.com/AlekseyMko/LexMedia/pull/19) by @Xitee1)
- Notifications are centered at every text length. ([#2](https://github.com/AlekseyMko/LexMedia/pull/2) by @Xitee1)

### When you update from 0.1.0

- The optional `lexmedia.xml` keyboard shortcuts have changed and Kodi does not update them. Download the file again.
- If you had turned off Player navigation, choose what Up and Down do again under Settings > Player buttons.

### Differences from Plezy

- Live TV opens on the channel list instead of the guide, and stays in the side menu without channels until you hide it.
- Favourites in the side menu has no counterpart in Plezy.
- Up, Down and OK during playback can each follow Kodi's behaviour instead.

## 0.1.0

First public preview.

- Browse movies and shows from Kodi's library sources. A Kodi tag named `Cartoons` separates animation from Movies.
- Choose Grid or List for each video library. Folders use a tree.
- Open the menu of a single episode from its thumbnail.
- Browse music by artist, album, genre, track or folder. Track rows scroll below a fixed toolbar.
- The interface is translated into 24 languages.

### Differences from Plezy

- Radio List shows the current station's description and artwork beside the list.
- The mini player shares space with the current page. Lists keep their type size and give up visible rows during playback.
- Advanced settings use Kodi's native categories and navigation.
