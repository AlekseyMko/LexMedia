# LexMedia

**A Kodi 21 skin for the living room.** Browse your movies, TV shows, music and radio stations from the sofa. Use a keyboard or a compatible Kodi remote.

[Live gallery](https://alekseymko.github.io/LexMedia/) · [Installation](#try-it-in-kodi) · [Screenshots](#a-closer-look) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md)

![LexMedia Home in Kodi with Blender films and independent music](docs/images/showcase/home.png)

> **Beta for Kodi 21.** Tested on Linux with Kodi 21.3. [Download the repository ZIP](https://alekseymko.github.io/LexMedia/kodi/repository.lexmedia.zip) for automatic updates.

## What you can do

- **Movies and TV.** Choose Grid or List separately for movies and TV shows. The Folders view shows a directory tree. Open the three-dot menu on an episode to mark just that episode as watched. With the optional keyboard shortcuts, hold Enter to open the same menu.
- **Music.** Browse scanned tracks by artist, album or genre, including music a media server add-on syncs into the library. Large lists open 500 entries at a time. Search finds artists, albums and tracks. A music source left out in Manage Libraries stays out of Music and Search. Play or shuffle a local folder. On Home, use the mini player to pause or resume music without opening Now Playing.
- **Radio.** Switch to List to see details beside the selected station. Descriptions, artwork and program information depend on your Kodi PVR provider.
- **Live TV (beta).** Watch TV channels from a Kodi PVR add-on. Browse the channel list or the guide, and pick a channel group. Without TV channels, Live TV leads to Kodi's PVR add-ons.
- **Appearance.** Pick a palette and change card density in Appearance. Reorder libraries in Manage Libraries. Advanced settings use Kodi's own categories. On CoreELEC, Advanced also opens the CoreELEC settings.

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

LexMedia builds on Estuary and takes design inspiration from Plezy. It is independent of both projects. Original code is [GPLv2](LICENSE). See [credits and third-party terms](NOTICE.md).
