# Changelog

## Unreleased

- With a remote, Left from the buttons beside the on-screen keyboard (OK, Cancel, layout and IP address) moves the focus to the keys. Before, the focus stayed on the buttons.

- With the libraries in the side menu, the side menu no longer shows Libraries as well. Each library appears once. Up and Down move between Home and the first library that is shown. With the libraries switched off in Appearance, the side menu shows Libraries. The radio entry labelled Live TV is gone: Radio opens through Libraries, which is then the current entry.

- Notifications sit centered at the bottom of the screen at every text length. Short messages no longer drift to the left.

- Home no longer moves the focus to Continue Watching after you have moved it yourself, for example to a library chip after changing settings.

- With Kodi's default keyboard controls, Escape from movie details returns focus to the selected poster.

- Switching from Tracks to Folders keeps focus on the tab selector.

- Reopening Search from the sidebar puts the cursor in the search field.

- Selecting Versions for the active LexMedia skin shows a notice to switch to Estuary before reinstalling, instead of opening the version picker. This avoids a Kodi 21.3 crash. Other add-ons keep their usual version picker.

- Restoring the music queue after restarting Kodi leaves the selected song paused at its saved position.

- In Music > Playlists, Down reaches the playlist cards. Left and Right move between Play, Shuffle, Edit and Delete playlist.

- Switching back to LexMedia restores the selected theme when Kodi resets its colours.

- The parent folder has a back arrow in Music grids and track lists. Going up keeps the previous folder selected without briefly moving focus to Play.
- The optional keyboard map opens the episode menu while Enter is held. A second press of OK after opening a page works even at typical key repeat intervals.
- Files keeps the selected song title and duration readable during playback. Switching back to Grid in Appearance refreshes the poster layout.

- Music > Folders shows folders with their artwork, including folders that also contain songs. Use the compact header to go back, play or shuffle. The optional keymap handles held Escape and Back in Music. When you return to Music on a folder you left, Back still climbs through its parent folders instead of leaving Music.

- Select one or more folders per category in Manage Libraries. Cartoons takes priority over Movies for shared folders. Clear the selection to restore the default rules. Video folders filter indexed titles. Use Files for direct playback.

- Files opens Kodi's video and music browsers from the sidebar. Play directly from a connected drive or add a source to your library.

- Home skips the radio shelf when Kodi has no radio stations, even if the channel list is still loading.

- New albums appear on the home screen as soon as the music library loads, including on first launch.
- Movie and episode deletion follows Kodi's file deletion setting. The confirmation also handles Windows paths.
- Use Settings > General > Scan local music folders to allow direct reads of the listed folders. Turn it off to stop scanning. Indexed music remains available without this permission.
- Playlist edits ask for confirmation and check the saved file before reporting success.
- Custom colours stay in your profile. Editing them does not change the installed skin.
- Changes to fullscreen shortcuts ask before updating the profile keymap. Reset leaves other keymaps intact.
- Missing language packs open Kodi's language settings. If Pillow is unavailable, the helper skips background processing.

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
