This release adds Live TV, Files, Favourites and a choice of player buttons, and LexMedia now works in Kodi for Windows. Most of the fixes are about moving around with a remote.

## Thank you, @Xitee1

Ten of the changes in this release come from [@Xitee1](https://github.com/Xitee1), who tests LexMedia on a real TV box. Live TV, Player buttons, Favourites, the Continue Watching changes and the CoreELEC settings are all their work. They also opened 30 detailed issues. Thank you!

## What's new

- **Live TV (beta).** A channel list, a guide and channel preview for Kodi's TV channels. Tested with IPTV Simple, so reports with other PVR add-ons help a lot.
- **Files.** Play from a connected drive or add it to your library.
- **Player buttons.** Choose what OK, Up and Down do during a film.
- **Favourites.** Add Kodi's favourites to the side menu under Settings > Appearance.
- **Music folders.** Artwork, Play and Shuffle for folders, and your place is kept when you go back up.
- **Library folders.** Pick the folders each library shows in Manage Libraries.
- **Continue Watching.** Each series appears once, without episodes you have already watched.
- **Navigation.** The focus stays where you left it on Home, in Search, in Music and after movie details.
- **Windows.** In 0.1.0 the skin opened in Kodi for Windows, but title pages, search, music, the player menus and settings did not respond. Now they do.
- **Themes.** Your theme comes back when you switch to another skin and return.
- **Updates through Kodi.** Install from the LexMedia Repository once, and Kodi installs new versions for you.

See the [full list of changes](https://github.com/AlekseyMko/LexMedia/blob/main/CHANGELOG.md).

## Updating from 0.1.0

- If you use the optional `lexmedia.xml` keyboard shortcuts, download the file again below. Kodi does not update it.
- If you had turned off Player navigation, choose what Up and Down do again under Settings > Player buttons.
- If you installed the two ZIPs, follow **Already installed the two ZIPs?** below once to get automatic updates.

LexMedia is a beta for Kodi 21, tested with Kodi 21.3 on Linux and on a Windows 10 PC, and on a CoreELEC box with a TV remote. Live TV, radio, network shares and remotes haven't been tested on Windows yet, so reports are welcome. If you're new, try it in a separate profile with your own media.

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

The optional `lexmedia.xml` keyboard shortcuts are managed separately. See the [setup guide](https://github.com/AlekseyMko/LexMedia#optional-keyboard-shortcuts) before installing them.

For [manual installation](https://github.com/AlekseyMko/LexMedia#manual-installation), use the two add-on ZIPs under Assets. To switch back, choose Estuary under **Settings > Interface > Skin**.

## Something not right?

Physical remote support varies by device. If a button behaves unexpectedly, [report the steps](https://github.com/AlekseyMko/LexMedia/issues) with your Kodi version, device and input method. Remove personal data from logs and screenshots.
