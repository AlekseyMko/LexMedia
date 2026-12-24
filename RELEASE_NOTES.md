LexMedia 0.3.0 brings its own keys for the remote, opens large libraries quickly and lets an episode play to its last picture. Settings are easier to walk through, and many details in the player, music and search are fixed.

## Thank you, @Xitee1

[@Xitee1](https://github.com/Xitee1) again tested on a real TV box and wrote part of this release: search in Kodi's music library, the visualization and track information in the music view, and many fixes to focus, labels and dialogs. Most of the other fixes began with their reports too. Thank you!

## What's new

- **Keys for your remote.** LexMedia brings its own keys and asks once whether you want them or Kodi's. With them OK pauses a video, and Up and Down open the player menu. There is no `lexmedia.xml` to copy any more. You can switch at any time under Settings > Controls > Player buttons.
- **Back ends a video.** Whichever keys you use, Back now stops the video, and it goes on from there next time. Before, it kept playing unseen.
- **Next episode.** An episode plays to its last picture. Then the next one follows, or a page offers it, depending on "Continue to next episode".
- **Large music libraries.** Artists, Albums, Tracks and Genres open in one to three seconds instead of about 15, in a test with 28,000 songs and a processor slowed down to the speed of a TV box. LexMedia also needs much less memory with such a library.
- **Long playlists.** Play and Shuffle take the whole playlist, not only its first 500 items, and it starts much sooner.
- **New libraries.** The first films and shows appear as soon as the scan ends. Before, you had to start Kodi again.
- **Search.** Finds artists, albums and tracks in Kodi's music library, ignores accents, case and punctuation, and takes title and artist in any order. Results show what you have watched.
- **What you heard last.** The player bar stays in Music and Radio with the last song or station, also after a film and after a restart. Play goes on where you stopped.
- **Settings.** Two levels side by side: Right goes deeper, Left goes back to the row you came from.
- **Interface in 4K.** The buttons of the player menu no longer lie over each other when the screen switches to the resolution of the film.
- **Profiles.** With "Ask for a profile" on, Kodi asks once after its start. Before, nobody got past the question.
- **Light themes.** Text and icons that could not be read are fixed throughout.

See the [full list of changes](https://github.com/AlekseyMko/LexMedia/blob/main/CHANGELOG.md).

## Updating from 0.2.0

- Kodi installs the new version by itself if you use the LexMedia Repository. Both add-ons are updated.
- If Kodi does not close after this update, end it and start it again. The old helper can cause this one last time.
- LexMedia asks once on the home screen whose controls you want. Until you choose LexMedia, Kodi's keys stay.
- If you had copied `lexmedia.xml`, there is no question, and LexMedia removes the file because it is no longer needed. A file you have changed yourself stays and wins over the new keys. Delete it and restart Kodi to get them.
- Music now also shows library tracks from outside your music sources, for example from a media server, and scanned radio recordings. To leave a source out, use Settings > Manage libraries > Choose folders.
- The setting "Scan local music folders" is gone. Search finds only music that is in Kodi's library.

LexMedia is a beta for Kodi 21, tested with Kodi 21.3 on Linux and on a Windows 10 PC, and in part on a CoreELEC box with a TV remote. Live TV, radio, network shares and remotes haven't been tested on Windows yet, so reports are welcome. If you're new, try it in a separate profile with your own media.

## Install with automatic updates

1. Download [repository.lexmedia.zip](https://alekseymko.github.io/LexMedia/kodi/repository.lexmedia.zip) and leave it zipped.
2. In Kodi, open **Add-ons > Install from zip file** and select that file. If prompted, enable **Unknown sources** under **Settings > System > Add-ons** for this step, then restore the previous setting.

**First installation**

Choose **Install from repository > LexMedia Repository > Look and feel > Skin > LexMedia**. Select **Install**, accept the helper and confirm the skin switch. Select **Yes** again to keep it.

**Already installed the two ZIPs?**

Choose the repository for both add-ons, even if the version numbers match.

1. In **Add-ons > My add-ons**, open **Services > LexMedia helper > Versions** and choose **LexMedia Repository**. If the repository is missing, check for updates and reopen **Versions**.
2. Switch to **Estuary** and confirm the change. Kodi can crash if you reinstall the skin you are using.
3. In **My add-ons > Look and feel > Skin > LexMedia > Versions**, choose **LexMedia Repository**, then switch back to LexMedia. Check your theme in **Appearance**, especially on version 0.1.0.

Leave automatic updates enabled in Kodi to receive new releases of the skin and helper.

For [manual installation](https://github.com/AlekseyMko/LexMedia#manual-installation), use the two add-on ZIPs under Assets. To switch back, choose Estuary under **Settings > Interface > Skin**.

## Something not right?

Physical remote support varies by device. If a button behaves unexpectedly, [report the steps](https://github.com/AlekseyMko/LexMedia/issues) with your Kodi version, device and input method. Remove personal data from logs and screenshots.
