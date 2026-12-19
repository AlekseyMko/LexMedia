# LexMedia

**A Kodi 21 skin for the living room.** Browse your movies, TV shows, music and radio stations from the sofa. Use a keyboard or a compatible Kodi remote.

[Releases](https://github.com/AlekseyMko/LexMedia/releases) · [Installation](#try-it-in-kodi) · [Screenshots](#a-closer-look) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md)

![LexMedia Home in Kodi with Blender films and independent music](docs/images/showcase/home.png)

> **Preview build.** Tested in an isolated Kodi 21.3 session on Linux. Public distribution is pending a [licensing review](NOTICE.md).

## What you can do

- **Movies and TV.** Choose Grid or List separately for movies and TV shows. The Folders view shows a directory tree. Open the three-dot menu on an episode to mark just that episode as watched. On keyboards that send repeated Select actions to Kodi, holding Enter opens the same menu.
- **Music.** Browse scanned tracks by artist, album or genre. Play or shuffle a local folder. On Home, use the mini player to pause or resume music without opening Now Playing.
- **Radio.** Switch to List to see details beside the selected station. Descriptions, artwork and program information depend on your Kodi PVR provider.
- **Appearance.** Pick a palette and change card density in Appearance. Reorder libraries in Manage Libraries. Advanced settings use Kodi's own categories.

## Try it in Kodi

Use a separate test profile and back up your keymaps first. LexMedia uses your Kodi library. No movies, music, radio streams or server accounts are included.

1. [Build the preview](CONTRIBUTING.md#build-and-test) and find **script.lexmedia** and **skin.lexmedia** in `dist/`. If you download from [Releases](https://github.com/AlekseyMko/LexMedia/releases), get both add-on ZIPs from the same release under **Assets**. Leave them zipped. GitHub's source archives cannot be installed in Kodi.
2. In Kodi, open **Add-ons > Install from zip file**. If prompted, enable **Unknown sources** under **Settings > System > Add-ons** only for packages you trust. Install **script.lexmedia** first, then **skin.lexmedia**.
3. Accept the switch to LexMedia and select **Yes** again to keep it. If the prompt times out, select **Settings > Interface > Skin > Skin > LexMedia** and confirm. Restore your previous **Unknown sources** setting.
4. For optional shortcuts on keyboards and remotes that send keyboard events, copy `lexmedia.xml` to the active profile's `keymaps/` directory and restart Kodi. This file affects other skins too. Check for conflicting mappings first.

The build also produces `lexmedia.xml` and a `SHA256SUMS` file for checking the downloads. To update, install the new helper and skin in the same order. Keep the previous pair for rollback.

To undo, switch back to Estuary, remove only the LexMedia keymap you installed, restore your previous mappings and restart. In **Add-ons > My add-ons**, uninstall **LexMedia** under **Look and feel > Skin** first, then **LexMedia helper** under **Services**. When Kodi asks about related data, select **No** to keep your settings.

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
