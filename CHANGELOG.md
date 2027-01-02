# Changelog

## Unreleased

## 0.4.0

[@Xitee1](https://github.com/Xitee1) asked for the side menu of this release ([#25](https://github.com/AlekseyMko/LexMedia/issues/25)) and reported faults, many of which are fixed here ([#13](https://github.com/AlekseyMko/LexMedia/issues/13), [#34](https://github.com/AlekseyMko/LexMedia/issues/34), [#73](https://github.com/AlekseyMko/LexMedia/issues/73)). [@george1955](https://github.com/george1955) asked for the pictures in the folders of video add-ons ([#100](https://github.com/AlekseyMko/LexMedia/issues/100)). Thank you!

### New

- **Libraries of your own.** With **Add library** in Settings > Manage libraries you make up to eight libraries of movies or TV shows from genres, Kodi tags or folders, and give each a name. They stand on Home and in the side menu like the others, and their titles leave Movies and TV shows. New titles of them join the row New movies or New TV shows on Home until you give them a row of their own in **Sections**. A title can be in several of them, but while one of these is hidden it shows in none. ([#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- **Arrange the side menu.** **Side menu**, in the menu of Home and in Settings > Manage libraries, lists the entries. OK puts one into the menu or takes it out, and two arrows move it. The libraries on Home follow the same order. Home and Settings are always in the menu, and a hidden library is not in the list. The entry **Libraries** can stand beside single libraries. ([#130](https://github.com/AlekseyMko/LexMedia/pull/130))
- **A side menu of icons.** **Look**, in the same list, keeps the side menu folded. With **Icons only** the name of the entry shows beside its icon. With **Icons, open at once** a section opens as soon as you rest on its icon, and Right or OK goes into it. Now playing, Search, Files, Settings and Power still wait for OK. ([#130](https://github.com/AlekseyMko/LexMedia/pull/130), [#134](https://github.com/AlekseyMko/LexMedia/pull/134))
- **Sections of Home.** **Sections**, in the menu of Home, puts the rows of new titles in your order, adds a row or takes one away. One row can show several libraries of movies or of TV shows, and **See all** then asks which one to open. ([#128](https://github.com/AlekseyMko/LexMedia/pull/128), [#129](https://github.com/AlekseyMko/LexMedia/pull/129), [#138](https://github.com/AlekseyMko/LexMedia/pull/138))
- **Folders as tiles.** **Folders** is a tab of every library of movies or TV shows. A folder is a tile with up to four of its posters and opens as a page with Play and Shuffle. A folder with a single film or show appears as that title. A switch in the header changes between the tiles and the tree of folders. ([#106](https://github.com/AlekseyMko/LexMedia/pull/106), [#129](https://github.com/AlekseyMko/LexMedia/pull/129), [#141](https://github.com/AlekseyMko/LexMedia/pull/141))
- **Music folders as a tree.** The same switch in **Music** > **Folders** shows a tree that opens in place, down to the songs, with Play and Shuffle on every folder. ([#112](https://github.com/AlekseyMko/LexMedia/pull/112), [#141](https://github.com/AlekseyMko/LexMedia/pull/141))
- **Time and weather.** Almost every page has the same header, with the time and, if Kodi has a weather add-on, the weather at the right. They open a menu for the clock, the time zone, the temperature unit and the city. **Clock** and **Weather** in Settings > Appearance switch them off, and **Clock and weather** in the menu of Home brings them back. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102), [#104](https://github.com/AlekseyMko/LexMedia/pull/104))
- **Queue beside the cover.** Now playing has a second layout, where the queue stands beside the cover and follows the song. A switch at the top right changes the layout. The pencil above the queue shows the buttons that move and remove songs, save the queue and clear it. The button beside it shows the lyrics in place of the queue. ([#136](https://github.com/AlekseyMko/LexMedia/pull/136), [#141](https://github.com/AlekseyMko/LexMedia/pull/141))
- **Pictures in the folders of video add-ons.** In Files films and shows of an add-on are posters, and clips and episodes are wide cards with title and length. Menus and folders without pictures stay a list. A switch in the header changes to the list, for all add-ons at once. ([#144](https://github.com/AlekseyMko/LexMedia/pull/144))
- **Refresh for one library.** Every library of movies or TV shows and Music have a **Refresh** button in the header. It looks for new files in the folders you chose for that library. Without chosen folders it looks in the sources that hold films or shows or nothing yet, and sometimes in all of them. It turns until it is done. Refresh on Home still looks through everything, and now turns until the music is done too. ([#114](https://github.com/AlekseyMko/LexMedia/pull/114), [#115](https://github.com/AlekseyMko/LexMedia/pull/115), [#129](https://github.com/AlekseyMko/LexMedia/pull/129), [#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- **Visualisation in the menu of Now playing.** Choose one, switch it off or open its settings there. **Get more...** installs others where Kodi's repositories have some for your device. ([#110](https://github.com/AlekseyMko/LexMedia/pull/110), [#113](https://github.com/AlekseyMko/LexMedia/pull/113))

### Improved

**Home and libraries**

- **Settings > Manage libraries** is one list. Two arrows beside every library change the order, and a page beside the list hides a library or chooses its folders. A new order shows at once, without loading the skin again. ([#105](https://github.com/AlekseyMko/LexMedia/pull/105), [#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- On a new installation Home shows new movies, new TV shows and new albums. ([#128](https://github.com/AlekseyMko/LexMedia/pull/128), [#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- Behind the new albums on Home is a soft picture of the artist, or of the cover, that fills the screen. Radio stations have no picture behind them. ([#98](https://github.com/AlekseyMko/LexMedia/pull/98))
- A large library opens sooner the first time, because the pictures behind Home are made only for the titles in its rows. With 5,000 films Movies opened in 9.6 seconds instead of 13 to 14, measured in a container on a Mac held to half a processor core, not on a real TV box. ([#140](https://github.com/AlekseyMko/LexMedia/pull/140))
- A collection has the buttons of a film: Play, Shuffle and a menu that marks all its films as watched. ([#105](https://github.com/AlekseyMko/LexMedia/pull/105))
- The pages of films, shows, episodes, people and collections show their name in the header at once, in place of the logo of a film. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- On Home the libraries stay at the top while the rows scroll. Now playing, the pages of titles and artists and every page below the first one in Settings and Files have an arrow back, for the mouse and a finger too. The search field stands in the header, which leaves more room for the results. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- The list of libraries at the top of a page has icons, as in Music, and in the tree a folder has the icon of a folder. ([#106](https://github.com/AlekseyMko/LexMedia/pull/106), [#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- Files show the whole way to a folder, such as Files / Video / Films / 2019, or the name of the add-on and of its folder. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102), [#144](https://github.com/AlekseyMko/LexMedia/pull/144))
- Lists no longer begin with "..", because the arrow in the header leads back. An empty list says that nothing is here yet. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- **Delete file** on a film with several versions says before you confirm that all versions leave the library, with your rating, and that the other files stay on the disk. It used to take them out without a word. ([#122](https://github.com/AlekseyMko/LexMedia/pull/122))

**Music and radio**

- Music folders without a picture of their own show the covers of up to four of their albums. Folders inside a folder keep the folder icon. ([#111](https://github.com/AlekseyMko/LexMedia/pull/111))
- Albums and playlists share one page with a smaller cover, so more tracks fit on the screen. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- An artist has Play, Shuffle and a menu in the header. A music folder that holds folders has the menu too. ([#105](https://github.com/AlekseyMko/LexMedia/pull/105))
- The menu of Tracks has **Play next** and **Add to queue** for all tracks. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- Every song of the queue has a cross that removes it, so you need not hold OK. In the new layout the pencil brings the crosses. The queue also says whether it is in order or shuffled. ([#105](https://github.com/AlekseyMko/LexMedia/pull/105), [#136](https://github.com/AlekseyMko/LexMedia/pull/136))
- Radio as a list and the TV channels have three dots at the end of every row, as songs do. Right leads to them, and OK or a click opens the menu of that row. The tiles of stations have them in the corner, for the mouse and a finger. ([#142](https://github.com/AlekseyMko/LexMedia/pull/142))

**Texts and settings**

- A long description or **File information** turns its pages with the wheel of the mouse, and the bar beside it is easier to take. ([#124](https://github.com/AlekseyMko/LexMedia/pull/124))
- Kodi's information about a video that is not in the library has the arrow back, so the mouse and a finger can leave it. Trailer and Refresh show only when they can do something. ([#124](https://github.com/AlekseyMko/LexMedia/pull/124))
- Settings show a value chosen in Kodi that LexMedia does not offer, such as 2.1 speakers, by Kodi's own name. Before, the first value of the list had the check mark. ([#120](https://github.com/AlekseyMko/LexMedia/pull/120))
- Settings that your device does not have, or that Kodi hides, are no longer shown. The power menu no longer offers to minimise Kodi on LibreELEC and CoreELEC. ([#96](https://github.com/AlekseyMko/LexMedia/pull/96))
- Escape on a keyboard goes back one level in the menus at the side, also with Kodi's own keys. ([#128](https://github.com/AlekseyMko/LexMedia/pull/128))

### Fixed

**Crashes and a busy processor**

- Kodi no longer crashes when you switch the profile while a radio station or a TV channel plays. ([#93](https://github.com/AlekseyMko/LexMedia/pull/93))
- Back while a list of Music is still loading no longer crashes Kodi. ([#133](https://github.com/AlekseyMko/LexMedia/pull/133))
- Kodi no longer crashes at the end of a music scan while a list of Music is open, and the list no longer turns empty. ([#115](https://github.com/AlekseyMko/LexMedia/pull/115))
- Kodi no longer closes when a folder, a file or a playlist has a name that is not UTF-8, as old disks and shares can have. Its songs play and stay in the queue. ([#116](https://github.com/AlekseyMko/LexMedia/pull/116))
- Starting a song of a music add-on from its page, its menu or the queue no longer hangs Kodi. ([#117](https://github.com/AlekseyMko/LexMedia/pull/117))
- Kodi no longer hangs when you switch the profile or quit just as a film ends, or right after you changed a shortcut. ([#117](https://github.com/AlekseyMko/LexMedia/pull/117))
- Kodi could crash, though rarely, when LexMedia asked it for something new while a window loaded. This is now far less likely. ([#131](https://github.com/AlekseyMko/LexMedia/pull/131))
- **Install** on LexMedia itself, in the list of another repository, asks to switch to Estuary first. It could crash Kodi. ([#95](https://github.com/AlekseyMko/LexMedia/pull/95))
- LexMedia no longer keeps the processor busy after a library scan, a search or a visit to a library. ([#95](https://github.com/AlekseyMko/LexMedia/pull/95))

**Profiles**

- After you switch the profile, LexMedia no longer shows filters, albums, folders or pages of the profile before, and the filters of one no longer overwrite those of the other. ([#121](https://github.com/AlekseyMko/LexMedia/pull/121))
- **Ask for a profile** no longer interrupts what plays, or a channel that Kodi opens at its start. With TV or radio channels the question waits up to 20 seconds until they are ready. ([#121](https://github.com/AlekseyMko/LexMedia/pull/121))
- The folders chosen in Manage libraries count as soon as you change the skin to LexMedia. Before, they did only after a restart of Kodi or a visit to the settings. ([#121](https://github.com/AlekseyMko/LexMedia/pull/121))

**Home and libraries**

- Continue Watching is no longer short when what you played last is in a hidden library. ([#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- Titles of a hidden library no longer stand in Similar titles, in collections and on the pages of people. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- The page of a library follows the library you pick: **For you** shows its titles at once. A library of movies opens also while Movies are hidden; TV shows opened in its place. When the library you were in has been hidden, the page opens on another one of the same kind. ([#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- When a row or a library goes from Home while another page is open, something has the focus when you come back. ([#126](https://github.com/AlekseyMko/LexMedia/pull/126))
- A side menu with many entries scrolls and no longer lies over the power button. Left on the page of Live TV works also when Live TV is not in the side menu. ([#129](https://github.com/AlekseyMko/LexMedia/pull/129))
- While music plays, the titles of the row with the focus on Home no longer hide under the player bar. ([#102](https://github.com/AlekseyMko/LexMedia/pull/102))
- Dark pictures behind Home no longer show stripes. ([#98](https://github.com/AlekseyMko/LexMedia/pull/98))
- In the tree of folders OK, Play, Shuffle and the menu act on the row you see, also right after a folder has opened. Only a press in the moment the list changes can still meet the new row. Two quick presses on **Load more** or **Back** turn one page. ([#127](https://github.com/AlekseyMko/LexMedia/pull/127))
- Play and Shuffle on a folder whose films have just left the library no longer start the films of other folders. ([#108](https://github.com/AlekseyMko/LexMedia/pull/108))
- OK opens a folder in every list of a video add-on. In lists that the add-on calls episodes it did nothing, for example on Next page or Load more. ([#143](https://github.com/AlekseyMko/LexMedia/pull/143))
- The progress of a scan stands below the header and no longer covers its buttons. ([#114](https://github.com/AlekseyMko/LexMedia/pull/114))

**Search, editing and deleting**

- **All** in Search shows actors and radio stations also when there are very many results. ([#138](https://github.com/AlekseyMko/LexMedia/pull/138))
- Search finds a title by its new name when Kodi tells of the change while Search is open. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- In **Edit details** and **Edit tags** the suggested names keep their places, and a check marks the chosen ones. Before, they moved up after each press, so a quick second press could add another name. Up and Down reach them too. While **Edit tags** saves, the list takes no more changes. ([#125](https://github.com/AlekseyMko/LexMedia/pull/125))
- **Edit details** shows the poster; its row was empty. It also asks about unsaved changes when you leave it through the player bar. ([#97](https://github.com/AlekseyMko/LexMedia/pull/97), [#98](https://github.com/AlekseyMko/LexMedia/pull/98))
- Deleting an episode from a file that holds two asks about both and removes both. The page of the show no longer offers a deleted episode. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- A film in a DVD or Blu-ray folder has no **Delete file** any more, because only a small index file went and the film stayed on the disk. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- When a file is deleted but its entry stays in Kodi's library, LexMedia says that the file is deleted. Before, it said the opposite. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- A playlist with a single entry shows and plays it, and playlists with relative paths can be edited. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109), [#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- **View details** in the menu of a Continue Watching card opens the page. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))

**Episodes**

- A file that holds two episodes plays once, and its second episode is no longer offered as the next one. A watched special no longer puts the other specials before the next episode. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- When folders are chosen for TV shows, an episode outside them is no longer offered as the next one. A show that you started from outside them goes on as before. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- Videos that another app adds to the queue are kept when the next episode starts, and the next episode still plays when the app has changed the queue. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))

**Music**

- Shuffle plays every song. Songs that landed before the first one were left out. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- A song added with **Play next** while Shuffle is on still plays next after you turn Shuffle off. ([#137](https://github.com/AlekseyMko/LexMedia/pull/137))
- **Play now** in the menu of a song in a folder starts that song, and **Play next** and **Add to queue** in the menu of a page of songs add them. They did nothing while animations were on. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- A song added while a long list still loads stands at the end of the queue, after the whole list. Music started meanwhile, or from a phone right after the start of Kodi, is no longer mixed with the old queue. ([#99](https://github.com/AlekseyMko/LexMedia/pull/99), [#101](https://github.com/AlekseyMko/LexMedia/pull/101))
- **Add to queue** no longer ends the TV channel in the small window, and the waiting song keeps its place when you add others. ([#119](https://github.com/AlekseyMko/LexMedia/pull/119))
- When a remote app on a phone changes the waiting queue, the player bar names the song that waits now, and Play starts that queue. Before, the old queue came back. ([#119](https://github.com/AlekseyMko/LexMedia/pull/119), [#123](https://github.com/AlekseyMko/LexMedia/pull/123))
- When Kodi cleans its music library between two of the chosen folders, a scan no longer leaves out the folders after it. ([#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- The only song of the queue, removed while it plays, no longer stays in the player bar on slower devices. ([#107](https://github.com/AlekseyMko/LexMedia/pull/107))
- The queue mutes the songs already heard, and only those. ([#139](https://github.com/AlekseyMko/LexMedia/pull/139))
- An album has the same picture everywhere. A folder on a network share with `#`, `?` or `|` in its name shows its whole name. Track information shows the date once. ([#99](https://github.com/AlekseyMko/LexMedia/pull/99))
- The arrow beside the sort order of Music shows the order of Music, and the menus of Music, Radio, Live TV and Now playing show their own icons. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109))
- Back to Music from a section that you opened from its side menu leads to the page, not into the side menu. ([#139](https://github.com/AlekseyMko/LexMedia/pull/139))

**Mouse, touch and remotes**

- Back on a phone remote, a gamepad or a TV remote over HDMI takes the same steps as on other remotes, for example to the top of a long list first. Before, it closed the page at once. It also turns down the next episode when its button shows. ([#97](https://github.com/AlekseyMko/LexMedia/pull/97))
- A click or tap on a row that the edge of the screen cuts opens that item, not one of the row above. ([#118](https://github.com/AlekseyMko/LexMedia/pull/118))
- The mouse no longer filters a library when it rests on the letters, or changes the season when it crosses the seasons. A click does. On Android a season still changes under the mouse. ([#118](https://github.com/AlekseyMko/LexMedia/pull/118))
- A long press on a touch screen no longer ends the film. ([#118](https://github.com/AlekseyMko/LexMedia/pull/118))
- The stars of **Set your rating** take a tap, and the three dots on the page of a station open their menu in every language. ([#109](https://github.com/AlekseyMko/LexMedia/pull/109), [#118](https://github.com/AlekseyMko/LexMedia/pull/118))
- Right in the side menu of the file manager leads back to the files. ([#97](https://github.com/AlekseyMko/LexMedia/pull/97))

**Settings and looks**

- **Continue to next episode**, **Background opacity** and **Use screen margins** change only their own part of Kodi's setting. What else you chose in Kodi stays. Confirming a number without a change keeps Kodi's value too. ([#96](https://github.com/AlekseyMko/LexMedia/pull/96), [#132](https://github.com/AlekseyMko/LexMedia/pull/132))
- Your own colours can be chosen again on the theme page after you picked another theme. ([#96](https://github.com/AlekseyMko/LexMedia/pull/96))
- **Enter hex colour** keeps the opacity of a colour that is not solid. ([#120](https://github.com/AlekseyMko/LexMedia/pull/120))
- Light themes: the details of the chosen search result are readable again. They were black on black. ([#139](https://github.com/AlekseyMko/LexMedia/pull/139))
- The icon of the side menu that has the focus no longer vanishes while a menu lies above. ([#139](https://github.com/AlekseyMko/LexMedia/pull/139))
- Long names in the side menu and **Use a URL** are no longer cut off. The buttons on empty pages look the same everywhere. ([#98](https://github.com/AlekseyMko/LexMedia/pull/98))

### When you update from 0.3.0

- If you use Cartoons, they become a library of your own in the same place, with the same view, sorting and filters. You can rename or delete it. Without such films or folders Cartoons go. They also go when they were hidden and made from the tag while folders are chosen for Movies. The films stay as they were.
- Your side menu and the rows of Home stay as they were. The row New cartoons now has the name of its library, Cartoons. Right after the update the side menu can show only Home and Settings, and Home no libraries, for a few seconds, once.
- The button **Manage libraries** on Home is now in the menu of the three dots, and **Refresh** is an icon.
- The time shows on its own, and the weather too if Kodi has a weather add-on. Settings > Appearance switches them off.
- The switches **Side menu shortcuts**, **Favourites** and **Live TV (beta)** are gone. Use the list **Side menu**.
- The pages **Change order** and **Choose folders** are gone. The arrows and the page of each library in Manage libraries take their place. The folder of the radio recordings is still in Settings > General.
- **Folders** has moved from the grouping to the tabs. If you had chosen it there, you find the tab with the tree.
- **Refresh** has moved from the menu of the three dots to the header.
- Right in the list of stations leads to the three dots. The page of a station is the last row of that menu, **Station page**, if you have chosen a folder for recordings.
- OK on the folder of a season in Files opens it instead of playing all of it.
- To have ".." back in the lists, turn on **Show parent folder items** in Settings > Advanced. Other skins keep their own choice.
- The pictures behind Home are made again once.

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
