LexMedia 0.3.0 brings its own keys for the remote and redesigned settings, opens large libraries quickly and lets an episode play to its last picture.

## Thank you, @Xitee1

[@Xitee1](https://github.com/Xitee1) again tested on a real TV box and wrote part of this release: the new design of the settings with two levels side by side, as on Android TV, search in Kodi's music library, the visualization and track information in the music view, and many fixes to focus, labels and dialogs. Many of the other fixes began with their reports. Thank you!

## What's new

- **Keys for your remote.** LexMedia comes with its own keys and asks once whether you want them or Kodi's. With them OK pauses a video, and Up and Down open the player menu. You can switch at any time under Settings > Controls > Player buttons.
- **Settings.** Two levels side by side, as on Android TV: Right goes deeper, Left goes back to the row you came from. Kodi's own settings pages work the same way. Values and numbers are chosen from lists, and themes show a sample.
- **Back stops a video.** It goes on from the same place next time. Before, the video kept playing unseen. Live TV still plays on while you are in its channels or guide.
- **Next episode.** An episode plays to its last picture. Then the next one starts, or a page offers it, depending on **Continue to next episode**.
- **Chapters.** The player shows the name of the chapter, and intros and credits are recognised in 15 languages.
- **Music.** The full-screen view shows the visualization you have chosen in Kodi. Music folders show their own picture. The player bar keeps what you heard last, also after a film and after a restart.
- **Search.** Finds artists too, ignores accents, case and punctuation, and takes title and artist in any order. Results show what you have watched.
- **Large libraries.** Artists, Albums, Tracks and Genres open in one to three seconds instead of about 15. This was measured with 28,000 songs in Docker with a limited processor, not on a real TV box. Long playlists play whole and start much sooner.
- **New libraries.** The first films and shows appear as soon as the scan ends. Before, you had to start Kodi again. An empty home screen leads to Files, where you add your folders.
- **LibreELEC.** Its own settings, with Bluetooth and the network, open from Settings > Advanced.

Also fixed:

- With the interface in 4K, the buttons of the player menu no longer lie over each other.
- With **Ask for a profile** on, Kodi asks once after its start, not after every choice.
- Leaving **Edit details** with unsaved changes asks first.
- When you come back to Home or a library after the side menu, the focus is on its content again.
- In light themes, texts and icons that were hard to see can be read.

See the [full list of changes](https://github.com/AlekseyMko/LexMedia/blob/main/CHANGELOG.md).

## Updating from 0.2.0

- Kodi installs the new version by itself if you use the LexMedia Repository.
- If Kodi does not close after this update, end it and start it again. The old helper can cause this one last time.
- There is no `lexmedia.xml` to copy any more. If you had copied it, LexMedia keeps its keys on without asking and removes the file. A file you have changed yourself stays and wins over the new keys. To get them, move the file out of `keymaps/` and restart Kodi, so your own keys are not lost.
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
