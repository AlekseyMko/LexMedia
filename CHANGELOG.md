# Changelog

## Unreleased

## 0.3.0

[@Xitee1](https://github.com/Xitee1) wrote seven of the pull requests in this release, the new design of the settings among them, and reported many of the faults that are fixed here. Thank you!

### New

- **Keys for your remote.** LexMedia brings its own keys and asks once, on the home screen, whether you want them or Kodi's. With them OK pauses a video, and Up and Down open the player menu. Outside a video, the Menu key or a held OK opens the menu of the selected item, and a held Back leads to the home screen (in Music it goes back one step). Remotes that reach Kodi through the TV (HDMI-CEC) have the same keys. You can switch later under Settings > Controls > Player buttons. ([#78](https://github.com/AlekseyMko/LexMedia/pull/78))
- **Settings in two levels.** The page you use is on the left, and what belongs to the focused row stands dimmed on the right. Right or OK goes one level deeper, Left or Back returns to the row you came from. Every page remembers its row, and Kodi's own settings pages work the same way. ([#72](https://github.com/AlekseyMko/LexMedia/pull/72) and [#57](https://github.com/AlekseyMko/LexMedia/pull/57) by @Xitee1, [#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- **Next episode.** With **Continue to next episode** on, an episode plays to its last picture and the next one follows, without the show page in between. With it off, a page offers the next episode after the end. **Next episode screen** in Settings > Video playback turns that page off. ([#67](https://github.com/AlekseyMko/LexMedia/pull/67), [#68](https://github.com/AlekseyMko/LexMedia/pull/68))
- **More music in Search.** Search also finds artists, and music that a media server add-on syncs into Kodi's library. ([#31](https://github.com/AlekseyMko/LexMedia/pull/31) by @Xitee1)
- **What you heard last.** After a film, after Stop and after a restart, the player bar stands in Music and Radio with the last song or station. Play goes on in the same queue at the same place. Nothing starts by itself. ([#79](https://github.com/AlekseyMko/LexMedia/pull/79))
- **Visualization.** The full-screen music view shows the visualization selected in Kodi, dimmed behind the cover, the queue and the lyrics. ([#61](https://github.com/AlekseyMko/LexMedia/pull/61) by @Xitee1)
- **Chapter names.** The player menu shows the name of the current chapter. Down from its buttons opens the list of chapters as before. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- **Files on an empty screen.** A home screen and a library with nothing to show offer Files, where you add your folders. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))

### Improved

**Large libraries**

- Artists, Albums, Tracks and Genres open much faster: one to three seconds instead of about 15, measured with 28,000 songs in Docker with a limited processor, not on a real TV box. The lists show up to 500 entries at a time, with **Load more** and **Back**, and Play still covers the whole list. ([#31](https://github.com/AlekseyMko/LexMedia/pull/31) by @Xitee1, [#77](https://github.com/AlekseyMko/LexMedia/pull/77))
- LexMedia needs much less memory with a large music library. ([#65](https://github.com/AlekseyMko/LexMedia/pull/65))
- **Play** and **Shuffle** on the page of a playlist take all of its items. Before, they left out what comes after the first 500. A long playlist, folder or show also starts much sooner, and the rest of it follows while it plays. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- The page of a playlist, **Folders** of a library and the seasons of a show have **Load more** and **Back** too. Before, they ended at 500 items, 300 rows and 30 seasons without a word. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- While music plays, LexMedia writes a few bytes every five seconds instead of the whole queue, which is easier on the memory of a TV box. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))

**Search**

- Search ignores upper and lower case, accents, punctuation and spaces: "cafe" finds "Café" and "its" finds "It's". The words can come in any order, also the title and the artist of a song together. ([#63](https://github.com/AlekseyMko/LexMedia/pull/63))
- Results show the watched mark and the progress of films and episodes. ([#81](https://github.com/AlekseyMko/LexMedia/pull/81))
- Each further search in the video library takes milliseconds instead of loading the whole library again. ([#31](https://github.com/AlekseyMko/LexMedia/pull/31) by @Xitee1)

**Music**

- Music also shows library tracks from outside your music sources, such as those of a media server, and scanned radio recordings. A source left out under Manage libraries > **Choose folders**, such as audiobooks, stays out of Music and Search. ([#31](https://github.com/AlekseyMko/LexMedia/pull/31) by @Xitee1)
- The page of a music folder shows the folder's own picture, and songs in a folder show their covers. ([#80](https://github.com/AlekseyMko/LexMedia/pull/80))
- **Folders** of Music can be sorted by the date a folder was last changed. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- Artists, Albums and Tracks follow Kodi's own order of names: "2" comes before "10", and "É" stands with "E". ([#77](https://github.com/AlekseyMko/LexMedia/pull/77))
- **Track information** in the menu of the full-screen music view opens Kodi's information about the track, also for tracks that are not in the library. ([#61](https://github.com/AlekseyMko/LexMedia/pull/61) by @Xitee1, [#70](https://github.com/AlekseyMko/LexMedia/pull/70))
- While a radio station plays and songs wait in the queue, the player bar has the queue button. The X in the bar also empties the queue and forgets the station. ([#79](https://github.com/AlekseyMko/LexMedia/pull/79))
- In queues of more than 2,000 songs LexMedia keeps your place too, and an album kept in one file with a cue sheet shows all its tracks. ([#77](https://github.com/AlekseyMko/LexMedia/pull/77), [#79](https://github.com/AlekseyMko/LexMedia/pull/79))

**Settings and texts**

- Settings with a number are chosen from a list. Where other numbers are allowed, the last row, **Custom**, opens the number pad. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- **Card density** is now called **Card size** and is a list from 1 to 5. Your setting stays the same. ([#58](https://github.com/AlekseyMko/LexMedia/pull/58) and [#72](https://github.com/AlekseyMko/LexMedia/pull/72) by @Xitee1, [#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- **Side menu shortcuts**, **Favourites** and **Live TV (beta)** have moved from Appearance to **Manage libraries**, and **Custom colours** from the themes to **Appearance**. A library is moved on a page of its own, **Change order**. ([#72](https://github.com/AlekseyMko/LexMedia/pull/72) by @Xitee1)
- **LibreELEC.** Its settings, with Bluetooth and the network, open from Settings > Advanced, as those of CoreELEC do. ([#90](https://github.com/AlekseyMko/LexMedia/pull/90))
- **Theme** and **Base theme** show a sample of the focused theme. Colours of the subtitles show a sample too, and you can enter a code of your own. ([#72](https://github.com/AlekseyMko/LexMedia/pull/72) by @Xitee1)
- Settings, player menus, filters and sort labels use the same names as the screens they belong to. ([#58](https://github.com/AlekseyMko/LexMedia/pull/58) by @Xitee1)
- Everything you switch on and off has the same switch instead of a check. ([#60](https://github.com/AlekseyMko/LexMedia/pull/60) by @Xitee1)

**Player**

- Intros and credits are recognised by more chapter names, in 15 languages, and only where an intro or credits can be. A chapter called "Opening Night" is no longer taken for an intro. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- A video playlist plays from entry to entry on its own, without a pause and without a button for the next entry. ([#67](https://github.com/AlekseyMko/LexMedia/pull/67), [#68](https://github.com/AlekseyMko/LexMedia/pull/68))
- The skin takes about 18 MB less room once installed. ([#84](https://github.com/AlekseyMko/LexMedia/pull/84))

### Fixed

**Start, update and scans**

- The first films and shows of an empty library appear as soon as the scan ends. Before, the home screen and the library stayed empty until Kodi was started again. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- A scan of the video library ends. Before, LexMedia started the next one after each scan that took longer than a moment, again and again. ([#81](https://github.com/AlekseyMko/LexMedia/pull/81))
- Refresh on the home screen looks for new music too. ([#81](https://github.com/AlekseyMko/LexMedia/pull/81))
- Kodi crashes far less often right after its start. The helper asked Kodi for two things at the same moment, which Kodi cannot take. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- Kodi also closes when LexMedia was updated right after Kodi had started. Before, the old version could go on beside the new one. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- With **Ask for a profile** on, Kodi asks once after its start. Before, the question came back after every choice, and nobody got past it. **Switch profile** also leads back into the profile you were in. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83))

**Playback**

- Back during a video stops it, whichever keys you use. The video used to play on unseen, and opening it again started it from the beginning. It still goes on while you are in the queue or in the channels and the guide of Live TV. ([#70](https://github.com/AlekseyMko/LexMedia/pull/70), [#78](https://github.com/AlekseyMko/LexMedia/pull/78), [#83](https://github.com/AlekseyMko/LexMedia/pull/83))
- With the interface in 4K, the buttons of the player menu no longer lie over each other when the screen switches to the resolution of the film. ([#84](https://github.com/AlekseyMko/LexMedia/pull/84))
- **Short jump** and **Long jump** reach the player. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))
- **Play** on a folder of a library plays season by season, with the specials last. Before, season 10 came right after season 1. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- OK on an item of a playlist plays that item also when files before it are missing. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- A film opened right after another title has its page for itself. Before, Play could start the other one. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83))

**Music**

- Songs added, removed or moved while a long list still goes into the queue no longer cut the list short, and neither does a missing file. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- The queue comes back after a restart also when a file name on a network share has a `#`, `?` or `|` in it. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- Music stays off when you stop it in its last seconds. ([#78](https://github.com/AlekseyMko/LexMedia/pull/78))
- Back leads to the page you came from: from the queue, from **Album** and **Information** in the full-screen view, and out of Music from every tab. ([#31](https://github.com/AlekseyMko/LexMedia/pull/31) and [#61](https://github.com/AlekseyMko/LexMedia/pull/61) by @Xitee1, [#78](https://github.com/AlekseyMko/LexMedia/pull/78))
- The queue stays open when the mouse pointer leaves it, and a button of the player bar no longer stays lit without its icon. ([#70](https://github.com/AlekseyMko/LexMedia/pull/70))

**Moving around**

- When you leave the home screen or a library through the side menu and come back, the focus is on its content. Before, it could stay in the folded side menu. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83), [#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- Back from the page of an actor or of another title returns to the page before it with every remote, also with a phone or a gamepad. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83))
- On the page of a show, Down moves to the episodes also when there is only one season, and Right reaches the seasons after the tenth. ([#57](https://github.com/AlekseyMko/LexMedia/pull/57) by @Xitee1, [#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- The hint on the empty Live TV page names the page of the settings that has the switch. ([#86](https://github.com/AlekseyMko/LexMedia/pull/86))
- When the last titles go from a page, the focus moves to what is left. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- After the mouse has moved, the next key in the settings goes on from the open page. ([#69](https://github.com/AlekseyMko/LexMedia/pull/69))

**Libraries and editing**

- Leaving **Edit details** with unsaved changes asks first. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- The letters beside a library follow the order of the list, with accents, Greek and Cyrillic letters, sort titles and the articles that Kodi leaves out. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- **Add to... > Collection** lists collections only. **Find new match** and **File information** leave the page below as it is. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- Similar titles no longer lists the open film or show itself. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83))
- A setting shows what Kodi really uses, also when Kodi refuses a change. "Use source resolution" and "Sync display refresh rate" give back your earlier choice when you switch them off and on again. ([#81](https://github.com/AlekseyMko/LexMedia/pull/81), [#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- Filters, the folders of radio recordings and the recent tags survive a crash of Kodi while they are saved. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- "Open favorites first" finds the group of favourites in the language of Kodi, and those of Enigma2 receivers. ([#81](https://github.com/AlekseyMko/LexMedia/pull/81))

**Looks**

- Light themes: the names of all seasons, the icons on cards, the focused row in settings and dialogs, and the texts of the full-screen music view can be read. ([#60](https://github.com/AlekseyMko/LexMedia/pull/60) and [#61](https://github.com/AlekseyMko/LexMedia/pull/61) by @Xitee1, [#70](https://github.com/AlekseyMko/LexMedia/pull/70), [#78](https://github.com/AlekseyMko/LexMedia/pull/78))
- Buttons fit in every language, a focused row stays readable when you change between mouse and keyboard, and corners and cursors are even. ([#60](https://github.com/AlekseyMko/LexMedia/pull/60) by @Xitee1)
- In a library with small cards, a long title ends with "..." and moves under the focus. ([#85](https://github.com/AlekseyMko/LexMedia/pull/85))
- The progress box of a background task stays visible while the sound is muted and while the volume is shown. ([#57](https://github.com/AlekseyMko/LexMedia/pull/57) by @Xitee1)
- An album opened right after its parent folder has its own title and cover, and of two themes chosen quickly the mark is on the one you see. ([#83](https://github.com/AlekseyMko/LexMedia/pull/83))

### When you update from 0.2.0

- There is no `lexmedia.xml` to copy any more. If you had copied it, there is no question about the keys, and LexMedia removes the file. A file that you have changed yourself stays and wins over the new keys. To get them, move the file out of `keymaps/` and restart Kodi, so your own keys are not lost.
- What you have set for Up, Down and OK during playback stays, whatever you choose.
- Music now also shows library tracks from outside your music sources, for example from a media server, and scanned radio recordings. To leave a source out, use Settings > Manage libraries > **Choose folders**.
- The setting **Scan local music folders** is gone. Search finds only music that is in Kodi's library.
- Songs added to a queue that waits join it instead of replacing it.
- Artist cards no longer show a number of tracks, and Tracks shows its total time only up to 500 tracks.
- Kodi may not close one last time after this update, because the helper that has to stop there is still the old one. End Kodi and start it again.

### Differences from Plezy

- Settings show two levels side by side instead of replacing the whole page, and numbers are chosen from a list instead of typed.
- With **Continue to next episode** off, a page offers the next episode. Plezy holds the last picture of the episode there.
- The countdown to the next episode runs at the end of the episode, or at the credits if **End credits** is set to skip them. Plezy always starts it at the credits.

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
