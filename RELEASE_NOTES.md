LexMedia 0.4.0 lets you arrange it your way: libraries of your own, your own side menu and your own rows on Home. It also fixes many of the faults that could crash Kodi.

## What's new

- **Libraries of your own.** Under Settings > Manage libraries you make up to eight libraries of movies or TV shows from genres, Kodi tags or folders, for example one for cartoons or one for each library of your Jellyfin server.
- **Side menu.** Choose its entries and their order. It can stay folded as icons, and a section can open as soon as you rest on its icon.
- **Home.** **Sections**, in the menu of Home, puts the rows of new titles in your order. One row can show several libraries.
- **Folders.** Folders of films and shows are tiles now, and the tree is still there. Music folders can be a tree too.
- **Time and weather.** They stand at the top of almost every page, the weather if Kodi has a weather add-on. You can switch both off in Settings > Appearance. Most pages have an arrow back there, for the mouse and a finger.
- **Now playing.** A second layout shows the queue beside the cover. You can choose and install visualisations from its menu.
- **Video add-ons.** Folders with pictures show them instead of a plain list.
- **Refresh.** Every video library and Music have their own Refresh button. If you chose folders for a library, it looks only there.
- **Radio and Live TV.** Every station and channel in a list has three dots that open its menu.

Also fixed:

- Kodi no longer crashes when you switch the profile during radio or TV, when you press Back while Music loads, or at the end of a music scan with a list of Music open.
- Shuffle plays every song, and a song added with **Play next** keeps its turn after you switch Shuffle off.
- The queue no longer mixes old and new music while a long list loads, or when you start music from your phone right after Kodi starts.
- A click or tap on a row that is cut by the edge of the screen opens the right item.
- Back on a phone remote, a gamepad or a TV remote over HDMI works as on other remotes.
- Settings that you changed in Kodi itself keep more of their own values.

See the [full list of changes](https://github.com/AlekseyMko/LexMedia/blob/main/CHANGELOG.md#040).

## Thank you

[@Xitee1](https://github.com/Xitee1) asked for the new side menu and reported several of the faults that are fixed here. [@george1955](https://github.com/george1955) asked for the pictures in the folders of video add-ons.

## Updating from 0.3.0

- Kodi installs the new version by itself if you use the LexMedia Repository. There is nothing to set up.
- Cartoons become a library of your own. You can rename or delete it. If you have none, the library goes. The [list of changes](https://github.com/AlekseyMko/LexMedia/blob/main/CHANGELOG.md#when-you-update-from-030) names the one other case.
- **Manage libraries** on Home is now in the menu of the three dots at the top right.
- The switches for the side menu are now one list, **Side menu**, in the menu of Home and under Settings > Manage libraries. The libraries on Home follow its order.
- Folders of a library is now a tab beside the others, and Refresh has moved to the header.
- Lists no longer begin with "..". To have it back, turn on **Show parent folder items** under Settings > Advanced.
- Right in the list of stations leads to the three dots. It used to open the page of the station. That page is now the last row of the menu, if you have chosen a folder for recordings.
- Right after the update the side menu can show only Home and Settings, and Home no libraries, for a few seconds, once.

LexMedia is a beta for Kodi 21. This version was tested with Kodi 21.3 on Linux. Earlier versions were also tested on a Windows 10 PC and in part on a CoreELEC box with a TV remote. This one hasn't been tried on Windows, on a TV box or on a touch screen yet, so reports are welcome. If you're new, try it in a separate profile with your own media.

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
