# LexMedia

**A Kodi 21 skin for people who'd rather be watching.** Films, music and radio in one place, easy to reach with a remote.

[Live gallery](https://alekseymko.github.io/LexMedia/) · [Installation](#try-it-in-kodi) · [Screenshots](#a-closer-look) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md)

![LexMedia Home in Kodi with film posters and albums](docs/images/showcase/home.png)

> **Beta for Kodi 21.** Tested with Kodi 21.3 on Linux, earlier versions also on Windows 10 and on a CoreELEC box with a TV remote. [Download the repository ZIP](https://alekseymko.github.io/LexMedia/kodi/repository.lexmedia.zip) for automatic updates.

## Why LexMedia

LexMedia started as more than two weeks of tuning Kodi for one living room: dozens of remapped remote buttons, saved views for each library, six patched skin files and a script just for the OK button. Then, in the middle of a film, pressing Left to go back a few seconds brought up a panel over half the picture. Ten seconds later it was still there.

That was the last straw. Instead of one more patch, the whole evening on the sofa was reworked: finding something to watch, playing it, going back, putting on music or the radio. Most of what took those two weeks is now simply how the skin works.

The layout takes inspiration from Plezy. The library, the player and the add-ons are Kodi's own, so your existing library works as it is.

## What you can do

- **Home.** Open your libraries straight from Home or the side menu, in the order you choose, and arrange the rows of new titles. The mini player lets you pause or skip music without leaving Home.
- **Movies and TV.** Choose Grid or List separately for movies and TV shows, make libraries of your own, or browse your folders as tiles or a tree. Continue Watching shows each series once, with the next episode you haven't seen. Open an episode's menu to mark just that episode as watched.
- **Playback.** Skipping shows a small label at the edge of the screen instead of a panel over the film. LexMedia comes with its own keys for the remote, and you choose what OK, Up and Down do. An episode plays to its last picture, then the next one starts or a page offers it.
- **Music.** Browse by artist, album, genre, track or folder. Large libraries open page by page. Play or shuffle a local folder, including its subfolders. The queue can stand beside the cover while you listen. The player bar keeps what you heard last, also after a restart.
- **Search.** Find films, shows, people, music and radio stations. Accents and the order of the words don't matter.
- **Radio and Live TV (beta).** Listen to stations and watch channels from a Kodi PVR add-on. Live TV has a channel list and a guide. Station and programme details depend on your provider.
- **Files.** Play from a connected drive or add a source to your library. Folders of video add-ons show their pictures.
- **Appearance.** Pick a theme and card size, reorder or hide libraries, choose their folders, and add Kodi's favourites to the side menu. The time stands in the corner of almost every page and opens a menu for the clock and the weather. The interface comes in 24 languages.

## Before you install

- **Do I need a media server?** No. LexMedia uses Kodi's own library and player. It isn't a Plex or Jellyfin client. Movies and shows that an add-on such as Jellyfin for Kodi puts into the Kodi library appear like any others. Music synced to Kodi's library appears in Music and Search. Jellyfin for Kodi tags every title with the name of its server library, so you can keep those libraries apart by making your own from the tags.
- **Will it run on my device?** It's tested with Kodi 21.3 on Linux. Earlier versions were also tested on Windows 10 and on a CoreELEC box with a TV remote. Reports from Android, Google TV and LibreELEC are welcome. Portrait mode on phones isn't supported yet.
- **Is it in the official Kodi repository?** Not yet. The LexMedia Repository gives you automatic updates in the meantime.

## Try it in Kodi

Use a separate test profile first. LexMedia uses your Kodi library. No movies, music, radio streams or server accounts are included.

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

<a id="optional-keyboard-shortcuts"></a>

### Keys and remote buttons

LexMedia brings its own keys for keyboards and TV remotes and asks once, on the home screen, whether you want them or Kodi's. With them OK pauses a video, Up and Down open the player menu, and holding Back outside a video leads to the home screen, in Music one step back. On Home, title pages, library pages, playlists, search and in Music, hold Enter to open the LexMedia menu for the selected item, as the Menu key does. The keys work only while LexMedia is your skin. Kodi's `keymaps/` folder may hold files of your own, and those win over LexMedia's. The switch **LexMedia controls** under **Settings > Controls > Player buttons** turns them on and off at any time. What OK, Up and Down do during a video can be chosen on the same page, with LexMedia's keys and with Kodi's.

Version 0.2.0 and older need a file instead: copy `lexmedia.xml` from [that release](https://github.com/AlekseyMko/LexMedia/releases/tag/v0.2.0) to the active profile's `keymaps/` directory and restart Kodi. Later versions take this copy for a yes, do not ask and remove it. If you have changed it, it stays and wins over the new keys. To get them, move the file out of `keymaps/` and restart Kodi, so your own keys are not lost.

### Manual installation

For manual updates, download both add-on ZIPs from the same [release](https://github.com/AlekseyMko/LexMedia/releases/latest). Use `SHA256SUMS` to verify them. In **Install from zip file**, install **script.lexmedia** first and **skin.lexmedia** second. Repeat for each update. Keep the previous pair for rollback. GitHub's source archives cannot be installed in Kodi.

### Uninstall LexMedia

To undo, switch back to Estuary. LexMedia takes its keys and your choices for the player buttons away with it. If the active profile's `keymaps/` directory still holds `lexmedia.xml` or `zz-lexmedia-choices.xml` from version 0.2.0 or older, move them out and restart Kodi. In **Add-ons > My add-ons**, uninstall **LexMedia** under **Look and feel > Skin** first, then **LexMedia helper** under **Services**. When Kodi asks about related data, select **No** to keep your settings.

If you also want to remove the update source, go to **My add-ons > Add-on repository > LexMedia Repository > Uninstall**.

### Set up your library

Add your video and music sources in Kodi and scan them. Under **Settings > Manage libraries**, hide the libraries you don't use or make up to eight of your own from genres, Kodi tags or folders, for example one for cartoons. To play or shuffle a folder, make sure Kodi can read it.

## A closer look

| Movies | Radio |
| --- | --- |
| ![Blender films in the movie grid](docs/images/showcase/movies.png) | ![Radio stations in a list with artwork for the selected one](docs/images/showcase/radio.png) |
| **Libraries of your own** | **Side menu** |
| ![Two libraries made from folders in the list of libraries](docs/images/libraries.png) | ![The entries of the side menu with arrows to move them](docs/images/sidemenu.png) |
| **Folders as tiles** | **Now playing with the queue** |
| ![Folders of films as tiles with the posters inside](docs/images/showcase/folders.png) | ![The queue beside the cover of the song](docs/images/showcase/queue.png) |
| **Albums** | **Mini player on Home** |
| ![Albums in the Kodi music library](docs/images/showcase/records.png) | ![Music controls on the Home screen](docs/images/showcase/playing.png) |
| **Player with chapters** | **Appearance** |
| ![The player menu over Big Buck Bunny with the name of the chapter](docs/images/showcase/player.png) | ![Appearance settings in the LexMedia profile](docs/images/appearance.png) |

The demo library uses silent tracks and [freely licensed artwork](NOTICE.md#gallery).

## Help improve LexMedia

Open an issue with your Kodi version, device and exact steps. A short recording helps with scrolling or focus problems. [Pull requests](CONTRIBUTING.md) are welcome. To test changes before a release, use the [nightly builds](CONTRIBUTING.md#nightly-builds). Please [report security issues privately](SECURITY.md).

Thanks to [@Xitee1](https://github.com/Xitee1), who built Live TV, Player buttons and Favourites, redesigned the settings, fixed many bugs and tests LexMedia on a real TV box.

LexMedia builds on Estuary and takes design inspiration from Plezy. It is independent of both projects. Original code is [GPLv2](LICENSE). See [credits and third-party terms](NOTICE.md).
