# LexMedia

**A Kodi 21 skin for the sofa.** Rewind without a panel over the film, press Back without losing your place, and keep music and radio as close as your movies.

[Live gallery](https://alekseymko.github.io/LexMedia/) · [Installation](#try-it-in-kodi) · [Screenshots](#a-closer-look) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md)

![LexMedia Home in Kodi with Blender films and independent music](docs/images/showcase/home.png)

> **Beta for Kodi 21.** Tested on Linux with Kodi 21.3. [Download the repository ZIP](https://alekseymko.github.io/LexMedia/kodi/repository.lexmedia.zip) for automatic updates.

## Why I made it

I wanted to hear one line of a film again. I pressed Left on the remote, and on my setup the controls covered half the picture and stayed there. I tried other apps and liked how Plezy handled films, but I also listen to a lot of music and radio, and I wanted those to be just as easy. So I kept Kodi's library and player and built the interface I was missing.

| What bothered me | What LexMedia does |
| --- | --- |
| Controls cover the film when you skip back a few seconds | A small badge shows how far you jumped. The picture stays visible. |
| Back takes you somewhere unexpected | Back is meant to return you to the item you came from. If it doesn't, that's a bug worth reporting. |
| Too many presses to reach a library | Libraries open straight from Home or the side menu. |
| Music is playing and you have to hunt for the controls | A mini player sits at the bottom of Home. |
| Radio is a full-screen picture instead of a list | Radio List shows your stations with details beside them. |

## What you can do

- **Movies and TV.** Choose Grid or List separately for movies and TV shows. Continue Watching offers the next episode you haven't seen. Open an episode's menu to mark just that episode as watched.
- **Music.** Browse by artist, album, genre or folder. Play or shuffle a local folder, including its subfolders.
- **Radio and Live TV (beta).** Listen to stations and watch channels from a Kodi PVR add-on. Live TV has a channel list and a guide. Station and programme details depend on your provider.
- **Files.** Play from a connected drive or add a source to your library.
- **Your buttons.** Choose what OK, Up and Down do during a film: open the menu, pause, change the volume or jump between chapters.
- **Your layout.** Pick a palette and card density, reorder or hide libraries, choose their folders, and add Kodi's favourites to the side menu.

## Before you install

- **Do I need a media server?** No. LexMedia uses Kodi's own library and player. It isn't a Plex or Jellyfin client. Movies and shows that an add-on such as Jellyfin for Kodi puts into the Kodi library appear like any others. [Separate server libraries](https://github.com/AlekseyMko/LexMedia/issues/49) aren't supported yet, and synced music may be missing from Music and Search.
- **Will it run on my device?** I test on Linux with Kodi 21.3, and the main contributor tests on a CoreELEC box with a TV remote. Reports from Android, Google TV and LibreELEC are very welcome. Windows and portrait mode on phones aren't supported yet.
- **Is it in the official Kodi repository?** Not yet. The LexMedia Repository gives you automatic updates in the meantime.

## Try it in Kodi

Use a separate test profile and back up your keymaps first. LexMedia uses your Kodi library. No movies, music, radio streams or server accounts are included.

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

If the switch times out, go to **Settings > Interface > Skin > Skin > LexMedia** and confirm.

### Optional keyboard shortcuts

For keyboards and remotes that send keyboard events, download `lexmedia.xml` from [Releases](https://github.com/AlekseyMko/LexMedia/releases/latest). Back up your keymaps, check for conflicts and copy the file to the active profile's `keymaps/` directory. Restart Kodi. On Home, title pages, library pages, playlists and search, hold Enter to open the LexMedia menu for the selected item, as the Menu key does. These shortcuts affect other skins too. Kodi does not update this file.

### Manual installation

For manual updates, download both add-on ZIPs from the same [release](https://github.com/AlekseyMko/LexMedia/releases/latest). Use `SHA256SUMS` to verify them. In **Install from zip file**, install **script.lexmedia** first and **skin.lexmedia** second. Repeat for each update. Keep the previous pair for rollback. GitHub's source archives cannot be installed in Kodi.

### Uninstall LexMedia

To undo, switch back to Estuary. Move `lexmedia.xml` (optional shortcuts) and `zz-lexmedia-choices.xml` (custom shortcuts) out of the active profile's `keymaps/` directory if present. Restore your previous mappings and restart Kodi. In **Add-ons > My add-ons**, uninstall **LexMedia** under **Look and feel > Skin** first, then **LexMedia helper** under **Services**. When Kodi asks about related data, select **No** to keep your settings.

If you also want to remove the update source, go to **My add-ons > Add-on repository > LexMedia Repository > Uninstall**.

### Set up your library

Add your video and music sources in Kodi and scan them. The optional Cartoons section uses the Kodi movie tag `Cartoons`. Hide unused sections under Manage Libraries. For a grid without a `..` tile, disable Kodi's parent directory items. Folder shuffle requires a path the operating system can read. For network shares, mount the share on the device or browse scanned tracks in Kodi's music library.

## A closer look

| Choose an album | Control music from Home |
| --- | --- |
| ![Independent albums in the Kodi music library](docs/images/showcase/records.png) | ![Music controls on the Home screen](docs/images/showcase/playing.png) |
| **Scroll under a fixed toolbar** | **Adjust layout and density** |
| ![Tracks in the music library](docs/images/showcase/songs.png) | ![Appearance settings in the LexMedia profile](docs/images/appearance.png) |

The demo library uses silent tracks and [Creative Commons artwork](NOTICE.md#gallery).

## Help improve LexMedia

Open an issue with your Kodi version, device and exact steps. A short recording helps with scrolling or focus problems. [Pull requests](CONTRIBUTING.md) are welcome. Please [report security issues privately](SECURITY.md).

Special thanks to [@Xitee1](https://github.com/Xitee1), who built Live TV, Player buttons, Favourites and much more, and tested it all on a real TV box.

LexMedia builds on Estuary and takes design inspiration from Plezy. It is independent of both projects. Original code is [GPLv2](LICENSE). See [credits and third-party terms](NOTICE.md).
