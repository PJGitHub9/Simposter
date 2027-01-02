# Changelog

## v2.3.0-beta.24 (2027-01-02)

### Changed
- The docs cover v2.3: every page follows the new menu, title pages, Designs, Overlays, History, System and Settings, with new screenshots. The picture tours are redone, and there is a new one for a title's page.
- New in the docs: **Where things moved in v2.3**, a table from each old page to its new place.

### Fixed
- Other art, Backdrops could show the titles of all your movie libraries, or the same title twice, after you opened it or changed library.

## v2.3.0-beta.23 (2027-01-02)

### Changed
- **Keep mine** keeps the poster you sent and keeps its overlays updating, on every plan. On a Simposter design it used to switch the title to **Don't touch**, which also stopped the overlays. Season posters, title cards and art still follow the plan. **Resume plan** on the title's page undoes it. Titles already on Don't touch stay that way: Don't touch is the choice for stopping everything.
- The library filter **Waiting** is now two: **Waiting for MediUX** (no poster from your creators yet) and **Waiting for art** (a fallback is used until better art is out).
- Picking a library filter shows one line that says what it means and what to do, for example under **Needs a look**.

### Fixed
- A poster you sent by hand on a Simposter design said "Kept by hand" in the list although the plan could still replace it.

## v2.3.0-beta.22 (2027-01-01)

### Added
- **Refresh** at the top of a title's page reads its pictures, seasons and file details from all its servers again. It sends nothing, and says so when a server doesn't answer. It replaces the small Reload under the poster.

### Fixed
- After sending a season poster, the title page and the designer kept showing the old one. They now show what was sent. The same goes for a show poster sent to Plex from the designer.
- Closing the designer of a show goes back to the show's page, not to the library.
- Switching servers on a title's page asked the new server for the old server's season pictures for a moment.
- A poster you send by hand while a new title is only on Plex now also goes to your other servers in the library group, when their scan finds the title. They used to keep the automatic poster.
- "On your servers" and History named the design that was asked for, not the one used, on Jellyfin, Emby and Silo (your design instead of its fallback).
- A server that is off: overlay refresh no longer draws posters for it one by one. It says how many wait, and the next run sends them. The library scan no longer reports its titles as removed (they never were).
- Showing pictures wrote to the database each time, which could hold up other work.

## v2.3.0-beta.21 (2027-01-01)

### Fixed
- **Fix: add overlays** and **Preview and send** did nothing on a title that follows a MediUX set you imported. They now send the set's poster again with its overlays, and the page says where it was sent and where it couldn't be.
- A title that Plex, Jellyfin or Silo lists under a new id (removed and added again) could stay without its overlays. Simposter now notices it from the library scan, and the next overlay refresh sends its poster with overlays again.
- The same goes for a title with your "If missing" design (MediUX has no poster yet): removed and added again, it kept the server's own poster, and Fix skipped it. It now gets its poster once, by itself.
- Overlay refresh stopped updating the overlays on "If missing" posters, so a status could stay on "Returning" after a show ended. They're kept up to date again.
- A show's "If missing" poster was sent to Plex only. It now goes to every server in the library group, like its season posters.
- Titles that missed out are listed under **Needs a look** with the reason. Select them and press Fix to send them; the update itself doesn't.

## v2.3.0-beta.20 (2026-12-31)

### Added
- **Choose whose poster you see** on a title's Poster tab: buttons for each server above the poster. The season posters and **What your overlays see** follow the same choice. **Reload** reads the picture from that server again.
- **Season posters with their pictures**, with the creator each poster follows and how many of the season's title cards follow one. Click a season to see it big.
- **Following**: one list with every piece of the title (poster, season posters, logo, backdrop, square art, thumb art, title cards), the creator it follows and how many of them, with **Stop** and **Follow again**.

## v2.3.0-beta.19 (2026-12-31)

### Added
- **What your overlays see**, on a title's Poster tab: resolution, HDR, codecs, channels, language, subtitles, edition, file name, ratings, runtime, content rating, dates, labels and lists, exactly as your overlay rules get them, for each server. The ones your overlays use have a dot. Above them, every overlay with the layers it draws on this title, and for the rest, why not. If the next overlay check would redraw the poster, it says so. Nothing is sent (`backend/overlay_data.py`, `GET /api/title-overlay-data`).

### Fixed
- **The top bar shows the whole version and the tag you run** (`v2.3.0-beta.19 | v2.3-uiupgrade-test`), not only `beta.19`.

## v2.3.0-beta.18 (2026-12-31)

### Fixed
- **Home counted only one server's titles per library** (your preferred server, else Plex). With servers that don't have the same titles the number was too low. It now counts every title once across all linked servers, by the same rules as the library page, and **New in your libraries** also shows titles your preferred server doesn't have (`backend/api/home.py`).
- **The debug package garbled overlay rules**: search patterns such as `\bDV\b` were taken for a network folder and came out as `[folder]`. They now stay as they are; folders of media files are still removed. Your own overlays were never changed (`backend/debug_package.py`).

## v2.3.0-beta.17 (2026-12-31)

### Changed
- **Everything on the dev branch up to v2.2.2 is in this version too**: its library updates (FastAPI, APScheduler, python-multipart, build tools) and its reviewed documentation, with v2.3's names.

## v2.3.0-beta.16 (2026-12-31)

### Changed
- **The share for finished posters is mapped to `/config/posters`** instead of `/posters`, so everything Simposter keeps is under `/config`. The posters you have still move over by themselves. A folder you mapped to `/posters` for beta.15 keeps working; to change it, map the same folder to `/config/posters`.
- Without a share, finished posters stay in `config/cache`: anything in `config/posters` would be hidden once a share is mapped over it.

### Fixed
- The ownership check at each container start leaves `/config/posters` alone, so it doesn't walk through a big share or change who owns it.
- A `/posters` folder that exists but isn't mapped is no longer used: what was in it went away with the container.

## v2.3.0-beta.15 (2026-12-31)

What is cache and what isn't. Saved settings don't change, and nothing is sent by updating.

### Added
- **Finished posters on another share**: map a folder to `/posters` in the container (or set `POSTERS_DIR`) and Simposter keeps every poster it sends there, to send again. The ones you have move over by themselves, each compared before the old one is removed. While the share can't be reached, new ones stay in the config folder and move later; sending goes on, and an automatic resend leaves the server's poster alone instead of making a new one over it. Without the mapping nothing changes. Status in **Settings → Files and Kometa** (`backend/kept_files.py`, `tests/test_beta15.py`).
- **Corners** next to poster previews, when you have a Silo server: see a poster with Silo's rounded corners, on a computer or a phone. Only the preview changes. In the designers, Batch Edit, Designs, a title's page and the overlay editor.

### Changed
- **Originals are out of `config/cache`**: clean posters and title cards that overlays are drawn on, sent logos and backdrops for Put back, and imported posters are now in `config/originals`. They can't be made again, and sat among files that can. They move once, at the first start; a link stays at the old place, so an older version still finds them.
- **System → Storage → What takes up space** has three parts: **Cache** (safe to delete), **Finished posters**, and **Yours to keep**.

## v2.3.0-beta.14 (2026-12-31)

A calmer look and clearer pages. Saved settings don't change, and nothing is sent by updating.

### Added
- **Designs** show a picture of each design, drawn once on one of your own titles and again only when the design changes (`backend/api/design_pictures.py`).
- **System → Storage → Clean up**: **Records of removed titles**. What Simposter noted for titles that left your libraries more than 30 days ago. History stays, and it can be put back from the trash.
- **Jellyfin and Emby**: **A new backdrop replaces all old ones** (on), per server in Settings → Connections.

### Fixed
- **New backdrops could stay hidden on Jellyfin and Emby.** They add a new backdrop behind the ones a title already has, so on titles with two or more you kept seeing an old one. The new one is now the one you see.
- **A backdrop that failed to upload left the title without any.** The old one is now removed only after the new one is on the server.
- Pages said "None yet", "No poster cached" or "not in a library group" while they were still loading (`tests/test_beta14.py`).

### Changed
- **Batch Edit**: pick the titles first; the options and preview sit beside them, and one bar at the bottom runs all three jobs. On a phone, **Options** opens them. An earlier run that went well is one line.
- **Library pages**: filters that count 0 are hidden, **Overlay check** and **Files and backup** moved under **More**, and on a touch screen no buttons cover the posters.
- **Discord and Apprise messages** share one shape: what it's about in small print, then what happened as the title.
- **Loading** shows the shape of what is coming instead of a line of text.
- **Animations** (Settings → General → UI animations) share one speed and feel: the line under a tab slides over, menus and sheets open from where you press, artwork fades in when it arrives.
- **Overlay check** says **Update changed posters**, and its cron line shows only for a schedule of your own. "Starter" designs and overlays are called **Ready-made** everywhere. The light theme uses Simposter's green, small text is a little larger, and buttons are easier to tap.

## v2.3.0-beta.13 (2026-12-31)

From setting up over an older install. Saved settings don't change (only missing library names are filled in), and nothing is sent by updating.

### Added
- **Setup, Overlays** has two lists: **On posters** and **On title cards (episodes)**. Ticked title card overlays go into the title card design each TV library already uses, or into a new one called "Title card overlays" that is drawn on the server's own title cards. The second list shows when you have a TV library.

### Fixed
- **A library could be called "Library 2"** in the menus, though its group had a name. Saving a poster plan for a Plex library Simposter had no entry for stored it without a name. Those entries now get their library group's name, and the menus use the group's name first (`tests/test_beta13.py`).
- **Setup, preview**: the last picture stays, dimmed, while the next one is drawn, instead of going blank.

### Changed
- **Selecting titles**: the plan box says **Set plan (optional)**. **Preview and send** alone uses the plan each title already has, and its window now says so.

## v2.3.0-beta.12 (2026-12-31)

The rough edges a first-time user ran into. Saved settings don't change, and nothing is sent by updating.

### Added
- **Settings → Artwork sources → MediUX → Smaller images** (off by default): MediUX art goes out as MediUX's optimized JPG, untouched, instead of the full file. Title cards become 1280x720 and posters up to 1000x1500. On one real show, posters went from 3.7 MB to 0.2 MB, title cards from about 450 KB to 125 KB, and the import took half the time. Logos, and anything overlays are drawn on, keep the original. Art already on your servers stays as it is.

### Security
- **Webhooks**: every id a webhook sends (Plex item, TMDb, TVDB, IMDb, Jellyfin show, and `library_id` in the address) must look like one. The Plex item id went into a Plex address as it came, so a crafted one could make Simposter open another Plex page with your token (`clean_ids` in `backend/api/webhook_helpers.py`, `tests/test_webhook_safety.py`).
- **Webhook errors** no longer send the reason back to the caller; it's in the log. A missing id answers 400 and says so, instead of 500.

### Changed
- **Radarr and Sonarr webhooks** are called plain **Simposter** when that Radarr or Sonarr serves one library, and "Simposter (Movies)" when it serves more. Existing webhooks keep their name.
- **Setup, Overlays**: every overlay shows its picture, and only the ones that go on a poster are offered (`tests/test_beta12.py`).
- **Setup and a design's Overlays tab** say when two overlays cover each other, and where. Setup also says when an overlay has nothing to show on the title in the preview.
- **Setup, preview**: **Another title** shows the plan on a different one, and a title that can't be drawn is skipped.
- **Setup, Try it**: a server whose library wasn't read yet gets the same poster once it has been. Before, it was left out. This stops if you change that title's plan or send it a poster in the meantime.
- **A title opened during the first scan** looks its ids up on your server right away, so its poster plan and MediUX sets show. Before, the page stayed nearly empty.
- **History, Home and notifications** say "MediUX poster with overlays sent" when the whole MediUX poster went up, not just the overlays.
- **A search that isn't in this library** says so, and where to find the title.
- **Finish setup** on Home no longer lists things the setup did by itself.
- Plainer words: "your top creator" instead of "best-ranked creator", and **Check overlays** on the title page instead of "Re-check now".

### Fixed
- The scan progress no longer covers **Preview and send** while titles are selected.
- The setup's preview was drawn again each time the scan found more titles.
- Restarting during the first library scan picks the scan up again. Finishing the setup used to erase that.
- A label or tag rule that matches nothing yet isn't shown in green.

## v2.3.0-beta.11 (2026-12-31)

A livelier Home, nothing hidden behind a Library tools menu, and Overlays and Designs each on their own. Saved settings don't change, and nothing is sent by updating.

### Changed
- **Home** opens with your newest posters as a big picture that slides to the next one, over the title's backdrop. Below it: what needs you, rows of posters, title cards and new titles with arrows, and a card with posters for each library. With UI animations on, the rows slide by themselves and stop while you point at them; **Stop sliding** turns that off. A line at the top says if anything needs you (`tests/test_beta11.py`).
- **Overlays and Designs are separate entries in the menu.** A design is a look; an overlay is a badge a design can use. Old links still work.
- **Activity is now History.**
- **Library tools is gone from its menu**: MediUX import, Batch Edit, Overlay check, Media Mirror, and Files and backup are tabs of each library.
- **Media Mirror and Overlay check show on each library group** in Settings, out of Advanced, with their state and a button.
- **Media Mirror** uses plain words, says what is still missing before it can copy, and **Save and copy now** always copies what is on the screen. Before, it used the last saved choices. Ticking a server lists its titles at once.
- **System, Storage** starts with cleaning up. The size of each folder is folded at the bottom, and Home no longer shows storage.
- **Preview and send** shows each title's poster.
- **The menu** keeps Settings, System, Logs and Help at the bottom again, apart from the pages you use every day. The ? at the top moved there.
- **Settings**: the sections are in three groups with icons, and show what is set up (3 servers, 12 groups) or still missing. Each section starts with its name and what it is for. **Login and security** is its own section, no longer inside General.
- **Settings, Library groups**: shorter cards. What isn't sent is a small + button instead of a line, and libraries that look the same are offered at the top.
- **Settings, Connections**: one box per server instead of a box in a box.
- **Batch Edit** says it is one time, and that a poster plan is the lasting choice.

### Fixed
- A Radarr or Sonarr that is off or has a wrong address says so in plain words instead of a long technical error. The same for Floppy.

## v2.3.0-beta.10 (2026-12-30)

Changing a poster plan lets you pick everything first, then sends once. Saved settings don't change, and nothing is sent by updating.

### Changed
- **Title page, Poster plan**: pick From, Overlays and If missing first. Nothing is saved or sent until **Change and send**; **Cancel** puts it back. Before, picking MediUX asked to send before the overlays could be chosen (`tests/test_beta10.py`).
- **Set plan on several titles** has the same boxes at the top of its window, with an updated list of what will change below. One title's **Plan** button in List view opens it too, instead of saving at once.
- **Batch Edit** shows an Overlays choice and a **Set plan** button after you pick a plan, which says when it also sends.
- The plan card in the designer works the same way.
- **MediUX is on by default** on a new install. An install you already use keeps its own setting.
- **Overlays says what each design draws**, for example "Main: Quality corner, Ratings", with an **Edit overlays** link that opens that design at its overlays.
- **Radarr and Sonarr cards say whether their webhooks are there**, with a button that goes straight to adding them. The Simposter address now comes before the Add button.
- **First run says why Next can't be pressed**, and the message takes you to the box to fill in.

### Fixed
- Changing the plan and its overlays together could send the poster twice, the first time with the old overlays.
- Changing If missing did nothing for a title that already had its If missing poster.
- A title switched to Simposter design on the title page wasn't sent when its group's Auto-send was off.
- The title page follows a send until each server has the poster, then says where it went. Before, it kept "Queued to send", "Not sent" and an old "Will be replaced" until the page was reloaded. When nothing had to be sent, it says why, for example that MediUX is off.
- If missing showed "Keep the server's" while changing a plan to MediUX, and the real design only after saving.
- A title that got its If missing design was listed as sent from MediUX.
- A title following a MediUX set imported without overlays showed "Don't touch" as its plan.

## v2.3.0-beta.9 (2026-12-30)

Settings sections switch properly on wide screens, Overlay data is easier to read, and a confusing design choice on a library group is gone. Saved settings don't change, and nothing is sent by updating.

### Changed
- **Overlay data shows every service on its own open card**, grouped by what it is for: ratings and awards, lists, and dates and requests. Each card says whether it is set up, and has its key, a link to get one and a Test button. The two rating choices are beside the keys they can use (`tests/test_beta9.py`).
- **"Titles set to Simposter design by hand use no design" is gone** from a library group when If missing or Overlays names a design: titles you or a tag rule switch to Simposter design now use that one. A different design can still be set with Show advanced on. Without any design to use, the group asks for one in plain words.

### Fixed
- **On a wide screen, opening another Settings section added it below the last one** instead of replacing it.
- A title switched to Simposter design got no poster from webhooks and scans when its MediUX or Server's poster group had no design of its own.

## v2.3.0-beta.8 (2026-12-30)

Home, Library groups, Artwork sources and the title page's artwork tabs are redesigned. Saved settings don't change, and nothing is sent by updating.

### Changed
- **Home** starts with the numbers, then what needs you, then two shelves: the latest posters, and the latest title cards at their real shape. **Since your last visit** has small pictures, is grouped by day, and can show only posters, title cards or failures. Libraries and what runs next are beside it (`tests/test_beta8.py`).
- **Library groups are cards.** Each has an Edit button, and clicking a line (Radarr, Poster, Backdrop, Tag rules) opens the group at that step. A library can be added on the card.
- **Plex labels to remove** moved from one box for all libraries to each group's page.
- **Artwork sources is one list**: TMDb, TVDB, Fanart.tv and MediUX, each with its key or switch and a Test, in the order they are tried. The separate order box is gone.
- **Tag rules say what each choice does.** "Same as library" is now **Group default** and names what the group does. "Server's poster" is now **Server's poster + overlays**.
- **Backdrop, Logo, Square art and Thumb art on the title page**: your current one on every server side by side, the options below, and one Send button. Tick the servers it goes to. No pop-up needed.

- **Open in designer, Re-check now and Send poster now** show only on the title page's Poster tab, since they are about the poster. "Send by plan now" is now called "Send poster now".

### Fixed
- **Send by plan now sent nothing when the group's poster Auto-send was off**, and could send a backdrop, thumb art or title cards along with the first poster. It now always sends the poster, and with a Simposter design only that.
- An error in one Settings section stopped the others from opening: the address changed but the page didn't. Each section now stands alone, and the page says when one stopped working.
- The group's own design was listed twice in a tag rule.
- A search result for a setting on a group's page opened the list of groups instead when you came from another section.
- A tag rule offered thumb art in groups where no server takes it, such as Plex only.

## v2.3.0-beta.7 (2026-12-30)

Adding a library group shows what is required and what is still missing. Saved settings and existing groups don't change, and nothing is sent by updating.

### Changed
- **A new group shows its steps at the top**, marked Required or done: at least one library, and a design if its posters are made by Simposter. All four steps show from the start. A finished group doesn't show the line (`tests/test_beta7_groups.py`).
- **Every button that makes a group opens its page**, also the ones under "On your servers, not in a group".
- **Each server has its own library picker** on the group. A library that is in another group is greyed out, with that group's name.
- **The list shows each kind of art**: poster, title cards, backdrop and thumb art, by design name or source, or Off. The servers share one Libraries column. A poster without a design says "Pick a design".
- **Library groups is always in the Settings menu.** With no media server it says to add one first.
- **Connections and Library groups say what comes next** on a new install, until there is a group and a TMDb key.
- **Add a Radarr** (or Sonarr) on a group opens the form, with a link back to the group.

### Fixed
- Opening Library groups before adding a server left that server's libraries out until the page was reloaded.
- A new group left without a name or library is no longer kept as an unsaved change.
- A broken link in the troubleshooting page stopped the docs site from building.
- The welcome tour named a settings box that no longer exists.

## v2.3.0-beta.6 (2026-12-30)

Settings follows the order you set things up, and libraries are built around the library group. Saved settings carry over and nothing is sent by updating.

### Changed
- **The Settings menu is in setup order**: Connections, Library groups, Artwork sources, New titles, Overlay data, Files and Kometa, Notifications, General and security. Every option is still there, and links to the old tabs open the right place (`tests/test_beta6_settings.py`).
- **Webhooks are set up on the group**, in step 2, next to its Radarr or Sonarr. All webhooks of one Radarr or Sonarr are still on its card, and the address builder is under Advanced.
- **Schedules are only in System → Tasks**: the library scan and retrying titles that wait for art. Settings shows their state with a link.
- **New titles** has one card per question: when a title arrives, when it already has a poster, when its art isn't there yet.
- **One Kometa card** in Files and Kometa. **When a poster is sent** in Library groups holds the logo and the Plex labels to add and remove.
- **Ratings and lists** have their own section, Overlay data. The **Poster API** switch is on its own page in System. The Storage and Backup cards that only linked elsewhere are gone.
- The artwork plan shows **Auto-send** only where it does something, and its second design picker is folded away.
- **One list of library groups** (`LibraryGroupsTable.vue`): each line shows the group's library on every server, its Radarr or Sonarr, its artwork and how many tag rules it has.
- **A group opens on its own page, in order**: 1. Libraries, 2. Radarr or Sonarr, 3. Artwork (poster, season posters, title cards, backdrop and thumb art together), 4. Tag rules. **What titles end up with** shows the result beside them. Every option is still there; the rare ones are under Advanced.
- **Radarr or Sonarr can be picked on the group**, not only on its card in Connections. Both change the same setting. The group also says whether its webhook is set up.
- With several Radarrs or Sonarrs, a new 4K group starts on the one with 4K in its name, and other new groups on one without. Groups you already have keep theirs.
- **Library settings** on a library's page opens that group. The browser's Back button returns to the list.
- The setup wizard explains groups the same way.

### Added
- **Same library?** points out groups that look like one library split in two, such as "Shows" on Jellyfin and "TV Shows" on Plex. **Put together** joins them; nothing changes until you save.

### Fixed
- In the light theme, switches that are on looked off.
- A group could say new titles were sent when Radarr or Sonarr adds them, while its webhook was missing or sending was off. It now says what really happens.
- A link to a card further down Settings could stop above it.
- Matching library names across servers: "Shows" and "TV Shows", "movies-sd" and "Movies", "Movies4K" and "4k Movies" are now seen as the same library (`tests/test_beta6_groups.py`).

## v2.3.0-beta.5 (2026-12-30)

Changes from the first hands-on feedback on v2.3.

### Fixed
- **Pages stayed blank until a refresh** (`App.vue`, `TitleWindow.vue`): leaving a title's page through the menu could break the page switch, and every page after it came up empty. The title page now has its own place in the layout (`tests/test_beta5_feedback.py`).
- A title that already has its year in its name showed it twice ("Dig (2026) (2026)").
- "No rule matches this title" was shown even when the plan was set by hand.

### Changed
- **Logs has its own entry in the side menu.** The old address still works.
- **Wide screens are used**: Settings shows its cards in two columns, and a title's page puts the plan beside what your servers have. One column as before on smaller screens.
- **Less text**: a setting shows one sentence, with the rest under More. How tag rules work together is folded into one place, and "Why this poster" is a short list.
- **System, Tasks** folds away MediUX boxset rescans that are off, like the overlay checks.
- **The poster designer has three fixed areas**: settings on the left, the preview at the window's full height, and what your server has now on the right. The page no longer scrolls. Save as a new design and the Plex labels fold away, and pressing a drawn season opens it.
- **MediUX import is three steps**: pick a set, choose what to take, import. Each piece shows the set's picture beside yours. "Overlays on the poster" sits in the Poster row and "Overlays on the title cards" in the Title cards row.

### Added
- **Title cards: a picture of each set** (four of its cards), with how many episodes of the season it covers. The overlay choice is there too.

## v2.3.0-beta.4 (2026-12-30)

Fixes and simplifications from a full design and workflow review.

### Changed
- **One poster designer look for movies and shows** (`DesignerBar.vue`): it opens in the page like the rest of the app, with Send at the top right and Save to disk, Send logo only and Try again later under More. Seasons are a row above a much larger preview: press a name to edit it, tick the ones to send. The poster plan is one line with Change.
- **Designer on phones**: Send stays at the bottom of the screen and only the preview stays at the top.
- **"Failed sends" is now "Waiting for art"**, since most of those posters were sent. It shows pictures, fits on a phone and has Retry all.
- **"Overlay Refresh" is now "Overlay check"** everywhere. Schedules are the same.
- **System, Tasks** folds away overlay checks that are off and have nothing to check.
- **Settings**: a card with only advanced options is one line, and switches stay beside their label on phones.
- **Batch Edit** starts with the library's design, says what is missing while its button is grey, and folds away the Plex labels. Batch Edit, Backup and Local Assets line up with the other pages, and Library tools is marked while one of them is open.
- **Setup** uses the same plan names as the rest of the app, and puts "Shows" on one server and "TV Shows" on another in one library. The page tour no longer opens by itself after it (it's on Help).
- Home shows either Finish setup or the first steps, not both.

### Added
- **Previous and Next on a title's page** (also the left and right arrow keys), in the order of the list you came from.
- **Jump to a letter** and **poster size** (Small, Medium, Large, under More) on Movies and TV Shows. `/` goes to search and `S` starts Select.
- **After changing a library's design**: a link that previews sending it to the titles you already have. Nothing goes out until you press Send.
- **A title's page has its own address**, so a reload or a bookmark opens it again.
- **The title page warns when a poster you sent by hand can be replaced**, with Keep mine.
- **Help: What decides a poster**, the full order in two short tables, plus the keyboard shortcuts.
- Movies without TMDb art (or a key) are drawn on the server's poster in the designer, as shows already were.
- Preview and send reminds you to make a backup first, and names servers whose first scan isn't done.

### Fixed
- **A design whose fallback is "Leave the current poster" was never tried again**, though Settings said so (`tests/test_beta4_promises.py`).
- **A waiting title was redone with the design you had since replaced.** It now follows the library's current one, and "Season posters: Keep the server's".
- **The poster setup guide**: unticking automatic posters now stops webhooks too, and MediUX with "keep the server's poster" no longer fills gaps with your design.
- The title page says when a followed boxset sends the poster.
- Backdrops and Logos could show another library's titles after a quick switch.
- The library card showed the old design after Save.
- System listed raw log lines as warnings. They are one line now, and don't count.
- Home's storage number leaves nothing out.
- Logs keep an error's lines together, in order.
- Activity's History no longer cuts off the When column. Light theme: button text is readable.
- Many sentences that named old pages, or promised something else than what happens.

## v2.3.0-beta.3 (2026-12-30)

### Changed
- **"Preset" is now "design"** in the app, API messages, notifications and docs. It covers posters, title cards, thumb art, backdrops and collections. Nothing saved changes: design names, webhook addresses, the Poster API's `preset=` and the API's field names are the same. "Library group" stays, since one group can hold several libraries.
- **Batch Edit** asks before it sends, says when a title reached no server, and lists the titles that were done when a restart cuts a run off.
- **The designer** opens with the design in the title's poster plan.
- **Run now on Library sync** (System, Tasks) runs the scheduled sync on the server, so closing the page doesn't end it. Tasks also opens with no media server set up.
- A failed send from the designer or Batch Edit is in Activity with its reason.
- **Preview and send** sends several titles at once (Settings' Concurrent renders, at most 4) instead of one by one.
- **MediUX sets from more than one creator**: with a poster from one creator and title cards from another, opening a creator's set no longer ticks the pieces that follow the other one, and the tab lists what follows whom. The Title cards tab has the same set list.
- Media Mirror's Run Now asks first, and "Used by" on Designs includes Plex libraries.

### Added
- **No TMDb key**: Home, System and every send dialog say that designs are then drawn on the poster the server has now. Nothing said so before.
- **Overlays being drawn after a plan change** show in the activity list, with Stop.
- **Silo's shared images**: Silo keeps one poster per title for all its libraries. The title page and the send preview name the other libraries a send changes.

### Fixed
- **Jellyfin and Emby: every image upload failed** ("cannot access local variable 'time'"), since v2.2.0-beta.32 (`tests/test_uploads_reach_the_server.py`).
- **"Send by plan now" and Preview and send said "Sent" when nothing or only a part had arrived.** They now name the servers that got the poster and those that didn't, with the reason (`backend/send_outcome.py`). When Plex can't be reached, the other servers still get theirs.
- History shows a manual send as Manual for every server, not Webhook for the ones after Plex.
- Sorting or paging a Jellyfin, Emby or Silo library no longer switches it to Plex, and an address without the server fills it in.
- First library scans carry on after a restart. Reloading during setup keeps your choices, and setup can go on without waiting for the artwork backup.
- A collection's Kometa design starts with the collection's name, not "COLLECTION NAME".
- Send and Save to Disk with no image picked say so instead of doing nothing.
- The backup box no longer covers the title page's buttons, and can be hidden.
- Phone: the designer's Save to Disk and Add to Retry Queue labels are readable.
- Messages name the Settings sections as they are now. Plex-only wording and options are hidden without Plex.

## v2.3.0-beta.2 (2026-12-30)

The v2.3 redesign: every page is rebuilt around a shorter menu. The backend only gains read-only endpoints; nothing that decides what is sent has changed, and `tests/test_update_sends_nothing.py` checks that the first overlay check after updating from v2.2.0-beta.33 re-sends nothing.

### Added
- **Home** (`backend/api/home.py`): recently sent posters (one tile per send, naming the servers), library numbers, what needs you and what runs next.
- **System**: Status, Tasks, Storage, Logs, Backups and Updates (`backend/api/system.py`). Tasks has one row per job and library, so an overlay check for TV Shows 4K has its own schedule.
- **Title page** for movies and shows: Poster (plan, why this poster, on your servers), Backdrop, Logo, Thumb art, Square art, Title cards and MediUX import (`backend/api/title_facts.py`). Search, Home and Activity open it too, through `?title=`.
- **Select** on Movies and TV Shows, with a preview of what will change, stay the same or be skipped, and on which servers, before anything is sent (`backend/api/send_preview.py`).
- **Before you save** on an overlay or preset already in use: how many titles would change, worked out from the database without calling a server (`backend/api/design_impact.py`). Saving without sending is always a choice.
- **"Where did it go?"** once after updating, and search in Settings.

### Changed
- **Menu**: Home, Movies, TV Shows, Designs, Activity, System, Settings. Libraries are picked at the top of Movies and TV Shows; Media Mirror, Poster Import, Local Assets, Backup, Overlay check and Batch Edit are under Library tools. Old addresses redirect.
- **Status pills** for the media servers, running tasks and warnings are in the top bar.
- **Designs**: overlays for posters, overlays for title cards, poster, title card and other art designs, and starters each have a tab.
- **Settings** has 8 sections, one save bar and a Show advanced switch. Less used options fold under Advanced; none were removed.
- **First run** is four steps. The last one sends only to titles you pick. A MediUX or "Keep my posters, add overlays" plan also reaches the titles you already have after setup; setup says so and asks first. The rest is a "Finish setup" list on Home.
- Boxsets is now "Import from MediUX". "Import, no overlays" is one click there.

### Fixed
- History on a phone: the picture sits on the left with the details beside it, and the saved database copies fit the screen.
- Light theme: button text and the "Changed" badge are readable.
- Counts on a library page no longer show 0 while the titles load.

## v2.3.0-beta.1 (2026-12-30)

First step of the v2.3 redesign, built on v2.2.0-beta.33. Frontend only: no backend file changed, so posters, overlays, schedules and saved settings work as before and updating sends nothing.

### Added
- **Design tokens** (`frontend/src/assets/main.css`): spacing in 4 px steps, three radii (6, 8 and 12 px), and success, warning, danger and info colours with their own values for the light theme.
- **Shared components** (`frontend/src/components/ui/`): `UiButton`, `PageHeader`, `SectionCard`, `SettingRow`, `StatusBadge`, `EmptyState` and `ConfirmDialog`. The new screens in later betas use them.
- `confirmDialog()` and `promptDialog()` (`frontend/src/composables/useConfirm.ts`). A question can list the titles and servers it affects and whether it can be undone. Escape or a click outside cancels, focus stays inside, and Cancel has the focus when something would be deleted or replaced.

### Changed
- **No more browser pop-ups**: every `confirm()`, `alert()` and `prompt()` in the app now uses the shared dialog or a notification. An action applies to what was on screen when it was clicked, even if the page changes while the question is open.
- **One page title style**: every page uses `PageHeader` and has exactly one main heading. Movies and TV Shows had none.
- The Inter font is bundled (`@fontsource-variable/inter`) instead of using each device's own font. Nothing is loaded from the internet.

## v2.2.2 (2026-12-31)

### Changed
- **Documentation review**: the Architecture page still described v1.5 (Plex only, Pinia, tables that don't exist) with the v1.6 "How It Works" page below it, and is rewritten from the current code. Also fixed: the upgrade notes' old plan names, the MediUX "Apply MediUX now" step, the Tautulli webhook address (no preset needed), the longer Jellyfin/Emby/Silo webhook lookup, Boxsets and TV collections, the Security tab in the settings list, the files and environment variable references, and the contributing checks. No app behaviour changed.

## v2.2.1 (2026-12-31)

Dependency updates from Dependabot. Nothing changes in how Simposter works.

### Changed
- Backend: FastAPI 0.168.4, python-multipart 0.0.37, APScheduler 3.11.4.
- Frontend build tools: Tailwind CSS 4.3.5, PostCSS 8.5.35, Prettier 3.10.3, eslint-plugin-vue 10.14.0, @vue/tsconfig 0.9.1, minimatch 11.0.31.

## v2.2.0 (2026-12-31)

Everything from the v2.2.0 betas, on top of v2.1.24.

### Added
- **Optional login** (Settings → Security): Simposter's own login page, or your reverse proxy's (Authelia, Authentik). With the login on, webhooks need a webhook secret and the Poster API needs its key. Public address and reverse proxy IP settings.
- **"Should have overlays" flag** in the List view, with **Fix** and **This is fine**, and a **Needs a look** filter.
- **Change poster plans from the List view**, an **Overlays** column, and badges on hand-sent posters a plan will replace.
- **A title's own "If missing"** in the editor's plan card.
- **Title card uploads as JPEG** (quality 85, default) and an opt-in JPEG option for posters (PNG stays the default).
- **Download logs** and a **Debug package** button on the Logs page.
- **`{season name}`** in custom text, for a season's own name.
- Title cards in History show small pictures of the cards sent.

### Faster
- Overlay Refresh reads settings and plans once per run, renders once for all servers, and only re-checks the title cards an edit can change.
- Title cards for a whole show are sent to every server at the same time.
- TMDb answers are cached, so missing seasons aren't asked for again all day.
- The TV List view and the vignette effect are much quicker.

### Smaller
- The database stores MediUX data compressed and tidies old History daily (one test database went from 201 MB to 112 MB).
- Cache trims: title card clean copies kept once, smaller resend copies and History thumbnails, with a fallback for disks that can't make hard links.
- Old logs are trimmed every day, and only the newest 5 upgrade backups are kept.

### Changed
- One set of poster plan names everywhere, with older options under Advanced.
- The first-run wizard is shorter.
- Clearer logs: one category per line, one line per send, and Problems grouped by kind.
- Docs folded from 63 pages into 30.
- The unused scripts API key is gone.

### Fixed
- The webhook send switch in Settings → Automation is now read.
- MediUX + overlays never quietly sends nothing; "Keep the server's" with overlays draws them.
- "Database is locked" errors at busy times.
- Many editor fixes: lost TMDb ids, wrong logos, save-to-disk names, season thumbnails on Jellyfin, Emby and Silo.
- Security: login bypasses, an open redirect after login, DNS rebinding, and scripts hidden in shared overlay files.

### Before you update
- **You can't go back to v2.1.x with the upgraded database.** To go back, restore the upgrade backup Simposter makes (`settings/simposter_<old version>.db.bak`).

The v2.1.15, v2.1.16, v2.1.22 and v2.1.23 notes below were missing from the v2.2-test changelog and are back in place; their fixes were already in the betas.

## v2.2.0-beta.34 (2026-12-30)

### Fixed
- **Jellyfin and Emby: every image upload failed** ("cannot access local variable 'time'") since v2.2.0-beta.32, so posters, logos, backdrops and title cards never reached those servers (`backend/media_server/jellyfin_client.py`, `tests/test_uploads_reach_the_server.py`). Plex and Silo weren't affected.

## v2.2.0-beta.33 (2026-12-30)

Speed and database size, from pj's Dec 29 log and database. Nothing that decides whether a poster or title card changed was touched, so the first Overlay Refresh after updating sends nothing new.

### Changed
- **Faster Overlay Refresh** (`backend/run_cache.py`): inside a run, presets, overlays, settings, library groups, title ids and collection keys are read once instead of once per poster copy. Each read opened its own database connection: about 190 ms per unchanged movie in pj's log, where 1,921 movie copies (637 movies on Plex, Jellyfin and Silo) were checked every 2 hours in 7-12 minutes and none changed. In a test run, 240 unchanged posters used 1,091 connections instead of 4,810. The UI and webhooks still read fresh values, and a preset, overlay or setting saved during a run is seen by that run straight away.
- **A title's poster plan is decided once per run**, not once for each server's copy. Checking plans was the silent first ~100 s of every movie run.
- **Title cards**: a server's sent-card records (~8,000 rows on Plex) are read once per run instead of once per show copy (~70 ms × 1,203 show copies). New index `idx_title_card_overlays_show` makes each show's card lookup about 60× faster.
- **One render and one encode for all servers**: copies of a title whose overlays draw the same thing share one render (Plex, Jellyfin and Silo were each drawn, 3-4 s apart). A copy that draws something different (another language badge, a Media server rule) is still drawn on its own.
- **Maintainerr and Seerr data is fetched when it's over an hour old**, not on every run. A run started with Force, and Overlays → Scheduler → Refresh now, still fetch it.
- **Progress in the log**: a whole-group run says which step it's on (poster plans, updating data, checking posters, checking title cards) and writes a line about every minute or 10%, e.g. `Movies: 193 of 1,921 checked, 0 changed`.
- **TMDb answers are kept** (new `tmdb_cache` table): "not found" for a season or show is remembered for a day, or 6 hours for a show still on air (pj's log: 3,616 requests in a day for 49 seasons TMDb doesn't have, one asked 1,200 times). Show details are kept up to a day for ended shows and 6 hours for shows on air (never past the next episode's air date), and survive a restart (~3,300 lookups a day for 259 shows before). Finished seasons are kept a day without crew and guest-star lists; seasons on air are read fresh, so new episodes' title cards still get TMDb's newest picture and name. Refresh now, Clear cache and a title card's refresh button ask TMDb again straight away. 429, 5xx and connection errors are never kept.
- **Smaller database** (`backend/db_compact.py`): MediUX answers and sets are stored compressed (pj's 62 MB of answers → about 16 MB; 13 MB of sets → 1.6 MB). Image fingerprints are stored as raw bytes instead of base64 text and compare exactly as before. A tracked poster's layer looks are kept once in `overlay_designs` instead of in every record (about 60 different looks across 2,743 records). Older rows are moved once in the background after start-up, in small batches, and read the same while that runs; then the file is compacted once with VACUUM and switched to incremental auto-vacuum. On a copy of pj's database: 201.6 MB → 112.1 MB in about 5 s. The upgrade backups shrink with it.
- **Daily database tidy**: History lines from overlay refreshes are kept 30 days, always keeping the newest 3 per title on each server (their thumbnails go when nothing else uses them). The Overlay Refresh log is kept 30 days. Stored MediUX answers older than 30 days are pruned once a day (before, on about 2% of MediUX requests). Other History is never touched.

### Fixed
- **"Database is locked"**: the database now waits up to 30 s for a lock (it was 10 s, and pj's 04:00 failures came exactly 10 s apart); WAL is set once at start instead of on every connection; one idle connection stays open so SQLite doesn't rebuild its write-ahead log hundreds of times a minute (queries still open their own connections). Other modules' own connections wait 30 s too.
- A database write held open longer than 2 s logs a warning naming the code that held it, to find what froze every page for 30 s.
- Debug packages leave out the kept TMDb answers and unpack the compressed MediUX sets before cleaning them.

### Note
- **Don't go back to dev (v2.1.x) with this database.** Older versions can't read the compressed MediUX answers, byte fingerprints or shared looks. To go back, restore the upgrade backup Simposter makes before this version runs.

## v2.2.0-beta.32 (2026-12-29)

### Added
- **Debug package** (Logs page, next to Download; `POST/GET /api/logs/debug-package`, `GET /api/logs/debug-package/download`, `backend/debug_package.py`): one `simposter-debug-<date>.zip` with `simposter-cleaned.db`, today's and the day before's log (each cut to its last 10 MB), `info.json` (version, rows and bytes per table, size and file count per cache folder) and `README.txt`. Made in a background thread from a `VACUUM INTO` copy, kept for an hour in `<config>/debug-package`. Cleaning, in every text cell and log line:
  - known values: every saved key/token/secret (settings, media servers, Radarr/Sonarr, list sign-ins, the values Simposter was started with), the hosts of every saved address, the login's username and Seerr usernames;
  - patterns: the log download's key/token/header/cookie patterns, web addresses whose site isn't a public artwork or list site (kept ones lose their query), `host='…'`, IPv4/IPv6, home network names (`.local`, `.lan`, `plex.direct`, `duckdns.org`…), e-mail addresses, the owner in MDBList list addresses, and media/save folders (the file name stays);
  - settings from an allow-list: a key that isn't on it keeps only true/false and numbers; inside the kept ones any field named like an address, key, token, password, PIN, user, e-mail or proxy is `[removed]` (an empty one stays empty);
  - `list_source_auth.data_json` is `{}`, Seerr users and avatars are `[user]`, the image fingerprints and `mediux_etags.body` are emptied (a 200 MB database became a 9.8 MB zip in about 30 s). A key column that cleans to the same text as another row keeps one row.
  - After cleaning, every known value is searched for again; a column that still has one is emptied and named in `info.json`.
- Logs: Level → **Warnings and errors**.

### Changed
- **One category per log line** (`backend/log_categories.py`, applied by the log formatter and mirrored in `LogsView.vue` for older log days): tags with a server id (`[SILO_CLIENT:silo-…]`, `[JELLYFIN_CLIENT:…]`, `[MEDIA_SERVER_SEND:…]`, `[WEBHOOK_SYNC:…]`) are written as `[SILO] [silo-…]` etc.; tags with spaces and second names are merged (`LIVE KOMETA` → `KOMETA`, `BATCH TV` → `BATCH`, `SONARR_WEBHOOK` → `SONARR`, `PLEXSEND`/`PLEX_CLIENT` → `PLEX`, `MEDIA_SERVER_SCAN` → `SCAN`, `TITLE_CARD_OVERLAYS` → `TITLE_CARDS`…); a line without a tag gets one from its module (`DB`, …, else `APP`). The Logs page only read `[WORD]` tags, so Silo's, Jellyfin's client and the per-server lines had no category. The Problems box knows Silo too.
- **Quieter INFO log** (in one day's log of a large library: 13,100 overlay lines, 7,000 plan lines, 4,500 TMDb lines): an overlay render is one line, `Title S01E02: drew 2 of 8 layers (…) from 'A' (2 layers), 'B' (6 layers)`; the data the rules saw and the not-drawn count are at DEBUG. A title's poster plan (`[MODE]`) is logged at INFO the first time and when it changes. TMDb's missing seasons (404) and "Fetching TV show details" are at DEBUG. The request lines of three polled pages (`/api/overlay-refresh/data-refresh`, `/api/activity`, `/api/title-cards/import`) are dropped like the other progress polls.
- **Send lines**: Plex, Jellyfin/Emby and Silo write one line per image, `Sent poster to Silo: Dune (2021) (6.2 MB, item …, HTTP 200) in 1.3 s`. A title card names its episode (`title card for Stags S01E02`, from the title card records) instead of "untitled item", Silo's title card sends are at INFO, and a title already ending in its year doesn't get it twice ("Stags (2024) (2024)").

### Fixed
- The Level in the log settings is used: at start (unless `LOG_LEVEL` is set in the container) and as soon as it's saved. It was saved and never read, so "set the log level to DEBUG" did nothing.

## v2.2.0-beta.31 (2026-12-29)

### Changed
- **Overlay Refresh after an overlay or title card preset edit only checks the title cards the edit can change.** Each title card record now also keeps which overlays drew on it and the values their rules checked at its last check (new columns `drawn` and `facts` in `title_card_overlays`, kept out of the signature, so nothing is redrawn because of them). After you save an overlay, the refresh offer (`/api/overlay-refresh/by-overlay`) lists only cards that drew it before or whose values pass its rules as saved now; a preset edit (`/by-preset` with the old list) only lists cards that drew an overlay that was taken out, moved or reordered, or that an added overlay's rules match. Cards checked before this version, rules on a value that wasn't noted, and overlays using group/weight or suppress are checked as before. The offer says how many shows were left out. Before, an edit checked every card of the preset (about 50 ms per card, 15 minutes or more on a large library).
- A refresh started for title cards only skips the library group's poster housekeeping (tracking other servers' copies, bringing back parked posters).

### Fixed
- A title card whose overlays didn't change is now settled before any image work: no clean copy is read from disk and nothing is downloaded (every scheduled run used to read every card's kept copy). The checked values of unchanged cards are written once per show, only when they moved.
- A redraw that comes out byte for byte the same as the card Simposter last sent (new column `sent_hash`) isn't uploaded again.

## v2.2.0-beta.30 (2026-12-29)

Brings over v2.1.24 from dev (PR 130 by Xornop; its notes follow). Where it met this branch's own changes, both were kept:

- Making title cards still draws several cards at once and sends each to every server at the same time (beta.14), and History still keeps their small pictures (beta.28). Each card now picks its picture as dev does: the TMDb still, else the episode's own image on the media server, else the picture its last card was drawn on, else Jellyfin's or Emby's online lookup, and only then the show's backdrop. A server picture that can't be read falls back to the backdrop. The server's records of sent cards are read once per run, before the cards are drawn.
- The title window's preview and the cards keep this branch's season names ({season name}).
- A TV batch run that fails on the series poster is still listed as failed (beta.12), and a show drawn on the server's own poster (no TMDb key) doesn't take a MediUX set for its seasons.
- Docs: the full backup size note went to History, backups and tools (the old Backups page is a "moved" note here); the title card note on "Don't touch" shows keeps this branch's plan name.

## v2.1.24 (2026-12-29)

Merges PR 130 by Xornop (thank you!).

### Fixed
- **Title cards without a TMDb key use the episode stills**: with no TMDb key (or no still on TMDb), Batch Edit and the title window drew every card on the show's backdrop and so replaced the stills the server had. A card is now drawn on the episode's own image on the media server, else the picture its last card was drawn on (kept in the new `title_card_sent.still` column), else the one Jellyfin or Emby finds online (`/Items/{id}/RemoteImages`), and only then on the backdrop. A card Simposter made is never taken for a still, and overlays Simposter drew on the server's image aren't drawn over again. The log says what a show's cards were drawn on. If that picture can't be downloaded (say a dead link from Jellyfin's online lookup), the card falls back to the backdrop. The title window's preview looks at every server that has the show, as making the cards does.
- **Overlay Refresh uses a title card image replaced on the server**: after a metadata refresh put the server's own still back, a card made with a preset was still counted as Simposter's, so no overlay was drawn on the new image. It's now compared with what was sent, and a replaced image gets the overlays when the show's plan draws them on the server's cards. Re-send all still sends Simposter's own card again.
- **Batch Edit works for shows without a TMDb key**: the poster pick, preview and render failed with "TMDB_API_KEY not set". A show and each of its seasons now draw on the media server's own poster, as movies have since v2.1.15. A season's preview no longer takes its Jellyfin id for a Plex one.
- **Maintainerr on title cards and season posters**: the show is also found by its own id on the media server, so its leaving date no longer goes missing when the TMDb/TVDB ids differ.
- **Full backup size estimate**: it comes from the real file sizes in the last backup, per title, season and title card, instead of a fixed guess.
- **Presets**: the Logo tag says "No logo" when a preset's logo is off, instead of "Any".

## v2.1.23 (2026-12-29)

### Fixed
- **A new show on Jellyfin/Emby gets its poster from Sonarr's webhook**: a show Sonarr had just added (All the Love Our Hearts Carry, in a user's log) was looked for 5 times 15 seconds apart, by its TVDB id only, and then given up. Jellyfin 10.9 and later has no TheTVDB without its plugin, so a new show there often has only TMDb and IMDb ids, and Jellyfin may still be adding it. Now:
  - The lookup also uses the TMDb and IMDb ids Sonarr sends (Radarr's IMDb id too), then the title's name and year. A name match is used only when exactly one show or movie in the library fits and the server has no other id for it that disagrees.
  - It keeps looking for about 10 minutes, with growing waits (15 s up to 2.5 min), instead of 75 seconds.
  - A lookup that gives up clears the webhook's 5-minute cooldown, so the show's next import event tries again. Before, every later episode event was skipped as a duplicate and the show never got a poster.
  - The log says plainly what happened: "Gave up on tv … after about 10 minutes: no library has it by TVDB …, TMDb … or by its name and year", and a miss on one library while still waiting is info, not a warning.

## v2.1.22 (2026-12-29)

### Fixed
- **Preset names fit in the plan box**: the Overlays (and Preset) box beside From in Settings → Libraries and in tag rules was squeezed to half the row and cut off preset names ("simposter-main" showed as "simposter-mair"). It now grows to fit the name and moves under From when the row is too narrow; on phones each box keeps its own line. Pointing at a box shows the full choice, here and in the editor's Poster plan card.

## v2.2.0-beta.29 (2026-12-29)

### Fixed
- **Disks that can't make hard links** (a Windows folder or SMB share mounted into Docker, an Unraid share with Support Hard Links off): beta.27's shared copies now check each folder once per start with two small test files (shared_files.links_work) instead of finding out on the first failed write. Where links don't work, copies are written as plain files as before, the log says `Hard links don't work in …` once, and the one-time passes don't mark themselves done: resend copies are still re-encoded at quality 90 (each copy on its own), and the linking runs on a later start if hard links are turned on. A disk that "links" by copying counts as not working.
- The title card base pass now logs a `[CACHE]` line for each folder even when nothing was identical, so the log always says it ran.

### Docs
- Reference → Files and folders: **How much space the cache really takes**, with how to check the real size (`du -sh`, which counts a shared file once), which disks can make hard links, and Unraid's setting as one example.

## v2.2.0-beta.28 (2026-12-29)

### Added
- **Title cards in History**: a title card line (one per run and server) keeps up to ten of the cards it sent as small pictures (360px JPEG, about 15 KB, backend/history_cards.py). The line's picture is the first card with the count on it; clicking it opens a pop-out with the cards and their episode codes. A run of more than ten shows the first ten and says to open the show to see every card (**Open the show**). The Plex and Jellyfin lines of one run share the same files. Lines from before this version have no cards.

### Less disk space
- **History thumbnails are 300px wide at JPEG quality 75** (were 400px at 80), about half the size. On the first start, older ones are shrunk once under the same names. Trimming old History entries in Cleanup also moves their card pictures to the trash.

## v2.2.0-beta.27 (2026-12-29)

Smaller cache: about a third of `config/cache` was copies of the same pictures.

### Less disk space
- **Title card clean copies are kept once** (backend/shared_files.py): the clean copy of an episode's card (`cache/title_card_base/`, and thumb art's `cache/thumb_base/`) was kept once per server, so the same card on Plex and Jellyfin took twice the space. Identical copies are now hard links to one file in the folder's `_shared/` folder. Every reader still reads the per-episode name, and a server that gets a new image only changes its own copy. On the first start, existing identical copies are linked (once, in the background; the log says how much it freed).
- **Resend copies at JPEG quality 90** (was 95, still full size and 4:4:4): about 30% smaller. On the first start, older copies above quality 90 are re-encoded once, and identical copies in `cache/poster_renders/` and `cache/poster_renders_by_tmdb/` become one file (new sends already shared one since 2.2.0-beta.1). A copy is never re-encoded twice: its quality is read from the file.
- **Leftover title card bases** in Settings → Cleanup: clean copies with no record, or whose show is no longer in a library as of the last scan (a show re-imported under a new id). Nothing is listed when no library has been scanned yet. Emptying the trash also removes shared files nothing uses any more.

### Note
- File managers that add up file sizes count each hard link, so these folders can look as big as before; `du -sh` shows the real size.

## v2.2.0-beta.26 (2026-12-29)

Release 4 of the simpler-setup plan: the docs.

### Changed
- **Docs folded from 63 pages into 30**, one page per idea. Each old page address is kept as a short "this page moved" note (built, not in the menu; `not_in_nav` in mkdocs.yml), so links from outside keep working. Links and anchors inside the docs and the question guides point to the new places.
- **One Poster plans page** (guide/poster-plans.md) replaces the plan parts of the old Poster plans page, the poster plan gate, What's never touched, What should I use?'s plan part and Posters from another app. New **Common setups** page: MediUX + overlays else a Simposter design, Aura-labelled titles, MediUX with no overlays, one show on another plan.
- **Poster doctor**: new branches for a title with no overlays (each overlay-check reason) and a title with the wrong plan.
- **Contradictions fixed** against the code: a Plex label rule beats a tag rule on a tie; a title whose rule stops matching follows the library default; no Apply step; which preset draws overlays; season posters; MediUX with no poster uses If missing (else the design preset); which preset a webhook uses; the webhook switch in Automation.
- Release 3's plan names everywhere in the docs; version stamps like "(v1.9.140)" are out of headings (anchors kept working).

### Fixed
- The "lost its rule" note said the title is treated as "Full"; it now says it follows the library default (poster_mode.warning_text).

## v2.2.0-beta.25 (2026-12-29)

Release 3 of the simpler-setup plan: one set of names and a tidier Settings.

### Changed
- **One set of poster plan names** (backend/plan_names.py, posterModes.ts MODE_LABELS): Simposter design, MediUX + overlays, MediUX no overlays, Server's poster + overlays, Don't touch. Used by the list view, the plan menus, logs and messages. "Overlay only", "Leave alone", "Keep server poster" and "MediUX (auto pick)" are gone from the screens; stored mode names are unchanged.
- **Under Advanced, still working:** the library map, a rule's Other pieces and Try a title (a rule that already sets another piece keeps showing it), MediUX retrying and set switching, Performance's rendering and rate limits, Output's custom file names, the all-libraries poster setup guide, and the followed-sets option on non-MediUX TV libraries. Each fold opens when it holds a setting in use or unsaved changes.
- **Webhooks:** Automation points to the Radarr & Sonarr card in Media Servers; the URL maker is labelled Advanced.
- **Rule order** in one sentence on the rules list; the List view's hover text now says a Plex label rule beats a tag rule on a tie (as poster_mode._combine does).
- **First-run wizard:** no Performance step (settings save when Automation is left); Group settings shows one poster plan box per library (ArtPlanEditor poster-only) and Walk me through it; Notifications says it sends through Apprise.

## v2.2.0-beta.24 (2026-12-29)

Release 2 of the simpler-setup plan: a badge with Fix, and the full plan box per title.

### Added
- **"Should have overlays" flag** (backend/overlay_check.py): a title whose plan wants overlays on its poster but has none on record shows the reason in the List view (overlays column, the "Should have overlays, doesn't" filter and Needs a look) and in the editor's Poster plan card. Reasons: imported from MediUX without overlays, MediUX has no poster yet, sent without overlays (no preset with overlays), overlays not drawn yet. Plans set by an older MediUX import or the setup wizard are checked against the title's tag rule or library default; plans set by hand in the editor or list, newer imports and Poster Import "as is" are choices and never flagged.
- **Fix** (`POST /api/library-list/fix-overlays`): only the titles pressed or ticked, after one confirm. A set imported without overlays is sent again from the set with the library's overlays and stays followed (mediux_follow.add_overlays); MediUX plans are looked at again now; Server's poster + overlays titles get the overlays drawn.
- **"This is fine"** (`POST /api/library-list/overlays-fine`): stops flagging a title while its plan stays the same.
- **A title's own MediUX "If missing"** (`POST /api/poster-plan/if-missing`, table poster_plan_if_missing): the editor's plan card has an If missing row; it beats the tag rule's and the library's choice.

### Changed
- **set_by on hand-set plans** (poster_modes.set_by): editor, list, import, wizard, poster_import or fix. Older import-set plans on titles that follow a MediUX poster are noted once as import_legacy.
- **Import windows** (Title window, Batch Edit → Import from MediUX): "Poster overlays" starts ticked when the library's default plan draws overlays.
- **Why this poster**: says when MediUX is off, and "else the server's poster is kept" when no backup design is set.

## v2.2.0-beta.23 (2026-12-29)

Release 1 of the simpler-setup plan: no more quiet overlay gaps.

### Fixed
- **Unset MediUX "If missing" uses the design preset**: a MediUX title no ranked creator had yet fell back to the library's design preset only while "Make posters for new titles found by scans" was on; with scans off it got nothing. An unset "If missing" now means the library's design preset either way ("Keep the server's" is still a choice). The Settings plan box shows it the same way.
- **MediUX + overlays never quietly sends nothing**: with no preset that has overlays, the MediUX poster went nowhere. It is now sent without overlays, the run says why, and the next run sends it again with overlays once a preset with them is set.
- **"Keep the server's" with overlays draws them**: a MediUX + overlays title with "If missing: Keep the server's" got no overlays on the server's poster. The plan's overlays are now drawn on it, once; a ranked creator's poster still replaces it when one posts.
- **Webhooks draw the same overlays as the first draw**: Radarr/Sonarr/Tautulli webhooks and new Jellyfin/Emby items for "Server's poster + overlays" titles used the design preset's overlays. They now go through the same choice as the first draw, drift and Overlay Refresh (preset last drawn, tag rule's overlay preset, last sent, library overlay preset); the preset the webhook came with (an older per-preset webhook address, or the design preset) is the last resort.
- **The webhook send switch works**: Settings → Automation → "Send webhook posters to your media servers" was saved but never read. It is now; the WEBHOOK_AUTO_SEND environment variable still wins when set.

### Changed
- **No catch-up sends**: titles skipped before this update wait for their own webhook, plan change or Fix. Library-wide passes (the daily and weekly MediUX check, the pass after a library scan, and MediUX titles reached by Overlay Refresh, drift checks, the retry queue, batches and Media Mirror) keep the older rules, so the update never sends a whole library at once. Saving the Settings plan box with "If missing" left on the design preset keeps it unset for the same reason.

## v2.2.0-beta.22 (2026-12-29)

Brings over v2.1.23 from dev.

### Fixed
- **A new show on Jellyfin/Emby gets its poster from Sonarr's webhook**: a show Sonarr had just added was looked for 5 times 15 seconds apart, by its TVDB id only, then given up, and its later episode events were skipped as duplicates. The lookup now also uses the TMDb and IMDb ids Sonarr sends (Radarr's IMDb id too), then the name and year when exactly one title fits; it keeps looking for about 10 minutes with growing waits; and a lookup that gives up clears the 5-minute cooldown so the next event tries again. The log says how long it waited and which ids it tried.

## v2.2.0-beta.21 (2026-12-29)

Brings over v2.1.22 from dev.

### Fixed
- **Preset names fit in the plan box**: the Overlays (and Preset) box beside From in Settings → Libraries and in tag rules was squeezed to half the row and cut off preset names ("simposter-main" showed as "simposter-mair"). It now grows to fit the name and moves under From when the row is too narrow; on phones each box keeps its own line. Pointing at a box shows the full choice, here and in the editor's Poster plan card.

## v2.2.0-beta.20 (2026-12-29)

Brings over v2.1.14 and v2.1.17 to v2.1.21 from dev (their notes follow). Where they met this branch's own changes, this branch's were kept:

- The List view keeps its own ticks, plan menu in each row, overlay filter and Needs a look (beta.16); dev's tick bar isn't added. It gains dev's "Why this poster" when you hover over a title's poster.
- Reading your own uploads from disk, as this branch does, stays as it is.
- Seerr requester notes keep this branch's wording.

## v2.1.21 (2026-12-29)

### Changed
- **One plan box for the poster**: Settings → Libraries (the library default), each tag rule and the editor's Poster plan card now use the same box. **From** picks MediUX, Simposter design, Server's poster or Don't touch; **Overlays** sits beside MediUX or the server's poster (None or a preset; a Simposter design shows its preset instead, since it brings its own overlays); **If missing** sits under MediUX: Simposter design with a preset, or keep the server's. It replaces the five plan names in these places and takes in "While MediUX has none" and, for MediUX libraries, "Fill gaps in followed MediUX sets". On phones, Overlays goes under From. Example: From MediUX, Overlays pj2; If missing Simposter design: pj.
- **Tag rules for the server's poster pick their overlay preset**: a "Server's poster" rule can name the preset whose overlays are drawn, before the preset last sent and the library's. An overlay preset left on such a rule from an earlier MediUX choice (it did nothing then) is cleared once on update, so nothing draws differently.
- **Which tag won**: when a title has two labels or tags whose rules want different poster plans, "Why this poster" in the editor names the other rule and says which won and why (the more hands-off plan, or the higher rule).
- **Why this poster in the List view**: hover over a title's poster or plan to see where its plan comes from, what the poster is now and when Simposter last sent it.
- **Batch Edit's Set poster plan...** says after a change that Make posters (or Process) sends the Simposter design posters and that the other plans start on their own, so nothing is sent twice.
- "Until then" and "While MediUX has none" read **If missing** everywhere. The editor no longer says a MediUX plan waits for Apply (it hasn't since v2.1.19).

Nothing you've set changes: every library default, rule and title keeps its plan, overlays and fallback, and nothing is sent again because of the update.

## v2.1.20 (2026-12-29)

### Fixed
- **Docs and checks for v2.1.19**: the help page link to "How Keep the server's poster, add overlays works" works again after the plan names changed, and the overlay preset tooltip names "this library's MediUX overlay preset" as the rest of the app does. Nothing else changed.

## v2.1.19 (2026-12-29)

### Fixed
- **Overlays with scans off**: a library with "Also check for new titles when a library scan runs" off ignored its design preset when looking for overlays. Titles set to "Keep the server's poster, add overlays" (for example shows tagged by Aura) got no overlays when another app changed the poster, and MediUX titles no ranked creator had drawn on before stopped with "no overlays to draw", while Settings still showed the preset. Overlays now fall back to the library's overlay preset, else its design preset, whether or not scans make posters.

### Changed
- **Plans act as soon as they apply**: a title that becomes "Keep the server's poster, add overlays", by hand or through a tag rule, has the overlays drawn on its current poster about a minute later, instead of waiting for another app to change the poster. Once after updating, every such title with no overlays yet gets them (one log line, no notification per title). A poster Simposter sent itself never gets them drawn twice, and imports and Batch Edit still draw their own.
- **No Apply step in the editor**: a plan changed in the editor's Poster plan card is sent right away. MediUX plans that were waiting for "Apply MediUX now" are sent once after updating.
- **Why this poster**: the Poster plan card says in one line where the plan comes from (set by hand, a tag rule or the library default), what it does, and when Simposter last sent the poster or drew its overlays. **Back to rules** clears a plan set by hand.
- **Set a plan from the List view**: tick titles in the library page's List view and pick a plan from **Set poster plan...**. After one question it's sent right away; **Back to rules** hands the titles back to the tag rules and the library default.
- **Plainer plan names**: "MediUX, with overlays", "MediUX, no overlays", "Keep the server's poster, add overlays" and "Don't touch (keep the server's poster)". Tag rules read as a sentence ("When a title has the Plex label Aura-poster, keep its poster, add overlays") and name the preset their overlays come from.

## v2.1.18 (2026-12-29)

### Changed
- **Library artwork plan is easier to read** (Settings → Libraries → a library → Artwork): rows that depend on a piece's From choice (Preset, Overlays, and what a title gets while MediUX has nothing) now sit indented under From with a guide line, in every box: Poster, Season posters, Backdrop, Thumb art and Title cards.
- **"Until then" is now "While MediUX has none"**, in the artwork plan, the setup guide and the label/tag rules, so it says what it waits for.
- **The design preset has its own part of the Poster box**: when posters come from MediUX or the server, Design preset sits under "Titles set to Simposter design", with a line saying it's for titles you switch to Simposter design by hand or that a rule sends there without its own preset, and for other choices that say "the design preset". It used to look like part of the MediUX rows above it. Nothing about what it does changed.
- **Other settings that only apply when a box is ticked are indented under it**: the retry interval and attempts (Automation → Retry queue), Scheduled cleanup, Scheduled scans, the Discord and Apprise settings (Notifications, which now use the same guide line as the rest), and the Sync tags buttons on a Radarr/Sonarr card.

## v2.1.17 (2026-12-28)

### Fixed
- **No Plex calls for Jellyfin/Emby titles on the library page**: the label lookup Batch Edit (movies and TV) makes for the titles on screen sent every title to Plex, even a Jellyfin or Emby one. On a setup with no Plex each failed in the log with "Invalid URL '/library/metadata/...': No scheme supplied". Jellyfin, Emby and Silo titles now get no Plex call (labels are read from Plex only, as the single-title lookup already did), and with no Plex set up a Plex title gets the labels its last scan stored.
- **"Plex isn't set up"**: any other Plex call made while no Plex address is set now stops at once with that message instead of the "Invalid URL" error.

### Changed
- **The overlay log says what Seerr matched**: when an overlay uses Seerr (requester text or picture), the Data line now ends with "Seerr: requested by …", "(no picture in Seerr)" when the requester has none, or why nothing matched and which ids were tried (TMDb, IMDb, the title's id on its server). A missing requester picture now shows its cause in the log.

## v2.1.16 (2026-12-28)

### Fixed
- **Seerr requester on a title with no TMDb id**: a Jellyfin movie with only an IMDb id (no TMDb id, no TMDb key) got its poster and Maintainerr overlay, but no Seerr requester name or picture, because Seerr requests were matched by TMDb id only. Seerr keeps each title's item id on your media server (Jellyseerr's Jellyfin/Emby id, Overseerr's Plex rating key) and its IMDb id, so a title is now also matched by those. Plex keys and Jellyfin/Emby ids are kept apart, so a Plex key never matches an Emby item with the same number.
- **TMDb id from Seerr**: since Seerr keys every request by TMDb id, a requested movie with no TMDb id in the library now gets Seerr's id, in a scan, Batch Edit or the preview, with no TMDb key. Rules and overlays that use the TMDb id then work for it too. The Seerr list picks up the new ids at its next update (hourly, or at the start of an Overlay Refresh run).

## v2.1.15 (2026-12-28)

### Fixed
- **Movies with no TMDb id on Jellyfin/Emby get a poster**: a movie the media server knows only by IMDb id (no TMDb id), on a setup with no TMDb key, failed Batch Edit and webhooks with "No TMDb ID found.", while its preview worked from the server's poster. Batch now does what the preview does: with no TMDb id, or no TMDb key, it draws the preset on the media server's own poster. It never draws on a poster that already has Simposter's overlays (it uses the clean copy, or the art Simposter last drew on). No logo is added, since the server's poster already shows the title, and designs built from TMDb art (a textless poster with a logo, a backdrop, TMDb text) get the server's poster as it is, with the preset's overlays and effects.
- **IMDb-only movies are matched on TMDb**: with a TMDb key set, a scan, Batch Edit and the preview look up the TMDb id for a movie the server knows only by IMDb id, and keep it in the library cache.
- **A movie identified after the last scan**: when the library cache has no TMDb id for a Jellyfin or Emby movie, Batch Edit and the preview ask its server again, instead of waiting for the next scan.
- **ProviderIds in any case**: Jellyfin/Emby ids written as "tmdb" or "TMDb" by other metadata plugins were missed; they're now read without regard to case.
- **No TMDb key is no longer an error**: with no key set, each TMDb lookup logged an ERROR, which the Logs page listed as "TMDb request failed", and every preview warned "TMDB lookup failed". It's now said once at info level, and the preview and batch say plainly why they used the server's poster (e.g. "no TMDb id in Jellyfin, only IMDb id tt…, and no TMDb key is set to look it up").
- **Overlay Refresh draws a changed Seerr requester picture**: the picture was kept for a week by its link, and Seerr gives a local or Jellyfin user's picture the same link after it changes, so a refresh drew the old one and saw no change. Each Overlay Refresh run now downloads the pictures again (once per run), and a new picture counts as a change ("new requester picture"). A second refresh of the same title no longer reuses the first refresh's render either. Posters with a requester picture are redrawn once on the first refresh after updating.

## v2.1.14 (2026-12-28)

### Fixed
- **A batch no longer runs again when the browser sends it again**: a computer that went to sleep while a long Batch Edit ran never got the answer, and when it woke the browser sent the same request again on its own. Simposter only refused a second batch while one was still running, so each late resend started the whole run again (one 183-movie Make posters run ran four times in a user's log, each a few minutes after the last had ended, with a notification each time). Each Make posters (movies and TV), MediUX Import and Title cards press now sends a one-time id. A request with an id Simposter has already seen isn't run again: if the first run has finished it gets that run's result back, and if it is still running the page says so. The log says when a repeat was turned away. Ids are kept in memory for a day, so a restart forgets them; requests with no id (older pages, scripts) work as before.

## v2.2.0-beta.19 (2026-12-28)

Brings over v2.1.15 and v2.1.16 from dev.

### Fixed
- **Movies with no TMDb id on Jellyfin/Emby get a poster**: a movie the media server knows only by IMDb id, on a setup with no TMDb key, failed Batch Edit and webhooks with "No TMDb ID found.", while its preview worked. With no TMDb id, or no TMDb key, batch now draws the preset on the media server's own poster, never on one that already has Simposter's overlays (it uses the clean copy, or the art Simposter last drew on). No logo is added, and designs built from TMDb art get the server's poster as it is, with the preset's overlays and effects.
- **The TMDb id is found another way**: with no TMDb id in the library cache, Batch Edit and the preview ask the Jellyfin/Emby server again (a movie identified after the last scan). A requested title gets Seerr's TMDb id (no key needed), and with a TMDb key an IMDb-only movie is matched on TMDb, in scans too. ProviderIds are read in any case ("tmdb", "TMDb").
- **No TMDb key is no longer an error**: it's said once at info level, instead of an ERROR per lookup that the Logs page listed as "TMDb request failed"; the preview and batch say why they used the server's poster.
- **Overlay Refresh draws a changed Seerr requester picture**: pictures were kept a week by their link, which Seerr keeps when a picture changes. Each run now downloads them again, a new picture counts as a change, and a second refresh of the same title no longer reuses the first render. Posters with a requester picture are redrawn once on the first refresh after updating.
- **Seerr requester on a title with no TMDb id**: requests are also matched by the title's item id on the media server (Jellyseerr's Jellyfin/Emby id, Overseerr's Plex key, kept apart) and its IMDb id.

## v2.2.0-beta.18 (2026-12-28)

### Added
- **Title card uploads** in Settings > Output, next to **Poster uploads**: title cards now have their own upload format, **JPEG** (default) or **PNG**, with their own JPEG quality (**85** by default, 50 to 100). TitleCardMaker uses about 70. Posters keep "Send posters to media servers as JPEG" (PNG by default), unchanged.
- A 1920x1080 card that went up as a PNG of about 2 MB now goes as a JPEG of about 350 KB at 85 (about 130 KB at 70), so each card uploads faster and takes less room on the media server.
- Every title card send uses it: Batch Edit title cards, MediUX title cards, cards sent by hand, webhooks and automatic sends, Overlay Refresh on title cards, and Full Copy.
- A card that's already a JPEG (a MediUX card, a card Simposter drew) goes as it is when that file is smaller than the re-encoded one, so it never grows. When overlays come off and the server's own card is put back, or a card is copied from another server, the JPEG goes as it is.
- Over Plex's upload size limit, a JPEG card steps its quality down until it fits. A PNG card keeps its JPEG fallback, as before.

### Changed
- Existing installs: title cards switch to JPEG at 85. Pick PNG under Title card uploads to keep them lossless. The poster setting no longer changes title cards.
## v2.2.0-beta.17 (2026-12-28)

### Added
- **Download logs** on the Logs page (Activity > Logs): a **Download** button next to Refresh saves the day you're viewing as `simposter-YYYY-MM-DD.log`, or every kept day as one `simposter-logs-YYYY-MM-DD.zip`, so a log can be sent from a phone or any other device without going to the log folder. It's a plain file download, so it works in phone browsers.
- API keys, tokens, passwords, webhook secrets and the login cookie are hidden in the downloaded copy. Besides the usual log redaction, the download also hides keys written as JSON or dict text (`"api_key": "..."`), header lines (`X-Plex-Token: ...`, `Authorization: Basic ...`), tokens inside encoded addresses (`X-Plex-Token%3D...`), and keys you saved after the line was written. A short note by the button says so.
- `GET /api/logs/download` (`?date=YYYYMMDD` for one day, `?all=true` for the zip) is behind the login like the rest of the API, and only serves Simposter's own log files (`simposter.log` and `simposter-YYYYMMDD.log` in the log folder).

## v2.2.0-beta.16 (2026-12-28)

### Added
- **Change the poster plan from the List view**: click a title's plan to pick another, or **Back to rules** to forget a plan set by hand. Tick titles (the heading's box ticks every title shown) and use **Set poster plan…** in the bar at the bottom to change many at once (2,000 per request, sent in parts beyond that). The page's Filter menu and the Posters view pick up the new plans.
- **Will be replaced / Can be replaced badges** on posters sent by hand that the plan replaces. Will be replaced: the plan is MediUX and the poster isn't held back (a rule or a plan moved the title into MediUX after you sent it). Can be replaced: the plan is Simposter design, the library or the rule has a design preset, and you sent a different one, so the next automatic send puts the design back. **Keep mine** keeps your poster: on MediUX it marks the poster kept by hand (MediUX still does seasons and title cards; Resume plan undoes it), on Simposter design it sets the plan by hand to Keep server poster (Back to rules undoes it). POST `/api/library-list/keep-mine`.
- **Overlays column**: one line per piece (Poster, and for TV Seasons and Title cards) with the overlay preset drawn on it and how many seasons or episodes, or "none". "none yet" marks a plan that adds overlays to the poster with none drawn yet.
- **Overlays menu and Needs a look** above the list: filter by overlay preset, no overlays on any piece, or overlays not drawn yet; Needs a look (with a count) shows the badged and "none yet" titles.

### Changed
- **Rules column shows the rule that decides**, such as "3 Plan: Aura-poster", instead of every matching rule. **+N** opens them all with what each decides for the title (Season posters, Title cards, Backdrop… or "nothing here (another rule wins)"), worked out the same way rule stacking picks.
- The plan cell says "rule 3" instead of repeating the rule's label; the Overlays lines under the poster and title card chips moved to the Overlays column.
- With no library picked (the TV page's default), the list uses the one library all the titles come from, so plans, rules and title cards show for a Jellyfin, Emby or Silo library too.

## v2.2.0-beta.15 (2026-12-28)

### Fixed
- **MediUX imports with overlays skipped posters the preset draws nothing on**: when the overlay preset has show overlays but no season overlays (or none at all), those season posters weren't sent anywhere. Each one was logged as an error, "preset has no overlays", once per server, and the import counted it as an error. Those posters now go out as the set made them, and the import no longer counts them as errors.

### Changed
- **Logs page: Problems starts closed**, since the log is right below it. Opening or closing it is remembered in this browser.
- **Problems groups the same kind of line on different shows** into one row with a count: a MediUX import problem is logged with the reason first ("Import problem: season 2 on plex-1: timed out (for Bait)"), server ids like plex-1 or silo-… count as the same, older "preset has no overlays" lines are one row, and "No background URL available" for previews is one row.
- **TMDb not having a season** (a 404 for a season or its episodes, common for new seasons and specials) is logged as a note instead of a warning, so it no longer fills Problems as "TMDb request failed". Other TMDb failures are still warnings.
- "... and N more" after a MediUX import's problems is a note now, not a warning.

## v2.2.0-beta.14 (2026-12-28)

### Changed
- **Title cards for a whole show are much faster** (Batch Edit's Title cards mode, a new show's cards, set fallbacks): cards were drawn and sent one at a time, to one server after another, about 2 seconds a card. Now up to 3 cards are in flight: the next ones are drawn while earlier ones upload, and each card goes to every server at the same time (at most 2 uploads per server at once). The upload file (PNG by default) is made once per card instead of once per server. TMDb season data, season names and the preset's overlay list are read once per show instead of once per card. Counts, errors, History and the notification picture come out in episode order, as before. A log line says how long the show took per card.
- **MediUX title card imports and a card made by hand** also send to every server at the same time.
- **Batch Edit's Title cards mode** shows the card it's on ("card 120 of 278") under the show's name, and the progress bar moves during a big show instead of only between shows.

## v2.2.0-beta.13 (2026-12-28)

### Added
- **`{season name}` in custom text**: the season's own name, such as "Murder House", on season posters and title cards. It's the name your server has, or TMDb's when the server only says "Season 1", as Plex and Jellyfin often do. A season without one gets "Season 1". `{season_name}` works too. Listed under the Text field and in the poster editor docs.

### Changed
- **`{season}` is always "Season 1" (or "Specials")**: Batch Edit, its preview, webhooks and new titles used the name the server has for the season, while the editor wrote "Season 1". To keep the name on your posters, put `{season name}` in the preset's text instead.

### Fixed
- **A season with "Special" in its name was labelled "Specials"** in the editor's rendered posters, saves and sends. Only season 0 is now.

## v2.2.0-beta.12 (2026-12-28)

### Fixed
- **Opening a show in the editor lost its TMDb id**: for a show Plex knows only by TVDB id, `GET /api/tv-show/{key}/tmdb` wrote Plex's missing TMDb id over the one a scan had stored, so the editor had no artwork and MediUX and title cards lost the show. It now keeps the stored id, or asks TMDb. If Plex can't be reached, the stored ids are used.
- **Wrong TMDb id after the first scan**: when Plex lists two TMDb ids for a title, TMDb decides which is right. The wizard's first scan ran before the TMDb key was entered, so it guessed, and the guess was kept until a restart. The wizard now starts that scan after the API keys step, and a guess made without TMDb isn't remembered: the next scan checks again.
- **A show whose posters all failed counted as done**: Batch Edit with season posters returned `ok` even when every poster failed. Such a show is now `error`; one with only some failures stays `ok` with `seasons_failed`. Both count as failed in the message and stay ticked. A run where everything failed shows a red message and a red activity pill, and one with some failures no longer shows a green one.
- **Save to disk in the movie editor used the "default" folder**: `{library}` in the save path is now the title's library, also for API calls without a `library_id`. Editor saves are listed in History, and local saves and failures are listed under the title's own server instead of Plex.
- **Saving square art or thumb art to disk replaced the saved poster**: with a save path that names the file (the default), all three got the same name. They are now saved next to it as `<name>-square-art` and `<name>-thumb`.
- **Opening another show in the editor could first draw it with the last show's poster**, and leave that picture under Rendered Posters. The editor now starts clean and draws once the new show's artwork is in.
- **Back from an editor opened through search shows the title's own library**, and reloading the page keeps the right copy when a title is in both a 4K and a regular library.
- **Opening a season drew the same preview up to three times.** It's drawn once.
- **Setup wizard: groups arranged by hand were lost** when going back to Select libraries and on again. They stay as long as the picked libraries are the same.
- **Batch Edit changed a title's stored logo without sending one**: after saving to disk (or a poster-only send) Logos could list it under Missing logo, or show TMDb's logo as the current one. Only a logo that was sent changes it now.
- **The white logo pick could change from one time to the next** when two logos scored the same.
- **Save to disk with an image that no longer exists** failed with a server error; it now says to pick another image.
- **Season thumbnails in the show editor** were broken for Jellyfin, Emby and Silo shows.
- **Choices for servers you don't have** are gone: square art without Plex; thumb art without Jellyfin, Emby or a Silo that takes it (title window, Batch Edit, MediUX import, the artwork plan, its walkthrough and map); the Plex label setting, labels to remove and History's Plex filters. Search can open the thumb art editor. Backup / Restore, Logos and Backdrops no longer say Plex on other servers.
- **The editor and Batch Edit picked different logos**: the editor went by file names to find white logos. It now asks for the pick Batch Edit and webhooks make (which never use MediUX logos). A logo you pick yourself stays.
- **Logo and backdrop editors said nothing was cached** when opened from a title's window.
- **Activity pill**: it moves up when a bar with buttons is at the bottom of the page, instead of covering them.
- Smaller ones: disk-only runs say "saved" in Batch Results; the wizard's last page says when Auto-send is off; its "Walk me through it" and "Edit" buttons are styled; the library header counts all titles, not the page; the show page of Batch Edit follows Default Sort Order and says "shows"; the selected count uses all titles while filtering; "Import for 1 TV show"; no failed request for collections when no Plex library is picked; the thumb art designer fits a phone and its buttons are styled; opening another show in the editor no longer draws a first preview with the last show's artwork; rating sources list only the servers you have; the activity pill says how many failed after a mixed run; a missing Fanart.tv key is no longer logged as a warning for every title; an empty library page fills in while its first scan runs; show and season posters that fail in Batch Edit are listed in History.

## v2.2.0-beta.11 (2026-12-28)

### Changed
- The test build includes dev's v2.1.11 to v2.1.13 (listed below): same size for every logo, channel logos, slimmer bundled starters, Batch Edit for TVDB-only shows, the Make posters button after a run, the Plex box, and TMDb ids for shows known only by TVDB id.

## v2.1.13 (2026-12-28)

### Fixed
- **Shows with only a TVDB id get their TMDb id**: when a library scan (Jellyfin, Emby or Plex), a media server webhook, Batch Edit, the preview or the poster picker meets a show its media server knows only by TVDB id, Simposter now asks TMDb which show that is and keeps the TMDb id in its library cache. Title cards, MediUX import, follow and MediUX first, and copying a sent poster to the same show on another server all look a show up by its TMDb id, so they skipped such shows before. A later scan that again reports no TMDb id keeps the stored one. Needs a TMDb API key; shows TMDb doesn't know stay as they were. Existing shows get the id on their next scan or the next time Batch Edit or the preview opens them.

## v2.1.12 (2026-12-28)

### Fixed
- **Batch Edit for shows with only a TVDB id**: a show its media server knows only by TVDB id (common on Jellyfin for a new show) failed Batch Edit with "No TMDB ID found for TV show", though its preview worked. Batch Edit, the poster picker and the preview now ask TMDb which show matches the TVDB id. When TMDb has no match, the show poster, season posters and logo come from TVDB and Fanart, and the poster is still sent to linked servers (they match shows by TVDB id). The poster picker no longer answers 404 for such a show.
- **Make posters stayed greyed out after a run**: every Batch Edit run (movies and TV) cleared the template, which only opening the page sets, so the button stayed off until you left the page and came back. The template now stays, and titles that failed stay ticked with their preset so you can run them again.
- **Plex box on a server with no Plex**: Batch Edit's Send to showed a ticked Plex box on a Jellyfin or Emby library with no Plex server. It now shows only when the library's group has a Plex library.

## v2.1.11 (2026-12-27)

### Added
- **Same size for every logo**: network and streaming logo layers have a new option, *Same size for every logo*. Each logo gets the same area inside the logo box, so a long wordmark like Netflix and a square or stacked logo look alike in size; the logo width and height are now the most a logo can take. Saved as `logo_fit: "even"`; layers without it are drawn as before. The Streaming & network logos and Backdrop logos starters in simposter-assets use it.

### Fixed
- **Channel logos**: a streaming service TMDb lists as another service's channel ("HBO Max Amazon Channel", "AMC+ Roku Premium Channel", "... Apple TV Channel") now shows the service's own logo, not the channel's stacked logo.
- **Bundled starters match simposter-assets**: the copies of the Ratings & info pills, Awards season and Spoiler blur starters that ship with Simposter (used when simposter-assets can't be reached) have the slimmer TV sizes: pills and flags about 54 px text in boxes about 1.4x the text, the award pill on its own along the bottom, and Awards season pills stacked up from the bottom left.

## v2.2.0-beta.10 (2026-12-27)

### Security
- **While the login is on, the Poster API needs its key.** With no key set, every Poster API request (`/poster`, `/api/poster`, `/api/poster/movie/...`) is refused with a message saying so, whether the Poster API was already on when you turned the login on or you turn it on later. Before, a Poster API with no key stayed open to anyone who could reach Simposter. Settings → Security, Settings → General and the Poster API page warn when it's on without a key. With the login off nothing changes.

## v2.2.0-beta.9 (2026-12-27)

### Changed
- **Settings → Security:** "Your reverse proxy's address" is now **Reverse proxy IP (NPM, Traefik…)**, with a note that it's the proxy's IP as Simposter sees it (usually its Docker network IP), not your domain. The domain goes in **Public address (your domain, if you use one)**. Nothing else changed; saved settings stay as they were.

## v2.2.0-beta.8 (2026-12-27)

### Added
- **Public address** (Settings → Security, with the login on): the name people use to reach Simposter through your reverse proxy, like `simposter.example.com`. Simposter answers to it without the `ALLOWED_HOSTS` container variable, and accepts changes from a page at that address even if the proxy doesn't pass the name on. Only a plain host name is accepted (a pasted `https://` address is cut down to its name); up to 5. It only counts while the login is on; `ALLOWED_HOSTS` works as before.

## v2.2.0-beta.7 (2026-12-27)

Fixes from an independent audit of the login and reverse proxy code. **If you use the login, update.**

### Security
- **The login's password could be removed while the login was off.** Anyone on the network could set the save location to `/config`, then read or delete `settings/auth.json` through Local Assets and set a password of their own. Local Assets, History and overlay images now only open and delete images, and nothing that takes a file path from a page or the database touches the login's files.
- **The login page could send you to another site** after logging in, through a crafted link to it (`/login?next=/.//other.site`).
- **Login turned off by a read error.** If `auth.json` couldn't be read (permissions, or a config share that went away), Simposter treated the login as off. It now stays on.
- **Proxy method:** headers that every request has (`Host`, `User-Agent`, `X-Forwarded-For`...) are refused as the user name header; with one of those, everyone coming through the proxy was logged in. A login header sent twice is ignored.
- The session cookie is now marked `Secure` behind an https proxy that isn't listed.
- Logging in ends the session that browser had before. A shorter "Stay logged in for" also counts for existing sessions. A session ended at the same moment as another request could keep working for up to 30 seconds.
- Pages and images that need the login are marked `private`, so a proxy or CDN cache doesn't hand them to others.
- Passwords are hashed with a stronger scrypt setting; a saved password is upgraded at the next login.
- What was typed as a user name is no longer logged on a failed login (people type their password there), and passwords in addresses (`http://user:password@host`) and Plex sign-in codes are hidden in the log.
- The wait after failed logins no longer holds a server thread, so many wrong tries at once can't stall every page. The wait ends 15 minutes after the last wrong try.
- The list of logged-in browsers can't be read or cleared while the login is off.
- "Don't ask on my local network" recognises more proxy headers (`Via`, Cloudflare's).
- Websockets would need the login too, should one ever be added.

### Fixed
- Another app's unusual cookie on the same host name could keep you from staying logged in.
- Correct logins no longer count towards the failed login limit.

### Changed
- **Settings → Security:** your reverse proxy's address can be set with Simposter's own login page too, so failed logins lock out the visitor who made them and not everyone behind the proxy.
- Docs: what to watch for with the proxy method and the local network option, the Poster API without a key, and what to do about a forgotten password.

## v2.2.0-beta.6 (2026-12-27)

### Removed
- **The API key for scripts** (Settings → Security) is gone, along with its `X-Api-Key` check: nothing in Simposter used it, and every key you don't need is one more that could leak. With the login on, the API needs a logged-in browser or your proxy's login. The webhook secret and the Poster API key are unchanged. A key made with beta.4 or beta.5 no longer works.

## v2.2.0-beta.5 (2026-12-27)

### Changed
- **Settings → Security:** the user name, password, login method, reverse proxy and local-network settings only appear once **Ask for a login** is ticked, and can't be changed while it's off (the server refuses them too). Turning the login off keeps them for next time.
- The **API key** box only appears while the login is on, and says what it's for: your own scripts calling Simposter's API. Webhooks keep using the webhook secret and the Poster API its own key.

## v2.2.0-beta.4 (2026-12-27)

### Added
- **Send posters to media servers as JPEG** (Settings → Output → Image quality, off by default). Off: lossless PNG as before. On: JPEG at the JPEG quality setting (90 at the least) with full colour detail. About 6 times smaller on the media server's disk (Plex keeps every uploaded poster as it is) and quicker to make. Very sharp overlay text and thin edges can show faint smudging up close. Applies to every send: the editor, Batch Edit, webhooks, Overlay Refresh, resends and Media Mirror.

## v2.2.0-beta.3 (2026-12-27)

### Changed
- **While the login is on, webhooks need a webhook secret.** With none set, Radarr, Sonarr, Tautulli and Jellyfin webhooks are refused (and the log says why), so nobody can start renders or sends through them without the login. Set one in Settings → Automation and add it to the webhooks. With the login off nothing changes. Settings → Security warns when no secret is set.
- **Only the newest 5 upgrade backups are kept.** Simposter saves a full copy of the database before each upgrade (`settings/simposter_<version>.db.bak`); older ones are now deleted after each new one. Copies made before a restore are never deleted.

## v2.2.0-beta.2 (2026-12-27)

### Fixed
- The test build includes dev's v2.1.9 (docs visual guides) and v2.1.10 (starter tests), and the release notes file merged with them builds again.

## v2.2.0-beta.1 (2026-12-27)

A security, speed and disk space pass, and an optional login. Test build on the v2.2-test branch.

### Added
- **Optional login** (Settings → **Security**, off by default). Simposter's own login page (one account; the password is stored as a salted scrypt hash), or your reverse proxy's login (Authelia, Authentik, oauth2-proxy...) passed in a header that is only believed from the proxy addresses you list. An **API key** for scripts (`X-Api-Key`). A list of logged-in browsers. Webhooks and the Poster API keep working with their own secret or key. Failed logins lock the address for 15 minutes (5 tries per user name, 30 in all), and any change to the Security settings asks for the current password, also while the login is off. "Don't ask on my local network" (off by default) only covers direct connections, never anything through a proxy. Uvicorn now runs with `--no-proxy-headers` so only Simposter reads `X-Forwarded-For`. Locked out: start with `SIMPOSTER_AUTH=off`. The login lives in `settings/auth.json` and `settings/auth.db`, never in database downloads or backups.
- Your own uploaded backgrounds and logos are read from the upload folder when a poster is drawn, also when the editor sends their full address.
- Docs: **Security and login** page.

### Security
- **Shared overlay files can't carry a script any more.** An image in an overlay file (overlay share, preset share, settings backup) is only kept when it is a real PNG, JPEG or WebP, and its type comes from the file, not from what the file says. Before, a file that said `svg+xml` was served as an SVG page of Simposter, and its script could read your keys.
- **DNS rebinding blocked.** With the login off, Simposter only answers to IP addresses, names with no dot and home-network names (`.local`, `.lan`, `.home`, `.home.arpa`, `.internal`, `.ts.net`...). Your own domain goes in the new `ALLOWED_HOSTS` environment variable. Webhook and Poster API addresses are always answered.
- The fetch check for Simposter's own paths could be passed with `%2e%2e` in the address; it now decodes the path first.
- Logo colour matching uses the same fetch check as every other image download.
- SVGs refused by the cleaner are no longer drawn by the older fallback renderers, and **CairoSVG is removed** (it couldn't load in the Docker image and fetched external references itself).
- Pictures over 40 megapixels are refused before they are decoded (small files that unpack to huge images).
- Every response has `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`; SVG responses get a sandboxing policy. `FRAME_ANCESTORS` can limit who frames Simposter.
- Starter credit links only open `http(s)` addresses. The Logs page only takes YYYYMMDD dates. A non-ASCII webhook secret is a plain mismatch, not a server error. The Fanart key's first characters are no longer logged.

### Faster
- **TV List view**: one preset look-up per preset instead of one per episode (200 shows × 60 episodes: 7.5 s → under 0.1 s).
- **Vignette** draws the same picture about 3× faster (140 ms → 45 ms on a 2000×3000 poster).
- Fonts: the font folders are listed once a minute instead of on every text size try (about 3× faster font loading).
- New database indexes for title card, overlay state, season media info, Poster API and MediUX follow look-ups; History sorts by its index (200k rows: 238 ms → 1 ms).
- Library scans mark titles as seen in one write, and MDBList batch ratings are saved in one write per batch.
- JSON, HTML, JS and CSS responses are gzipped (`/api/movies` for 10,000 titles: about 5 MB → 0.2 MB); the app's hashed files are cached by the browser.
- The first page loads half the JavaScript (1.08 MB → 0.55 MB, 304 KB → 148 KB gzipped): the editor windows for logos, backdrops and square art, the setup and tour windows and the release notes load when first opened.
- Opening a title no longer reads the full settings (which could ask Plex for library names) just to get the source order.
- Fanart responses are kept in a bounded cache (it grew until restart).

### Less disk space
- **Resend copies**: every send saved the same full-size poster twice (by rating key and by TMDb id), and made the JPEG twice. It is now made once and the second file is a hard link: about half the space of `cache/poster_renders*`.
- **Old logs are trimmed every day** to the number of days set on the Logs page. Before, they were only trimmed at a restart. Web request lines only go to the log at DEBUG.
- The database's `-wal` file shrinks back to at most 64 MB after a big scan.
- Docker: a `.dockerignore` keeps `.git`, docs, tests and local config out of the build; fonts are stored once; the container's start only fixes the owner of files that need it, instead of walking every cache file; package installs are cached between builds.

## v2.1.10 (2026-12-27)

### Fixed
- **Tests no longer depend on simposter-assets**: the tests for the Ratings & info pills and Spoiler blur starters installed the live copies from simposter-assets, so the bigger pills pushed there on Dec 27 broke the pills' spacing test on dev. They now use the copies that ship with Simposter, with no network. Nothing in the app changed.

## v2.1.9 (2026-12-27)

Visual guides for the docs site. Nothing in the app changed.

### Docs
- **The big picture** (Getting started): Simposter on one page, as diagrams where every box is a link: how servers, library groups, the artwork plan, rules, presets and overlays fit together, what starts a poster, and a new movie's trip from Radarr to your server, step by step.
- **What should I use?** (Getting started): four question-by-question guides that end on the setting to use and where to read more: where posters come from, how titles get posters, which artwork is which, and where overlays go. Each one's answers are also listed in a table on the page.
- **Poster doctor** at the top of Troubleshooting: the same kind of guide for "no poster arrived", fallback looks, double posters and more.
- **Clickable screenshots**: numbered points on the main screen (The interface) and the poster editor explain each part, with links.
- **Starter overlay gallery** (Overlays): every starter overlay with its picture, read live from simposter-assets, with the app's tabs and groups.
- **Enlarge** under every diagram opens it full screen, with + and − to zoom. The How it works overview links each box to its page.
- The docs build checks the links in the guides, in diagram boxes and in screenshot notes, so a broken one fails the build.

## v2.1.8 (2026-12-27)

### Changed
- **Logos are back to simposter-assets' set**: network and streaming logo layers and studio, network and streaming badges use the transparent, poster-ready logos again, as in v2.1.5 and before. TMDb's logos (v2.1.6 and v2.1.7) often have a background and don't sit well on a poster. The badge mode is called **Simposter Asset** again.
- The set is lynxstrike's "Studio Icons - Coloured - Modded" pack, based on Kodi's studio icons and licensed CC BY-SA 3.0 US. Help → Credits and the README now say so.

## v2.1.7 (2026-12-26)

### Changed
- **Studio, network and streaming badges** set to the logo mode (renamed **TMDb logo**, was **Simposter Asset**) now use TMDb's logos: the title's own studio or streaming service logo as TMDb lists it, else the name looked up on TMDb (a streaming service in the layer's country, a TV network or a company). They used to come from the logo collection in simposter-assets, which has no license, and Simposter no longer downloads its list. A name TMDb has no logo for falls back to text, as before.

## v2.1.6 (2026-12-26)

### Changed
- **Network and streaming logos** in overlays (the Streaming & network logos and Backdrop logos starters, and any image layer whose source is a title's network or streaming logo) now come from TMDb: the network's logo and the streaming service's logo as TMDb lists them for the title. They used to come from the logo collection in simposter-assets, which has no license. The editor's preview with example values looks them up by name. Studio badges are unchanged.
- Help has a Credits section with TMDb's notice.

## v2.1.5 (2026-12-26)

Try overlays on your own titles, and overlays shared by other users.

### Added
- **Show on** in Starter overlays: pick one of your movies or shows, and every starter's picture is drawn on that title with its own values (media info, ratings, awards, Maintainerr...), before you add it. Title cards use a show's backdrop and its first episode. The larger view of a starter has the same search, and the title is remembered in this browser.
- **Community** group in Starter overlays: overlays other users shared in simposter-assets' `starter_overlays/user_submitted/` folder, with who made each one. A shared overlay never takes the place of one of Simposter's own.
- **Submit to simposter-assets** asks for your GitHub account and builds one folder, `starter_overlays/user_submitted/<account>/<overlay>/`, with `overlay.json`, `preview.jpg`, images and fonts. Its picture can be the overlay drawn on one of your own titles.

### Changed
- The upload step of Submit is one folder to drag (`starter_overlays`) instead of two.

## v2.1.4 (2026-12-26)

### Fixed
- A title with no poster art on TMDb or Fanart yet (for example a movie announced before its key art is out) logged "will retry at next interval" but was never put in the retry queue, so nothing tried it again. Batch Edit, Radarr/Sonarr and media server webhooks, and the new-title scan now queue it as **No poster art yet**, and the retry job keeps trying until art exists. With **Retry until the preset can be met** off, the log now says that it won't be tried again.
- The new-title scan no longer counts a title with no poster art yet as failed.

## v2.1.3 (2026-12-26)

### Added
- **Update available** for starter overlays: when a starter you added has a new version in simposter-assets, its card on the Overlays page says so, and in Starter overlays it's outlined in amber with an **Update** button in place of Replace and a note at the top. **Keep mine** keeps your copy and stops offering that version.

## v2.1.2 (2026-12-26)

Premiere and finale flags that match the episode, and layer queues that are easy to use.

### Changed
- **Queues are now stacks.** On a layer's Position tab, a stack starts at a corner and goes down, up, right or left, with a space between layers that you set. Each layer takes the room it needs, and a layer that isn't shown leaves no gap. A small picture shows how it lines up, and **Show at most** keeps only the first few.
- A stack's order is the layer list's order: the layer highest in the list comes first. ↑ and ↓ in the stack's Order move layers in the list too.
- Distances on the Position tab are in pixels of the overlay's own image: 1920×1080 for title cards and thumb art (2000×3000 for posters, as before).
- Layer numbers show on the preview only for the layer under the mouse.
- Queues from Kometa files keep their fixed spots; **Line them up automatically** turns one into a stack.

### Fixed
- **Premiere or finale**: a show's first episode is the Series premiere even when its first season isn't numbered 1; specials (season 0) get no flag; the last episode of a season is its finale once a later season exists or the show has ended, even when TMDb hasn't marked it; the last listed episode of a season still airing isn't called a finale.
- The preview with **A real show** used example values for an episode's air date, rating and premiere or finale, so S01E01 could show NEW EPISODE and SEASON FINALE. It now uses the picked episode's own values from TMDb. With **Example values**, Premiere or finale and Days since it aired can be set.

## v2.1.1 (2026-12-26)

New starter overlays and the data behind them, spoiler blur for title cards, poster looks, the title behind the subject, and ways to share overlays. Tested on the `v2.1-test` image as 2.1.0 and 2.1.1 betas; this is the first dev build with all of it.

### Added
- **Starter overlays from Simposter**, in a window with Posters, Title cards and Thumb art & backdrops tabs, groups and a picture of each: ratings and info pills, awards season (Oscars, Golden Globes, Emmys), networks and streaming logos, library flags, Leaving soon (Maintainerr), show status, quality corner, episode info strip, language pills, episode rating, premiere and finale flags, watched tick and backdrop logos.
- **New values for text and rules**: runtime, aspect ratio, subtitles, audio language, post-credits scenes, awards and nominations, Rotten Tomatoes fresh or rotten, IMDb and TMDb ratings from the media server, HDR, Dolby Vision and Atmos, next episode air date, and per-episode rating, air date and premiere or finale flags.
- **Awards season**: nominations and wins from Wikidata and Wikipedia, kept as a daily file in simposter-assets. Awards elsewhere come from MDBList first, then a free OMDb key (Settings → Ratings & Lists).
- **Spoiler blur for title cards** until a chosen person has watched the episode, on Plex, Jellyfin, Emby and Silo, with an instant trigger from Jellyfin's Webhook plugin.
- **Poster looks** (duotone and halftone) in presets.
- **Title behind the subject**: the title drawn behind the person or object on the poster. An opt-in add-on that downloads its model on first use; it isn't in the image.
- **Title logo layers** in overlays, and **layer queues** you can set up in the editor's Position tab.
- **Where used** on each overlay card: the presets, libraries and label or tag rules that use it.
- **Submit to simposter-assets** in an overlay's … menu: a ready-made package and GitHub's upload page, which opens a pull request.

### Changed
- The Overlays page and the Starter overlays window are cleaner and use the full width.
- Version numbers can carry a test tag such as `-beta.1`, which sorts before the release; only the test image uses them.

### Fixed
- An OMDb key is no longer dropped when Settings are saved. If you set one in a 2.1.0 beta and saved Settings on v2.0.3, enter it again.
- What's new shows the notes since the version you last saw, even when that version isn't in the list.

## v2.0.3 (2026-12-24)

The 2.1.0 betas are off `webui-overhaul-dev` and on their own test branch.

### Changed
- **The 2.1.0 work moved to the `v2.1-test` branch** (image tag `ghcr.io/pjgithub9/simposter:v2.1-test`): the Ratings & info pills starter overlay (v2.1.0-beta.1), poster looks and the 3D logo (v2.1.0-beta.2) and spoiler blur for title cards (v2.1.0-beta.3). They are taken back off this branch with a revert commit so people running the dev image don't get unfinished features; they come back to dev when 2.1.0 is ready.
- The version code keeps its pre-release support (v2.1.0-beta.1 sorts before v2.1.0), so the update check and What's new understand beta numbers.

### Fixed
- **Coming back from a 2.1.0 beta**: an install that ran a beta keeps working on this version. What's new shows only this version once (it no longer lists every old release, or comes back on every visit, because the last version seen is newer than the app); the last seen version may move down when it is newer than the running app.
- Rules installed by the beta starters fail closed here: a rule on a field from the betas (`watched_by`, Rotten Tomatoes, runtime, aspect ratio, subtitles, post-credits, awards) never matches on this version, so a spoiler blur rule can't blur every title card and info pills stay hidden. Their images, presets with a look or 3D logo, and a saved OMDb key do nothing here (the OMDb key is dropped the next time settings are saved). The beta's cache table stays in the database unused.

## v2.0.2 (2026-12-24)

Docs and maintenance only. No changes in the app itself.

### Changed
- **The versioned docs site is live**: GitHub Pages now serves the `gh-pages` branch, so https://pjgithub9.github.io/Simposter/ opens the stable docs with the version picker, the dev docs are at `/dev/`, and old links without a version open the same page in the stable docs.
- `.github/workflows/docs.yml`: removed the old GitHub Actions Pages deploy (the `deploy` job and the Pages upload), which can't run now that Pages deploys from a branch. Publishing is the `versions` job only; every other branch and pull request still only builds the site.
- CONTRIBUTING.md: how the stable and dev docs are published.

## v2.0.1 (2026-12-24)

Docs and maintenance only. No changes in the app itself.

### Added
- **Docs version picker.** The docs site gets Material's version selector next to the site name, with two versions built by [mike](https://github.com/jimporter/mike) on the `gh-pages` branch: **stable** (from `main`, also called `latest`, and the one the site opens on) and **dev** (from `webui-overhaul-dev`). The dev docs show a banner saying they can describe features that aren't in the latest image yet, with a link to the stable docs (`docs/overrides/main.html`). `mike==2.2.0` is in `docs/requirements.txt`; `mkdocs.yml` has `extra.version` and `theme.custom_dir`.
- `.github/workflows/docs.yml` has a new `versions` job: pushes to `main` publish `stable` (alias `latest`, set as default), pushes to `webui-overhaul-dev` publish `dev`, one at a time. It also puts `.github/docs-404.html` at the root of `gh-pages` as `404.html`, so old links without a version (such as `/Simposter/getting-started/install.html` in the README) open the same page in the stable docs.
- The old GitHub Actions Pages deploy from `webui-overhaul-dev` stays until the repository's Pages source is switched to **Deploy from a branch**, `gh-pages`, `/ (root)`; the versioned site goes live then, and the old deploy job will be removed.

### Notes
- **Dependabot alert (Pillow, GHSA-rr9w-vmjp-9cg9, moderate)**: ImageMath integer divide or modulo can crash on a crafted 32-bit TIFF. It covers every Pillow release up to 13.0.0, and there is no fixed release yet, so nothing to update to. Simposter never uses ImageMath, so it isn't affected. Dependabot's weekly pip check will open an update once Pillow publishes a fix.

## v2.0.0 (2026-12-24)

Simposter v2 is now the stable release: `main` and the `latest` image move from v1.8.107 to v2.0.0. Same code as v1.9.180 on `webui-overhaul-dev`, plus the docs changes below.

### Changed
- **Version 2.0.0.** `webui-overhaul-dev` (with the merged `simposter-v2` work) is merged into `main`, tagged `v2.0.0` and published as `latest`. Installs on `latest` get the curated "Simposter v2" highlights (majorReleases v1.9.0) and the **Welcome to Simposter v2** tour once; the setup wizard doesn't run on an existing install.
- **`v1.8-stable` branch and image** (`ghcr.io/pjgithub9/simposter:v1.8-stable`, v1.8.107) kept for going back. `branches.json` lists it as retired with a pointer to `main`.
- **Docs, Upgrading to v2**: `latest` is v2 from v2.0.0 (it said `latest` was v1.8 and to switch to `webui-overhaul-dev`); new **Before you upgrade** (make a Full backup: upgrades don't get the wizard's Before Simposter backup), first-start notes (nothing is redrawn on its own, the old webhook keeps working, the image's new memory settings), and **Going back to v1.8** (restore the `.db.bak` copy, `v1.8-stable` image). The upgrade's database copy is `simposter_<old version>.db.bak`, or `simposter_pre-upgrade.db.bak` when v1.8 hadn't stored its version since the last settings save (v1.8's settings save cleared it).
- **README**: the quick start's `webui-overhaul-dev` comment now says development builds, not v2.
- Docs: removed two empty links (Poster API, Overlays).

### Notes
- `main` and `webui-overhaul-dev` both used v1.8.104 to v1.8.106 for different releases in December. Both sets are kept below: the ones marked `main` branch are main's, the others are webui-overhaul-dev's. Main's dependency updates were already in v1.9.164.

## v1.8.107 (2026-12-22) — `main` branch

### Changed
- `branches.json`: `simposter-v2` is marked as merged into `webui-overhaul-dev` (v1.9.168 and later), so installs on the `simposter-v2` image are told to switch. No app changes.

## v1.8.106 (2026-12-21) — `main` branch

### Improvements
- **Dependency updates** (Dependabot rebased PRs #104, #107, #108, #117 and #118 onto v1.8.105 with newer patch releases): fastapi 0.168.1 → 0.168.3, uvicorn 0.57.0 → 0.58.0 (only changes defaults when the optional zttp or zuvloop packages are installed; neither is), vue-router 5.6.0 → 5.7.6, @vitejs/plugin-vue 6.1.0 → 6.1.2, vue-tsc 3.4.1 → 3.4.3. Vite stays on 8.3.7. Checked the same way as v1.8.105. No app changes.

## v1.8.105 (2026-12-21) — `main` branch

### Improvements
- **Dependency updates** (Dependabot PRs #104, #106, #107, #108, #109, #111, #112, #117, #118, #119, in one commit): fastapi 0.165.0 → 0.168.1 (starlette 1.11.2), uvicorn 0.54.0 → 0.57.0, apprise 2.2.0 → 2.4.0, pydantic-settings 2.16.3 → 2.16.4, PyYAML 6.0.4 → 6.0.5; vue-router 5.3.1 → 5.6.0, @vitejs/plugin-vue 6.0.8 → 6.1.0, autoprefixer 10.5.4 → 10.7.1, eslint-plugin-vue 10.10.0 → 10.13.0, vue-tsc 3.3.10 → 3.4.1. Vite stays on 8.3.7. Checked on Python 3.12 with `import backend.main`, a backend start against an empty config (version, settings, presets and the web UI all 200), `vue-tsc --noEmit` and `vite build`. No app changes.

## v1.8.104 (2026-12-17) — `main` branch

### Security
- **Vite 8.3.5 → 8.3.7** (GitHub advisory GHSA-p4f5-76q4-ffq7, CVE-2026-140097): the Vite dev server could run code sent to it when exposed to the network with `--host` or `server.host`. Only `npm run dev` was affected; the Docker image only uses Vite to build the frontend, so it was not. Lockfile now has rolldown 1.2.19. No app changes.

## v1.9.180 (2026-12-24)

### Added
- Docs site: a **How it works** tab, drawn from the code as flowcharts and tables. Seven pages: an overview; **Triggers** (Radarr/Sonarr webhooks: events, ids, dry run, the 5-minute duplicate check, the wait-and-look-up, the group's other servers; library scans: setup not finished, first scan, recent webhook; Batch Edit; the editor); **The poster plan gate** (hand, rules, library default; what MediUX, a followed set or a boxset turn the plan into; other pieces); **Making a Simposter design** (which preset, Resend or render fresh, picking art and the poster/logo fallbacks, sending and afterwards); **MediUX paths** (auto pick, followed sets, boxsets); **Retries, upgrades and changes** (the retry queue job, upgraded files, posters changed on the server, Overlay Refresh); **What's never touched**. The home page lists it.

## v1.9.179 (2026-12-24)

### Added
- **Simposter defaults** (simposter-assets `presets/defaults.json`, no app code change): a fourth starter title card preset, **simposter-titlecardcoded**. It's simposter-titlecard with the episode code (`{episode_code}`, 48 px, box 1500×100 at y 88%) in the second text box, and the main text box 152 px high instead of 302 so the episode name sits above it. It has no overlays. `min_version` v1.9.169, so older installs skip it. Imported with Presets → Import → **Import Simposter defaults**.
- Docs, Presets: the starter presets box says they include thumb art and title card presets.

## v1.9.178 (2026-12-24)

### Fixed
- Docs site: three bullet lists that followed a numbered list (MediUX → Applying a boxset, Overlays on other artwork → Rules, Title cards → Edit one title card by hand) were drawn as extra numbered steps. They now have a lead-in line and show as bullets.

## v1.9.177 (2026-12-24)

### Changed
- Docs site, "How it compares" (Why Simposter?): now a table, and the Posterizarr row is corrected. It said Posterizarr was automation-only with no manual per-item customization; it now describes Posterizarr's web UI for single titles (Manual mode with search, upload or URL and a logo browser, the Asset Replacer, Dynamic Overlays with Kometa-style YAML and a live preview studio) and its servers and triggers, from Posterizarr's own docs and release notes.
- Docs site made easier to scan: long paragraphs turned into tables, step lists, short bullet lists, "at a glance" boxes and Mermaid diagrams, with no facts dropped. Reshaped most: MediUX, the title window, poster plans, Settings, the setup wizard (a 14-step summary; the duplicate picture at the top is gone), webhooks, Batch Edit, presets, overlays on other artwork, Kometa overlays, ratings and lists, collections, History, library tools, environment variables, Silo, backups and the interface page (a List view table). Old link labels such as "OVERLAYS.md" now name their pages.

## v1.9.176 (2026-12-23)

### Changed
- Docs site: the last five pages without a screenshot have one, taken on v1.9.175 with no keys, tokens, usernames or server addresses showing: the v2 tour (Upgrading to v2), Silo in Settings → Media Servers (Silo), the Retry Queue tab (History), the Collection type chooser and the Kometa collection editor (Collections).

## v1.9.175 (2026-12-23)

### Changed
- Docs site screenshots retaken on v1.9.174 at 1920x1080 (Batch Edit at 2560x1440), from a real Plex + Jellyfin install with no keys, tokens, usernames or server addresses showing. The 30 old v1.8.85 screenshots are replaced or deleted (`history-retry.png`, `settings-group-card.png`, `kometa-creator.png`, `collection-chooser.png`; `settings-ratings.png` is now `settings-sources.png`, matching the tab). New shots on pages that had none: title window, title cards, backups, poster plans (a library's Edit window), MediUX boxsets, Radarr and Sonarr, overlays on title cards and thumb art, plus TV Shows grid, Help page, Poster Import, square art and the Settings General, Sources, Performance and Advanced tabs. The README screenshot is the new Movies grid.

## v1.9.174 (2026-12-23)

### Added
- `scripts/docs-screenshots/`: takes the docs site's screenshots from a demo install with no real data. `mock_servers.py` runs stand-in Plex (32400), Jellyfin (8096) and TMDb (8091) servers with 12 made-up movies, 4 made-up shows and a made-up collection whose art is drawn by Pillow (`demo_data.py`). `run_demo.py` starts the app on 127.0.0.1:8003 from an empty config with placeholder tokens and points its TMDb client at the stand-in (in that process only). `seed.py` finishes setup, scans, sends six posters, adds three starter overlays, makes title cards for one show and a full backup. `capture.py` takes 41 shots at 1440x900 with Playwright into `out/` (git-ignored). Not used by the app or its tests.

## v1.9.173 (2026-12-23)

### Changed
- README is short: what Simposter is, a screenshot, a feature summary, a Docker Compose quick start and links to the docs site (https://pjgithub9.github.io/Simposter/). The long feature list, screenshot table and docs table are gone; their content is on the site. The "Why Simposter?" comparison, credits and license note moved to a new docs page, `docs/getting-started/why-simposter.md` (first in Getting started).

## v1.9.172 (2026-12-23)

### Changed
- Help page: the **User guide** button is now **Docs** and opens the docs site (https://pjgithub9.github.io/Simposter/) instead of `docs/USER_GUIDE.md` on GitHub's main branch (`HelpView.vue` `docsUrl`). It was the app's only link to the docs. The Help page section of the docs mentions the button.

## v1.9.171 (2026-12-23)

### Changed
- The docs site is live at https://pjgithub9.github.io/Simposter/. `.github/workflows/docs.yml` now publishes on every docs change pushed to `webui-overhaul-dev` (and on a manual run there) without the `DOCS_PUBLISH` repository variable from v1.9.170; Pages deploys from GitHub Actions and the `github-pages` environment allows that branch. Pull requests and other branches still only build the site.

## v1.9.170 (2026-12-23)

### Added
- **Docs site**: the docs are a searchable MkDocs Material site (`mkdocs.yml`, theme in `docs/assets/extra.css`), set up for GitHub Pages at https://pjgithub9.github.io/Simposter/. The seven long guides are split into about 35 pages in `docs/getting-started/`, `docs/guide/`, `docs/overlays/`, `docs/servers/`, `docs/automation/`, `docs/reference/` and `docs/developers/`, with a home page and new pages for title cards (including the second text box), backups and restore, upgrading to v2 and troubleshooting. Settings is one section per tab. `ARCHITECTURE.md` and `WORKFLOW.md` moved to `docs/developers/`; the old `docs/*.md` guides are short notes pointing to the new pages (left out of the site). The changelog, CONTRIBUTING.md and SECURITY.md are included as they are. `use_directory_urls: false` keeps the raw `<img>` paths working on the site and on GitHub.
- `.github/workflows/docs.yml` builds the site with `mkdocs build --strict` when docs change (any branch, separate from CI; the Docker image doesn't include the docs). Publishing to Pages runs only on `webui-overhaul-dev` once the repository variable `DOCS_PUBLISH` is `true` and Pages deploys from GitHub Actions. `docs/requirements.txt` pins mkdocs-material 9.8.3; CONTRIBUTING.md says how to preview it with `mkdocs serve`.
- README's docs table points to the new pages.

## v1.9.169 (2026-12-22)

### Added
- **Second text box on title cards**: title card presets have optional `text2_*` settings (`text2_enabled`, `text2_custom_text`, `text2_font_family`, `text2_font_size`, `text2_font_weight`, `text2_text_color`, `text2_text_align`, `text2_text_transform`, `text2_letter_spacing`, `text2_line_height`, and the box `text2_box_max_w/max_h/offset_x/offset_y/h_align/v_align`), drawn after the main text with the same placeholders ({episode_title}, {episode_code}, {episode}, {season number}, {title}). A style left empty follows the main text; shadow and outline are shared. It needs the custom text on. `templates/universal.py` `second_text_options()` / `render_custom_texts()` draw it in both the full render (`uniformlogo.py`) and the overlay-cache fast path (`rendering.py`), so manual sends, Batch Edit, auto-sends, MediUX follow fallbacks and previews all get it. New title card presets carry the defaults with the box off; presets without `text2_enabled` draw pixel-identical to v1.9.168.
- Title card designer and the preset form: a **Second text box** section under Text (turning it on fills its empty fields with the defaults), and the preview shows its box as **Text 2**, draggable and resizable like the others.
- Tests: `tests/test_title_card_second_text.py`.

## v1.9.168 (2026-12-22)

### Changed
- `simposter-v2` (v1.9.167) is merged into `webui-overhaul-dev`: the dev branch and its image now carry the v2 code. No other code changes. An install coming from v1.8.x is upgraded on its first start (a copy of the database is kept beside it) and sees the Simposter v2 tour once.

## v1.9.167 (2026-12-22)

### Changed
- The tour, What's new, Settings → Advanced and the docs say **Simposter v2** instead of "Simposter 2" ("Welcome to Simposter v2").

## v1.9.166 (2026-12-22)

### Fixed
- **Setup backup cut off by a restart**: its copy stayed "Being made…" forever with Delete greyed out, and the existing-titles run was dropped without a word. `full_copy.mark_interrupted()` marks such a copy (wizard or manual) as stopped early at startup, so it can be deleted and the libraries it finished restored. `first_run` keeps the groups still to do in the database (`first_run_pending`); `first_run.recover()` turns them into a `notice` on `/api/first-run/status`, which the app shows once (`POST /api/first-run/notice-seen`). The run isn't picked up again by itself.
- **Removing an older webhook first**: Settings → Media Servers copied its preset only to libraries that already had their own webhook. It now goes to every library of that Radarr/Sonarr without a design preset, unless another older webhook with a preset still draws them. A library's own webhook with a preset in its address does the same for that library. The message says which libraries got it.

### Added
- Tests: `tests/test_restart_during_setup.py`, more in `tests/test_hook_presets.py`.

## v1.9.165 (2026-12-22)

### Fixed
- **Setup backup**: a poster that couldn't be downloaded counted as "no poster" and the library as backed up, so the existing-titles run replaced posters it had no copy of. Media server clients have `read_image()` (None only when there's no such image, raises otherwise); `full_copy` records the titles it couldn't save in each library's `manifest.json` (`failed`, with `hold` for posters, season posters and logos). The wizard passes the copy's id to `/api/first-run/start` (`backup_required`, `backup_copy_id`), and `first_run` leaves those titles alone, skips a library the copy didn't finish, and skips everything when the backup never started. The app says which libraries or titles were left alone.
- **Per-library webhooks after webui-overhaul-dev**: the preset in an older webhook's address was lost when it was replaced, so a library with no design preset got no posters. New `hook_presets.copy_to()` copies it to those libraries when their webhook is added, moved, or the older webhook is removed, without turning on posters for scanned titles. The tour, the wizard and Settings → Libraries warn about a library with no design preset, and the webhook's log line is a warning.
- Wizard: a change made after going Back past Performance is saved (`saveSettings` ran once per wizard).
- A new title whose poster a followed boxset sends still gets its library's backdrop and thumb art, unless the boxset has that piece (`auto_extras.send_for_boxset_title`).
- Settings → Libraries: Discard with an empty saved **Labels to remove** list no longer leaves the page unsaved; the same for ticking and unticking a label.
- Restoring title cards in parallel no longer logs "duplicate column name" (`title_cards._ensure_sent_table`).
- v2 tour: the last page's webhook result ends with a full stop before the next sentence.

### Added
- Wizard, Radarr & Sonarr step, and the docs: a download that lands before Finish may already get a poster.
- Tests: `tests/test_setup_backup_guard.py`, `tests/test_hook_presets.py`, `tests/test_boxset_library_backdrop.py`, `tests/test_v19165_fixes.py`.

## v1.9.164 (2026-12-21)

### Improvements
- **Dependency updates** (the Dependabot updates merged on main as v1.8.105 and v1.8.106): fastapi 0.165.0 → 0.168.3 (starlette 1.11.2), uvicorn 0.54.0 → 0.58.0, apprise 2.2.0 → 2.4.0, pydantic-settings 2.16.3 → 2.16.4, PyYAML 6.0.4 → 6.0.5; vue-router 5.3.1 → 5.7.6, @vitejs/plugin-vue 6.0.8 → 6.1.2, autoprefixer 10.5.4 → 10.7.1, eslint-plugin-vue 10.10.0 → 10.13.0, vue-tsc 3.3.10 → 3.4.3. Vite stays on 8.3.7. uvicorn 0.58 only changes defaults when the optional zttp or zuvloop packages are installed; neither is. No app changes.

## v1.9.163 (2026-12-21)

### Changed
- Artwork plan → Backdrop follows the Thumb art pattern (pj): source **Simposter design** (`design`, new in `art_plan.SOURCES`) with a **Preset** row, instead of v1.9.161's separate Design dropdown under TMDb. `design` is stored as before (`backdropSource` unset + `autoBackdropPresetId`), so sending is unchanged; **TMDb (first textless)** now always means as it is (the preset is cleared). MediUX's **Until then** offers "Make it with <backdrop preset>" (`waiting: design`, stored as `backdropWaiting` unset + `autoBackdropPresetId`). `from_legacy` shows a v1.9.161 group with a preset as `design` (or MediUX waiting `design`), `_backdrop_piece`. The Artwork walkthrough, library map and the title's plan ("Simposter design: <preset>") use the same words. Simposter design is greyed out until a backdrop preset exists.
- Batch Edit: "Backdrop: TMDb, as it is" for no preset.
- Tests in `tests/test_backdrop_collection_presets.py`.

## v1.9.162 (2026-12-21)

### Changed
- Collection posters get no overlays (pj: collections shouldn't have overlays). `overlay_engine.without_overlays()` empties the overlay lists, drops a preset's legacy `overlay_config_id` and sets `no_overlays`, which `uniformlogo.py` and the overlay-cache path in `rendering.py` honour (no preset-linked overlay either). Applied to `/api/preview` (`is_collection` or template `collection`), `/api/save`, `/api/plex/send` for collections; a Jellyfin/Emby/Silo collection send never re-renders for a "Media server" overlay rule (`_editor_render_for_server`). Collection (Simposter) presets are saved and created with empty overlay lists. UI: the editor's Overlays card is hidden for collections, and Collection (Simposter) presets have no Overlays tab (Kometa presets never had one).
- Overlay Refresh never tracks collection posters: `record_send` stops tracking (and forgets) a collection, and a group run or `prune_without_overlays` drops collection rows tracked before (`_is_collection_state`). Tests in `tests/test_collection_no_overlays.py`.

## v1.9.161 (2026-12-21)

### Added
- **Backdrop template** (`backdrop`): presets drawn by the uniformlogo renderer on the 16:9 Thumb canvas (`canvas.for_template`, `NATIVE_16X9`), like thumb art. `POST /api/presets/backdrop-new` starts one from `BACKDROP_DEFAULTS` (the plain backdrop: no fade, no logo, no text) or a copy of a backdrop/thumb art/title card preset. The thumb art designer has a backdrop kind (`ThumbArtDesigner kind="backdrop"`), and Presets has a Backdrop group with New preset, Preview (`/api/batch-thumb-preview` with `template_id: "backdrop"`) and Design. Backdrop presets pick their backdrop with `backdrop_filter` and its fallback, as thumb art presets do, and can carry thumb art overlays.
- Sending: `batch_art.send_designed_backdrop` renders the TMDb backdrop through the preset (once, or per copy when it has overlays) and sends it as a data URL to every copy, Plex included (`_send_backdrop` now takes `art_data`/`image_data`). Library groups have `autoBackdropPresetId` (artwork plan `backdrop.presetId`, shown as **Design** on the Backdrop row when the source is TMDb or MediUX with the TMDb one until then); Batch Edit (movies and TV) sends `backdrop_preset_id` next to Backdrops. No preset keeps the old behaviour (the backdrop as it is). MediUX backdrops are never redrawn; a title whose only backdrop is the server's own still gets nothing sent. The title's plan shows "TMDb, as <preset>".
- **Collection (Simposter) template** (`collection`): saved looks for Simposter-type collection posters, rendered like poster presets on the 2:3 canvas, no season settings or fallbacks. `POST /api/presets/collection-new` copies a poster or collection preset. In the poster editor a collection lists Collection presets, then Poster presets (`usePresetService().collectionMode`; the picked id sets the template), and Save As from a collection saves a collection preset. Collections stay manual only: nothing automatic was added for them.
- `GET /api/presets` leaves `backdrop` and `collection` out unless `include_thumb=1` (`NOT_POSTER_TEMPLATES`), so poster pickers don't list them; exports, the tour, onboarding's summary and the thumb art editor know both. Tests in `tests/test_backdrop_collection_presets.py`.

### Changed
- Boxset window: with **Follow boxset** ticked the Apply button reads **Apply and follow boxset** (**Apply again and follow boxset** once applied); the title count moved to its tooltip.

### Fixed
- Library pop-out (Settings → Libraries): Plex **Labels to remove** are compared with the saved lists (`savedRemoveLabels`, from SettingsView's snapshot), so a change marks the Server changes section and the pop-out Unsaved, closing asks to save, and Discard restores them (`reset-labels`). Before, only the page's section outline showed it, behind the pop-out.
- Thumb art editor: title card presets were listed as poster presets to fit to 16:9 (`EXCLUDED_TEMPLATES`).

## v1.9.160 (2026-12-21)

### Added
- Full copies of every library's artwork (`backend/full_copy.py`): posters, season posters, logos, backdrops, square art (Plex), thumb art (Jellyfin/Emby) and, optionally, episode title cards (`title_cards.episodes()`/`download()`), downloaded with each server's client four at a time, the server's own bytes kept. Each copy is a dated folder `config/backups/full-copies/<id>/` with `copy.json` and one folder per library (`manifest.json` maps each file to its server, item id, art type, season/episode). A copy is written once: a clash gets the item id added, never an overwrite (the per-library backups in `api/backup.py` replace their files on every run). Uses `backup_status`, so the corner popup shows it and only one backup or restore runs at a time.
- Setup wizard → **Your existing titles**: **Back up the artwork your servers have now** (ticked on a new install) and **Include episode title cards**, with a size estimate (`GET /api/backup/full-copy/estimate`) and free space. **Finish** starts the copy (`kind: "setup"`, shown as **Before Simposter**) before the existing-titles run; `first_run._run` waits for each group's libraries (`full_copy.pending()`/`wait_for()`) and skips a group whose libraries weren't copied because the copy stopped (`full_copy.covered()`).
- Backup / Restore → **Full backups** (`FullBackupsPanel.vue`): list, make (`POST /api/backup/full-copy/start`), delete, browse a library's titles with their poster, and restore ticked titles, a library or everything, by art type (`/api/backup/full-copies/{id}/titles|file|count|restore`). A restore uploads to the recorded item (falling back to a single title/year match in the library for top-level art), records the drift baseline, stops Overlay Refresh tracking of restored posters (and drops the Plex refresh label), and forgets the title-card-sent record of restored title cards. Tests in `tests/test_full_copy.py`.
## v1.9.159 (2026-12-21)

### Fixed
- No automatic posters from library scans while a new install's setup wizard is still open (`first_run.setup_finished()`, `onboarding_completed` is `"false"`), on Plex (`_new_for_auto_generate` in `api/library_scan.py`) and Jellyfin/Emby/Silo (`api/media_server.py`). A tester's log from a new install (on v1.9.157) showed the wizard's Plex scan finishing on the Group settings step, counting all 649 movies in one library as new, and auto-generate (turned on by the wizard) rendering them one by one, before the TMDb key step was done (194 failed with no key, 100 were sent to Plex in 20 minutes). v1.9.158 already makes a library's first scan a starting point; this adds the setup check, so nothing is made automatically before **Finish**. Radarr/Sonarr webhooks are unchanged. Tests in `tests/test_first_scan_baseline.py`.

## v1.9.158 (2026-12-21)

### Changed
- Setup wizard → Performance: **Send the saved copy (faster)** is the default for new installs (`existingContentMode` ref in `OnboardingModal.vue`, and the `AutomationSettings.existingContentMode` default in `schemas.py` is now `"resend"`). A re-run of the wizard still starts from the saved choice. Saved settings from before the field existed (automation settings saved without it) are read as `"regenerate"`, which is how auto-generate and the webhooks already treated them (`_read_settings` in `api/ui_settings.py`), so no existing install changes.

### Fixed
- **New titles only** on a new install: the Plex scan compared each title with the cache from before the scan, and on a library's first scan that cache is empty, so every title counted as new. Once the wizard had turned on auto-generate (saved on the Performance step, while the wizard's first scan is often still running), the end of that scan made a poster for every title. Now a library whose titles were all unknown before the scan is a first scan: it only records the starting point and makes no posters (`_new_for_auto_generate` in `api/library_scan.py`, movies and TV). This also covers a Plex library added later. The Jellyfin/Emby/Silo scan already skipped a library's first scan (`media_server.py`). New test `tests/test_first_scan_baseline.py`.

## v1.9.157 (2026-12-20)

### Fixed
- Setup wizard: the Radarr/Sonarr webhooks are now added while **Next** on the Group settings step waits (`syncArrWebhooks` in `OnboardingModal.vue`), instead of in the background. When one fails (most often a Simposter address Radarr/Sonarr can't reach), the step shows which and why, once; **Back** fixes the address, **Next** again carries on without trying again. The Finish page says that some webhooks weren't added and where to add them. Before, the only sign was a toast that was gone while the next step was read.
- The failure message names libraries that failed the same way together (`groupReasons` in `services/arrSync.ts`) instead of repeating the whole reason for each one, and only says a Radarr/Sonarr "keeps its older webhooks" when it has some.
- Welcome to Simposter 2 tour: the Radarr and Sonarr step is now the wizard's step (`ArrStep`). Adding the first Radarr no longer switches the step to another view that hid **+ Add Sonarr** (since v1.9.99), and each Radarr/Sonarr shows its **Libraries** checkboxes, so the Libraries step's "go Back and tick the library there" is true. After the Libraries step the tour adds or moves the webhooks the same way as the wizard (`librarySyncOptions`, now shared in `services/arrSync.ts`). **Add a webhook for each library** starts unticked when Radarr/Sonarr were already connected, so stepping through still changes nothing.
- Settings → Media Servers → Webhooks: the Simposter address starts as the one this Radarr/Sonarr's webhooks already use (as the wizard does), not the browser's address, until you type one.
- Wording: the note about an older webhook for every library reads "A, B and C each still have ... next to them"; the wizard's Radarr step explains older one-preset webhooks only when there are some.

## v1.9.156 (2026-12-20)

### Changed
- Settings → Media Servers, Radarr/Sonarr card: a **Libraries** list of checkboxes, one per library of its kind (movie libraries on a Radarr, TV libraries on a Sonarr, `arrLibraryRows` in `services/arrWebhook.ts`). Ticking a library sets its `arrInstanceId` to this one, moving it from another (each library still uses exactly one); a library on another one says "on <name>". Unticking sets `arrInstanceId` to `"none"` (`ARR_NONE`): the library uses no Radarr/Sonarr, so no webhook and no tags. Staged like the rest of the card (the section turns yellow, Save sends it), and after the save `syncLibraryWebhooks` moves or removes the webhook as before, where webhooks are in use. Existing links carry over as they are.
- The card's webhook target dropdown ("Each movie library (one webhook each)") and preset dropdown are gone. **Webhooks** lists the webhooks and, for ticked libraries with none yet, one **Add webhook** button (`POST /api/arr/{id}/webhook`). Each library's webhook uses its library's design preset; older one-preset webhooks keep their preset. The list reads itself again when a save's webhook sync finishes (`simposter-arr-webhooks-synced` event).
- Settings → Libraries → Rules: the Radarr/Sonarr is shown as text with its address and an **Edit** link that closes the window and opens that card in Media Servers (`?tab=media-servers&arr=<id>`), instead of a dropdown. Rules still use its tags.
- Setup wizard (and the v2 tour): the Radarr & Sonarr step lists each one's libraries as the same checkboxes (`ArrStep.links()`); the Group settings step shows the link as text and writes it with the rest.
- Backend: `arr_client.library_arr_id` returns "" for `"none"`, saving settings keeps `"none"` instead of filling in the first enabled one, the sync's prune pass (`prune_moved`) also removes the webhook of a library that now uses none, and the one-library add refuses such a library. Messages point to the Libraries list on the card instead of Settings → Libraries. New test `tests/test_arr_library_ticks.py`.

## v1.9.155 (2026-12-20)

### Changed
- Drift detection covers collection posters, report only. A collection poster that changed on the server (scan sees a new version of a poster it had cached, `cache_collection_poster`) goes through `poster_drift.check_after_download(..., is_collection=True)`: listed under Changed Outside Simposter, and notified when the action is notify or resend. The resend action is turned into notify for collections, poster plans and overlay-only handling are skipped, and `_rerender_and_send` never redraws a collection. Collection posters are made by hand; nothing automatic puts them back. The drift list names a collection from `collection_cache`.

### Fixed
- Setup wizard, Radarr/Sonarr step: with "Add a webhook for each library" ticked and no Simposter address (nothing typed and no existing webhook to take one from), Next stops with a message instead of moving on and adding nothing. `syncLibraryWebhooks` also reports "No Simposter address to give ..." instead of returning silently.
- Switching to per-library webhooks when one Radarr/Sonarr fails to take its new webhooks: the others still switch over (their ticked older webhooks are removed), the one that failed keeps its older ones and is named in the message. Webhooks of libraries that moved are only removed when every Radarr (or every Sonarr) took its new ones, so a moved library never ends up with none.
- Settings → Media Servers, webhooks: says why **Add webhook** is greyed out when the Simposter address is empty or doesn't start with http:// or https://.

## v1.9.154 (2026-12-20)

### Security
- `safe_get()` connects only to the addresses the SSRF check approved. The check and the connection used to look the host up separately, so a host that answered a public address to the check and a LAN address to the connection (DNS rebinding) got through; the v1.9.153 answer cache made that easy, since the check kept passing on the old answer for 120 s. `_check_ssrf()` now returns the addresses its verdict was made on, and while a `safe_get()` hop runs, a thread-local pin on `urllib3.util.connection.create_connection` sends that host's connection to them (TLS still checks the certificate against the host name). A connection to any other host inside the pin, other than the request's proxy, is refused. A non-strict fetch whose host can't be resolved is now refused instead of being left to the connection's own lookup. Behind an HTTP proxy the proxy resolves the host, so the pin doesn't apply there.
- New test `tests/test_dns_pin.py`: a DNS answer that switches from public to LAN after the check still connects to the checked public address; a cached public answer is used for the connection; an unchecked host inside a pin is refused; a real HTTP download through the pin reaches the approved address with its own Host header.

## v1.9.153 (2026-12-19)

### Performance
- SSRF check (`middleware/validation._resolve_all`): resolved addresses are kept for 120 s per hostname; failed lookups are not kept. Each image download resolved its host four times for the check (two lookups per check, checked by both `_download_image` and `safe_get`) plus once to connect. A user's log showed every TMDb download taking exactly 5.2 s or 10.2 s whatever its size: a resolver timeout hit on one or two of those lookups.

## v1.9.152 (2026-12-19)

### Performance
- Logo colour analysis (`white` logo preference) is cached per URL for the life of the process; failed downloads are not cached. Every preview, thumb art preview and logo pick used to download and measure up to six logos again (5 s for one pick in a user log).
- The analysis computes HSV saturation/value with NumPy instead of a per-pixel `colorsys` loop (same numbers, about 12x faster).

### Changed
- `[PREVIEW] Render time` adds "choosing art" and "drawing" times; `_download_image` logs downloads taking 1.5 s or more, with their size.

## v1.9.151 (2026-12-19)

### Performance
- MDBList lists past their refresh time are returned from the cache and re-fetched in the background (as the other list services already were). A preview with "on list" overlay rules waited for each one in turn, about 2 s per list (an 11.7 s preview with 5 lists). Overlay Refresh (`wait=True`) still fetches first.
- `/api/preview`: a request identical to one still rendering waits for it and gets the same result. A cancelled browser request doesn't stop its render, so bursts of the same preview ran side by side (five in 1.5 s, the last taking 30 s).
- Batch Edit (movies and TV): template, preset, title and season changes go through one 300 ms debounce, so a burst of changes sends one preview.

## v1.9.150 (2026-12-19)

### Fixed
- Changed Outside Simposter (resend): a poster synced to Jellyfin/Emby/Silo has no resend cache under its own item id, so putting it back failed with "No cached poster for <id>". It is now drawn again from the Overlay Refresh state tracked for that copy and uploaded.
- MediUX set import: each error is logged (first 5), not only the count.

### Performance
- Overlay Refresh keeps the last two renders by their inputs. Copies of one title on several servers reuse the render (and the encoded file, per Plex/non-Plex) instead of drawing it again; overlays with a "Media server" rule still render per server.

## v1.9.149 (2026-12-18)

### Changed
- Overlays page: the Poster / Title card / Thumb art overlay tabs moved out of the Your overlays header onto their own full-width row, 44 px tall, with an accent underline and count badge (they were a small segmented toggle).
- Overlays page: Scheduler and Advanced open by default, so they show as full sections like Your overlays and Your images. They can still be collapsed.
- Live Kometa files: roomier file cards, actions drawn as bordered buttons (Remove in red), and a status dot before each file's last result.

## v1.9.148 (2026-12-18)

### Fixed
- Radarr/Sonarr webhooks: the setup wizard and a Settings save no longer add library webhooks to a Radarr/Sonarr that still has an older webhook for every library (each title would have been sent twice). A note says which one and how to switch it.
- Settings: changing a library's Radarr/Sonarr only touches that library's webhook, not every library of that kind.
- Setup wizard: with "Add a webhook for each library" off, a library moved to another Radarr/Sonarr on the Group settings step still takes its existing webhook with it.
- Setup wizard: an edited Simposter address now also updates the existing Simposter webhooks; an address typed without http:// gets it added, and one that isn't an address shows an error instead of being skipped.
- Setup wizard: the address field shows the first Radarr/Sonarr's webhook address, not whichever answered last, and says when they use different ones.
- The note after a sync says what happened: added, moved, readdressed or removed.

## v1.9.147 (2026-12-18)

### Fixed
- Presets: a thumb art or title card preset's Overlays tab with no overlays of that kind yet now says so, with a link that opens Overlays on the right kind (it showed only "No overlays on this preset" and no way to add one). The Overlays tab shows how many overlays the preset has.
- Overlays page opens on poster, title card or thumb art overlays from a link (?kind=).

## v1.9.146 (2026-12-18)

### Fixed
- **Wizard older webhooks:** older ones ticked for removal are checked again after the new ones go in, so a webhook that became a library's own (after you moved that library) is kept and no library is left without one.
- **"Add a webhook for each library" off now adds nothing**, also when Radarr/Sonarr already has Simposter webhooks.
- **Simposter address:** the wizard shows the address your existing webhooks use; if you change it, every new webhook uses yours.
- **"On Import" warning** is back on the wizard's Radarr/Sonarr cards.
- **Settings moves a library's webhook:** changing a library's Radarr/Sonarr (or adding a library) and saving adds its webhook to the new one and removes it from the old one, where Simposter webhooks are in use.
- **One per library, also in the API:** a library's webhook can only be added to the Radarr/Sonarr it uses.
- **Addresses** show their path too, so two behind one reverse proxy can be told apart.

## v1.9.145 (2026-12-18)

### Changed
- **Simpler Radarr/Sonarr step in the wizard:** it now only connects them. Each one shows its address (host and port), with Test, the tag option, and a tick to remove older Simposter webhooks once the new ones are in. One tick, on by default, adds a webhook for each library after the next step, when each library has its Radarr or Sonarr; a note says how many were added. The per-instance Set up buttons, library lists and "Use for all" choice are gone.
- **One Radarr or Sonarr per library:** "Not linked" is gone. A library uses the one picked for it, else the first enabled one, and saving writes that in. Webhooks, tag rules and tag syncing all go by it, and Settings lists only that library's webhooks under its Radarr/Sonarr.
- **Addresses in lists:** the wizard's library step, Settings → Libraries and the poster setup guide show each Radarr/Sonarr as "Name (host:port)", and Settings → Media Servers shows the address next to the libraries that use it.

## v1.9.144 (2026-12-18)

### Fixed
- **Older webhooks reach Jellyfin/Emby libraries:** a webhook with no library in its address (or one for a removed library) now searches Plex first, then the Jellyfin/Emby libraries in your library groups, so a title in a Jellyfin-only library still gets its poster.
- **Older webhook held for a later download:** a title found by a library's webhook earlier no longer stops the older webhook on the next download, when every library's webhook misses.
- **No second drawing:** once the older webhook has run for a title, a library webhook that arrives late for it is skipped.
- **Wizard webhooks with a switched-off Radarr/Sonarr:** the wizard now reads the webhooks of switched-off ones too, so a library that isn't linked still gets its webhook in the next one.
- **Webhook docs:** "first Radarr" now says first enabled; the debugging section uses the per-library address with `&test=true`, and a wrong secret is listed as 401.

## v1.9.143 (2026-12-18)

### Fixed
- Setup wizard re-run: moving a library to a Radarr/Sonarr that had no webhook yet could leave the library with none. The wizard now uses the address typed on the Radarr/Sonarr step or another one's, adds every new webhook first, and removes old ones only once they're all in; if adding fails, the old ones stay and a note says so.
- A kept older webhook could draw a title twice when one library's webhook missed it while another library's found it. The older one now runs only when every library webhook that took the title missed it, and is dropped as soon as one finds it.
- A library set back to "Not linked" loses its webhook in the Radarr/Sonarr that no longer serves it.
- A webhook for a library that no longer exists (`?library_id=`) searches every library instead of blocking the title.
- Unlinked libraries go to the first enabled Radarr/Sonarr. Settings → Libraries says "Not linked" and explains that the link also picks who sends the library's webhook.
- A Simposter behind a reverse-proxy path keeps that path when the wizard reuses an existing webhook's address.
- Clearer message when a second Radarr/Sonarr has no library linked to it. WEBHOOKS.md now shows per-library addresses only.

## v1.9.142 (2026-12-18)

### Fixed
- Setup wizard: changing which Radarr/Sonarr a library uses moves its webhook on a re-run too, not only when Set up webhooks was pressed in that run. A Radarr/Sonarr left with no library loses its webhook, and a failed update shows a note instead of being dropped.
- A library that isn't linked to a Radarr/Sonarr gets its webhook from the first one only, as the wizard and Settings show it. The group step says so beside "Not linked".
- Webhooks with `?library_id=` in their address are recognised as that library's, and a webhook for a renamed or removed library counts as an older one.
- An older webhook skipped because a library's webhook got the title first now runs if that library doesn't have the title, so the title still gets a poster.
- Settings: a valid webhook is no longer offered for removal when only some libraries are checked, and adding one library's webhook lists older ones the same way as Each library.
- Settings → Automation's webhook URL maker needs a library; it no longer makes an address for every library.
- Webhook rate limit raised to 60 a minute, since each library has its own webhook.

## v1.9.141 (2026-12-18)

`pr-116-test` branch. Fixes from the third run of the new-user and dev-to-v2 wizard walkthroughs.

### Fixed
- **No double drawing with an older webhook:** an older Simposter webhook with no library, kept next to the per-library ones, no longer draws and sends a title a second time. Whichever arrives first makes the poster.
- **Unlinked libraries get a webhook:** a library not linked to any Radarr/Sonarr belongs to the first one of its kind (as the wizard shows), and to any Radarr/Sonarr nothing is linked to, also once another library is linked to it.
- **Wizard webhooks follow the library links:** after the group step, the wizard adds the webhooks for libraries now linked to a Radarr/Sonarr and removes the ones left in the first Radarr. In Settings, a webhook for a library linked to another Radarr is listed with the older ones.
- **One Radarr, two libraries:** the other library's webhook stops at once when Simposter already knows the title is in another library, and otherwise logs a quiet note instead of an error after its retries.
- **Settings → Automation's webhook address** uses the library's id, and an older `?group=<name>` address counts as that library's webhook everywhere (setup check, older list, duplicates).
- **MediUX title cards with no creators ranked** also come from the most popular set with title cards for shows whose poster is from MediUX.
- **Wizard re-run:** the group step keeps each library's Radarr/Sonarr link and says each library keeps its plan; the last page no longer waits on a scan it didn't start.
- **Set up webhooks** in the wizard no longer needs a default preset.
- **Finish page:** "2 thumb art presets", with poster presets first.
- Docs: which libraries a Radarr/Sonarr serves, older webhooks, and the URL maker.

## v1.9.140 (2026-12-18)

`pr-116-test` branch. Fixes from the second run of the new-user and dev-to-v2 wizard walkthroughs.

### Changed
- **A webhook for each library:** the setup wizard, the v2 tour and Settings → Media Servers add one Radarr/Sonarr webhook per library, named after it (e.g. "Simposter (Movies)"). There's no longer an all-libraries webhook. A Radarr serving two libraries gets one for each, and each finds the title only in its own library. Older webhooks with no library (the earlier all-libraries kind, or one with a preset) keep working and are offered for removal so a title isn't drawn twice. Settings → Automation's URL maker picks a library too.
- **Wizard's last page** lists the presets that are really in Presets now, shows the default poster preset by name, says MediUX and server-poster libraries keep their own posters, and on a re-run doesn't say a scan started.
- **Group settings step intro** on a re-run says each library keeps its plan until you change it.

### Fixed
- **Title card and thumb art ticks** in the wizard name the preset they'll use, stay off when no such preset was imported, and carry that preset into each library's plan.
- **Thumb art tick for Silo** shows when Silo sends thumb art as the backdrop.
- **MediUX title cards with no creators ranked** take the most popular set that has title cards.
- **What's new** no longer pops up right after finishing the v2 tour.
- **The v2 tour's preset import** no longer resets starter presets you edited.
- **Scheduled scan:** saving the schedule in Settings starts or stops it right away, and an empty library pick saved as "None" no longer stops it after a restart.
- Docs: per-library webhooks, TVDB optional, wizard button names, when the scan starts, and MediUX with no ranked creators.

## v1.9.139 (2026-12-18)

`pr-116-test` branch. Setup wizard and v2 tour fixes from the new-user and dev-to-v2 walkthroughs.

### Added
- **More choices on the wizard's look step:** "Also for new titles" ticks for title cards on new episodes (TV), thumb art (Jellyfin/Emby) and backdrops, all off unless ticked. They carry into each library's plan.
- **MediUX creators in the wizard:** when a library uses MediUX, the group settings step can rank up to 5 creators.
- **Silo switch on the Connect step:** "Send thumb art as the backdrop".
- **"Also in Simposter v2" on the wizard's last page:** title cards in Batch Edit, Import from MediUX, thumb art, backdrops and rules in Settings → Libraries.
- **Older webhooks:** after adding one webhook for every library, Radarr/Sonarr setup lists the older per-library or per-preset webhooks and offers to remove them.
- **Simposter 2 in What's new**, and the last version you saw is kept on the server, so What's new doesn't show again on another browser.

### Changed
- **Group settings step:** one line per library with "Walk me through it" and Edit. The guide now opens on top of the wizard.
- **TVDB is optional** in the wizard; TMDb covers shows without it.
- **First run on existing titles** uses each library's own preset, not only the default.
- **MediUX (auto pick) with no creators ranked** takes each title's most popular MediUX set instead of nothing.
- **Webhook preset:** a preset named in the webhook address now wins over the library's preset (a label or tag rule's preset still wins over both). If that preset was deleted, the library's is used.
- **v2 tour:** says plainly that it only changes what you change, and names the two scheduling changes (Timezone setting, cron weekday 0 = Sunday). Only Simposter-design libraries get starter presets ticked. Libraries use the same one-line view as the wizard.
- **Skip setup** still imports the starter presets.
- Quick start guide wording: Overlays page name, Backup under Settings → Advanced, Silo listed with the other servers, Batch Edit mentions title cards and MediUX.

### Fixed
- Re-running the wizard no longer overwrites starter presets you changed.
- The poster setup guide no longer pops up right after the wizard.
- The Plex label field for Overlay Refresh only shows when Plex is connected.
- Upgrading from v1 with the old default save path no longer changes where TV posters are saved.
- Radarr and Sonarr webhooks for the same id no longer share a cooldown.

## v1.9.138 (2026-12-18)

`pr-116-test` branch. Import from MediUX: a shorter summary, movie wording, and thumb art in Fill with.

### Added
- **Thumb art in Fill with:** Batch Edit's Import from MediUX (form and walkthrough) can fill missing thumb art with a thumb art preset or the rule's or library's choice. It's sent to Jellyfin and Emby only (and Silo when it takes thumb art as its backdrop).
- **What thumb art and backdrops are:** a short note where you pick them (Import from MediUX, a library's Artwork box and its walkthrough). Backdrop: the wide background, on every server. Thumb art: the wide tile Jellyfin and Emby show in rows; Plex has none.

### Changed
- **"What the import will do"** is now a few short lines instead of a long list.
- **Movie libraries** no longer mention title cards or season posters in Import from MediUX's walkthrough, warnings or Start over help.

## v1.9.137 (2026-12-18)

`pr-116-test` branch. Overlays on the server's own thumb art, with Overlay Refresh, and Check overlays removed from Batch Edit.

### Added
- **Overlays on the server's own thumb art (Jellyfin, Emby):** a library's Artwork box has Thumb art > From > Keep the server's > Overlays from a thumb art preset, and a label or tag rule's Other pieces has Thumb art > Keep the server's, with overlays. Simposter keeps a clean copy of each title's thumb art and always draws on it, so overlays never stack; a new image on the server becomes the new clean copy; turning it off puts the server's image back. Thumb art Simposter made and sent itself is left alone, and so are titles a rule or a hand choice leaves alone. Silo isn't supported (its thumb art is the backdrop).
- **Overlay Refresh > Thumb art:** its own Check, Refresh and Re-send buttons next to Posters and Title cards, run after them by a scheduled refresh, and counted in the refresh notification. New titles get their overlays on the next refresh.
- Saving a thumb art preset or a thumb art overlay offers to refresh the titles that use it.

### Removed
- **Batch Edit > Title cards > Check overlays:** the library's Overlay Refresh already does this. The tab now points to it.

## v1.9.136 (2026-12-18)

`pr-116-test` branch. Thumb art overlays, like poster and title card overlays, plus three changes from testing.

### Added
- **Thumb art overlays:** a Thumb art overlays tab in Overlays, with a 16:9 preview on the picked title's backdrop. A thumb art preset gets an Overlays list on the Presets page and in the thumb art designer (Extras). The overlays are drawn with each title's own values (per server copy) on all thumb art Simposter makes with the preset: the designer, the Thumb art window, Batch Edit and auto-send. In Batch Edit and the designer, a poster preset fitted to 16:9 still draws no overlays (its overlays are made for posters), and Save as new from one no longer copies them.
- **History:** with UI animations on, the rows slide in one after another when the page opens.

### Changed
- **UI animations** moved from Settings > Advanced to Settings > Performance.

### Fixed
- **Batch Edit > Title cards:** the preview showed the show's poster. It now shows the show's first episode card made with the picked preset, overlays included (nothing is sent). With Check overlays picked, it says there's nothing to preview.

Not built yet: keeping the server's own thumb art with overlays drawn on it, and Overlay Refresh for thumb art.

## v1.9.135 (2026-12-18)

`pr-116-test` branch. Thumb art and title cards now work without a TMDb API key. Before, a Jellyfin, Emby or Plex user with no TMDb key saw "Couldn't load images (error 400)" in the thumb art designer, because its backdrops and logos came only from TMDb.

### Fixed
- **Thumb art and title card designers:** when no TMDb API key is set, TMDb has no match, or TMDb has no backdrops, they use the backdrop and logo your media server already has for the title, and say so under the preview. Title card episode images still need TMDb, so title cards use the show's backdrop.
- **Thumb art window** (a title's Thumb art button): same fallback, with a clear message when neither TMDb nor the server has a backdrop.
- **Batch Edit thumb art** (send and preview) and **title card batches**: same fallback. Sending a backdrop is skipped when the only backdrop is the server's own, since it's already there.
- The designers' logo pick no longer fails with no TMDb key.
- The preview, save and title card send accept Simposter's own cached backdrop and logo paths, read from disk; outside addresses are still checked as before.

## v1.9.134 (2026-12-18)

`pr-116-test` branch. More animations and small touches across the app. All of them only play with **Settings → Advanced → UI animations** on, and none on systems set to reduce motion. Nothing works differently.

### Changed
- **Buttons** give a little under a press (Batch Edit's bar, the app's accent and outline buttons, small buttons and chips).
- **Batch Edit:**
  - The three mode cards lift under the pointer and the picked one glows; the options below rise in when you switch.
  - The bar at the bottom slides up when you pick titles, and the "selected" count pops when it changes.
  - While an import or batch runs, a light sweeps across the bar's button and the progress bar. The button now keeps the longer progress line from v1.9.133 to one line (the full line shows when you point at it), with or without animations.
  - Each title's result slides in as it finishes; the closing "Done: …" line rises in with a glow, and an error gives a small shake. A finished step's tick pops in the Import steps.
- **Unsaved changes:** the Unsaved marks pop in (Settings header, a library's card, the dots in a library's side menu), the amber edge draws down a changed section of a library's window, and Settings sections ease into their amber look.
- **Settings:** the accent bar beside the open section grows in (sideways on phones), sections fade in when you switch, the Saved line rises in with a glow, and a save error shakes.
- **Side menu:** the accent bar beside the open page grows in.
- **List view:** rows fade in a few at a time and ease their highlight.
- **Title cards** on a show's page pop in like poster cards and lift under the pointer.
- **Toasts and the Activity panel:** the success tick draws itself in toasts and on the Activity pill when a job finishes, and a toast's cross draws in.

## v1.9.133 (2026-12-18)

`pr-116-test` branch. Clearer MediUX import progress, and plainer wording for what happens when a new show or movie is added.

### Changed
- **The MediUX import says what it's doing.** The Activity panel, the pill and Batch Edit's bottom bar used to show only "Importing MediUX sets (1 title)" and "0 of 1". Now:
  - The job is called **Importing MediUX sets for 3 shows** (or movies).
  - While it runs, the line shows the title and its step, e.g. **Fallout (1 of 3): Sending 24 title cards · 6 pieces sent so far**. Steps: looking for a set (from your creators, a named creator or the most popular), using a creator's set, sending the poster and season posters, title cards, logo, backdrop, square art or thumb art, looking at your other creators' sets for missing pieces, filling pieces the set doesn't have, and filling a title that has no set.
  - When it ends: **Done: 2 shows got a set, 1 filled while waiting for a set, 1 skipped · 9 pieces sent, 2 filled with a preset**, plus how many titles had errors. Batch Edit says the skipped ones are listed below with the reason.
  - The Activity panel's line wraps to two lines instead of being cut off, and its count reads "0 of 3 done".
  - Behind it: `mediux_follow.import_set` and `apply_to_titles` report steps through a new `on_step` callback; `/api/mediux-follow/batch` adds `current`, `step`, `index`, `sent`, `filled`, `now_line` and `finish_line`. Test: `tests/test_import_progress.py`.
- **"When should new shows get their artwork?" is now "What happens when a new show is added?"** (step 6 of a library's walkthrough). It explains that when Sonarr or Radarr adds a title, its webhook tells Simposter straight away and Simposter sends the artwork picked on the earlier steps.
  - "Send posters for new shows on their own" is now **Make the poster for each new show automatically**, shown only when the poster is a Simposter design, since a MediUX or server poster is always sent for new titles. Its help says that off means new titles keep the server's poster until you make one, and that backdrops, thumb art and title cards have their own switches.
  - "Also when a library scan finds a new show" is now **Also check for new shows when a library scan runs**, for a library Sonarr or Radarr doesn't manage or as a backup if a webhook is missed.
  - The same wording in a library's Artwork settings: the poster's **Auto-send** is greyed out and ticked for MediUX and server posters, with a tooltip saying why; the scan option and the other Auto-send tooltips say "when Radarr or Sonarr adds a new title". Same in the library map, Help and the docs (`MEDIA_SERVERS.md`, `USER_GUIDE.md`).

## v1.9.132 (2026-12-18)

`pr-116-test` branch. A design pass on Batch Edit so its three tabs look alike. Looks and wording only; nothing works differently.

### Changed
- **Batch Edit's tabs share one set of styles** (`components/batch/batchTabs.css`, loaded from `main.ts`). Create posters, Import from MediUX and Title cards each had their own copy, with different gaps, tick box sizes and alignment, dropdown heights (32, 34 and a taller padded box) and main buttons. Now:
  - Boxes and their text line up the same way in every tab: 16 px tick boxes and radio buttons sitting on the first line of their text, help text under its option in the same size and colour, and the same space between options and between sections.
  - Dropdowns and text boxes are all 34 px high with the same corners, border and text size.
  - The main button of Create posters and Title cards is the app's usual accent button, full width, the same size in both; small buttons (Walk me through it, All options, Switch to Import from MediUX) all use the app's small button size.
  - Warnings are the same amber box in both tabs that have one (Title cards' note on replacing followed cards was plain orange text).
- **The page title** is **Batch Edit** for TV too (it said TV Show Batch Edit), matching the side menu.
- **Wording**: the Create posters tab reads "Make them with a preset" (was "Render with a preset"); the Title cards tab opens with "Makes or checks the episode title cards of the selected shows in one go"; its link to the other tab reads **Switch to Import from MediUX**; Settings paths use arrows like the rest of the page; your creator order is separated with dots.
- **Batch Edit's run summary** uses the theme's text colours in place of fixed light-blue and grey ones, so it matches the rest of the page.
- Removed the page's old, now unused styles for the Create tab (`.checkbox-label`, `.form-control`, `.btn-process` and the like in `BatchEditView.vue` and `TvBatchEditView.vue`).

## v1.9.131 (2026-12-18)

`pr-116-test` branch. Fixes from pj's test of v1.9.130: a library's walkthrough and unsaved changes, and a simpler Batch Edit Import from MediUX.

### Fixed
- **A library's Walk me through it opened behind the library's window** (Settings → Libraries, **Edit**). Walkthroughs now open in front of it (`GuideShell.vue`, z-index 1300 over the window's 1200), and Escape in a walkthrough closes only the walkthrough, not the window behind it (a capture listener that stops the key there).
- **Changes in a library's window didn't show as unsaved.** The page's yellow outline sat behind the window and the footer line was plain grey. Now each changed section (Linked libraries, Artwork, Rules, Server changes) is marked **Not saved yet** with an amber edge, the side menu shows a dot beside it, the footer says what changed in amber, and the group's card says **Unsaved** once the window is closed. **Done**, the Close button, Escape or a click outside asks to **Save changes**, **Keep editing** or **Discard changes** (puts the group back as it was saved). The window compares the group with its last saved copy, which the Settings page now keeps from the moment it loads (`initialLibraryGroups` was only filled after the first change, so the window had nothing to compare with). Plex labels to remove aren't part of that check yet.

### Changed
- **Batch Edit, Import from MediUX** is simpler:
  - The tab opens with three steps (pick the titles, check the choices, press Import) and **What the import will do**, the choices in plain sentences. Every option is folded under **All options**, numbered in the walkthrough's order: whose sets, pieces, when a set is missing a piece, when no set is found, fill with, titles that already have MediUX artwork, overlays. The three tick boxes for titles Simposter sent to before are now one choice (start over, give them the new set, or leave them).
  - **Walk me through it** waits until titles are picked, since it asks about them, and is also in the bar at the bottom.
  - **Import** moved to the bar at the bottom, next to the titles you picked; it was at the top and the bar's **Go to import** only scrolled there. The bar shows a one-line summary of the choices, progress while it runs, and **See results** afterwards.
  - The choices start on: your creator order only (no most popular fallback; most popular sets when no creators are ranked), every piece, gaps filled for now, titles with no set filled and watched, **The rule's or library's choice** as the fill, and **Start over with these choices** (`defaultChoices` in `services/batchGuide.ts`).
  - The walkthrough's step on gaps, and the form, now say that filling or trying your other creators can mix and match, so a show's title cards may not all look alike.
  - The walkthrough's summary and the tab's summary come from one function (`describeChoices`).

## v1.9.130 (2026-12-17)

`pr-116-test` branch. Every walkthrough and guide now looks like the rest of Simposter.

### Changed
- **Walkthroughs share one frame** (`components/common/GuideShell.vue`): the Poster setup guide now uses the same frame as the library Artwork and Batch Edit walkthroughs. The frame uses the app's own pieces: the theme's surface and border, the main **Next** and **Use these choices** buttons in the accent style of Send to Media Server, **Back** and **Cancel** in the quiet outline style, a "Step 2 of 6" line with a progress bar, choices as selectable rows (the picked one is outlined in the accent colour, like the Send to Media Server list), grouped choices in quiet cards, warnings in the app's amber, and a summary box on the last step. Escape closes it.
- **UI animations** (Settings → Advanced): with them on, a walkthrough fades in like the app's other windows, each step rises in, and the progress bar slides along. With them off, or with reduced motion set on your system, nothing moves.
- **First-run setup, What's new in Simposter 2 and Tour of the pages** used fixed dark colours, so they ignored the theme. They now take their colours from the theme (Neon, Slate, Dracula, Nord, OLED and Light), and fade in like the other windows with UI animations on. Layout and wording are unchanged.
- Batch Edit's **Walk me through it** button uses the app's outline button style.

## v1.9.129 (2026-12-17)

`pr-116-test` branch. Guided walkthroughs for a library's Artwork and for Batch Edit's Import from MediUX, in the style of the Poster setup guide.

### Added
- **Walkthrough for a library's Artwork** (Settings → Libraries, a library's **Edit**, Artwork, **Walk me through it**; `components/settings/LibraryArtGuide.vue`): one question at a time, like the Poster setup guide. Where posters come from (Simposter design, MediUX (auto pick), Keep the server's) and what each means, what MediUX titles get until a creator has a poster, overlays, season posters, title cards, backdrop and thumb art, when new titles get their artwork, filling new seasons and episodes of followed sets, and how rules and a title's own plan win over the library. It ends with what the library will do in plain sentences. **Use these choices** fills in the Artwork box; nothing is saved until **Save Changes**. It warns when MediUX (auto pick) is picked with MediUX off or no creators ranked.
- **Walkthrough for Batch Edit's Import from MediUX** (**Walk me through it** at the top of the tab; `components/batch/MediuxBatchGuide.vue`): whose sets, which pieces, what happens when a set lacks a piece (your other creators first, fill for now, or leave it), titles with no set, Fill with, titles that already follow a set (leave, replace, or start over), MediUX (auto pick) titles and overlays, then a plain summary. It starts on the form's current choices, and **Use these choices** fills in the form; nothing is sent until **Import**.

### Changed
- The artwork plan's linked choices (MediUX posters bring MediUX title cards; a title card source change) live in `services/artPlanEdit.ts`, shared by the Artwork box and its walkthrough. No change in behaviour.

## v1.9.128 (2026-12-17)

`simposter-v2` branch. Title card overlays, contributed by Xornop in pull 116 (thank you!), then reworked and tested on `pr-116-test` so they work like poster overlays: their own overlay kind, title card presets, overlays on cards Simposter designs, and Maintainerr episode collections.

### Added
- **Overlays on the server's own title cards** (`backend/title_card_overlays.py`). Title card overlays are their own kind of overlay, put in a **title card preset**, and a show gets that preset for its title cards next to its poster preset:
  - **Overlays page**: two lists, **Poster overlays** and **Title card overlays** (the `overlay_configs.shape` column, `"card"` or NULL for a poster; `shape` in the save request and share files, kept when a save leaves it out). **New poster overlay** / **New title card overlay** make one of the kind shown; the editor previews it in its own shape (`PREVIEW_W`/`PREVIEW_H` computed: 416x234 for a card, 380x570 for a poster) and its Poster test value is fixed to **Title card** (`episode`). A title card overlay is previewed on a TV show only (the picker lists TV libraries only) and on an **Episode** you pick: its own title card as the server has it, before Simposter's overlays (`GET /api/overlay-preview/episodes`, `GET /api/overlay-preview/episode-image`), with that episode's code, title and numbers in the text layers. The show's backdrop stands in when the episodes can't be listed. A **Full-card image** layer (the Full-poster image layer, named for title cards) stretches over the whole card; picking an image the shape of the whole card or poster (within 2%) for an **Image** layer turns it into one, and an Image layer that already has such an image offers **Stretch it over the whole title card** (an Image layer is drawn at its own pixel size, so a 1920x1080 frame on the 2000x1125 card stopped short of the edges). Text layers get an **Episode** group: `{episode_code}`, `{episode_title}`, `{episode}`, `{season_number}`.
  - **Presets**: a title card preset has an **Overlays** tab now, offering only title card overlays (poster presets and the poster editors offer only poster overlays). They are drawn on every title card made with the preset: the server's own cards (below) and cards Simposter designs with it. The **title card designer** has them on its **Extras** tab (**Overlays**), and its preview draws them for the picked episode (the preview sends the show's TMDb id, and `/api/preview` reads that episode's values with `title_card_overlays.design_metadata()`; it used to look the TMDb id up as a server key, so no Maintainerr data matched). Saving changed overlays offers **Refresh title cards** for the shows drawn with it (`/api/overlay-refresh/by-preset` and `/run-preset` handle `template_id` `titlecard`).
  - **Libraries**: the artwork plan's **Title cards: Keep the server's** has **Overlays: None / Overlays from <title card preset>** (group field `titleCardOverlayPresetId`, the plan's title card `overlayPresetId`). A label/tag rule's **Title cards** has **Keep the server's, with overlays** and a preset (rule piece `titlecard: {send: false, overlayPresetId}`), stacking like the rule's other pieces. The Libraries map and a show's Plan list say "Keep the server's, with overlays from <preset>" (not for Leave alone or MediUX shows, which never get them). With MediUX posters the stored choice is kept, unused, for a switch back.
  - **Designed cards** (`title_cards._send_designed`): a card made with a title card preset (Make title cards, Send to S01E05) gets the preset's overlays drawn for that episode on each server. The card as designed is kept as its clean copy with a `title_card_overlays` record of `template_id` `titlecard-design`, so Overlay Refresh redraws it from that copy with the preset's current overlays when what they show changes (an episode joining a Maintainerr collection), and puts the design back when nothing applies. A card sent from the designer with overlays the preset doesn't have saved is kept as sent (its record has no preset). Turning a library's server-card overlays off leaves designed cards alone, and the run fetches fresh Maintainerr/Seerr/list data for their presets too (`prepare_states`).
  - Drawn on each episode's own image at 16:9 (`overlay_only.render_overlay_only()` takes a canvas size now). An episode is checked like a poster of its season (the show's ids, ratings and media info), and for Maintainerr against its own collections first: Maintainerr's **episode** collections are read now too (`maintainerr_data.TYPES` has `episode`, matched by the episode's server id only, `lookup_episode()`; an older Maintainerr that refuses episodes keeps the rest), then the season's and the show's. The overlay editor's preview on an episode does the same (`/api/overlay-preview-metadata` takes `episode_key`), with the Poster rule `episode`. A card where nothing applies is left as the server has it.
  - The server's image is kept as a clean copy in `config/cache/title_card_base/`, and the overlays are always drawn on that copy. It is only downloaded again when the server's change stamp moved (Plex/Jellyfin `list_episodes()` now also return the episode's `season_key`); a new image becomes the new clean copy, the same card re-encoded is recognised by its fingerprint. One record per server and episode (table `title_card_overlays`, with the preset it was drawn with).
  - **Overlay Refresh** does the group's title cards after its posters on whole-group runs, and picked ones on their own (keys `card:{server}:{show}:{episode}`, so **Refresh these** after a check includes them). Saving a title card overlay offers to refresh the shows whose title card preset has it (`/api/overlay-refresh/by-overlay`). New episodes get their overlays a couple of minutes after a Sonarr or Tautulli webhook, and once more 15 minutes later.
  - Left alone: cards Simposter made itself (MediUX sets, and designed cards apart from their own preset's overlays; sending one drops the episode's server-card record), Leave alone and MediUX shows, and a show whose artwork plan or mode can't be read (reported as failed, not drawn; `poster_mode.effective_for_item(strict=True)`). A show whose plan no longer draws overlays (None, a rule that turns title cards off or sends Simposter's own) gets the server's own images back on the next run. Removing a media server drops its records and clean copies. A show the library no longer lists keeps the records of cards that have overlays until the server no longer lists the episode, so a show that's briefly missing or moves group never gets its overlays drawn on top of themselves; a recorded designed card that's no longer Simposter's own is drawn on from the card as designed. If Maintainerr's episode collections can't be read, the last ones are kept. Run results and notifications count title card failures even when no card was checked.
- **Title cards From MediUX with any poster choice** (`mediux_first.refresh_cards()`, group `titleCardSource`): the library's Artwork, Title cards, From now always offers MediUX, with Overlays and Until then. With a Simposter design poster and Auto-send on, a new show or episode gets the best-ranked creator's card, and the daily MediUX check brings in a better-ranked creator's card. Shows whose rule picks its own title cards are left alone.
- **Rules: From MediUX for backdrop, thumb art and title cards** (`piece_plan` pieces `source: "mediux"`, `mediux_first.refresh_backdrop()` / `refresh_thumb()` / `refresh_cards()`): a label or tag rule's Other pieces can take each From MediUX, whatever the title's poster plan. The piece comes from the best-ranked creator's set, is followed and upgraded by the daily check; while no ranked set has it (or that episode's card), the title gets the library's choice. MediUX thumb art goes to Jellyfin and Emby only. Title cards From MediUX pick their overlays (the library's MediUX card overlays, none, or a title card preset's). Stacking as before: Don't send wins, then the higher rule.
- **Overlays on MediUX title cards** (`title_card_overlays.mediux_card_preset()`): a show that gets its title cards from MediUX can have a title card preset's overlays drawn on the creator's cards, apart from the poster's overlays, so MediUX posters with Simposter overlays and MediUX title cards with Simposter overlays are two separate choices.
  - **Title window**: the MediUX import bar's **Overlays** is now **Poster overlays**, and next to **Title cards** a **Card overlays: none / Card overlays from <title card preset>** choice (title card presets with overlays only; `server_cards` returns `card_overlay_preset_id` and `card_overlay_presets`). It starts on the show's own choice. `POST /api/title-cards/import` takes `card_overlay_preset_id` (`""` none, left out: the show's own choice; a preset with no overlays is refused). A pick that differs from the rule or library is kept for the show (table `title_card_mediux_overlay`); picking the same as the rule or library drops it, so later changes there reach the show.
  - **Libraries**: the artwork plan's **Title cards: From MediUX** has **Overlays: None / Overlays from <title card preset>** (group field `mediuxCardOverlayPresetId`, the plan's title card `mediuxOverlayPresetId`; used only while the library's posters come from MediUX).
  - **Rules**: a label/tag rule with **MediUX** or **MediUX + overlays** has **Title card overlays: the library's / from <title card preset>** (rule field `cardOverlayPresetId`, TV only). A **MediUX + overlays** rule also has **Poster overlays: the library's / from <poster preset>** (rule fields `overlayTemplateId`, `overlayPresetId`), which comes after a title's own pick and before the library's MediUX overlay preset (`mediux_first.overlay_preset`, source `rule`).
  - Order for a show's MediUX cards: the title window's pick, then a matching MediUX rule's, then the library's. A preset with no overlays counts as none.
  - The creator's card is kept as the clean copy (a `titlecard-design` record, origin still `set`, so it stays followed), and Overlay Refresh redraws it when the overlays' values change or the show's preset changes, and puts the creator's card back when overlays are turned off. New cards from a followed set get them as they arrive. A creator's card sent before overlays were picked gets them on the next run, when the server still has that card (a card changed outside Simposter is left alone). Leave alone shows keep these cards current too. The show's Plan list says "From your MediUX creators, with overlays: <preset>".
- **Library List view** (Movies and TV Shows, **View: Posters / List**; `backend/library_list.py`, `POST /api/library-list`, `components/common/LibraryList.vue`): one row per title from Simposter's own records, read only. Poster: where it came from (a followed MediUX set, MediUX first with the creator, MediUX first's design fallback, a Simposter design sent automatically, sent by hand from `poster_history` sources `manual`/`batch`, or the server's own) and the overlay preset drawn on it (`overlay_state`). Poster plan with the rule number (or set by hand, or library default); a poster that follows a MediUX set shows "Follows the MediUX set" with the stored plan as what applies if the follow stops (the import stores Keep server poster), every rule matched (`poster_rule_hits`), shown as its number with Plex label / Radarr or Sonarr tag and the value, and what follows a MediUX set (whole set, posters only, title cards only, with creators). TV: the title cards' source (followed set, From MediUX, a title card preset, made in Simposter, the server's), episodes with a card sent (`title_card_sent`, each episode counted once across servers) and with overlays (`title_card_overlays`), and the card overlay presets. Four columns (three for movies), each with the source as a colour-coded chip and the details in small text under it, a small poster thumbnail from the page's poster cache (no extra requests), zebra rows, a sticky header and a colour key. Sortable columns, filters in the toolbar's Mode menu, renamed Filter in List view, beside the poster plans (MediUX + overlays, server poster + overlays, sent by hand, following, title cards from MediUX, no title cards sent, and more), 200 rows at a time; the page's Label/Mode/search filters still apply. The choice of view is remembered.
- **Refresh button on each title card** (title window, Title cards): a small button in a card's corner (on hover) brings in the newest card where Simposter can (`POST /api/title-cards/refresh`, `title_cards.refresh_one()`). A card followed from a MediUX set: MediUX is read now and the creator's newest card is sent (with the show's card overlays) when it changed or the server's card was changed outside Simposter. A card made with a title card preset: made again with that preset and the episode's newest TMDb picture and name. The server's own card: read from the server again and, when the show draws overlays on its server cards, those are checked and drawn; Simposter can't fetch a newer image into the server for it.
- **Batch Edit: Title cards** (TV libraries, third mode next to Create posters and Import from MediUX; `components/batch/TitleCardBatch.vue`): for the selected shows, **Make them with a title card preset** (`POST /api/title-cards/batch` action `design`, one `title_cards.start_design()` per show in the title card queue, source `batch`; the preset's overlays are drawn as for Make title cards) with **Leave cards that follow a MediUX set alone** (`render_cards(skip_followed=True)`, counted in `followed`; unticked, those cards are replaced and stop following), or **Check overlays on the server's own title cards** (action `overlays`, `title_card_overlays.run_for_shows()` in the background, status at `GET /api/title-cards/batch`; refused when no library or rule draws title card overlays). `GET /api/title-cards/batch-presets` lists title card presets and whether each has overlays. Import from MediUX's batch has **Title card overlays** (each show's own choice, none, or a title card preset; `card_overlay_preset_id` on `POST /api/mediux-follow/batch`, passed through `apply_to_titles()` and `import_set()` to `import_cards(card_overlays=...)`).
- **Batch Edit: Fill gaps with** (Import from MediUX; `backend/mediux_gaps.py`, `fill_gaps` on `POST /api/mediux-follow/batch`, passed through `apply_to_titles()` to `import_set(fill_gaps=...)`): what a set's gaps get now, per ticked piece. Poster (`server`, `library`, `preset:<template>:<preset>`): the show poster when the set has none and every season on the servers it has no poster for, drawn through the webhook render's inner step (source `mediux_follow`, so no follow stops and no backdrop or thumb art rides along); `library` uses `design_preset.mediux_fallback()` and, for seasons, `piece_plan.season_for_key()`. Backdrop (`server`, `library`, `tmdb`): `batch_art.send_extras()`; `library` follows the library's automatic backdrop setting and the rule. Title cards (`server`, `library`, `preset:<id>`): episodes the set has no card for, through `set_fallbacks.make_cards()`. Gaps that follow another set are left alone. Filled and kept gaps are marked in `mediux_fallbacks`, and Batch Edit now always waits for pieces a set lacks (`wait_missing`), so the creator's piece replaces the filler: `_pending_seasons()` now takes marked gaps, the show poster (`-1`) included, and shows whose set had no show poster (season rows only, with marks); the notification says *just added to the set by* the creator. Each batch result lists `filled`, `waiting`, `kept`, `skipped` and `errors` (errors no longer hide the skipped pieces), shown per title with errors in red. Tests: `tests/test_mediux_gaps.py`.
- **Batch Edit: fill titles with no set yet** (Import from MediUX; `backend/mediux_noset.py`, `fill_found` / `fill_no_set` on `POST /api/mediux-follow/batch`, two tick boxes that can both be on): with `fill_no_set`, a title no set fits from the chosen source gets the Fill gaps choice for every ticked piece (`mediux_gaps.fill()` with an empty set) and a row in the new `mediux_follow_noset` table. The follow check (`_run_check_locked`, after the follow check, skipped when MediUX is down) looks again for each, oldest look first (100 a day, all in the weekly full check, one a second) with the same source (`pick_ranked` / `pick_set`), imports the first set found with `wait_missing` and the gaps kept marked, notifies, and drops the row. A row also goes when `import_set()` sends a piece for the title or its poster is sent by hand (`on_history`). MediUX first titles are left to MediUX first. With **Skip titles that already follow a MediUX set**, waiting titles are skipped. Results and the batch summary count these titles (`no_set`). The scheduler keeps the follow jobs while any title waits. Tests: `tests/test_mediux_noset.py`.

- **Batch Edit: Replace pieces from creators not in your ranking** (Import from MediUX, `replace_unranked` on `POST /api/mediux-follow/batch`, `mediux_gaps.replaceable()`): with Your creator order, a fill ticked and the most popular fallback off. A gap that follows a creator not in the ranking (say what a most popular set pick left behind) stops following it (`status_reason` "Replaced: creator not in your ranking") and gets the Fill with choice, then waits for a ranked creator like the other fillers; replaced title cards are made even though Simposter carded the episode before (`set_fallbacks.make_cards(replacing=...)`). With Skip them on, a title that only follows such creators isn't skipped. Kept: ranked creators' pieces, the set just imported, title cards picked by hand. Each result lists what was **Replaced**. The API refuses it with another source, with no fill, or with the most popular fallback on.
- **Batch Edit: fill new seasons and episodes the same way** (`mediux_gaps.fill_new()`, new `mediux_fill_choices` table): Import from MediUX keeps each show's Fill with choice for posters and title cards (`apply_to_titles()` → `mediux_gaps.remember()`; Keep the server's isn't kept, a run with no fill forgets it). Right after a Sonarr webhook or a library scan, in `title_cards.send_new_episodes()` before `set_fallbacks.run_followed()`, a season or episode the followed set has nothing for, or any new one of a show with no set yet, gets that choice (`mediux_gaps.fill(new_only=True)`: gaps not filled or marked before). A show still waiting for a set with something new is first checked on MediUX right then (`mediux_noset.look()`, `fetch_sets_now`), not only at the daily check; a set found is imported and its new gaps get the kept choice (`import_set(fill_new_only=True)`; the daily check does the same). A show that no longer follows a set or waits for one drops its choice. `title_cards._has_followed()` counts these shows so the webhook and scan checks run. Tests: `tests/test_mediux_fill_new.py`.
- **Followed sets switch to a higher-ranked creator** (Settings → Sources, Preferred MediUX creators; `mediux.switchToRanked` and `mediux.switchHandPicked`; new `backend/mediux_upgrade.py` and `mediux_follow_picks` table): after the daily follow check (`_run_check_locked`, after the no-set check), followed titles are looked at (100 a day, oldest look first, all in the weekly full check, MediUX's 24 h set cache), and when `pick_ranked(..., fallback_popular=False)` finds a set by a creator ranked above the one the title mostly follows (unranked counts as below every ranked creator), that set is imported with the title's followed and waited-for pieces (`wait_missing`, the kept Batch Edit fill if any) and a notification says who it switched from. Kept: pieces stopped by hand (`import_set(skip_seasons=..., skip_cards=...)`; a poster whose seasons are all kept is "Left as it is" and not waited for), title cards picked by hand, and sets imported in the title window (`POST /api/mediux-follow/import` marks them; Batch Edit and the no-set watch clear the mark) unless `switchHandPicked`. Pieces the creator removed and gaps the replace option freed may take the new set's. MediUX first titles are skipped. Tests: `tests/test_mediux_upgrade.py`.
- **Batch Edit: Start over with these choices** (Import from MediUX, under **What Simposter sent before**; `reset` on `POST /api/mediux-follow/batch`, `mediux_gaps.resettable()`): needs a fill ticked. Each title gets its set and the Fill with choices as if nothing was sent before: gaps that follow any other set stop following it (`status_reason` "Replaced: Batch Edit started over", which the higher-ranked switch doesn't count as stopped by hand), and title cards Simposter made or sent before (earlier fillers, cards from another preset) are made again with this run's preset (`set_fallbacks.make_cards(replacing=...)` now also skips the "made before" check). The fillers wait for the creator as usual. Title cards picked by hand in the title window are kept, including where the new set has a card (`import_set(reset=True)` leaves them out). Skip them and Replace pieces from creators not in your ranking are greyed while it's on. Each result lists what **Started over** replaced. Made for resending a new title card preset to many shows as placeholders until MediUX has their cards.

- **Batch Edit, Import from MediUX: Fill gaps from your other creators first** (`fill_others` on `POST /api/mediux-follow/batch`, Your creator order only; `mediux_follow.other_ranked()`, `_from_others()`): a piece the picked set lacks (show poster, season posters, backdrop and other art, title cards) comes from the next ranked creator's set that has it, each followed to the set it came from, before any fill; only what none of them has gets the Fill with choice. Gaps that follow another set (unless freed by Start over or the replace option) and pieces stopped by hand are left alone. Each result lists what came **From your other creators**. New seasons and episodes later still get the main set's fill.
- **Batch Edit, Import from MediUX: Include titles on MediUX (auto pick)** (`include_auto_pick`, off by default): titles whose poster plan is MediUX (auto pick), by hand, a rule or the library, are skipped with "Uses MediUX (auto pick); left as is", since auto pick already takes each piece from the best-ranked creator. Boxset titles aren't affected.
- **Poster plan: other followed pieces** (`poster_plan.other_follows()`, `set_pieces` on the plan): when the show poster follows no set but other pieces do (the set had no show poster), the Poster plan card says which creator's set the title follows for which pieces, and that the poster gets the plan shown. Batch Edit's poster plan summary counts selected titles whose poster follows a set.
### Changed
- **One name for MediUX's best-creator plan: MediUX (auto pick)** (was MediUX, MediUX first and MediUX (best creator) in different places): poster plan choices, library artwork, help, tour, notifications, History and Activity. The artwork plan explains auto pick against following one creator's set, and Batch Edit's import says how the two differ.
- **Pieces you stopped or replaced by hand are kept** (`mediux_gaps.HAND_REASONS`, `stopped_by_hand()`; `import_set(keep_stopped=True)` from Batch Edit): a season poster, art piece or title card that stopped following because you stopped it, changed it, or made a title card over it is no longer re-sent from the set or filled by Batch Edit; results say "kept (you stopped or replaced it by hand)". **Start over with these choices** still replaces them.
- **Sets from Batch Edit's One creator count as picked by hand** for **Switch followed sets to a higher-ranked creator** (`mark_picked(by_hand=True)`), like a set imported in the title window. The sub-option is now **Sets I picked myself too**, and Batch Edit warns under One creator when the switch would move them.
- **Clearer wording**: the library's **Fill gaps in followed MediUX sets** shows its help on screen (it was a hover tip); label/tag rule choices read **Send it (the library's source)** for the backdrop and **Make it / Make them with a preset** for thumb art and title cards; the MediUX plan's help says a title gets the rule's or library's Until then choice while no ranked creator has a piece. Batch Edit's Title cards mode says a card made for an episode a followed set lacks is a placeholder until the creator adds theirs.
- **Batch Edit layout**: Import from MediUX reads top to bottom in boxes: Whose sets, Pieces, Gaps and titles with no set (the two tick boxes, then Fill with per piece, greyed while neither is ticked), What Simposter sent before (Skip titles that already follow a set, Replace pieces from creators not in your ranking, Start over with these choices, with why each is greyed when it can't be used), Overlays (only when Poster or Title cards is ticked), then Import. Shorter help text. Create posters uses the same boxes: Preset, Send to (servers and Save to disk), What to make (Show poster and Season posters for TV, Logos, Backdrops, Thumb art), Plex labels to remove, Titles with another poster plan; its button reads **Make posters for N titles**.
- **Overlay Refresh page** (each library's Tools): a TV library that draws overlays on its title cards has **Posters** and **Title cards** parts, each with its own Check for changes, Refresh and Re-send all (`/api/overlay-refresh/run` takes `scope`: `all`, `posters` or `cards`), results listed apart, and **Refresh both now**. The last-refresh line counts each. A scheduled run still does both.
- **Refresh offer after saving an overlay or preset**: says in plain words what uses it, e.g. "The Walking Dead: Dead City uses this overlay on its title cards, through the title card preset "Leaving soon"." Libraries show their name, never the group's internal id (any refresh offer or result), and counts read "1 poster", "3 shows".
- **Overlay editor: Enlarge** (button on the preview's corner) pops the preview out over the page, as big as the window allows, with the rest dimmed. Layers can still be dragged there; Esc or a click outside closes it. With UI animations on it zooms in.

### Fixed
- **Batch Edit, Import from MediUX**: titles where a set was found didn't list what was Filled or Left as is (`import_set()` didn't return them); they do now.
- **Thumb art and title cards ignored the preset's logo choice** (`batch_art.pick_logo_url()`): Batch Edit's and auto-send's thumb art (and its preview) and title cards made with a preset always took TMDb's first logo. They now pick the logo like posters: the preset's **Logo style** (`logo_preference`, else `logo_mode`, so White logos picks the brightest low-color one), the **White logo fallback** setting (next logo, or none) and the language preference; **No logo** draws none. The Thumb Art editor and the thumb art / title card designer start on that logo too (`POST /api/logo-pick`) and pick again when the logo style changes.
- **Overlays page**: an overlay's ⋯ menu opened behind the next section with UI animations on (the hovered card's lift made the menu stack under it).
- **Overlay editor**: the Kometa blur preview blurs to the edges now. The canvas blur faded to see-through at the sides, so the sharp image showed round them; the preview pads with the edge pixels first, like the backend's blur.

## v1.9.127 (2026-12-17)

`simposter-v2` branch (cloud agent).

### Changed
- **Code housekeeping, no change in behaviour.** The largest backend and frontend files are split into smaller ones. `backend/api/batch.py` -> `batch_shared.py`, `batch_render.py`, `batch_tv.py`, `batch_movie.py`; `backend/api/webhooks.py` -> `webhook_helpers.py`, `webhook_lookup.py`, `webhook_sync.py`; `backend/api/movies.py` -> `asset_cache.py`, `library_scan.py`, `local_assets.py` (their routes are included last, so the route list is unchanged). The old modules re-export every moved name. History page drift tab and retry queue logic moved to `useHistoryDrift` and `useRetryQueue`; the movie and TV Batch Edit pages share their list, filter, paging and cache code through `useBatchList` and `useLibrarySessionCache`. ARCHITECTURE.md and WORKFLOW.md point to the new files. Files changed by the title card overlays work (pull 116) were left alone.

## v1.9.126 (2026-12-17)

`simposter-v2` branch (cloud agent).

### Security
- **Vite 8.3.5 -> 8.3.7** (GitHub advisory GHSA-p4f5-76q4-ffq7, CVE-2026-140097): the Vite dev server could run code sent to it when exposed to the network with `--host` or `server.host`. Only `npm run dev` was affected; the Docker image only uses Vite to build the frontend, so it was not. Lockfile now has rolldown 1.2.19. No app changes.

## v1.9.125 (2026-12-17)

`simposter-v2` branch (cloud agent).

### Changed
Docs only; no app changes.
- **Guides match the app as it is now.** README, User Guide, Getting Started, Collections & Posters, Overlays, Media Servers, Poster API and Webhooks: poster plans (Simposter design, Server poster + overlays, Keep server poster, MediUX) and how rules stack replace the old poster mode wording; Collection type (Kometa or Simposter); Presets Import and Export; Follow again; Plex label to add; Radarr/Sonarr Add webhook and Tag the titles Simposter manages; Settings pages as they are now; the setup wizard's Your existing titles step.
- **Env vars documented:** ALLOWED_ORIGINS, WEBHOOK_SECRET, MDBLIST_API_KEY and PLEX_MOVIE_LIBRARY_NAMES.
- **Tidied:** a repeated Presets line and collections paragraph removed, and a dead link fixed.

## v1.9.124 (2026-12-16)

`simposter-v2` branch (cloud agent).

### Changed
Presets and Overlays pages cleaned up. Wording and layout only; no API or stored data changes.
- **Presets: one card shape per template.** Poster, Thumb art, Title card and Collection (Kometa) always show, empty ones included, each with its preset count, a line saying what that image is, and a **New preset** button that opens the create form (primary when the group is empty). Thumb art and title card keep their create forms (moved inside the button); poster and Kometa get "copy a preset you have" plus a pointer to Save As in their editors.
- **Presets: jump bar** under the header with each template and its count; a click scrolls to the group (smooth with animations on) and highlights its heading.
- **Presets: Import and Export in the page header.** The Import presets box at the bottom of the page is now a window from the Import button (same paste box, Open file, and Import Simposter defaults).
- **Presets: Edit shows the preset in the preview** (poster, thumb art, collection), and the previewed preset is tagged "In preview".
- **Presets: preview picker.** "Preview on" (a random movie / show / season / Pick a movie…) and an **Another** button replace the four buttons; changing either renders the preset in the preview again on the new title.
- **Presets: fallback chips in words** and only when they can happen: "No textless poster: skip", "No logo: other preset", thumb art "No backdrop: skip". "Season config" chip is now "Own season look".
- **Overlays: Your overlays and Your images are full width**, one above the other (they were side by side at half width, which squeezed the overlay buttons). Overlays are a grid; each shows "N layers · uses X of your images", an Edit button and a ⋯ menu (Share as a file, Delete…). Import is one menu (Simposter overlay, Kometa overlay files).
- **Overlays: Your images** remembers whether it's open, shows "8 images, 7 in use", and each tile shows which overlays use it ("In 2 overlays", or "Not used" with a dashed border), a checkerboard behind transparent images and a visible Delete… button. Deleting an image in use lists the overlays first. Upload takes several files at once, and files can be dragged onto the box. Pickers say "Pick an image..." (was "Select asset...").
- **Boxsets:** the apply button says "Apply to 1 movie and follow boxset" when Follow boxset is ticked.

### Added
More effects under Settings → Advanced → UI animations (off with the setting off and for systems set to reduce motion): small menus grow from their button, an opened preset / New preset form / the Your images grid rise into place, image tiles pop in and shrink away with the rest sliding over, image tiles and overlay rows lift under the pointer, the Your images box breathes while files are dragged over it, jump bar chips ease, the "In preview" tag pops, and the Presets preview fades in on each new render.

## v1.9.123 (2026-12-16)

`simposter-v2` branch (cloud agent).

### Changed
One naming rule across the UI: a **template** is a kind of image (Poster, Thumb art, Title card, Collection) and a **preset** is a saved look for one template. Wording only: stored data, settings keys, API paths, webhook URLs and export files are unchanged.
- **Template Manager is now "Presets"** (sidebar, page title, Quick start guide, every "Edit it in ..." message, docs). The page's groups are headed by the template name (`templateLabel`) with a preset count. `/presets` is a new alias of `/templates`, so old links work.
- **Collections have a type.** `kometa` shows as **Collection (Kometa)** (was "Collection art") in Presets, export, History, the v2 tour and onboarding. The collection picker is "Collection type: Simposter / Kometa" (was "Choose your creator: Simposter Creator / Kometa Creator"); Simposter-type collections use poster presets. Kometa editor kicker: "Collection · Kometa".
- `/api/templates/list` names: Poster (was Uniform Logo), Collection (Kometa) (was Kometa Style); group label Posters (was Basic). Ids unchanged.
- History's fallback line shows the fallback preset's name (or the template name) instead of raw ids like `uniformlogo/stock-poster`; filter option "All templates".
- Wording where "template" meant a preset: thumb art tooltip in Batch Edit, preview hint ("uses the poster defaults"), batch error ("select movies and a preset"), Retry Queue button tooltips, Poster plan "Simposter design" tooltip, Image and logo defaults help, Notifications MediUX descriptions, Performance overlay cache help, MediUX First Discord/Apprise summary ("Made with your preset", "N with your preset") and its "no preset to fall back to" error.
- Other meanings renamed so "template" isn't overloaded: Poster API and onboarding "URL templates" → **URL formats**; text overlay hint "template variables" → **placeholders**; Kometa import "Template file" → **Kometa template file** (Kometa's own term).
- README tagline "Preset-based poster generation"; User Guide section renamed **Presets** with the rule; Collections & Posters guide lists the templates (Poster, Thumb art, Title card, Collection) and notes backdrops have no presets.

## v1.9.122 (2026-12-16)

`simposter-v2` branch (cloud agent).

### Changed
- **Try a title** shows what the Library default gives a piece no rule sets, e.g. "Library default (Server's + overlays)", using the library map's own Library default row (6ec8b26, pushed without its own version).

### Added
More effects under Settings → Advanced → UI animations. All are off with the setting off (the default) and for systems set to reduce motion, short (0.2 to 1 s), and mostly transform/opacity.
- **A poster that was just replaced glows** once in the accent colour on its card (Movies and TV Shows), when the card's poster changes after a send, resend or refresh. Loading a poster for the first time doesn't count.
- **The poster plan badge pops** on a card when it changes (for example when a title starts following a MediUX set).
- **Resend tick draws itself** on a poster card when a resend goes through.
- **Editor previews fade in** when a new render arrives (movie, TV, Kometa creator, thumb art, title card, square art), so you can see the preview really changed.
- **Activity tray:** jobs slide into the list and out of it, the rest close up, a job's row lights up when it finishes, and the pill pulses once when a job finishes (red if it failed).
- **Messages (toasts)** slide out when they go and the others close up; a thin bar along the bottom shows how long each will stay. `useNotification` now keeps each message's duration.
- **Placeholder posters while a library loads** on Movies and TV Shows, with a soft shimmer (new `components/common/LoadingTiles.vue`).
- **Try a title** (poster plan rules): a row lights up when ticking a label or tag changes what that piece gets or which rule decides it.
- New `v-flash` directive (`frontend/src/directives/flash.ts`) for one-shot change highlights; it adds nothing with animations off. The Settings help text lists what the setting now covers.

## v1.9.121 (2026-12-16)

`simposter-v2` branch (cloud agent).

### Changed
- **Label and tag rules stack, piece by piece.** A title that matches several poster plan rules (Plex labels and Radarr/Sonarr tags alike) now gets each piece (poster, season posters, backdrop, thumb art, title cards) decided on its own, only by the matching rules that set it. A piece a rule leaves on "Same as library" is not its say. When two matching rules set a piece differently, the hands-off choice wins ("Keep the server's" season posters, "Don't send"), the same idea as "Keep server poster" winning the poster plan; a tie goes to the higher rule. A piece no rule sets follows the Library default. So Aura-style labels can be one rule per piece Aura handles, e.g. Aura-poster keeps the server poster, Aura-titlecard sets Title cards to "Don't send", and a show with both gets both. Before, one rule won the whole title and the other rules' pieces were ignored. The poster plan itself is still picked as before (strongest rule; label beats tag on a tie). A title that matches one rule gets exactly what it got before. Webhooks, auto-generate, MediUX first, drift checks and overlay refresh all read the stacked plan through `piece_plan._rule_for_key`.
- Which rules each title matched is stored in a new `poster_rule_hits` table, written with the poster plan rules (`poster_mode.evaluate_group` / `evaluate_item`); tag matches are kept while Radarr/Sonarr can't be read. A title not checked since this version uses the single winning rule as before until its library's rules are next applied.

### Added
- **"Same as library" poster plan for a rule** (`mode: "library"`): the rule matches titles and sets only its other pieces, and never decides the poster.
- **Rules screen shows how rules combine:** a numbered "How rules work together" list, a number on each rule (higher wins a tie), a row of chips under each rule that lights up the pieces it sets and dims the ones it leaves to the library (click one to open Other pieces), and a "Try a title" box: tick the labels or tags a title has and see which rule decides each piece.
- **Plan list in the title window's Poster plan card:** each piece, what it gets, and which rule (or the Library default, or a choice made by hand) decided it, with the rules the title matched. New `piece_plan.title_pieces()`, returned as `pieces_plan` by `GET /api/poster-plan`. It also says when a server-poster show gets no library title cards ("The library's title cards go with a Simposter design poster. A rule can set Title cards to Send them.").

## v1.9.120 (2026-12-16)

`simposter-v2` branch (cloud agent).

### Added
- **Follow again.** A season poster you stopped following shows a "Follow again" button in the title window's Season posters list. It sends that one season's poster from the set it followed (to every copy of the show) and follows it again; the other seasons and pieces are left alone, and the title's poster mode stays as it is. A poster, logo, backdrop, square art or thumb you stopped following, or changed by hand, gets a "Follow <creator> again" link under its tile that does the same for that piece. New `mediux_follow.refollow()` and `POST /api/mediux-follow/refollow`.
- **Title cards say where they came from.** In the title window's Title cards section, a card followed from a MediUX set has a "Set followed" badge on the image, and its line reads "Following <creator>" (hover for the set number). Cards made with a title card preset or the designer read "Made in Simposter", or "Made in Simposter · pending set upgrade" when the show follows a creator's title cards and that creator's set has no card for the episode yet (the new-episode check sends and follows theirs once they add it; not when MediUX first manages the show or the episode's followed card was replaced on purpose), a set card you stopped following reads "<creator>'s, not followed", and the rest read "Server's own". Simposter now records whether each card it sends came from a set or was made here (`title_card_sent.origin`); cards sent before this version count as made here when no set follows them. New `title_cards.card_source()`.

## v1.9.119 (2026-12-16)

`simposter-v2` branch (cloud agent). Also lists the fixes pushed earlier today under v1.9.118 (b9ca0a9 to cc4fe88), which had no changelog entry of their own.

### Changed
- **Notifications name each item's library.** MediUX First, MediUX Following, MediUX boxset, Art Changed Outside Simposter and the Auto-Generate summary list their items under a bold library heading in Discord (one heading per library, so a run that touches Movies and TV Shows shows both), and as "Movies:" lines in plain Apprise. The name is the library group's name (as in History and backups), else the Plex library's name. The Auto-Generate summary drops its single "Library" field, since each title now sits under its own library. Title card notifications get a "Library" field. Lists are cut at whole lines to fit Discord's 1024-character field limit. New `backend/notify_lines.py` (`Line`, a `str` that carries its library, and `library_name()`).
- **MediUX creators show their rank:** "backdrop from Koltom (#3)", where the number is the creator's place in Settings → Sources → creator ranking. A creator who isn't ranked shows the name alone. Used in MediUX First, MediUX Following ("updated in the set by Koltom (#3)", was "in Koltom's set"), set fallbacks and title card notifications. New `mediux_ranking.creator_label()`.

### Security (b9ca0a9, 2aa4e81, 8ff7b04, 594ce66)
- Backups and cleanup trash refuse ids that leave their folders (path traversal).
- New origin guard refuses writes a browser marks as coming from another website; CORS allows localhost and the new `ALLOWED_ORIGINS` env var only. Local dev origins (127.0.0.1, [::1]) are let through. Database downloads are sent with `Cache-Control: no-store`.
- The unused `/plex/upload-season-poster` endpoint (it fetched any URL) is gone. SSRF checks resolve every IPv4/IPv6 address and block metadata addresses.
- Preset ids are unique across templates (`/presets/save` returns 409 on a clash).
- Discord and Apprise URLs are masked like other secrets, left out of a database download without secrets, and a failed test no longer shows or logs the webhook token.
- The rate limiter reads X-Forwarded-For only from trusted proxies.

### Fixed (f61b8a9, 78a03f0, 594ce66, 8ff7b04, 2aa4e81, 9063020)
- Failed sends and saves are no longer shown as successful (editors, Save to disk, Settings). A poster one server refused names that server and its reason.
- Scheduler: scheduling the library scan no longer wipes the cleanup schedule; schedules follow Settings → General → Timezone ("UTC", the default, keeps the container's zone); cron weekdays count from Sunday ("0 3 * * 0" ran on Mondays).
- Cleanup no longer flags cached TV show, collection or season posters as orphans, and refuses a history of 0 days or less.
- Batch Stop no longer cancels webhook and auto-generate items running at the same time, and stops overlay-only items.
- A full Settings save no longer erases the log settings, an older open page no longer puts back an older preferred server or collection matches.
- Webhook season posters follow the library's season choice for overlay-only shows.
- Editors: switching season no longer shows the old season's images; an older render can't overwrite a newer preview.
- MediUX follow runs one check at a time; retry rows at the attempt cap are removed; MediUX switched off says so instead of "can't be read"; Settings → Sources has a MediUX "Check now" button.
- Backups: a re-run keeps its manifest; Plex and Jellyfin/Emby/Silo libraries in one group get separate folders; art a server has no slot for is skipped, not failed.
- Saving: an unknown library gets "Unknown library" instead of its id, and "Dig (2026) (2026)" becomes "Dig (2026)". The status badge says Emby for Emby.
- Radarr/Sonarr webhook add (f666138, cc4fe88): uses the `WEBHOOK_SECRET` env var too, logs Radarr/Sonarr's own reason, keeps the message until closed, waits up to 120 s for Radarr's save, and when Radarr's test call can't reach Simposter, says so and names the address to check.
- Logs page: "Today" is centered with the search box. Plain error messages instead of raw exception text in 31 API errors.

### CI (745c30d)
- CI runs every `tests/test_*.py`, a real `vue-tsc --build` type-check, and `scripts/check_version.py`.

## v1.9.118 (2026-12-16)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.118).

### Changed
- **Exported presets:** thumb art, title card and collection art presets no longer carry season settings. None of them use seasons; the settings were leftovers from the poster preset they were started from.
- **Simposter defaults** (simposter-assets, no update needed): **Import Simposter defaults** now also brings two thumb art presets (simposter-thumb, stock-thumb) and three title card presets (stock-titlecard, simposter-titlecard, simposter-logotitlecard). Versions before v1.9.102 skip them.

### Docs
- Install and update commands use `docker compose` (Compose v2) instead of the old `docker-compose`, and the shipped `docker-compose.yml` drops the obsolete top-level `version:` key (README, Getting Started, Architecture). Thanks to vocalvisions_ for the fix.

## v1.9.117 (2026-12-16)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.117).

### Changed
- **Template Manager: Export presets.** One button opens a window where you tick what to export by kind: Posters, Collection art, Thumb art and Title cards, all of a kind or one by one. It downloads one file (a .zip when overlay images or fonts go with it), which **Open file…** imports.
- **Copy compact** is gone, and so are Export all and Download file (they put very long JSON in a text box). The bottom section is now just **Import presets**.

## v1.9.116 (2026-12-16)

`simposter-v2` branch. Merges PR 115 (by Xornop).

### Fixed
- **Preset preview on Jellyfin/Emby without TMDb** (Template Manager's ▶, and any other `/api/preview` call whose TMDb/TVDB poster lookup finds nothing or fails): it failed with "Invalid background image." The fallback in `backend/api/preview.py` (four copies: movie/TV, lookup empty/failed) always built a Plex `/library/metadata/{key}/thumb` URL, also for a Jellyfin/Emby item, and with no Plex server configured that URL had no host. The four copies are now one helper, `_media_server_poster_fallback()`: a Plex item still gets the Plex `/thumb` URL; any other item gets its poster through the poster cache (`fetch_and_cache_poster()` / `fetch_and_cache_tv_poster()`, which already fetch from the item's own server), and the renderer reads that cached file from disk for the relative `/api/movie/<key>/poster` or `/api/tv-show/<key>/poster` path (`rendering._read_own_cached_poster()`, never an HTTP fetch). The cache holds a display copy (1000 px tall), which is enough for a preview.
- When no poster could be found at all, the preview showed "Preview failed." (HTTP 500): the endpoint's generic `except Exception` caught its own `HTTPException`. It now shows "Could not find a poster image ..." as intended.

## v1.9.115 (2026-12-16)

`simposter-v2` branch, on top of the PR 114 Seerr merge.

### New Features
- **Seerr requested seasons**: the snapshot keeps each request's seasons (`seerr_requests.seasons`, declined seasons left out) and each season's status from `media.seasons` (`season_status`, `status4k` for a 4K request); added to existing databases with `ALTER TABLE`. New text values `{requested_seasons}` ("S1–S3, S5", specials as "Specials") and `{requested_season_count}`, and Show when fields **Number of requested seasons** and **This season requested** (yes/no, season posters only).
- **Per-season Seerr values**: on a season poster, `seerr_data.lookup(..., season=N)` uses only the requests that asked for that season, and `{seerr_status}` is that season's own status. A season nobody requested has no Seerr values (before, every season showed its show's requesters).
- **Poster** Show when field (group Item): *Series poster*, *Season poster* or *Movie poster*, so one overlay can keep a layer on the series poster or on season posters only. The season number now reaches the overlay engine: `overlay_engine.overlay_metadata()` adds the render options' `season_number` to the overlay metadata (render, overlay-only render, Uniform Logo, and the Overlay Refresh check), and Overlay Refresh falls back to the tracked `season_index`.
- Overlay editor preview: test values for Poster, This season requested and Requested seasons.

## v1.9.114 (2026-12-15)

`simposter-v2` branch. Merges PR 114 (Seerr integration, by Xornop) into v2. The Seerr settings card is a fold under Ratings & Lists, next to Maintainerr.

### New Features
- **Seerr requesters in overlays** — new `backend/seerr_client.py` reads every request from Seerr (also Overseerr / Jellyseerr) via `GET /api/v1/request?filter=all&sort=added`, paged 100 at a time, with the API key in `X-Api-Key`. `backend/seerr_data.py` keeps a snapshot in the new `seerr_requests` / `seerr_sync` tables, built the same way as the Maintainerr one: used for an hour, refreshed in the background when stale, forced before an Overlay Refresh run, the old rows kept when a fetch fails. Declined requests (status 3) are skipped. Titles match on TMDb ID, then TVDB ID for shows; a season uses its show's requesters.
- Text values `{requested_by}` (the earliest requester's display name), `{requested_by_all}` (everyone, comma-separated) and `{requested_date}` (date of the first request), and a **Requested by** Show when field (group "Seerr") that matches anyone who requested the title. A missing value hides the layer, as with other values.
- Settings → Ratings & Lists: a Seerr card (address, API key, Test via `POST /api/seerr/test`). `GET /api/seerr/requesters` lists the names. The API key is in `SECRET_FIELD_PATHS`, bound to the address like the Maintainerr key, and dropped when the address changes without re-entering it; changing the address or key clears the snapshot.
- Overlay editor: the Seerr values and field are offered once Seerr is set up, a warning shows on layers that use them when it isn't, and the preview has a "Requested by (Seerr)" test value (comma-separated) and loads the real requesters for a picked item.
- More Seerr data per title (new `seerr_requests` columns `request_status`, `is_4k`, `media_status`, `approved_by`, `avatar`): text values `{request_count}`, `{days_since_request}`, `{approved_by}` (`modifiedBy` of an approved/failed/completed request) and `{seerr_status}` ("Partially available", ...), and Show when fields Number of requesters, Days since requested, Approved by, Seerr status (`media.status`, or `status4k` for a 4K-only request; a pending request without a media status counts as pending) and Requested in 4K (yes/no).
- **Requester avatar**: new layer field `image_source: "seerr_avatar"` (with `avatar_round`, default true) on an image layer, or as the image next to a Kometa-placed text layer. `seerr_client.load_avatar()` resolves Seerr's relative avatar paths against the Seerr address (fetched like its API, key included, no redirects) and fetches other links (plex.tv, Gravatar) through `safe_get(strict=True)`; the image is cached a week in `seerr_avatar_cache/` and made a 150 px square (circle-masked when round). A title nobody requested gets no avatar (an image layer is skipped, a text layer is drawn without it). Free-placed image layers get it through `_apply_custom_image`'s new preloaded `_image`. `GET /api/seerr/avatar?name=&round=` serves it for the editor preview, which draws a placeholder initial with example values. Overlay Refresh counts a different avatar as a change (`_element_value`).

## v1.9.113 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.113).

### Fixed
- **Settings > Libraries:** a library group you just added showed an empty Artwork box until you saved. It now shows the starting plan (posters sent automatically with a Simposter design, everything else off), and you can change it before the first save.

## v1.9.112 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.112).

### Fixed
- **UI animations** now work like every other setting: ticking the box marks the section as changed (yellow) and nothing happens until you press **Save**. It is saved with your settings, so it applies in every browser.

## v1.9.111 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.111).

### Changed
- **Sidebar:** every library lists its Batch Edit, Boxsets, Collections and Tools links again. The links are a little tighter, and the list scrolls if it is longer than the window, so History stays reachable.

### Added
- **UI animations** (Settings > Advanced, off by default): pages slide in, posters fade in one after another and lift with a glow when you point at them, preset cards light up on hover, windows grow into place and messages slide in. Saved in this browser. Nothing moves if your computer is set to reduce motion.

## v1.9.110 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.110).

### Fixed
- **Sidebar:** only the open library lists its Batch Edit, Collections and Tools links, so History is no longer cut off at the bottom of the menu.
- **History** showed a library's ID for a library that isn't in a group; it now shows the name the server reports.
- **History's table** no longer runs off the right edge.
- **Logs:** the toolbar wraps, so the Level filter isn't cut off.

### Changed
- **Batch Edit:** once titles are ticked, a bar stays at the bottom with the count, Select all and Clear, the preset, Change settings and Process. The search comes first and the filters sit on one row; the preset box is a normal width.
- **History:** seven columns: a small poster (hover or click for the big one), Title and year, What happened (with fallback, error or file under it), Library, Preset, Source and When ("Yesterday 4:09 PM"). The filters fit on one row.
- **Template Manager:** each preset has **Preview** and **Edit** buttons; Rename, Duplicate, Share and Delete are in a "More" menu. The first poster preset is previewed when the page opens.
- **Logs:** the log file settings fold away under the logs.

## v1.9.109 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.109).

### Changed
- **Library editor in sections.** The library pop-out now has a side menu with five numbered sections: **Linked libraries**, **Artwork**, **Rules**, **Server changes** and **Scan and remove**. Each section has a title, one short line, and its settings in their own box. **Show the map** sits in the Artwork header, each rule is its own box, the long rules help folds under **How rules work**, and **Remove group** sits in a red-tinted box at the end. On phones the menu becomes a row across the top.
- **Settings pages share one layout.** Every Settings page starts with its name, one line on what it is for, and links that jump to each of its sections. Each section box has a clear heading with a line under it.

## v1.9.108 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.108).

### Changed
- **Edit on a library opens a window.** In Settings, Libraries, **Edit** opens the group in a wide pop-out window instead of making the page longer: its name and **Done** stay at the top, and **Save Changes** sits at the bottom. The list keeps an "Editing" placeholder. Close it with **Done**, Escape, or a click outside; unsaved edits are kept until you save. Full screen on phones.

## v1.9.107 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.107).

### Changed
- Rule and season options that use the library's design preset now name it, for example **Until then: the library design preset (pj)**, and the rules help says where it's set (the Preset in the Library default's Poster box).

## v1.9.106 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.106).

### Added
- **Library map.** Settings, Libraries, a library's **Library default** has **Show the map**: one box per rule plus **Every other title**, each listing what those titles end up with (poster, Until then, season posters, backdrop, thumb art, title cards), with the rules and the Library default worked out. What a rule sets itself is tagged **rule**. It also shows what wins (set by hand, then rules, then the Library default) and updates as you edit, before saving.

## v1.9.105 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.105).

### Added
- **MediUX rules have "Until then".** A rule set to **MediUX (auto pick)** (with or without overlays) can say what its titles get while none of your ranked creators has the piece: **the library's choice** (as before), **keep the server's**, **the design preset**, or **make it with** a preset. So in a Simposter design library, a tag like `mediux` can send those shows the best-ranked creator's art and draw the rest with your preset.

## v1.9.104 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.104).

### Added
- **Season posters apart from the show poster.** A TV library's **Library default** (Settings, Libraries) has a **Season posters** box: **Same as the poster** (the default, as before), **Simposter design** with a preset, even when the show poster comes from MediUX or the server, or **Keep the server's**, so webhooks, scans and MediUX first never send season posters. Batch Edit still sends them when you ask.
- **Rules set the other pieces too.** Each poster plan rule has **Other pieces**: season posters, backdrop, thumb art and title cards for the titles it matches, each **Same as library** unless you change it. For example, titles tagged kids can keep the server's poster but get title cards. Existing rules are unchanged.

## v1.9.103 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.103).

### Fixed
- **Batch Edit showed titles from other libraries.** Opening a library's Batch Edit straight from the sidebar (for example Movies (4k)) could list titles from another library too, until you opened the library first. Batch Edit now always loads its own library when it opens.

## v1.9.102 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.102).

### Added
- **Thumb art presets pick textless or text backdrops.** A thumb art preset's **Image** tab has **Backdrop**: **Textless** (the default, as before), **With text** or **Any**. Its **Fallback** tab says what happens when there's none of that kind, like a poster preset: **Use the first available backdrop** (the default), **Skip** (no thumb art for that title) or **Use a different thumb art preset**, which then draws with that preset and picks its own kind of backdrop. Used by Batch Edit, its preview and automatic sends. The preset list shows a **Backdrop** tag. Tip: with **With text**, set the preset's logo to None so the title isn't drawn twice.

### Fixed
- Thumb art, title card and collection art presets no longer show a **Season config** tag. They kept season settings from the poster preset they started from, but never use them.

## v1.9.101 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.101).

### Changed
- **Batch Edit progress is in the Activity tray.** The box at the top right is gone for Batch Edit (and library scans): the tray at the bottom right shows the batch with its count, the current title and a **Stop** button. Backup / restore keeps the top box.

## v1.9.100 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.100).

### Fixed
- **Your own Batch Edit posters listed as "changed outside Simposter".** When an overlay shows differently per server (a **Media server** rule), Batch Edit draws a separate poster for each linked server, but Simposter remembered the first server's version for all of them. The next scan then saw a different poster on Plex or Jellyfin and reported it in History and Discord (and with **Put it back** chosen, sent the wrong one back). Each server now remembers the poster it actually got. Titles already listed: **Dismiss** them in History → Changed Outside Simposter, or send the batch again.

## v1.9.99 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.99).

### Added
- **Welcome to Simposter 2 tour.** An install set up before v2 sees a short walkthrough once, after updating: what's new, **New starter presets** (tick the ones to add; presets you already have are never changed), **Radarr and Sonarr** (Tag the titles Simposter manages, and the webhooks, with one webhook for every library), **Your libraries' artwork plan** (each library group's plan, as it is today) and **A few more things** (with the Silo thumb art switch when you have Silo). Every step only saves what you change; **Skip tour** and **Not now** change nothing. It stands in for What's New until it's done or skipped. Open it again from **Settings → Advanced → Run the v2 tour**.

### Changed
- **Setup wizard, Radarr and Sonarr:** **Set up webhook** now adds the one webhook for every library (each title drawn with its library's design preset, which the wizard sets), and each Radarr or Sonarr has **Tag the titles Simposter manages** (off unless ticked). New installs finishing the wizard don't get the v2 tour.

## v1.9.98 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.98).

### Added
- **Thumb art to Silo's backdrop.** Silo has no thumb image it lets apps set, and shows the backdrop as the thumb. A new switch on the Silo server, **Send thumb art as the backdrop** (Settings → Media Servers, off by default), sends thumb art there as Silo's backdrop: from the Thumb Art page (Silo shows as **Silo (as backdrop)**), Batch Edit and automatic sends. The Thumb Art page also appears for a library group with only Silo when it's on.

## v1.9.97 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.97).

### Added
- **Thumb Art: Missing filter.** A new **All / Has thumb art / Missing** list on the Thumb Art page, and a count of the titles with none. Simposter asks each Jellyfin or Emby server once for the whole page (one request per 100 titles).

### Fixed
- **Phones: the menu showed only icons** when the sidebar was collapsed on a computer. The slide-in menu now always shows the full menu with names.

## v1.9.96 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.96).

### Added
- **Setup wizard: artwork plan per library.** The Group settings step now shows each group's artwork plan (Poster, Backdrop, Thumb art, Title cards, with Auto-send and where each comes from), the same as Settings → Libraries. It starts on Simposter design with the preset picked on the look step. The step now shows whenever there's a library group.

### Fixed
- **Phones: Settings → Libraries.** Movie and TV libraries are one above the other instead of side by side (the TV column was cut off). In the artwork plan each label sits above its dropdown, so the choices aren't cut off.

## v1.9.95 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.95).

### Changed
- **Tidier artwork plan.** Each piece is one box with its **Auto-send** switch in the corner and its choices as label and dropdown rows (From, Preset, Overlays, Until then). The separate "Send automatically" block is gone, the long help lines moved into hover text, and the options (scan, one creator, fill gaps) sit together under the boxes. Boxes sit side by side on wide screens. Nothing about how it works changed.

## v1.9.94 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.94).

### Added
- **MediUX backdrops.** In a library's artwork plan, Backdrop can now come from **MediUX (your ranked creators)**. The best-ranked creator that has a backdrop is sent and followed, and it is swapped when a higher-ranked creator posts one (the daily MediUX check looks). **While no ranked creator has one** sends the TMDb backdrop or keeps the server's. It works whatever the poster comes from. A backdrop you change by hand is left alone.
- **Keep pieces from one creator when possible** (shown when the poster or backdrop is MediUX). Off, as before: each piece comes from the best-ranked creator that has it. On: the set with the most pieces for the title (poster, season posters, backdrop, title cards) is used first, ties going to the better rank, and the rest are filled by rank.

## v1.9.93 (2026-12-15)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.93).

### Changed
- **Library default is one artwork plan.** In Settings → Libraries, a group's Edit shows the plan piece by piece:
  - **Send automatically for new titles**: Poster, Thumb art, Backdrop, Title cards, and whether a library scan also sends them (not only webhooks).
  - **Poster**: Simposter design with a preset; MediUX with overlays (or none) and what to do while no ranked creator has it; or keep the server's poster, with or without overlays. Season posters follow the poster.
  - **Thumb art**: Simposter design (thumb art preset, or the poster preset fitted to 16:9) or keep the server's. Jellyfin and Emby only; Silo has no thumb art.
  - **Backdrop**: the first textless backdrop from TMDb, or keep the server's.
  - **Title cards** (TV): Simposter design with a preset, or keep the server's; with MediUX posters they come from MediUX, with a choice for episodes no creator has.
  - **Fill gaps in followed MediUX sets** (TV).
- The plan is built from your existing settings, so nothing changes until you edit it. Overlays now always name their preset.

## v1.9.92 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.92).

### Added
- **Title cards in Automatic sends** (TV libraries, off by default). Tick **Title cards** and pick a title card preset: a new show gets cards for all its episodes, and later episodes of a show Simposter made cards for get one too (episodes after the last one Simposter carded). Only for Simposter design titles.
- **MediUX titles can get a backdrop and thumb art.** MediUX doesn't send these, so a MediUX library can now have Simposter send them once per new title (off by default).

### Changed
- For a library on MediUX, **Automatic sends** becomes **If no creator has it yet**: what's made for the poster and season posters, and for title cards, when none of your ranked creators has them, plus the backdrop and thumb art switches above. These moved out of Library default.

## v1.9.91 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.91).

### Added
- **Title cards no creator has (MediUX).** A TV library on MediUX gets a **Title cards no creator has** box under Library default: keep the server image (as before), or make them with a title card preset. Each card is made once and is replaced when a ranked creator posts one. Episodes that already got a card from Simposter are left alone.
- **Fill gaps in followed sets** (TV libraries, off by default). When a show follows a MediUX set and a new season or episode arrives that the set doesn't have yet, Simposter makes the season poster with the design preset and the title card with the chosen title card preset. When the creator adds theirs, it replaces yours at the next scan after the nightly MediUX check. Only seasons after the set's last season and episodes after the last followed card count, so older pieces you left out stay as they are.

## v1.9.90 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.90).

### Changed
- **The Library default's second box follows the poster plan.** Simposter design: **Design preset**. MediUX: **If no creator has it yet** (keep the server poster, or make it with a preset). MediUX + overlays: **Overlays for MediUX posters** and **If no creator has it yet**. Server poster + overlays: **Overlays for server posters**. Keep server poster: no preset. For any plan but Simposter design, a smaller **Titles set to Simposter design use** box picks the preset for titles a rule or you set to Simposter design.
- **If no creator has it yet** is now its own setting. Libraries that never set it keep working as before: the design preset when **Make posters for new titles** is ticked, else the server poster.
- **Server poster + overlays** titles with no overlay history use the library's overlay preset before the design preset. Imports "with overlays" start on it too.

## v1.9.89 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.89).

### Changed
- **Library default.** In Settings → Libraries, a group's Edit has one **Library default** block: the **Poster plan**, the **Design preset** and **Make posters for new titles a scan finds** (the old auto-generate switch). Webhooks use the design preset whether or not that box is ticked. MediUX titles that no ranked creator has yet still get it only with the box ticked, as before.
- **One webhook per Radarr or Sonarr.** Webhooks now draw each title with its library's design preset. `/api/webhook/radarr` and `/api/webhook/sonarr` work without a template or preset; **Add webhook** in Settings → Media Servers makes one webhook for every library by default, and the URL generator in Settings → Automation offers "Each library's design preset". An older webhook with a preset in its address keeps working; its preset is only used for a library with no design preset.
- The library preset list no longer offers thumb art and title card presets.

### Added
- **Simposter design rules with their own preset.** A poster plan rule can now say **Simposter design** and pick a preset, so titles with a Radarr/Sonarr tag or Plex label (for example anime) are drawn with another preset by webhooks and scans. Other rule plans win over it.

## v1.9.88 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.88).

### Added
- **Edit and send one title card by hand.** Click an episode's card in a show's **Title cards** section to open the title card designer on that episode. Change the background, logo, text or anything else, then **Send to S01E05** sends that one card, as it looks now, to every server that has the episode. Saving the preset isn't needed and the preset isn't changed. A MediUX card followed for that episode stops being followed. History says "S01E05 title card made by hand".

## v1.9.87 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.87).

### Added
- **Boxset poster to a collection.** A movie boxset window's **Collection posters** now lists the boxset's own poster first, as **Boxset poster**. It goes to a collection named like the boxset (without "Boxset" and anything in brackets, so "Wizarding World (of Harry Potter) Collection Boxset" matches **Wizarding World**), or use **Link** to pick any collection. It's sent with the apply and with **Send collection posters now**, and never takes a collection one of the boxset's collection posters already goes to unless you link it.

## v1.9.86 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.86).

### Added
- **Title card presets and designer.** Template Manager has a new **Title card presets** list. Create one from the defaults or copy a thumb art or title card preset, then press **Design**: pick a show, a season and an episode, and the preview draws that episode's still with the show's logo and text. The text can use `{episode_title}`, `{episode_code}` (S01E05), `{episode}`, `{season number}` and `{title}`. Save, Save as new and Undo work as in the thumb art designer.
- **Make title cards with a preset.** A show's **Title cards** section has a new row: pick a title card preset and the current season or all seasons, then **Make N title cards**. Each episode gets its own card (its TMDb still, or a textless backdrop if it has none) and it goes to every server that has the show, in the same queue as MediUX imports. History gets one line per server. MediUX title cards followed for those episodes stop being followed. **Design** next to it opens the designer.

### Fixed
- The preview used the show's poster instead of the chosen backdrop or still for shows when no Plex server was set up (thumb art and title cards).

## v1.9.85 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.85).

### Changed
- **Tidier Settings → Media Servers.** Only the server types you use are shown, not an empty box for each one. Each saved server, Radarr and Sonarr folds to one line (name, address or linked library, Off when disabled) with **Edit** to open it; a new one opens straight away. One **Add a server** row (+ Plex, + Jellyfin, + Emby, + Silo) and one **+ Radarr / + Sonarr** row replace the add button under every box. Nothing about what's saved changed.

## v1.9.84 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.84).

### Added
- **Update Radarr/Sonarr webhooks when the webhook secret changes.** After you save a new (or removed) webhook secret, Simposter checks your saved Radarr and Sonarr for Simposter webhooks that still use the old one, says how many, and asks whether to update them. Yes changes only the secret in each webhook's address; everything else in the webhook, and every other connection, is left alone.

## v1.9.83 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.83).

### Added
- **If a poster changes on the server, per library.** Each library in **Settings → Libraries** has **If a poster changes on the server**: *Use the History setting* (the default, so nothing changes until you pick), *Leave it, list it in History*, *Leave it and tell me*, *Put Simposter's poster back* or *Don't check*. It covers posters, logos and backdrops a scan finds changed. A title's own choice in its Poster plan still wins.

### Changed
- In the Poster plan box, the first choice reads **Library: ...** when the library has its own choice and **Default: ...** when it follows History's Changed outside Simposter setting. *List it* now reads *Leave it (listed in History)*.

## v1.9.82 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.82).

### Added
- **Add and remove Radarr/Sonarr webhooks from Simposter.** Each saved Radarr or Sonarr in **Settings → Media Servers** has a **Webhooks** block: it lists the Simposter webhooks already in that app, and **Add webhook** creates one for the library and preset you pick (sends on import and upgrade, with your webhook secret). **Remove** deletes it. Only Simposter webhooks are listed or removed; other connections in Radarr/Sonarr are never touched. The Simposter address is the one Radarr/Sonarr uses to reach Simposter (in Docker usually the container name).

### Changed
- The **Radarr & Sonarr** section in Settings → Media Servers is open by default.

## v1.9.81 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.81).

### Changed
- **Notifications say why.** Webhook and auto-generate notifications have a **Why** line: *Radarr: movie imported*, *Radarr: movie file upgraded (replaced by a newer file)*, *Sonarr: new episode S02E03*, *Sonarr: episode file replaced by a newer file (S02E03)*, *Tautulli: recently added*, *New in your library (found by a scan)*. For shows it adds the posters made, for example *Made: Season 2 poster*. **MediUX Following** lists what changed for each title: *Percy Jackson and the Olympians: Season 2 poster added; poster updated in jdoe's set*, or *Season 3 poster sent, season added on your server*. Title card messages already said new episode or file replaced.

## v1.9.80 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.80).

### New
- **Automatic sends per library.** Settings → Libraries → Edit on a group has **Automatic sends**: what a webhook or auto-generate sends when a new title arrives in that library. **Poster** (on by default, as before), **Backdrop** (the first textless backdrop) and **Thumb art** (Jellyfin and Emby only; a thumb art preset, or the poster preset fitted to 16:9). Backdrop and thumb art go out once per title, so later webhooks for the same title (new episodes, plays) don't send them again, and titles set to Keep server poster or MediUX get neither. Nothing changes until you tick something.

## v1.9.79 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.79).

### New
- **Boxes in the Thumb art designer.** The preview shows the logo box and the text box, the same way the poster editor does. Drag a box to move it, or drag its corner to resize it; the sliders follow. **Boxes** and **Guides** toggle them.
- **Poster presets in the Thumb art designer.** The preset list also has your poster presets, shown fitted to 16:9. A poster preset can't be changed from here: **Save** is off, and **Save as new** keeps your changes as a new thumb art preset. **Open designer** in the Thumb Art editor now works for poster presets too.

## v1.9.78 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.78).

### New
- **Thumb art designer.** Edit a thumb art preset with a big live 16:9 preview, like the poster editor. Pick a title to preview on (search or **Random**, movies or shows) and its backdrop and logo, then change the settings in the **Backdrop**, **Logo**, **Text** and **Extras** tabs: the preview follows every change. **Save** updates the preset; **Save as new** makes another. Open it with **Design** on a thumb art preset in Template Manager (it also opens when you create one), or **Open designer** in the Thumb Art editor when a thumb art preset is picked. The quick Thumb Art editor and the poster editors are unchanged.

## v1.9.77 (2026-12-14)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.77).

### New
- **Thumb art presets.** Template Manager has a **Thumb art presets** list: presets designed on the 16:9 thumb shape Jellyfin and Emby show. Create one from a poster preset (it starts out looking exactly the way that preset looks as thumb art today), edit its values, and preview it on a title's backdrop. The Thumb Art editor lists them first and has **Save as thumb art preset**; Batch Edit has a list next to **Send thumb art** to pick one (the preview follows it).

### Changed
- The template names **uniformlogo** and **kometa** are no longer shown. Template Manager lists **Poster presets**, **Thumb art presets** and **Collection art presets**; History, the editors and Settings say Poster or Collection art. The Template box is hidden in the Square Art, Thumb Art and retry windows where there was only one choice. Nothing stored changes, so presets, History, webhooks and exports keep working as before.

## v1.9.76 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.76).

### New
- **Thumb art preview in Batch Edit**: with **Send thumb art** ticked, the Preview panel shows the thumb art under the poster, exactly as the batch will send it (same backdrop, logo and preset).

### Fixed
- Batch Edit's thumb art left custom text such as {title} empty. It now fills in the title and year, as the poster does.

## v1.9.75 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.75).

### Fixed
- Custom text on thumb art (and anywhere its box was wider than the picture) ran off both sides, for example "LAW & ORDER: SPECIAL VICTIMS UNIT". Text now wraps inside the picture, and text placed near the bottom that wraps onto more lines is kept above the bottom edge. Text that already fit is drawn exactly as before.

## v1.9.74 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.74).

### Fixed
- Thumb Art editor: **Backdrop Position** did nothing. A backdrop is already 16:9, so there was no room to move it. It now moves the picture up or down, as in the poster editor (moving it down leaves a dark band at the top). Square Art is unchanged.
- Batch Edit's thumb art starts at the preset's backdrop position, as the Thumb Art editor does (v1.9.72 set it to 0).

## v1.9.73 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.73).

### Fixed
- Thumb Art and Square Art editor previews drew a tall logo too big (it could run off the bottom), so what you sent from the editor didn't match the template's real layout or Batch Edit's thumb art. The preview now sizes the logo (and text box) for the shorter canvas, as the full render does. Posters are unchanged.

## v1.9.72 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.72).

### Fixed
- Batch Edit's thumb art now matches the Thumb Art editor: same logo, logo size (150%) and picture position. Before, the logo was smaller and the picture sat a little higher.

## v1.9.71 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.71).

### New
- **Batch Edit can send backdrops and thumb art** (Create posters): tick **Send backdrops** to send each title's first backdrop without text to the same servers as its poster, and **Send thumb art** to render your template on a 16:9 thumb over that backdrop (no overlays) and send it to the Jellyfin and Emby servers you ticked. Both go after the title's poster.

### Fixed
- TV Batch Edit said "movies" in the filter box, loading text and the "select ... and a template" message.

## v1.9.70 (2026-12-13)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.70).

### New
- **Simposter's tags in Radarr and Sonarr** (off unless ticked): Settings → Media Servers, **Tag the titles Simposter manages** on a Radarr or Sonarr. The titles of the library groups linked to it get **simposter** and **simposter-overlay** (Radarr), or **simposter-series**, **simposter-season**, **simposter-titlecards** and **simposter-overlays** (Sonarr), for each piece Simposter manages: a MediUX plan, a MediUX set you picked, or a Simposter design it has sent; overlays it draws; title cards that follow a set. Tags are updated after each library scan and taken off when Simposter stops managing that piece. **Sync tags now** and **Remove Simposter's tags** buttons. Only these tags are ever added or removed. Simposter's own tags aren't offered for poster plan rules.

## v1.9.69 (2026-12-12)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.69).

### Fixes
- **Title cards changed outside Simposter weren't in History**: a scan noticed them (the log said so, and the title window marked the episode), but the **Changed Outside Simposter** tab only listed posters, logos and backdrops. Title cards now have their own section there, with what Simposter sent beside what's on the server now, **Put Simposter's back** and **Keep server's**. Cards noticed before this update are added at the next TV scan.

### Logging
- Sonarr imports: the log names the episodes and says when it was an upgrade or replaced a file, for example **Episodes: S03E01 (download event, upgrade, replaced 1 file(s))**.
- For a show with followed title cards, an import logs what happens to each episode's card: sent again, sent when a set has one, or left alone because it isn't followed. When a card can't go out yet, the reason is logged (episode not on the servers yet, or the set has no card).
- A title card changed outside Simposter gets its own log line with the difference and your setting. A Sonarr webhook for a show Simposter hasn't scanned yet says so.

## v1.9.68 (2026-12-12)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.68).

### Changes
- **Smaller posters in notifications**: a one-title Discord notification (and a Discord URL in Apprise) shows the poster as a small picture beside the text instead of a large image under it.
- **Title card notifications**: a title card sent for a new episode, or sent again after Sonarr replaced an episode's file, gets its own notification, for example **Title card for Dig (2026) S01E09 sent**, with the reason, the creator, the servers and the card as a small picture. These used to be a line in the MediUX Following summary. They use the MediUX following toggles in Settings, Notifications.

## v1.9.67 (2026-12-12)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.67).

### Changes
- **Clearer MediUX names**: the poster plans are now **MediUX (auto pick)** and **MediUX (auto pick) + overlays** (Simposter picks your best-ranked creator's set), and the grid filter for sets you chose yourself in the title window is **MediUX set you picked** (was "MediUX set you follow"). Names only; nothing works differently.
- The Rules hint now lists every place "+ overlays" takes its preset from, including the poster setup guide's overlay preset.

## v1.9.66 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.66).

### Fixes
- **A replaced episode's title card could wait 15 minutes**: after a Sonarr import, Simposter waits a couple of minutes and then sends the cards. If a 15-minute retry for the show was already waiting (from an earlier import), the new import joined that retry instead, so the card only went out at the retry or at the next library scan. The waiting check now moves forward to the sooner time.
- **History title card lines just said "sent"**: the detail written since v1.9.64 was never read back. Lines now read, for example, **Plex + Jellyfin: S01E09 title card sent again (Sonarr replaced the file)**, **Plex: S01E06 title card from tallinex (new episode)** or **Plex: 10 title cards from tallinex (6 new, 4 replaced willtong93's)**.
- **History shows one row when servers name a show differently**: a send to Plex ("Dig (2026)") and Jellyfin ("DIG") made two rows. Rows for the same send are now merged when the names match apart from case and the year.

## v1.9.65 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.65).

### Fixes
- **Title cards lost when Sonarr replaces an episode's file**: when Sonarr imported a new file for an episode that already had its card (an upgrade or a re-import), the server dropped the custom image and Simposter didn't send it again, because it only sent cards for episodes it hadn't sent before. Now a Sonarr import sends the followed card again for each episode it names: a couple of minutes after the import, and once more 15 minutes later in case the server was slow to pick the file up. Cards you replaced or stopped following are left alone. Works for followed sets and MediUX first shows.

## v1.9.64 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.64).

### New
- **Title cards in History**: every title card import now adds one line per server, for example **Title cards on Plex + Jellyfin: 10 title cards from tallinex (6 new, 4 replaced willtong93's)**. It says how many were new, updated by the same creator, or replaced another creator's. The Source column says **Manual** (title window), **MediUX first** or **MediUX follow** (new episodes, the follow check), and both can be filtered on. **Title cards** is in the Action filter.
- **The title window says when MediUX first is working on the title**: a new show's artwork takes a little while (poster, overlays, seasons, title cards). While it runs the window says so, and it refreshes when it's done.

### Fixes
- **MediUX first kept sending after you picked a set by hand**: if you used Import + follow while MediUX first was still sending a new title's artwork, it carried on and sent its season posters and title cards too (Dig got its poster and cards twice). It now checks the title's plan before each step and stops once it's no longer MediUX first.
- **Radarr webhook errors on events with no movie id**: an event without a TMDb id made Simposter answer with an error (Missing tmdbId), so Radarr showed the webhook as failing. It now also reads the id from the event's remote movie, and an event with no id at all is answered OK and noted in the log with its type.
- **A Sonarr webhook with the Radarr address (or the reverse) is spotted**: Sonarr events sent to the Radarr address failed with "Missing tmdbId" every time. Now the log says plainly "This is a Sonarr event, sent to the Radarr webhook address" and how to fix it, the event is answered OK instead of with an error, and the poster setup guide and the setup wizard's Radarr/Sonarr step say when an instance's Simposter webhook uses the other app's address.
- History's Source column showed **Manual** for MediUX first and MediUX follow lines; they now say which.

## v1.9.63 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.63).

### Changes
- **Title card imports queue up**: starting a title card import while another is running no longer fails with "A title card import is already running". It waits its turn: the button says **Queued, N ahead**, then shows progress and its own result when it runs. The Activity tray shows how many are queued.
- **Title cards you pick by hand stay put on MediUX first shows**: importing a set's title cards from the title window marks them as your choice, so MediUX first no longer replaces them with a higher-ranked creator's cards. They still follow that set (the creator's updates come through, and new episodes get the set's cards). Choosing MediUX first for the show again hands its title cards back to MediUX first, and leaving MediUX first no longer stops following cards you picked yourself. Posters were already safe: importing a set's poster from the title window takes the show off MediUX first.

### Fixes
- **"MediUX has no sets" when MediUX just didn't answer**: if MediUX timed out, the title window said the title had no sets (seen on Fallout, which has 37) and kept saying so for 10 minutes. It now says **MediUX didn't answer just now** with **Try again**, which asks MediUX again right away (still respecting MediUX asking Simposter to slow down). When sets were read before, those are shown, with a note that they're from the last time MediUX answered.

## v1.9.62 (2026-12-11)

`simposter-v2` branch (cloud agent).

### Changes
- **Import + follow includes title cards**: for a show whose chosen set has title cards, the bar at the bottom of the title window has a **Title cards** tick box (ticked by default). **Import + follow** then imports and follows the set's pieces and its title cards in one go. It sends the cards ticked under **Title cards** (all of them unless you untick some), and their progress shows there as before. Untick **Title cards** to import only the pieces. The separate title card import button is still there.

## v1.9.61 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.61).

### New
- **Follow pieces a set doesn't have yet**: in the title window's **After import** view, a piece the chosen set lacks (say a logo or backdrop) can now be ticked. It says **Follow when added**, and when the creator adds that piece to the set, the daily follow check sends it and follows it from then on. For a show whose set has no title cards yet, tick **Get them when** *creator* **adds them** under the pieces. You can wait for pieces on their own, without importing anything else. **On your server** shows **Waiting for** *creator* on those pieces; **Stop following ticked** (or **Stop** for title cards) stops waiting. If the set is removed from MediUX, the wait ends and you're told, as with followed pieces. Titles on MediUX first are left to it. Nothing changes unless you tick a missing piece.

## v1.9.60 (2026-12-11)

`simposter-v2` branch (cloud agent).

### Changes
- **Title window, importing a MediUX set says it follows**: the button is now **Import + follow** (was "Use this set"), ticked pieces say **Import + follow** (was "Will import"), and unticked ones say **Not ticked, stays**. The line above the button explains what following means: when the creator updates a followed piece Simposter sends it again, changing one by hand stops that piece following, and everything else stays as it is. Behaviour is unchanged.

## v1.9.59 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.59).

### New
- **Link a boxset's collection to your own collection**: in a boxset window, each collection poster has a **Link** button. Pick any collection in the library, whatever it's called on your server, and the boxset's collection poster goes there (and to its copies on the group's other servers). **Change link** and **Remove link** are there too; removing it goes back to matching by TMDb id or name. A link to a collection that's since been deleted is ignored. When none of a boxset's collections match by name, they're all listed so you can link them.

### Faster scans
- **Plex scans skip art an item doesn't have**: before, every scan asked Plex again for the logo, backdrop and square art of every movie and show that has none (one or two requests each, every scan). Now, once Plex has answered that an item has none, Simposter doesn't ask again until the item changes in Plex. Timeouts and errors aren't remembered, and "Scan and re-download all art" still asks for everything.

## v1.9.58 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.58).

### New
- **Full database backup and restore** (Settings, Advanced, "Full database"). Download the whole database file (settings, presets, History, follows, poster plans and caches), restore one you downloaded, or restore one of the copies Simposter saves before each upgrade. Before every restore the current database is saved too, so a restore can be undone from the same list. A restore waits until no scan or other background job is running, refuses a damaged file, a file that isn't a Simposter database, and a backup from a newer Simposter. An older backup gets this version's tables when restored. Image files (cached art, saved posters, overlay images, fonts) are in folders, not in the database, so a restore never deletes them; scan your libraries afterwards so the caches catch up.
- The JSON backup above it is now called "Settings backup".

## v1.9.57 (2026-12-11)

`simposter-v2` branch (cloud agent).

### Fixes
- **Settings, Libraries**: starting a scan no longer shows a green "Rescanning library 1..." note at the top right (it named the library by its Plex id and repeated the Activity tray). The note still shows how the scan ended.

## v1.9.56 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.56).

### Changes
- **Library scans show in the Activity tray**: a library scan (Plex, Jellyfin or Emby, started by hand, on a schedule or by the setup wizard) now shows in the Activity tray at the bottom right with its progress, like other background jobs. The separate "Rescanning library..." box at the top right is gone, so it no longer covers the page. A short scan that ends between two checks still shows as done for a little while.

## v1.9.55 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.55).

### Changes
- **Webhooks already in Radarr or Sonarr are spotted**: the poster setup guide ("Posters the moment a title arrives?") and the setup wizard's Radarr/Sonarr step now look in each connected Radarr and Sonarr for a webhook that points at Simposter. When there is one, they say "Already set up" with its name instead of showing the "Set up webhook" button. If that webhook has "On Import" turned off, they say so, since new titles then won't reach Simposter. The check only reads; nothing in Radarr or Sonarr is changed.

## v1.9.54 (2026-12-11)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.54).

### Fixes
- **First scans keep going if you close the tab**: the setup wizard now hands the first library scans to the server, which runs them one after another. Before, the browser ran them, so closing or reloading the tab stopped the libraries still waiting. Asking again while they run does nothing.
- **Title window, Square art on Jellyfin and Emby**: the "Plex only" note no longer squeezes the piece's header. The header shows just the name, and the reason sits inside the empty box.

## v1.9.53 (2026-12-11)

`simposter-v2` branch (cloud agent). Found by running a fresh install against a real Jellyfin server and TMDb.

### Fixes
- **Setup wizard, closed half way and opened again**: unticking a library the second time now removes the library group the first visit made for it. Before, that group stayed (hidden on the groups step) and got automatic posters turned on, and it showed in the sidebar and on "Your existing titles". The wizard remembers the groups it made in the browser until setup is finished; groups made any other way are never touched.
- **First scan progress** named a Jellyfin/Emby library by its id ("Scanning Jellyfin: f137a2dd… (movies)"); it shows the library's name now.
- **Poster setup guide after a reload**: it opens once after setup even when the page was reloaded while the quick start guide was up (before, it only opened from the quick start guide's button).
- **Quick start guide** no longer says "send it to Plex" to a Jellyfin or Emby user.
- **Editor errors** show the reason in words ("Preview failed: Invalid background image.") instead of the raw server reply.

## v1.9.52 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.52).

### Fixes
- **New season of a followed show**: when a followed show set already has a season's poster and that season arrives later, the poster is now sent with the new-episode check (after a library scan, a Sonarr import or a Tautulli "added"), like title cards. Before, it waited for the weekly full follow check, and the new season showed the server's own poster until then. A season not on any server yet is tried again 15 minutes later and at the next scan. Shows imported without season posters, seasons changed by hand, and MediUX plan titles are left alone.

## v1.9.51 (2026-12-10)

`simposter-v2` branch (cloud agent).

### Changes
- **Help page, Examples**: three worked set-ups, each with the poster setup guide answers and where to set it by hand: MediUX first with your design as the fallback; your design first with MediUX artwork ahead of TMDb, TVDB and Fanart; a TV library with MediUX sets only.

## v1.9.50 (2026-12-10)

`simposter-v2` branch (cloud agent).

### New
- **Help page** (sidebar, under Logs; `/help`): opens the poster setup guide, the page tour and What's new again, links to the user guide, and has quick tips for each way to set up posters (a library plan, one title by hand, following a MediUX set, label/tag rules, Batch Edit, the Mode filter) plus the retry queue, changes made outside Simposter and overlays. **Report a bug** opens GitHub's bug form with the version filled in; **Request a feature**, **See open issues** and **Copy version details** sit next to it.

## v1.9.49 (2026-12-10)

`simposter-v2` branch (cloud agent).

### Fixes
- **Poster setup guide, MediUX for everything**: the Radarr/Sonarr webhook step now also shows for a library on MediUX first with automatic posters off (before, it only showed with automatic posters on), so new titles get their MediUX poster when they arrive instead of at the next scan. The webhook only prompts MediUX first to look; nothing is drawn from the preset in its URL. The step now comes last, after the MediUX questions.

## v1.9.48 (2026-12-10)

`simposter-v2` branch (cloud agent).

### Fixes
- **Poster setup guide**: the MediUX first library fallback (your preset when none of your creators has a poster) only works with automatic posters on. The first step's note said otherwise; it now says so, and picking MediUX first with automatic posters off shows a note with a **Use <preset> for those** link that turns them on.

## v1.9.47 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.47 section).

### New
- **Poster setup guide**: opens once after the first-run setup and quick guide (when a server and a library group exist), and any time from **Settings → Libraries → Poster setup guide → Open guide**. It asks, per library group: make a poster for new titles automatically (and with which preset); add the Radarr/Sonarr webhook; use MediUX (and your top 5 creators); MediUX first or your design first (plus MediUX artwork first in the source order); what your preset does when it can't be made yet (poster with text, another preset, or skip); and overlays on MediUX posters (and which preset). A summary shows what will happen before Save. It writes the same settings you can change later: auto-generate, the library's **Every title** plan, the MediUX creator ranking, API source order, Retry until the preset can be met and the preset's fallbacks. A library on Keep server poster or Server poster + overlays keeps it unless you pick MediUX first. Hand-set plans and label/tag rules are untouched.
- **Library overlays for MediUX posters** (`LibraryGroup.mediuxOverlayTemplateId/PresetId`, set by the guide): MediUX + overlays uses it after a preset picked for the title and before the auto-generate preset.

## v1.9.46 (2026-12-10)

`simposter-v2` branch (cloud agent).

### Fixes
- **Poster plan card, If it changes on the server**: **Tell me when it happens** now shows when the title is on Leave it through the library setting too (before, only after picking Leave it for the title). A stray "If it changes on the server: list it in History" line under the list is gone. The default entry reads **Library: Leave it** so it fits the card.

## v1.9.45 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.45 section).

### Changes
- **If it changes on the server, three choices**: the card's list is now **Library setting**, **Put our poster back**, **Draw the overlays again** and **Leave it**, with a **Tell me when it happens** box under Leave it (stored as notify; unticked is list). A title saved earlier with Do nothing shows as Leave it and keeps doing nothing until changed. Nothing changes in what happens on the server.

## v1.9.44 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.44 section).

### Changes
- **Overlay preset in the Poster plan card**: with overlays on a poster from the server, MediUX or a followed set, **Overlays from** lists the poster presets and shows the one in use (also one outside the list). Picking one draws it now (`POST /api/poster-plan/overlays`): MediUX + overlays remembers it for the title and sends the MediUX posters again; the others redraw on every copy, recorded as the preset last drawn, so later redraws and the set's updates use it. A followed set keeps following. The separate Overlay only note under the card is gone (the picker shows the same preset).
- **One import button in the title window**: **Import ticked pieces** and **Import with overlays** became **Use this set**, with an **Overlays** box and the preset picker next to it. The box starts ticked when the title's poster follows a set with overlays.

## v1.9.43 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.43 section).

### Changes
- **Library default poster plan**: Settings → Libraries, a group's Edit, **Poster plan → Every title** (`LibraryGroup.posterModeDefault`: Simposter design, MediUX, MediUX + overlays, Keep server poster, Server poster + overlays). Every title no label/tag rule matches gets it; rules and hand-set plans win. Stored per title as a rule mode with the reason "library default" on each scan and on Save, and read straight from the setting for a title not scanned yet (a new webhook item). Changing it back to Simposter design drops it without the "lost its rule" heads-up. Libraries without it behave as before. A Settings save that doesn't send the field keeps it.
- **Poster plan card says what is happening now**: a Simposter design whose preset can't be met yet (its fallback was sent, the title is in the retry queue), the MediUX creator that poster came from and a wait for a better-ranked creator; for MediUX, that the auto-generate preset was sent because none of your ranked creators has it, or that the poster is from a creator below your #1 (`now` in `GET /api/poster-plan`).

## v1.9.42 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md` (v1.9.42 section).

### Fixes
- **Imported MediUX set shown as Keep server poster**: an import stores Overlay only (with overlays) or Leave alone (without) so the poster stays if following stops, and the Poster plan card read that as "Keep server poster". While the poster follows the set, the card now shows **MediUX: (creator)'s set** with the import's overlays. Nothing the automatic paths do changes.
- **Use library rules flipped the card**: that link cleared the import's stored mode, which is what made the card show the set. It is hidden while a set is followed, as before; picking another **Poster from** source now asks, stops following the set for the poster, then saves the new choice (before, it did nothing while the set was followed).
- **Mode filter**: titles whose poster follows a MediUX set are listed under a new **MediUX set you follow** option (and no longer under Simposter design, Keep server poster or Server poster + overlays); their card badge is the MediUX one, with the creator in its tooltip.
- **Paused** also shows for an imported set whose poster you replaced by hand (it only showed for sets followed from a Simposter design).

### Changes
- **Faster MediUX imports**: a set's pieces go to your servers side by side instead of one server after another (a 9 MB backdrop to Plex, Jellyfin and Silo took about 17 s). Copies on the same server still go one at a time.

## v1.9.41 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/boxset-follow.md`.

### Changes
- **Follow boxset**: a new box in the boxset window's bar (on by default when applying). A followed boxset's titles that reach the library later get its pieces with the same overlay preset and follow their set. It runs after library scans and in the nightly MediUX check, which re-reads the boxset for sets the creator added. An automatic render (webhook, auto-generate, retry) of such a title is skipped, so it doesn't get a template poster first. Titles in the library at apply time and titles changed by hand or following another set are left alone; a failed apply is tried again. On an applied boxset the box switches it at once (`POST /api/mediux-boxsets/{id}/follow`); Stop following ends it. A notification lists what it applied (MediUX following switches).

## v1.9.40 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-politeness.md`.

### Changes
- **Lighter on MediUX**, following MediUX's notice to tool builders:
  - Identical requests within 5 minutes reuse the answer, and identical requests made at the same time share one (a collection's sets used to be read again for every film in it).
  - Answers are kept with their ETag and asked for again with If-None-Match, so an unchanged answer costs MediUX almost nothing.
  - A "slow down" (429) is waited out for the time MediUX gives before anything else is sent. Overnight checks wait and carry on, and a rate limit no longer pauses MediUX for 5 minutes as if it were down.
  - The nightly and Sunday follow checks start at a minute picked at random once per install (between 4:00 and 5:00, and 5:00 and 6:00) instead of 4:30 and 5:00 everywhere.

## v1.9.39 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Changes
- **Light theme readable everywhere**: many pages hard-coded dark-theme colours (near-white text, dark panels), so in the light theme movie titles, page headings, Batch Edit's Send to bar, the Logos/Backdrops/Square/Thumb cards, Poster Import's tabs, Template Manager chips, Poster API badges and log levels were white on white or dark on dark. Light-only overrides now map them to the theme's colours (status colours keep their hue, darkened to read on white). An automated check of every page went from 338 low-contrast text elements to 3 (two placeholder labels inside dark logo boxes, one badge at 4.4:1). Dark themes are pixel-identical apart from the item below.
- Theme variables some components used but no theme defined (`--surface-alt`, `--input-bg` and five more) are now set for the light theme, which is what left those dark panels behind.
- The faintest grey (sidebar section headings, settings tab groups, boxset title lists) is a little brighter in the dark themes and darker in the light one, to reach 4.5:1.
- Search boxes and filter/sort dropdowns that had only placeholder text now have names for screen readers (58 controls, plus the top search).
- Log level and category badges are 11px instead of 9px (10px instead of 7px on phones). The Backup page's emoji asset icons are gone.

## v1.9.38 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md`.

### Changes
- **If it changes on the server, per title**: the Poster plan card has a list with **Default** (the Changed outside Simposter setting, as before) and the choices the plan allows: put our poster back (Simposter design or MediUX ranked), draw the overlays again (plans with overlays), tell me, list it, do nothing. Stored in `poster_plan_on_change` (`POST /api/poster-plan/on-change`). A title with no choice behaves exactly as before. A choice the plan doesn't offer (after switching plans) is kept but not used. With a choice, MediUX titles are now compared after a download too, and "put back" on a MediUX title sends the MediUX poster again.
- **Paused + Resume plan**: a hand send still pauses a MediUX title (that piece) or a followed set's poster, as before; the card now says **Paused: you sent this by hand** with **Resume plan** (`POST /api/poster-plan/resume`: MediUX sends its pieces again; a set is imported again and followed) and, for a set, **Keep mine** (`POST /api/poster-plan/keep-mine`).

## v1.9.37 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md`.

### Changes
- **Poster plans in the UI** (step 3 of the plan clean-up; the stored modes and the API are unchanged):
  - The editor's poster mode line is now a **Poster plan** card: **Poster from** (Simposter design, MediUX, MediUX: (creator)'s set when following one, Keep server poster), **Overlays** (the preset it draws, or "from the design's own preset"), and **If it changes on the server** (from `GET /api/poster-plan`). A change is saved as the matching mode; MediUX still waits for Apply. **Use library rules** clears a choice made by hand.
  - New names everywhere a mode is picked or shown (Batch Edit **Set poster plan...**, group rules, grid filter, card tooltips, Batch run summary): Full is **Simposter design**, Overlay only is **Server poster + overlays**, Leave alone is **Keep server poster**, MediUX first is **MediUX**, MediUX first with overlays is **MediUX + overlays**. The Batch Edit menu groups them by where the poster comes from.
  - Editor MediUX wording: **Apply MediUX now**, "MediUX sends ...".

## v1.9.36 (2026-12-10)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/poster-plans.md`.

### Internal
- **Poster plans, step 1 (no visible change)**: `backend/poster_plan.py` describes each title as three choices instead of a mode: **poster** (`design` = a Simposter template, `mediux` = best-ranked creator or one followed set, `server` = keep the server's poster), **overlays** (off, or the preset drawn), **on_change** (`put_back`, `redraw`, `notify`, `list`, `ignore`). `plan_for()` maps the stored modes and MediUX follows onto a plan, read only; `to_mode()` maps a plan back; `reconcile()` carries a plan out now by calling the existing senders. `GET /api/poster-plan`, `POST /api/poster-plan/apply`.
- `poster_mode.automatic_mode()`: the automatic-render decision taken out of `gate()` and shared with the plans, so they can't disagree. Behaviour unchanged (tests compare every mode and follow combination with `gate()` and the Changed outside Simposter handling).

## v1.9.35 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-first.md`.

### Changes
- **MediUX first set in the editor waits for Apply**: picking the mode in the editor's Poster mode menu used to start a run two seconds later, so the poster went out before you could look at the preview. The editor now sends `wait_for_apply` (`/api/poster-modes/set`); the title is marked in `mediux_first_pending` and every run skips it ("waiting for Apply") until **Apply MediUX first now** (`/api/mediux-first/apply`, now an applied run). The note says "Not sent yet" and offers Apply also when no MediUX poster is shown. Batch Edit and group rules start at once, as before. Leaving the mode clears the wait.
- "Use (preset) overlays" on a title that is still waiting only saves the choice; Apply sends it.

## v1.9.34 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-first.md`.

### Fixes
- **MediUX first with overlays drew no overlays** when the library has no auto-generate preset: the import logged "preset has no overlays" on every server and sent nothing, and the editor preview showed the plain poster without saying why.
  - The overlay preset is now resolved by `mediux_first.overlay_preset`: the preset picked for the title in the editor (new table `mediux_first_overlay`), else the library's auto-generate preset, else the preset last drawn on the title, else the one it was last sent with; the first that has overlays. It is passed to the import, so the follow keeps drawing it.
  - None has overlays: the MediUX poster isn't sent (as before) and the run's error says how to fix it; the preview note says so in orange.
  - New in the editor note: **Use {preset} overlays** (`POST /api/mediux-first/overlay-preset`) stores the editor's selected preset for the title and sends its MediUX posters again with those overlays (`refresh(resend=True)`). A preset without overlays is refused.
- The preview note names the preset whose overlays it shows and where it came from.

## v1.9.33 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-first.md`.

### Fixes
- **Editor layout with MediUX first**: the mode's note in the Current column was one long line that widened the column and pushed the preview to the side. The poster mode block now wraps at 200 px, and the note is shorter.

### Improvements
- **The editor previews what MediUX first sends** (movie and TV editors, series and each season): `POST /api/mediux-first/preview` (`mediux_first.preview`, read only) picks the best-ranked creator's poster exactly as a run would (cached sets first), with the auto-generate preset's overlays drawn on it for MediUX first with overlays. A note names the creator, their rank and the set; when no ranked creator has the piece it names the preset that makes it and the preview is the editor's own render; when MediUX can't be read it says so. It also notes a poster you sent by hand (left alone).
- **Apply MediUX first now** (`POST /api/mediux-first/apply`) replaces the Send button while the MediUX preview shows: it runs MediUX first for the title at once (asks MediUX for fresh sets); the activity pill shows it. **Preview my own render** brings back the normal preview and Send button.

## v1.9.32 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/activity-tray.md`.

### New
- **Activity tray**: a pill at the bottom right of every page while background work runs, with a progress ring, the job's name and percent, and a count of other jobs. Click it for the list (progress bar, current item, how it ended, close button). Finished jobs stay 30 s.
  - `GET /api/activity` (`backend/api/activity.py`) reads the existing status stores: Batch Edit, MediUX set/batch imports (`_batch_state`, now with a label), title card imports (label "Title cards: Show"), Poster Import, Overlay Refresh, Media Mirror, the boxset scan, the MediUX follow check (`mediux_follow.check_running`) and MediUX first (`mediux_first.current_title`). Nothing is started or stopped by it.
  - `frontend/src/stores/activity.ts` polls it (1.5 s while something runs, 10 s idle, 30 s with the tab hidden) and watches the app's own requests: starting a job polls fast at once, and imports that finish inside one request (a single MediUX set, boxset collection posters, Kometa YML overlays import) show as a job until the request returns.
  - The Batch Edit job is hidden while the existing top-right Batch Edit box is showing.

### Improvements
- **Discord notifications look nicer**: a single title now has the source on the author line, "Title (Year)" as the heading, a sentence saying what happened ("Poster sent to Plex, Jellyfin"), Library/Preset/Asset fields and the poster as the large image. Colours follow the source (manual purple, webhook blue, batch gold, others teal) and switch to orange/red on failures. Every message posts as "Simposter" with "Simposter vX.Y.Z" in the footer. Summaries (MediUX first, MediUX following, Changed outside Simposter) list titles as bullets. Apprise text messages are unchanged apart from dashes. Batch progress edits (PATCH) keep their layout.
- Em dashes removed from notification text (Media Mirror, Overlay Refresh, auto-generate summary, Apprise titles, the Apprise test error).

## v1.9.31 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-first.md`.

### Improvements
- **Notifications for MediUX first**: one Discord/Apprise summary per run (gathered over a quiet minute; the daily check sends its own at the end) listing pieces sent from MediUX and pieces made with the template. Uses the **MediUX following** toggles. The template renders' own per-title notifications (source `mediux_first`, which had no toggle and showed the raw source name) are no longer sent; History labels the source "MediUX First".
- **Title cards for new episodes** now send a MediUX following summary ("Show (2 new title cards)"); they sent none before.
- **Changed outside Simposter** notification: the text says "item(s)" (title cards are included since v1.9.29), the footer points title cards to the show's Title cards section, and the re-sent marks no longer use dashes.

## v1.9.30 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/mediux-first.md`.

### New
- **MediUX first** poster mode (`mediux`, and `mediux_overlay` for overlays on the MediUX posters), set per title or by a group rule like the other modes. `backend/mediux_first.py`:
  - Each poster (show/movie, each season the servers have) comes from the best-ranked creator in the MediUX ranking that has it; unranked creators are never used. A poster none of them has is rendered once with the group's auto-generate preset (`process_webhook_poster_generation`, source `mediux_first`, the series and the missing seasons only). Each episode's title card comes from the best-ranked creator that has it; none: the server's image stays.
  - Upgrade: a piece is re-sent when a strictly better-ranked creator has it (or any ranked creator has one that was a template render). MediUX pieces are ordinary follow rows, so the follow check keeps them current.
  - `mediux_first_pieces` records each poster's source (mediux, template, manual). A poster sent by hand (History, manual sources) or a follow dropped by hand or "Stop" is never touched again until the mode is set again. Leaving the mode drops the follows it made.
  - Runs: on entering the mode; from `poster_mode.gate` (an automatic render of the title nudges it, 1 and 15 minutes later); after library scans (cached sets only); after the daily follow check (`check_all`, 24 h set cache). MediUX unreadable: nothing happens, never a template fallback.
  - `gate()` returns Leave alone for these titles (Overlay only for pieces followed with overlays), so webhooks, auto-generate and retries don't render them. The follow check's "creator added a season / title card" sends and `title_cards.send_new_episodes` skip them (MediUX first decides by rank).
- Mode pickers (editor, Batch Edit, group rules, grid filter) list **MediUX first** and **MediUX first with overlays**; cards show a bars badge.

## v1.9.29 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/title-cards.md`.

### Fixes
- **Batch Edit (TV) sent the show's logo to every season**: with "Send logos" on, `_render_and_save_poster()` sent the show logo for each season item as well as the show. Both logo sends (multi-server sync and the direct Plex path) now need `season_index is None`.

### New
- **Title cards on Silo**: Silo servers that report `episode_stills` (`GET /admin/catalog/capabilities`) take title cards as the episode's still (`POST /admin/items/{id}/images/upload`, `type=still`). Episodes come from each season's listing (`/catalog/series/{id}/seasons/{n}/episodes`); the title window shows the still there now (`still_is_episode_still: false`, the series' art as a fallback, counts as none). An older Silo is left out as before, with a log line.
- **Title cards changed on a server are noticed**: each card sent is remembered (`title_card_sent`: image fingerprint and the server's change stamp: Plex's thumb path, Jellyfin/Emby `ImageTags.Primary`, Silo `still_thumbhash`). After each TV scan, followed shows' episodes are listed once per server (one request per show on Plex/Jellyfin/Emby, one per season on Silo); only an episode whose stamp moved has its image downloaded and compared, so a re-encode isn't reported. What happens follows **Changed outside Simposter**: Off does nothing, List logs it and marks the episode **Changed on** *server* in the title window, Notify also sends one notification, Resend puts the followed card back.

### Improvements
- The after-scan title card check runs only when the scan included TV (a movie-only Scan All skips it).
- Tautulli: an episode "added" event without `grandparent_rating_key` or `grandparent_tvdb_id` logs a line saying title cards can't be checked for it, instead of skipping silently.

## v1.9.28 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **TV editor, clicking a season re-rendered it with the wrong poster**: switching to a season you hadn't picked a poster for kept the previous season's selection when it was also in this season's list (a series textless poster shows up in every season's list with the Textless filter), and the switch re-renders, so the season's Rendered Posters thumbnail changed. `restoreSettingsForCurrent()` now gives a season (or the series) with no picked poster `seasonAutoPoster()`: the first thumbnail the left panel shows for it. The strip (`seasonRenderInputs`) and Save to Disk use the same function, so all three agree, and they now follow the source ticks and language filter as the thumbnails do (`filterPosterCandidates()`, taken out of `filteredPosters`). The series uses its show-level posters (the strip used to fall back to the poster on the server for it). A clicked or uploaded poster is remembered for its season at once (`pickPoster()`).

### Improvements
- **Add to Retry Queue** is a button in both editors' action row; the ... menu that held only it is gone.
- **Preview frame**: the preview panel drops its background and border once a poster is rendered (`.has-image`), and the TV editor's image is sized to the poster instead of a letterboxed 2:3 box. The Boxes/Guides toolbar is placed on the image's own top-right corner (`PreviewOverlay`).

## v1.9.27 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/settings-save.md`.

### Improvements
- **Template Manager, Image and logo defaults** (was Default Batch Settings, whose "Applied when a preset doesn't override" was only true for some of it). Wording and layout only; no behaviour change. Two groups:
  - **Every render**: Language preference (`pref.language`, read on every TMDb fetch), Logo source priority (`pref.logo_source`; also stamped into a preset on its first save by `_apply_global_template_defaults`) and White logo fallback (`fallback.white_logo_fallback`).
  - **Starting values**: Poster filter (stamped into a preset on save, and the editor's starting filter), Logo filter (the editor's starting filter only; no render reads it), Logo selection (stamped into a preset on save).
  - A line of help under each setting. The button is now **Save**.

## v1.9.26 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/settings-save.md`.

### Fixes
- **Settings save kept the template fallback options**: `save_ui_settings()` deletes every settings row and writes the payload back. The Settings page and the scheduler API build that payload from the `UISettings` model, which has no field for the keys written on their own with `set_setting()`, so each save erased `fallback.*` and `pref.*` (Templates page: fallback filters, logo mode, language, logo source) and `app.version`. Keys starting `app.`, `fallback.` and `pref.` are now kept unless the payload carries them. Everything else saves exactly as before.

## v1.9.25 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/title-cards.md`.

### Improvements
- **Title cards for new episodes**: a followed title-card set's cards for episodes the servers didn't have are sent when the episodes arrive, not only at the follow check. `title_cards.after_scan()` runs at the end of a TV library scan (Plex scan with its linked libraries, a Jellyfin/Emby scan, the linked-libraries scan); `title_cards.on_new_show_episodes()` runs on a Sonarr import (not Grab) and a Tautulli episode "added", 2 minutes later, with one retry 15 minutes after that when cards are still waiting for their episode. Calls for the same show are merged; one run at a time.
- Only cards nobody has sent or dropped are looked at (a card changed by hand, or Stop following title cards, is left alone). After a scan the set list comes from the local MediUX cache, however old, so a scan makes no MediUX requests; a webhook may ask MediUX once per show (the usual 24 hour cache). A show with nothing pending costs one database read; one with pending cards lists its episodes once per server.

## v1.9.24 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/title-cards.md`.

### New
- **Episode title cards from MediUX** (first step of title cards: MediUX import; rendering our own comes later). MediUX's `/seasons/{id}/assets`, which Simposter already reads for season posters, lists every episode's title cards with the set each belongs to, so the sets now carry `title_cards` (`{season: {episode: entry}}`) at no extra request. Sets with only title cards are now listed too.
- **Title window, Title cards section** (TV): one season at a time, each episode's current card (a small JPEG made from the server's image, cached until a card is sent) and, with a set that has title cards chosen and After import on, the set's card with the current one inset, a tick per episode, and **Import N title cards**. Runs in the background with progress. **Stop following title cards**. A **Title cards** filter chip in the set gallery; set cards say how many title cards they have.
- **Servers**: Plex takes a card as the episode's poster (`/library/metadata/{episode}/posters`, which sets the thumb), Jellyfin and Emby as the episode's Primary image. Episodes are listed with Plex `/allLeaves` and Jellyfin `/Items?IncludeItemTypes=Episode`. Silo is left alone.
- **Following**: one `mediux_follows` row per episode, piece `title_card`, `season_index` = season × 1000 + episode. The daily check re-sends a changed card, sends cards the creator added to a followed set, and marks removed ones as gone. Title card rows are left out of the title window's piece list and the editor's follow line.
- **Batch Edit and boxsets**: `title_card` is accepted as a piece (TV), imported per show through the same code.
- New: `backend/title_cards.py`; `GET /api/mediux-follow/title-cards`, `GET /api/title-cards/server`, `GET /api/title-cards/thumb`, `POST`/`GET /api/title-cards/import`; `list_episodes()` on the Plex and Jellyfin clients.
- Not in History (one row per poster would flood it); one log line per import.

## v1.9.23 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **Batch Edit logos on linked servers**: Batch Edit already sent the logo to every ticked server (the multi-server sync), but only the direct Plex send recorded it for drift detection and stopped a MediUX logo follow. A logo synced to Jellyfin, Emby or Silo now does both, for movies, shows and seasons (`_after_synced_logos()` in `backend/api/batch.py`; only servers whose report says the logo was sent).

## v1.9.22 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Collection posters from a boxset**: a boxset's collection sets carry the collection's own poster. The boxset window (movie libraries) now has a **Collection posters** section: the collections that match one on your library group's servers (by TMDb collection id when Simposter has looked it up, otherwise by name with a trailing "Collection" ignored, plus manual matches from Collection matching), with the others behind a "not on your servers" chip. **Also send the collection poster** (on by default when one matches) sends them after an apply; **Send collection posters now** sends them alone. They go as they are: collection posters aren't followed and get no overlays. New `POST /api/mediux-boxsets/{id}/collection-posters`; the apply takes `collection_posters`.
- **Boxsets remember the overlay preset**: an applied boxset stores the overlay preset it used (new `overlay_preset` column on `mediux_boxsets`), and the window starts on it next time.
- **Weekly boxset rescan**: a per-library switch on the Boxsets page, **Scan again every week**, off by default. A daily job scans each switched-on library whose last scan is a week old, one at a time. New table `mediux_boxset_autoscan`, `POST /api/mediux-boxsets/auto-scan`.
- **Season posters in the title window preview** (TV): After import lists the set's season posters, which come with the poster.
- **Square art and thumb art default to stock-poster** (when it exists) instead of the first preset in the list (usually simposter-main).

## v1.9.21 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **Settings Save stayed on "No Changes"**: on opening Settings, the page took its "saved" baseline only after the Plex connection test finished, which takes a few seconds with a real server. Anything changed meanwhile (adding a preferred MediUX creator, say) became part of the baseline, so Save never lit up. The baseline is now taken first and the Plex test runs after it. Also, when the settings store finished its first load after the page had opened, change tracking was switched off and never back on; it's now switched back on.
- **Two logos in Batch Edit's preview with no preset**: without a preset the preview picked any poster (movies) or the show's current poster (TV), and the template drew its logo on top of one already printed on it. With no preset it now asks for a textless poster first (falling back to the first poster as before). Batch runs always use the preset's own poster filter and were not affected. The preview endpoint now uses a `poster_filter` sent in the options when there's no preset.

## v1.9.20 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Batch Edit: Create posters / Import from MediUX**: a switch at the top of Batch Edit (movies and TV) picks one of the two. Create posters is the preset form as before. Import from MediUX replaces the "Apply MediUX sets instead" link under the Process button with its own panel: **Whose sets**, **Pieces**, **Options** and a full-width **Import** button with a progress bar. The choice is remembered in the browser.
- **Your creator order**: the MediUX import can now pick, per title, the set from the best-ranked creator in Settings → Sources (Preferred MediUX creators) that has a ticked piece, falling back to the title's most popular set (or skipping it, if that box is off). One creator and most popular are still there.
- **Skip titles that already follow a MediUX set** (on by default in the panel), so a whole library can be run again later to fill in only new titles.
- Backend: `POST /api/mediux-follow/batch` takes `source` (`creator` default, `ranking`, `popular`), `fallback_popular` and `skip_following`. Without them it behaves as before (the boxset apply uses it unchanged).

## v1.9.19 (2026-12-09)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **Sidebar library names starting with a number**: "4k movies" showed as "k movies". The sidebar strips the emoji at the start of each label using `\p{Emoji}`, which also matches the digits 0-9, `#` and `*`. It now strips only pictographic emoji (and keycap sequences such as 4️⃣), so "4k movies", "1080p" and "#1 picks" show in full.

## v1.9.18 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **Missing 4K / edition overlays after a MediUX import or boxset apply**: the library scan stores a movie's edition (from Plex's listing) but not its resolution, codecs or audio, and a cached row with only the edition counted as complete. Overlays drawn without the editor open (MediUX imports, boxsets, Overlay only redraws) then skipped every badge that needs the resolution, such as Ultra-HD and Extended-Edition-4K. A cached row now counts only when it has stream details; otherwise the full info is read from Plex once and saved. Titles opened in the editor before were already fine, which is why one of three LOTR films had the badges.
- **Editor follow line after a send**: sending a poster by hand stops following the set (as before), but the "Following <creator>'s set" line stayed until the editor was reopened. The movie and TV editors now refresh it after every send.

## v1.9.17 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Import preview in the title window**: clicking a MediUX set switches the left side to **After import**: each piece shows the set's artwork with what's on the server now in the corner. Pieces that will be imported are outlined ("Will import"); unticked ones are dimmed ("Not ticked"); pieces the set lacks keep the current art ("Not in this set, stays"). Clicking a piece there ticks or unticks it. **On your server** switches back to the editable view.
- **Faster boxset scan**: 6 titles are read at once (the same as the title window uses), and each boxset found is read straight away so its other sets need no request. 20 movies (Marvel, Star Wars and others) went from 54 s and 390 requests to 6 s and 280 requests, with the same 47 boxsets. A rate-limited title waits 20 s and is tried once more before it counts as a failure.

## v1.9.16 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Boxsets for your library**: the Boxsets page now lists every boxset the library's titles are in, as a poster gallery: title, creator, "You have 2 of its 44 movies", which titles, and an **Applied** badge. Search by boxset, creator or title; **Hide applied**. Click a card to open the boxset window and apply it. Pasting a link still works, now under "Have a MediUX link?".
- **Scan library**: MediUX can't list boxsets, so a background scan reads each title's MediUX sets and each set's boxset (movies also their collection's sets, once per collection). Progress shows on the page. Answers are kept in the database (a title for 7 days, a set's boxset for 30 days, or 7 when it has none), so a later scan only reads new or stale titles. Three titles failing in a row stops the scan; what was read is kept. One scan runs at a time.
- Backend: `POST /api/mediux-boxsets/scan`, `GET /api/mediux-boxsets/scan` (progress), `GET /api/mediux-boxsets/available`. Tables `mediux_set_groups`, `mediux_title_boxsets`, `mediux_boxset_info`.

## v1.9.15 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Title window: sets vs boxsets**: the right side is now "MediUX sets for this movie", one creator's artwork for this title. A movie that belongs to a collection gets a **Collection** section on the left: "Part of Iron Man Collection on MediUX" (linked) and the collection's boxsets, each with **Open boxset**, which opens it on the Boxsets page to see and apply the whole series. Set cards that come from a boxset are tagged "In" plus the boxset name, and the import bar says the import is for this title only, with a link to the boxset.
- Backend: `GET /api/mediux-follow/collection?tmdb_id=` returns the collection's id, name and MediUX link (TMDb `belongs_to_collection`; MediUX's movie page when TMDb can't be read).

## v1.9.14 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Pick the overlay preset for MediUX imports**: "Import with overlays" (title window), Batch Edit's MediUX apply and the boxset window now have a preset picker. It lists the poster template's presets (simposter-main, stock-poster, ...) and starts on the library's auto-generate preset. Kometa Creator presets (Plex-Requests, LEAVING-SOON) make collection art and aren't listed; a preset without overlays is listed but can't be picked.
- **The choice sticks**: when a followed set's poster changes, the overlays are drawn again with the preset last drawn on the title (the one picked at import), instead of always the library's auto-generate preset.
- Backend: `GET /api/mediux-follow/overlay-presets`; `overlay_template_id`/`overlay_preset_id` on `/mediux-follow/import`, `/mediux-follow/batch` and `/mediux-boxsets/{id}/apply` (400 for a Kometa preset, an unknown one or one without overlays). Without them, imports use the auto-generate preset as before.

## v1.9.13 (2026-12-08)

`simposter-v2` branch (cloud agent). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Fixes
- **Poster editor in the light theme**: it was unreadable (dark labels on fixed dark panels). The poster, TV and collection editors, their panels and pop-ups, and the logo, backdrop, square art and thumb art editors now use the theme's colours. Dark themes look as before; the editor's highlight colour now follows each theme's accent instead of always being teal.

### Improvements
- **Boxset window**: bigger, like the title window. Its titles are a poster gallery (backdrop inset, "Following" badge, status under each) with filters for All, Following, Not following and titles not in your library. The pieces, overlay option and Apply sit in a bar at the bottom.
- **Overlay only names its preset**: the editor's poster mode line now says which preset's overlays Simposter draws when another app changes the poster, and why ("the preset last drawn on it", "the preset it was last sent with" or "this library's auto-generate preset"), or that none is known yet. Tooltips on the mode menu, the rule help in Settings → Libraries, Batch Edit and the MediUX follow tag say which preset applies. Backend: `GET /api/overlay-only/preset`, using the same lookup the automatic redraw uses (`overlay_only.resolve_preset`, now shared). What gets drawn is unchanged.

## v1.9.12 (2026-12-08)

`simposter-v2` branch (cloud agent): title window redesign. Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Bigger, two-part title window**: it fills most of the screen. The left side, **On your server**, shows each piece at its real shape (poster 2:3 beside the backdrop and logo, square art and thumb art below), with its tick box and status on one line above it. The right side holds the MediUX sets.
- **Set gallery**: sets are shown as poster cards, with the set's backdrop and logo inset in the corner, and the creator, set name and pieces underneath. Followed sets come first, then your preferred creators in rank order (with a "Preferred #n" badge), then MediUX's own order. A search box (creator or set name) and **Has** chips (poster, backdrop, ...) filter the list.
- **Import bar**: the chosen set, what will be imported and the two import buttons sit in a bar at the bottom that is always visible. On phones it appears once a set is picked.
- Removed the empty "Title cards: coming later" tile.
- Below 1100px wide the two parts stack. Same actions, same requests: only the layout changed.

## v1.9.11 (2026-12-08)

`simposter-v2` branch (cloud agent).

### Improvements
- **Settings sections stay in view**: the left list of settings pages (Setup, Posters, System) now stays pinned while you scroll a long page. On phones, the tab bar along the top stays pinned instead.

## v1.9.10 (2026-12-08)

`simposter-v2` branch (cloud agent): Settings pages simplified. Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **Shorter pages**: every settings page was rewritten for length. Long help text is now one short line, with the detail in a tooltip. Settings you rarely change sit in folds that show their status (On/Off, Key set) while closed. The longest page, Sources, went from about 3,600px to about 1,400px; Automation, Advanced and Cleanup are about half their old height. Words on screen fell from about 3,600 to about 1,500 across all pages.
- **Save stays in reach**: the Save button sticks to the bottom of the window on every settings page.
- **Sources**: grouped into Artwork and metadata, Overlay ratings, and Lists and other services (MDBList, WeTrakr, SIMKL, Floppy, Maintainerr and the Poster API each in a fold with its status). The "coming soon" panel (AniList, MyAnimeList) was removed.
- **Automation**: the webhook secret and the URL maker are folds. Logos and Plex labels are merged into **When sending**. Renamed: "Retry until the preset can be met", "Reuse a recent poster for (days, 0 = off)".
- **Advanced**: API Source Priority first, then **Backup** (Export backup / Restore backup), **Run setup wizard**, and the other pages' settings in a fold.
- **Cleanup**: shorter copy, each server's maintenance in its own fold, and the "coming soon" ImageMaid panel removed.
- **Performance**: Rendering, Rate limits (trusted proxies in a fold) and Caches (This browser / Server).
- **Libraries**: "Force Refresh All Art" is now **Scan and re-download all art**. **Media Servers**: Radarr and Sonarr are in a fold.
- No setting was added, removed or changed in what it does; only labels, help text and layout. No change to rendered posters.

## v1.9.09 (2026-12-08)

`simposter-v2` branch (cloud agent): "Import with my overlays" now says which overlays. Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- "With overlays" on a MediUX import has always drawn the library's **auto-generate** template and preset (Settings → Libraries), but nothing said so. The title window's button now reads **Import with <preset> overlays**, with a note naming the preset and its template. Batch Edit's MediUX apply and the boxset window name it on their check box the same way.
- When the library has no auto-generate preset, the option is switched off with a note on where to set one. Before, the import went ahead, set the poster to Overlay only, and then reported "preset has no overlays".
- Backend: `GET /api/mediux-follow/overlay-preset` and `overlay_preset` in `GET /api/mediux-follow/title`. Both use the same lookup as the import (`overlay_only._group_auto_generate`, on the same copy). What gets imported or drawn is unchanged.

## v1.9.08 (2026-12-08)

`simposter-v2` branch (cloud agent): UI polish pass following the Impeccable design skill (product UI: consistency over decoration). Notes: `ai_repo/simposter/v2-notes/ui-polish.md`.

### Improvements
- **One font everywhere**: buttons, inputs, selects and text areas now use the app font (they were falling back to the browser default, Arial on Windows). One sans stack (`--font-sans`, the system UI font) and one mono stack (`--font-mono`, which replaces seven different monospace stacks).
- **Type scale**: about 40 different font sizes collapsed onto 8 tokens (`--fs-caption` 11px through `--fs-page` 24px) in every style block. Body text is 14px. Tiny 8 and 9px thumbnail badges are unchanged.
- **Editor buttons**: one primary (filled with the theme accent: Send to Media Server, Preview, Pin to Poster API) and one secondary style (outline: Save to Disk, Send Logo Only, preset save buttons, More). The orange, purple and teal colours, coloured glows and hover lift are gone, and drawn icons replace the emoji. The same applies in the TV and collection editors and the Send to Media Server dialog.
- **Title window**: each artwork tile has its name, tick box and status on one row; the thumbnail itself opens the editor and carries an **Edit** label that stays visible (no hover needed on touch screens). Section headings (Artwork, Season posters, Import from MediUX), "Stop following ticked" moved next to the Artwork heading, theme colours instead of fixed dark ones (it now follows the light theme), full screen on phones.
- No change to rendered posters (Quirk #17): only the app's own CSS and markup changed.

## v1.9.07 (2026-12-08)

`simposter-v2` branch, Phase 3 (cloud agent): MediUX boxsets. Plan: `ai_repo/simposter/plans/2026-12-08-simposter-v2-phase3-boxsets.md`; notes: `ai_repo/simposter/v2-notes/phase3.md`.

### New Features
- **Boxsets** page under each library (sidebar, below Batch Edit; `views/BoxsetsView.vue`). MediUX's public API has no boxset search, so a boxset is found from a pasted link: a boxset link, or a collection link, which lists the boxsets its sets belong to (`/collection-set/{id}` carries `group: {kind: boxset, id}`). Boxsets applied to the library are listed below.
- **Boxset window** (`components/boxsets/BoxsetWindow.vue`): the boxset's titles of this library's kind with their status (Following, Not applied, Changed by hand, Following another set, Not in your library), pick pieces, optionally add your overlays to posters, **Apply** (each title is imported from its own set in the boxset through `mediux_follow.import_set`, so it follows and updates like any followed title; runs as the background batch), and **Stop following**.
- Title window: "Part of boxset <name>" link when a followed piece's set belongs to a boxset applied to the library.
- Backend: `backend/mediux_boxset.py` (link parsing, reading `/boxsets/{id}` into one item per title, collection lookup, status, `mediux_boxsets` + `mediux_boxset_sets` tables); endpoints `GET /api/mediux-boxsets/find`, `GET /api/mediux-boxsets`, `GET /api/mediux-boxsets/{id}`, `POST /api/mediux-boxsets/{id}/apply`, `POST /api/mediux-boxsets/{id}/stop`. `apply_to_titles` takes an explicit per-title set id. An outage is reported as such (503), never as "not found".

## v1.9.06 (2026-12-08)

`simposter-v2` branch (cloud agent): menus and flow cleaned up. Notes: `ai_repo/simposter/v2-notes/ui-revamp.md`.

### Improvements
- **Sidebar**: Settings and Logs pinned at the bottom with the narrow/widen button; no empty header on desktop; each library's sub-pages always listed; the sidebar stays in view while the page scrolls.
- **Library page**: filters in one toolbar row with short labels; "Refresh Cache" and "Force Poster Refresh" moved into a **More** menu and renamed to what they do (**Reload list**, **Re-download posters on this page**). New `components/common/MoreMenu.vue`.
- **Artwork merged into the library**: a **Show** switch at the top of a library (Posters, Logos, Backdrops, Square Art, Thumb Art) replaces the separate Artwork menu entry. The artwork pages, routes and links are unchanged; nothing was removed (their missing-art filters and library-wide views aren't in the title window).
- **Settings → Sources** (was Ratings & Lists) now also holds the TMDb/TVDB/Fanart.tv keys and MediUX (moved from General) and the Poster API switch (moved from Media Servers). General is appearance and library display only.
- **Tools**: the switch groups Overlay Refresh and Media Mirror apart from Poster Import, Local Assets and Backup / Restore.
- **Page titles**: one style on every page (`.page-title`); History is titled "History".

## v1.9.05 (2026-12-08)

`simposter-v2` branch (cloud agent): tabs and menus redone, following the navigation and dark-mode guidance in github.com/owl-listener/designer-skills (the user's pick).

### Improvements
- **Settings**: the 10 tabs that ran off the screen are now a section list on the left, grouped under Setup, Posters and System, with a marker bar on the current one. Phones keep a scrolling row. Order within the list changed to match the groups; every section is the same.
- **Sidebar**: entries grouped under Libraries and Workspace; the current page has a marker bar and bold text (not colour alone); submenu current item marked with a line.
- **Tab rows** (Artwork and Tools pages, History, Logs): segmented controls instead of teal underlined tabs.
- Dark theme text is off-white rather than near-white; dropdown text follows the theme.

## v1.9.04 (2026-12-08)

`simposter-v2` branch (cloud agent): a quieter look, after the user asked for a UI that looks less AI-made (rules from github.com/nutlope/hallmark). No change to rendered posters. Notes: `ai_repo/simposter/v2-notes/ui-revamp.md`.

### Improvements
- **Frame**: the top bar, sidebar and main area sit flush with the window (hairline dividers) instead of floating rounded glass panels; flat theme backgrounds (no glow blobs); `--radius` 10px and one soft `--shadow` in every theme; `.glass` is a solid surface with no blur or hover glow.
- **Sidebar**: line icons instead of emoji (labels in App.vue keep their emoji, Sidebar maps them to icons); quiet active/hover states; no repeated name on desktop.
- **Everywhere** (mechanical sweep of component styles): `transition: all` (168) became explicit property lists; small tracked-uppercase labels (65) are now sentence case with normal spacing; two-colour gradient buttons/bars (21) are solid; gradient text (3) is solid; coloured glow shadows (5) removed; pulsing badges stopped; emoji removed from page headings; keyboard focus rings on buttons and links; `prefers-reduced-motion` honoured.
- **Library cards**: no box around each poster; flat placeholder; a 1px lift on hover.
- **Title window**: pieces without nested boxes, tags as plain coloured text.

## v1.9.03 (2026-12-08)

`simposter-v2` branch, Phase 5b (cloud agent): Batch Edit can apply MediUX sets. Notes: `ai_repo/simposter/v2-notes/phase5b.md`.

### New Features
- **Apply MediUX sets** in Movies and TV Batch Edit (`components/batch/MediuxBatchApply.vue`): under the Process button, pick pieces and optionally a creator (empty = each title's most popular set), optionally add your overlays to the poster, and apply to the selected titles. Runs in the background with per-title results. `POST/GET /api/mediux-follow/batch`, `mediux_follow.pick_set()` / `apply_to_titles()` (reuses `import_set`, so sends, History and following work as in the title window). Template rendering in Batch Edit is unchanged.

## v1.9.02 (2026-12-08)

`simposter-v2` branch, Phase 4 (cloud agent): TV shows in the title window. Notes: `ai_repo/simposter/v2-notes/phase4.md`.

### New Features
- **Title window for TV shows** (`TitleWindow.vue`, `TvShowsView.vue`): clicking a show opens the window (series poster from `/api/tv-show/{key}/poster?meta=1`, logo/backdrop/square art with `is_tv=1`, MediUX show sets). Importing the poster brings the set's season posters (existing `import_set` seasons path); a **Season posters** list shows each season's tag with **Stop**. **Edit** on the poster emits `edit-poster` and the page opens `TvShowEditorPane` the usual way through App.vue: the TV editor isn't mounted inside the window (Quirk #13). The `?edit=` deep link still opens the editor directly.

## v1.9.01 (2026-12-08)

`simposter-v2` branch, Phase 2 (cloud agent): the title window for movies. Plan: `ai_repo/simposter/plans/2026-12-08-simposter-v2-phase2-title-window.md`; notes: `ai_repo/simposter/v2-notes/phase2.md`.

### New Features
- **Title window** (`frontend/src/components/title/TitleWindow.vue`, `services/titleWindow.ts`): clicking a movie in the Movies grid opens a window with the poster, logo, backdrop, square art, thumb art and a title-cards slot. Each piece shows its current image (`/api/movie/{key}/poster?meta=1`, `/api/logo|backdrop/{key}?meta=1`, `/api/square-art/{plex key}`, `/api/thumb-art/{jellyfin/emby key}`), a follow tag and a tick box. **Edit** opens the existing editors unchanged: `EditorPane` in a full-screen layer teleported to `<body>`, `LogoEditorModal`/`BackdropEditorModal`/`SquareArtModal`/`ThumbArtModal` on top. **Import from MediUX** lists the title's sets; the ticked pieces the chosen set has are imported (as-is or with overlays on the poster) and followed. **Stop following ticked**. The `?edit=` deep link, search and History still open the editor directly.
- `GET /api/mediux-follow/title` (follow rows, the title's copies with server type, `can_take` per piece and `reasons` when no server can take one) and `GET /api/mediux-follow/sets` (a title's MediUX sets, lean: creator, title, popularity, per piece thumb and image id; no request when MediUX is off). `mediux_follow.title_targets()`.

## v1.9.0 (2026-12-08)

`simposter-v2` branch, Phase 1 (cloud agent). Following MediUX sets. Plan: `ai_repo/simposter/plans/2026-12-07-simposter-v2-phase1-following.md`; notes: `ai_repo/simposter/v2-notes/phase1.md`.

### New Features
- **Following MediUX sets** (new `backend/mediux_follow.py`, table `mediux_follows`, one row per library group, title and piece; status `following`/`dropped`/`gone`). `import_set()` sends a set's poster (and season posters), logo, backdrop, square art (Plex only) and thumb (Jellyfin/Emby only) to every copy of the title in the group, then follows each piece that went out. As-is sets poster mode Leave alone; with overlays sets Overlay only and stores the MediUX image as the clean copy. History source `mediux_follow` (`custom_posters._upload_as_is()` gained `source`).
- **Daily follow check** at 04:30 and a full one on Sundays at 05:00 (`scheduler.schedule_mediux_follow()`, only while something is followed). The daily check reads MediUX's changed-sets feed (`/feeds/media-sets/{date}`, `mediux_client.changed_set_ids()`) from the last day read (at most 14 days) and re-reads only followed sets in it; a missing or truncated day falls back to every followed set. A changed image is downloaded and sent like the import; a new season poster in a followed show set is imported and followed; a piece the creator removed is marked `gone` and nothing is sent. MediUX being down skips the run without dropping anything (`fetch_sets_now()` returns None on failure, unlike `get_*_sets()`' `[]`).
- **Manual changes stop following, per piece**: `record_poster_history()` gained `piece` and calls `mediux_follow.on_history()`; sources `manual`, `batch`, `poster_import` stop following that piece (a season send only that season). The editors' logo/backdrop/square art/thumb sends and Batch Edit's Plex logo upload call `on_manual_send()`. Automatic sources never change following.
- **Followed posters skip automatic template renders**: `poster_mode.gate()` treats a followed title as Leave alone (Overlay only when followed with overlays), unless `allow_followed=True`.
- **API** `/api/mediux-follow/item|import|drop|check` (rate limit 300/min). Editors: "Following <creator>'s set · Stop" under the current poster; in the movie editor, "Use this set and follow it" for a picked MediUX poster.
- **Notifications**: one Discord/Apprise summary per check that updated or lost something, with its own "MediUX following" toggles in Settings → Notifications (`discordNotifyMediuxFollow`/`appriseNotifyMediuxFollow`, default on).

### Improvements
- MediUX set entries carry `image_id`; cached sets without it are read again.

## v1.8.111 (2026-12-07)

### New Features
- **SVG logos** (Quirk #259): new `backend/svg_render.py` renders SVG with `resvg-py` (MIT, prebuilt wheels with resvg compiled in; no system library, unlike cairosvg's libcairo). External references (`href`/`xlink:href`, CSS `url()` other than `#id`/`data:`) are blanked and `<!ENTITY` refused before rendering; long side 2000 px, 10 MB/64 MP caps. Used first in `rendering._download_image()` (older cairosvg/resvg-binary/Inkscape fallbacks kept), in `normalize_logo_for_plex()` (uploads to every server), and in `analyze_logo_color()`; `pick_logo()` only drops SVGs when resvg-py is missing. The six front-end SVG filters are gone. `requirements.txt`: `resvg-py==0.5.0`.
- **More MediUX art** (Quirk #258): the client keeps each set's logo, square art and thumb (assets `logos`/`squareArts`/`thumbs`; images not in a set get their own `asset-{id}` entry, as MediUX logos usually are). `poster_sources.mediux_art()` ranks them like posters; the three image endpoints add MediUX logos to `logos` (at MediUX's place in the order) and return `mediux_square_art`/`mediux_thumbs`. Square Art and Thumb Art show a "Ready-made from MediUX" grid; a pick is previewed and sent as-is by URL (`art_url` / `image_url`), Save to Disk is off for it. MediUX originals are always used (AVIF and SVG included).

### Improvements
- **Faster editor open** (I/O only, nothing about rendering changes, Quirk #17): `EditorPane.vue` runs `fetchTmdbAssets()`, `fetchLabels()`, `fetchExistingPoster()`, `fetchExistingLogo()` and `presetService.load()` with `Promise.all` before applying the preset (they were awaited one after another); `TvShowEditorPane.vue` does the same after `fetchSeasons()`, with `fetchTmdbAssets()` → `fetchImagesForCurrentSeason()` kept in order. `/tmdb/{id}/images` starts TMDb images, Fanart, external ids and `mediux_art()` together once details are in; `/tmdb/tv/{id}/images` (series) starts TMDb images, external ids and MediUX together, then TVDB and Fanart together. `mediux_client._fetch()` requests assets, sets and details in parallel, then every season's assets (6 at a time). Interstellar's image list: 1.51 s → 0.40 s cold.

### Bug Fixes
- **API Priority Order never loaded** (`SettingsView.vue`): the page's local `apiOrder` started as the default and was never filled from the store, so the saved order showed as the default after a reload and the next save on any tab wrote the default back. `loadLocalSettings()` now copies it in.
- **MediUX outages blocked the poster list**: a 503 now fails at once (429 gets one retry, ≤3 s, timeout 10 s); a failed title is skipped for 10 minutes; 3 failing titles in a row pause MediUX for 5 minutes (a success or a passing Test resets it). Found when the editor took 85 s to list posters while MediUX's API was down.

## v1.8.110 (2026-12-07)

### Bug Fixes
- **MediUX's new API** (Quirk #258): the old `images.mediux.io/graphql` answered 502 on every request (MediUX moved to a public REST API, `api.mediux.io`, docs at docs.mediux.io/api). `mediux_client.py` rewritten: `GET /{movies|shows}/tmdb/{id}` (302 to the MediUX id), `/{family}/{id}/assets` (posters/backdrops grouped by `set.id`, collection sets included), `/{family}/{id}/sets` and, for a film, its collection's `/collections/{id}/sets` (download counts → `popularity`), `/shows/{id}` + `/seasons/{id}/assets` (season posters). No key, no query strings, 429/503 retried with `Retry-After`. Same output shape for `get_movie_sets()`/`get_show_sets()`. Images on `img.mediux.io/assets/original/{id}.{ext}` (non-png/jpg/webp originals use `/assets/jpg/{id}.jpg`), thumbs `/assets/w300/{id}.avif`. `translate_legacy()` maps old `images.mediux.io/assets/{id}` URLs (ids carried over) in `_download_image()` and the logo/backdrop/overlay-only fetches; `/api/mediux/image` now redirects old links. New `mediux.enabled` setting replaces the key requirement; `mediux_rest_api_v1` turns it on for installs with a saved key and clears `mediux_sets`. The Test button checks the connection.

### Improvements
- Settings → Ratings & Lists: "Use MediUX poster sets" switch instead of the key field (`mediux.enabled`); API Priority Order says "off" instead of "needs a key". Docs updated.
- **Fallback summary** in Template Manager's Fallback tab (`PresetEditForm.vue` `fallbackSummary`): one line per poster/logo rule, the retry-queue note, and warnings for a deleted fallback preset or Textless with MediUX first in `apiOrder`.
- **Retry Queue**: a plain explanation per reason (`getRetryReasonHelp()`), and "Next automatic check" from `GET /api/retry-queue`'s new `next_run` (the `poster_retry_job` time, only when `retryUntilTemplateMet` is on).
- Jellyfin `Fields`: dropped `ProductionYear`, `CommunityRating`, `CriticRating`, `IndexNumber` (not `ItemFields` names; `DtoService` always returns them).

## v1.8.109 (2026-12-07)

### Bug Fixes
- **Logo fallback for TV series and seasons** (Quirk #257): `select_tv_series_assets()` and `select_tv_season_assets()` (`backend/tmdb_render.py`) now apply `fallbackLogoAction` (template / skip / continue) when no logo is found, the logo mode isn't "none" and the poster step didn't already switch presets, like `select_movie_assets()`. Template: fallback preset's options merged with `merge_fallback_options()` (seasons resolve the fallback preset's season options against its base), poster re-picked with its filter, logo re-picked with its logo mode. Skip returns `skipped_no_logo`. Both TV call sites in `batch.py` pass `logo_fallback_used/template/preset` to `_render_and_save_poster()` (so the title stays in the retry queue); the season loop reports `skip_status`. The Poster API gets it through the shared function.

### Improvements
- `docs/COLLECTIONS_AND_POSTERS.md`: "How a poster and logo are picked" section with `images/how-fallbacks-work.png` and a Mermaid flowchart.

## v1.8.108 (2026-12-04)

### New Features
- **First run for a library group** (Quirk #256): `backend/first_run.py` + `/api/first-run/plan|start|status` run one Batch Edit per chosen group in the background (waits for the library scan first); new wizard step `firstrun` (`FirstRunStep.vue`) with New titles only / Make posters for everything / Overlays on the current posters per group; `App.vue` re-attaches the batch poller for each group.
- **TV library collections** (Quirk #254): `/api/collections` takes `media_type` (`movie`/`tv`), the Plex scan reads TV libraries' collections, Jellyfin/Emby/Silo TV scans get a collections pass, scan progress counts them, and `/collection-matching` takes `media_type`. New `tv-collections` route and sidebar entry; `CollectionsView.vue` uses the TV library list and TV library group on it. Media Mirror mirrors a TV group's collections too (`tv_collection`), and a TV collection's editors use its member shows' posters, backdrops and logos (`/api/collection/{key}/movies` now returns shows with a `media_type`).

### Bug Fixes
- **Cache growth** (Quirk #255): Cleanup gains `poster_renders` (resend copies), `drift_sent` (kept Put back copies) and `history_thumbnails` categories, all orphan-based (`db.get_all_item_keys()` also counts collections, seasons and tracked overlay posters; thumbnails newer than an hour are skipped); trimming old History entries moves their thumbnails to the trash batch and restore puts them back. The three are in the scheduled-cleanup defaults (an existing schedule keeps its own ticked list). `drift_sent` copies are stored shrunk (`sent_backdrop` 1920 px JPEG, `sent_logo` 800 px PNG) and existing ones shrunk once (`drift_sent_shrink_v1`).
- History shows `scheduled` Overlay Refresh rows as "Scheduled" (styled like Auto, included in the Auto filter) and user-started runs as "Refresh (manual)"; they fell through to "Manual".

## v1.8.106 (2026-12-02)

### Improvements
- **Batch Edit run summary on the server** (Quirk #253, spec `ai_repo/simposter/specs/2026-12-01-batch-run-summary-design.md`): new table `batch_runs` (`backend/batch_runs.py`), one row per Batch Edit run, written as `running` at the start of `_execute_batch()` and updated at the end with counts and a per-item summary (`items_json`); leftover `running` rows become `interrupted` at startup; the newest 10 per (media type, library, server) are kept. `GET /api/batch-runs?media_type=&library_id=&server_id=` and `GET /api/batch-runs/{id}`; `batch-progress` and the batch POST responses include `run_id`. A second batch while one is running is a 409. Each item records every requested server's poster and logo outcome (sent / not sent / not on server / failed, with the reason): `sync_render_to_linked_servers()` gained an optional `report` list (return value unchanged; poster and logo are now uploaded in separate tries, so a failed poster no longer stops the logo), the direct Plex uploads record theirs, and overlay-only items are converted from `apply_for_title()`'s results. TV seasons carry their own entries. Recording failures only log.
- Both Batch Edit pages use a new shared `BatchRunSummary.vue` instead of the browser-only results panel (`localStorage` keys dropped): latest run for the library, run picker, "needs attention" view by default, Show all / Fallbacks / Skipped / Stopped toggles, a note while a batch is running and for interrupted runs.
- A Plex logo upload that answers an error status is now treated as failed (it used to be recorded as sent).

## v1.8.105 (2026-12-01)

### Improvements
- **Overlay only titles with no earlier send** (Quirk #252): when a scan sees a new poster version on an Overlay only title that has no drift fingerprint (Simposter never sent it anything), `poster_drift.check_after_download()` now calls `overlay_only.on_external_poster()`: the poster is assumed clean, kept as the clean copy, and the overlays are applied with the group's auto-generate preset (or the last send's). Runs even with the drift action set to Off, never lists the title under Changed Outside Simposter. The first scan after upgrading only records versions, so nothing fires on upgrade. Season posters aren't checked by scans, so they aren't covered. A title Simposter sent before drift fingerprints existed (pre-v1.8.11) is skipped, since its poster is Simposter's own and may already carry overlays.

## v1.8.104 (2026-12-01)

### Improvements
- **Setup wizard Silo form**: a Profile PIN field (sent as `pin` to `/api/media-server/test-connection` and saved on the server entry; a masked PIN is prefilled on a re-run and cleared when the address changes, like the API key) and a line saying to create the key on an admin account with no permissions ticked and not tied to a profile. Settings → Media Servers already had both (Quirk #243).

## v1.8.103 (2026-12-01)

### Improvements
- **Dependency updates** (the open Dependabot PRs): fastapi 0.162.3 → 0.165.0 (starlette 1.10.0), numpy 2.5.5, pydantic-settings 2.16.3, python-multipart 0.0.34, PyYAML 6.0.4; vue 3.5.46, postcss 8.5.34, prettier 3.10.1 (still pinned exactly), @tsconfig/node24 24.0.6, @types/node 26.6.11; `npm audit fix` cleared cross-spawn (via npm-run-all) and minimatch, dev tooling only. Checked on Python 3.12 with the local tests (133 passed), a backend start against an empty config (settings, presets, version, overlays, movies, upload all 200), `vue-tsc --build --force` and `npm run build`.

## v1.8.102 (2026-11-30) — `dev-mediux` branch

### New Features
- **Overlay sharing** (Quirk #251) — new `backend/api/overlay_share.py`: `POST /api/overlay-configs/share-info`, `/share` (a `.yml`, or a `.zip` with `overlay.yml`, `assets/`, `fonts/` when uploaded images or fonts Simposter can't download are needed), `/import-file` (multipart `file`, form `replace`) and `/import-text` (`{yaml, replace}`). Format: top-level `simposter_overlays: 1`, `exported_with`, `overlays` (id, name, streaming_region, notes, conditions, elements), `assets`, `fonts`. A Kometa file is refused with a pointer to Import Kometa; a newer format version is refused. Import reuses an identical overlay or existing image, saves a different overlay with the same id as a copy named "(imported)", or overwrites it in place with `replace` (their notes included). Importing the same conflicting file again reuses the copy made last time. Every overlay entry is checked before anything is written (string ids/names, layers and rules must be lists of objects, YAML aliases refused), so a bad file is a 400 with nothing saved. Zip import only reads the files the YAML names (200 MB upload, 50 MB per entry); a font already present is never overwritten.
- Overlay Manager: a Share button per overlay, checkboxes with "Share N selected", and an Import overlay button (file or pasted YAML).

### Improvements
- `overlay_bundle.restore_bundle()` is split into `restore_assets()` and `restore_config()` (preset import behaves as before). Font helpers shared by preset and overlay sharing moved to `backend/share_fonts.py`.

## v1.8.101 (2026-11-29) — `dev-mediux` branch

### Improvements
- **No downgrade for mixed retry rows** — a retry row with another reason plus a MediUX creator wait now passes `mediux_no_downgrade` (`mediux_ranking.retry_kwargs()`), and `mediux_ranking.guard_blocks()` refuses a lower-ranked creator's poster for it (creator-only rows still need a strictly better one, `mediux_guard`). Both render paths use `guard_blocks()`.
- The "still needs_retry and send_only_if_ideal" log line is no longer printed when only the creator guard held the upload back.
- Settings → General's "MediUX isn't first" note reads the page's staged API Priority Order (new `apiOrder` prop on `GeneralTab.vue`), so it follows unsaved edits.
- `tests/test_mediux_client.py` sample data uses MediUX's real `iso_639_1` field name (the code was fixed in `da36125`, the test wasn't).

## v1.8.100 (2026-11-29) — `dev-mediux` branch

### New Features
- **MediUX creator ranking** (stage 2, Quirk #250) — `mediux.creatorRanking` (up to 5 usernames, best first, case-insensitive), `mediux.retryUnranked` (default off) and `mediux.retryUnrankedDays` (default 90, 1-365). New `backend/mediux_ranking.py`: ranked creators' sets come first in every MediUX candidate list (language-first inside each rank), `wait_for()`/`is_upgrade()`, and `precheck()` for the retry job. Batch results carry `mediux_wait`/`mediux_creator`/`mediux_source`/`mediux_sent` (series poster only for TV); a creator-wait retry passes `mediux_guard`/`mediux_sent_creator`, and the render won't upload anything not strictly better ranked. The retry job and Retry Now check MediUX's 24 h cache first and only render when a better-ranked set exists; skipped checks don't count as attempts. Ranked creators only apply when MediUX comes at or before the poster's source in `apiOrder`; textless picks never wait.
- **Retry queue** — new columns `creator_wait`, `sent_creator`, `sent_source`; reason `mediux_creator` for rows that only wait for a creator. New `backend/retry_queue.py` (`apply_result()`) is used by batch, webhooks and auto-generate instead of each building rows itself. Batch Edit now also removes a row whose new render needs nothing, when the batch uploads something (webhooks/auto-generate already did); a save-only batch leaves the queue alone.
- Settings → General: preferred creators list and the unranked option; History → Retry Queue shows the creator a title waits to replace. Poster API render hash includes the ranking.

## v1.8.99 (2026-11-26) — `dev-mediux` branch

### New Features
- **MediUX as a poster source** — `UISettings.mediux.apiKey` (masked, string-only, redacted in logs; blank by default, no key shipped), `POST /api/test-mediux` (`GET images.mediux.io/users/me`). New `backend/mediux_client.py`: GraphQL `POST https://images.mediux.io/graphql` with a Bearer key (query shapes from mediux-team/AURA), sets sorted by popularity then `date_updated`, 24 h cache in table `mediux_sets` (empty results cached, errors not), one request per title under concurrency, 429 retry (2 s, 5 s, `Retry-After` ≤ 15 s). MediUX entries have `has_text: true`, `source: "mediux"`, `mediux_creator`, `mediux_set_id`. Images: `rendering._download_image()` adds the key only on `images.mediux.io` hops (`safe_get(headers_for=...)`, so a redirect elsewhere never gets it; also wired into overlay-only source art and media-server/Plex sends from a URL); the browser loads them through `GET /api/mediux/image` (disk cache `config/cache/mediux/`, 15 MB cap, rate limit 1500/min). Frontend: key + Test in Settings → General, MediUX in the API Priority Order (greyed until a key is saved), a MediUX source checkbox and creator badge in the editors and image pickers.

### Improvements
- **Source order drives every poster pick** — new `backend/poster_sources.py` (`source_order()`, `movie_posters()`, `series_posters()`, `season_posters()`) builds candidates in `apiOrder`; used by `tmdb_render` (batch, webhooks, auto-generate, retries, Poster API), `preview.py`, the editor image endpoints and `GET /tv-show/{key}/select-poster` (Batch Edit TV preview). Automated paths pass `stop_when=<filter>` so later sources are only fetched when needed. TMDb errors still fail the render as before. Logos unchanged.
- **Order migration** (`applied_migrations` `api_order_mediux`): the untouched default `["tmdb","fanart","tvdb"]` (or none) becomes `["tmdb","tvdb","fanart","mediux"]`, matching what automation used before; any other order keeps its order with `mediux` appended.
- **TV seasons follow the show's MediUX set** — the series pick's set id is passed to season renders; a season rendered alone re-derives it from the series pick with the preset's series filter (none when the show has a Poster Import poster).
- **Poster API** `preset_hash()` includes the source order, so cached renders refresh after a key or order change.

## v1.8.98 (2026-11-25) — `dev-silo` branch

### Improvements
- **Auto-generate notifications merged** — from the user's Unraid log: Aura regenerates its "next episode" posters on ~20 overlay-only shows twice a day, and each scan put the overlays back on Plex, Jellyfin and Silo with one notification per title per server (37 at 00:55). `send_discord_notification()`/`send_apprise_notification()` (`backend/api/notifications.py`) now queue `source="auto_generate"` sends per channel, merged by title+year (servers combined); after 90 s with nothing new (at most 10 min after the first) one title sends the normal notification and several send one summary (`_auto_summary()`: titles with their servers, Library/Preset/Action, first poster attached). The old functions are `_send_discord_single()`/`_send_apprise_single()`; other sources are unchanged. Queued notifications are flushed at shutdown (`atexit`).

### Bug Fixes
- **Silo collection posters never loaded** (v1.8.97 only fixed the filter) — checked live against the user's Silo: `GET /admin/collections/{id}` returns an empty `poster_url`/`backdrop_url`, so `SiloClient.download_image()` never had a link and all 55 collections kept the fetch-on-demand URL. Only the list (`GET /admin/collections?library_id=`) carries the signed links (poster `w300` webp, backdrop `w1280`; other sizes 404 and `image_size` is refused with 422). `download_image()` now falls back to the list entry (`_collection_from_list()`, cached 60 s per server+library, so a page of posters makes one list call). Verified: 55/55 downloaded with one list call.
- **Collection posters cached and kept up to date by scans** — the Plex scan downloaded a collection poster once and never re-checked it; Jellyfin/Emby/Silo scans didn't download them at all (fetched on first view, then never re-checked). New `movies.cache_collection_poster()` keeps the cached copy while the server's poster version is unchanged, else downloads it. Versions come from the collection listings: Plex `thumb` path, Jellyfin `ImageTags.Primary`, Silo artwork path hash (`image_version` on each listing entry). Used by the Plex scan's collection loop and by `_cache_collection_posters()` in `_scan_one_collection_library()` (6 at a time, one log line per library). Verified on a DB copy against the user's Jellyfin and Silo: 147/147 cached, second scan 0.3 s with no downloads, a changed version re-downloaded once.

## v1.8.97 (2026-11-24) — `dev-silo` branch

### Bug Fixes
- **Silo collections missing from the Collections page** — on the user's Unraid DB all 55 Silo collections are stored, but each has the same title as a Plex collection, so with the group's Merge items on `_dedupe_collections_by_title()` folds them into the Plex cards (Silo only in `also_on`). The page's server filter (`CollectionsView.vue`) only offered servers that won a card, so Silo never appeared. It now offers every server in a card's `server_id` + `also_on`, and filtering to one shows each matching card as that server's copy (`asServerCopy()`: its key from `other_servers`, its poster, the shown copy moved into `also_on`/`other_servers`). Frontend only.

## v1.8.96 (2026-11-24) — `dev-silo` branch

### Bug Fixes
- **Overlay Refresh covers every copy in a library group** — it only refreshed copies with an `overlay_state` row, and copies sent before v1.8.93 (scan/webhook syncs) or by Media Mirror had none, so they kept an old overlay (e.g. The Debut on Jellyfin without its "upcoming" frame). New `overlay_refresh.adopt_group_copies()`, run at the start of every refresh/check run: for each tracked movie or show, every same-TMDb-id copy on the group's other members without a row gets one copied from the tracked copy. When both copies' recorded poster fingerprints match it's stored as up to date; otherwise it's marked `_adopted` and the run sends it once (reason "wasn't kept up to date before"). Seasons, collections and overlay-only titles are not copied. On the user's Unraid DB copy: 704 copies picked up, 71 to send.

## v1.8.95 (2026-11-24) — `dev-silo` branch

### New Features
- **Live files from a link** — new `backend/remote_files.py`: a live file (Poster Import or live Kometa overlay file) can be `https://…` (GitHub `blob` links turned into raw files) or Kometa's `git: <path>` (`raw.githubusercontent.com/Kometa-Team/Community-Configs/master/<path>.yml`, as Kometa's `modules/github.py` builds it; `repo:` is refused, it needs Kometa's `custom_repo`). Fetched with `safe_get(strict=True)`, 5 MB cap, HTML pages rejected, `If-None-Match` with the stored ETag (table `remote_file_cache` keeps the last copy). Overlay files' images named by path are looked for relative to the link (`remote_files.image_finder()`). `live_kometa.validate_source()/read_source()/source_name()` are shared by both.
- **Changed Outside Simposter list view** — Cards/List toggle (`localStorage` `simposter-drift-view`). List rows group a title's server copies per library group and asset type (`frontend/src/services/driftRows.ts` `buildDriftRows()`); multi-select with bulk Put back (asks first) and Keep, run 3 at a time through the existing per-item endpoints (`runLimited()`), with a summary naming each failure. The card moved to `components/history/DriftCopyCard.vue` and is shared by both views. No backend change.
- **Ask before applying** — `require_approval` on both live-file types. Overlay files: a changed file sets `pending_hash` and keeps the current overlay until `POST /live-kometa-files/{id}/sync?approve=true`. Poster Import files: new/changed titles are stored in `pending_json` and listed; `?approve=true` imports them. A first import of a new overlay file is not held (there's no overlay yet).

## v1.8.94 (2026-11-24) — `dev-silo` branch

### New Features
- **Poster Import** — Tools → Poster Import per library (`PosterImportView.vue`, routes `poster-import`/`tv-poster-import`). Reads Kometa metadata files (`metadata:`/`collections:`, keyed by TMDb id, shows by TVDB id, or by title with `title:`/`year:`) and TPDbCollectionMaker output (keyed by title, `seasons:`); matches titles in the library group (id, else normalized title + year; ambiguous titles are reported) and collections by name. Each linked image is downloaded once (spaced 0.5 s apart, SSRF-checked, 25 MB cap) into `config/cache/custom_posters/`. Modes: render with a preset (Full), Overlay only, or upload as-is and set Leave alone; collections are always uploaded as-is. Backend `backend/custom_posters.py`, `backend/api/poster_import.py`.
- **Imported posters stay the title's art** — table `custom_posters`; `tmdb_render.custom_poster_override()` makes every movie/series/season selection use the imported poster over TMDb's (filters and poster fallbacks don't apply to it), `rendering._download_image()` reads it from disk, and `overlay_only.resolve_base()` uses it as the base.
- **Live poster files** — table `poster_import_files`, scheduler jobs `poster_import_<id>` (restored at startup). A changed file applies only entries that are new or whose links changed; failed entries are tried again next time; removed entries are left as they are.
- `process_single_movie_poster()`/`process_single_tv_show_poster()` take explicit `targets`/`source_server_id`.
- History shows these sends as source "Import".

### Improvements
- **Overlay only sends run per server in parallel** — `overlay_only.apply_for_title()` rendered, uploaded and verified each server copy one after another (~5 s each for a 5.5 MB poster, so ~15 s for Plex + Silo + Jellyfin). Copies now run in a thread pool (up to 4); results keep the copies' order. Rendering and encoding are unchanged.
- **Remove overlays covers every server** — `/api/overlay-only/remove-overlays` only removed the overlays on the copy shown in the editor. It now also finds the other tracked copies of the same title/season in the library group (`overlay_state` by TMDb id + season, limited to the group's member libraries) and removes them in parallel; the response lists `removed_from`/`failed`.
- **Editor Overlay only send in parallel** — `/api/overlay-only/send` had its own one-at-a-time loop over targets (not `apply_for_title()`); it now uses a thread pool too.
- **Poster Import progress** — the status is set to running before the worker thread starts (`custom_posters.mark_starting()`), so the page's first poll no longer sees "idle" and stops polling; the Import button shows the count and a progress bar sits under it.

## v1.8.93 (2026-11-23) — `dev-silo` branch

### Bug Fixes
- **Scan progress** — every stage of a scan overwrote `scan_status.total/processed` with its own scale: the bar stayed at 0% during Plex label fetching, and each linked Jellyfin/Emby/Silo library reset it to 0% (`_fetch_art_and_media_info_for_scan()` set `total` to its item count); a Jellyfin/Silo-only scan went "1/2" → item counts → "1/2". New `backend/scan_progress.py` is the only writer of `total`/`processed`: a scan starts with a total in work units (Plex movie 5, show/collection/linked item 1, linked libraries sized from their last scan's counts via `db.count_cached_items()`/`media_server.linked_scan_budget()`), each stage takes a `phase()` that `resize()`s to its real size, and `processed` only moves forward.
- **Linked libraries scanned twice from Settings** — `SettingsView.scanLibrary()` called `/scan-linked` after `/api/scan-library`, which already scans them (Quirk #146), so they were scanned again after the popup said done. Removed; `/api/scan-library` returns `linked_errors` for Settings to show.
- **A second scan request failed the running scan** — the 409 was raised inside the scan's `try`, whose error handler set the shared status to "error". The check is now outside it.
- **Popup froze at scan start** — the Plex scan only set "running" after listing every library, so the popup's first poll could see the previous scan's "done" and stop polling. It now reports running immediately.
- **Reuse cached poster ignored overlays** — `batch.py`'s reuse-by-TMDb-id shortcut (Quirk #41) re-sent a render cached under an older item id, untouched. When the new id is a different file (UMTK placeholder replaced by the real file, a Radarr upgrade), overlays like "upcoming", quality and ratings can differ. New `resend_policy.reuse_check()` refuses the shortcut when the preset draws overlays (same rule as the resend shortcut, Quirk #199), in both the movie and TV paths.
- **Reused cached posters skipped the retry queue** — the reuse shortcut always reported `needs_retry: False`. `save_render_cache_by_tmdb(..., info=)` now writes a `.json` next to the cached poster (template, preset, source, needs_retry, reason); batch sends and manual Plex sends (source `manual`, not seasons) write it. `reused_poster_retry()` (batch.py) marks a reuse as needing a retry when the cached poster was a fallback or another template/preset, unless it was manual; posters cached before this read the same from History (`db.get_last_render_info_for_tmdb()`, by item id or cached title). The reuse's History row records the preset the poster was really made with, and a reuse with only a rating key for a title now looks the title up.
- **Synced copies not tracked by Overlay Refresh** — `_sync_poster_to_other_servers()`, its follow-up queue and `auto_generate._deliver_cached_plex_render()` uploaded the Plex poster to Jellyfin/Emby/Silo without an `overlay_state` row, so Overlay Refresh never updated those copies. New `overlay_refresh.track_synced_copy()` records each copy from the Plex copy's tracked render.

### Improvements
- Scan popup shows a percentage (the counts are work units now) and polls every second.

## v1.8.92 (2026-11-23) — `dev-silo` branch

### New Features
- **Silo profile PIN** — Silo reads the catalog as the primary profile (`X-Profile-Id`); a profile with `has_pin` also needs `X-Profile-Token` from `POST /profiles/{id}/verify-pin`. Optional `pin` on the Silo media server entry (masked on read, kept only for the same address, removed from database exports without keys). The client verifies once, caches the token per server and profile until `expires_at`, never sends a PIN Silo rejected again (Silo locks the profile for 5 minutes after 5 wrong tries) and reports a 429 lock. Test Connection names the profile.
- **Silo audio language** — the admin listing has no audio tracks; `get_item_metadata()` reads `/catalog/items/{id}` and takes this library's file (matched by `file_id`), default track else first. A one-time migration (`silo_audio_language_v1`) clears Silo's stored scan Etags so the next scan fetches it for every movie.

### Bug Fixes
- **Silo TV shows had no file path** — Silo lists no files for a series. `list_items()` and `get_folder_name()` take the show folder from an episode's path (one level up from a `Season N`/`Specials` folder).
- **Silo collections without a poster** — `list_collections()` reports `has_poster` (Silo's `poster_url`); a collection without one is stored and returned with poster `""` (not `None`, which the cache write ignores), so the grid shows its placeholder instead of requesting a poster that 404s. `MovieCard` no longer sets `url(null)` as a background.
- **Scan re-sent a season a webhook already sent** — `_deliver_cached_plex_render()` now skips targets `poster_already_sent()` covers.
- **Overlay only on every episode import** — `apply_for_item()` skips the upload when the server still shows Simposter's own overlaid poster and the new render's sha256 equals the last one sent there (new table `overlay_only_hashes`); `apply_for_title()` sends one notification per title (servers in "Also synced to"); Overlay Refresh's per-item overlay-only call no longer notifies (the run has its own summary).

### Improvements
- **Silo API keys** — the Silo section says to create the key on an admin account with no permissions ticked (full access) and not tied to a profile; a key with permissions ticked can't upload images (Silo admits scoped keys only to the routes their scopes name). Test Connection reports such a key (403 on `admin/collections/capabilities`); listings retry without `include_file_paths` after a 403.
- **Silo ids checked before they go into a URL** — the Silo client refuses an item id with anything but letters, digits, `-` and `_` (a `/` or `..` could have reached another Silo admin route).
- **Silo in more than one library group** — Settings → Media Servers and the library group cards note that Silo keeps one poster, logo and backdrop per title for all its libraries.

## v1.8.91 (2026-11-22) — `dev-silo` branch

### New Features
- **Silo collections** — Silo's `/catalog/box-sets` is a search (`q` is required), so the old listing always failed (error swallowed) and Collections stayed empty; Silo also has no upload route for TMDb box sets. `SiloClient.list_collections()` now lists Silo's curated library collections (`GET /admin/collections?library_id=`), keyed `collection-<id>@silo-<lib>`; members come from `GET /library/{lib}/collections/{id}/items`; posters/backdrops upload with `PUT /admin/collections/{id}/poster|backdrop` (multipart `image`) and download from the collection's `poster_url`/`backdrop_url`. Send is enabled for Silo collections in the Simposter and Kometa Creators (Send Logo stays off: no logo slot). A list failure is logged as a warning. Checked against Silo's source (2026-11-22); Posterizarr uses the same routes.

### Bug Fixes
- **TV editor multi-season send sent the series poster** — the send loops switched the editor to each season and read the live `selectedPoster`/`lastPreview`; `restoreSettingsForKey()` only sets a poster for a season opened before, so others kept the previous item's (series) poster, and the `watch(currentSeason)` handler re-rendered in the middle of the loop. New `seasonRenderInputs()` (what `renderAllSelectedSeasons()` renders for a season, now shared) and `sendItemFor()`: each item is sent from its own background/logo/options and its strip image (cached, or rendered from the same inputs); the editor no longer switches context. Both the multi-server loop and the Plex-only loop.
- **`/api/plex/send` ignored a preset's season options** — it merged only the base options, while `/api/preview` uses `resolve_season_options()` for a season. Now the same when `season_index` or `season_text` is set.
- **No Logo was only honored by `/api/preview`** — the renderer draws any `logo_url` it gets; only `/api/preview` dropped it for `logo_mode: none`. `render_poster_image()` and `render_with_overlay_cache()` now do it themselves, so Plex sends, editor re-renders for other servers, Overlay Refresh and Save to Disk match the preview (seasons sent with the strip's inputs got the series logo over their text).
- **TMDb id used as a TVDB id** — five `external_ids.get("tvdb_id") or external_ids.get("id")` fallbacks (`batch.py`, `preview.py`, `tv_shows.py` ×3) used TMDb's own id when TMDb has no TVDB id (Quirk #217's "pre-existing bug 2").

### Improvements
- **Plex dropping TheTVDB (Dec 3, 2026)** — shows Plex matches afterwards may have no `tvdb://` id. `find_plex_show_by_tvdb_id()` also matches `tmdb://` (id passed in or from new `tmdb_client.find_tmdb_tv_id_by_tvdb()`, TMDb `/find?external_source=tvdb_id`); `PlexClient`/`JellyfinClient.find_item_by_external_id()` match a show by TVDB id, else TMDb id.

## v1.8.90 (2026-11-20) — `dev-silo` branch

### New Features
- **Silo media server** — new `backend/media_server/silo_client.py` (`SiloClient`), on Silo's own `/api/v2` with an admin API key (`Authorization: Bearer`, plus `X-Profile-Id` on catalog reads). Libraries are reported as `silo-<id>` and items as `<content_id>@silo-<library>`, so a title in two Silo libraries gets one cache row per library (media info from that library's version) while Silo keeps one shared poster; after an upload the sibling copies get the same drift fingerprint and cached image (`db.get_silo_sibling_keys()`). Scans read `admin/catalog/items` (paged, 200 max) with a listing-based etag, episodes once per library for show/season quality, and ratings as server type `silo`. Uploads: poster/backdrop/logo (seasons poster/backdrop); square art, thumb art, season logos and box sets raise `NotImplementedError`. Requests are paced to 15/s per server and a 429 waits `Retry-After` (Silo's default API-key limit is 20/s, 1200/min). Registry, Test Connection, ratings source `silo`, and a 400 for a second Silo server.
- **Logo/backdrop changes in Silo** — the admin listing has no logo/backdrop links, so `list_items()` also pages `POST /catalog/query` (100 per request, `logo_url`/`backdrop_url`) for `logo_version`/`backdrop_version`, also part of the etag. Checked on the owner's server: 593 movies in 0.6 s.
- **Frontend** — Silo section in Settings → Media Servers (replacing the "Future update" placeholder; one server only), the wizard's Connect step, library group cards, labels and Silo's own app icon (`frontend/public/icons/silo.svg`, a rounded tile of Silo's `silo-icon-1024.png`). Thumb Art (page, Artwork tab, Media Mirror) only counts Jellyfin/Emby copies. Send/Send Logo are disabled with an explanation for Silo collections. The Silo section notes turning off Silo's own card overlays.
- **"Media server" overlay rule** — new condition field `media_server` (values: a server id, or a type `plex`/`jellyfin`/`emby`/`silo`; the context holds `[id, type]`). Only evaluated when an overlay uses it (`needed_data()`; derived from the render's `metadata.media_server`, else the rating key's server). Every multi-server send draws once per distinct result (`overlay_engine.media_server_outcome()`): Batch Edit (`batch._per_server_poster()` → `sync_render_to_linked_servers(poster_for_server=…)`), webhook cross-sync, its follow-up queue and the scan's cached-Plex delivery (`overlay_refresh.render_for_server()`, from the Plex copy's tracked render), Media Mirror posters, and the editor's Jellyfin/Emby/Silo sends (`_editor_render_for_server()`). Overlay Refresh records and checks each server copy with its own server. Overlay Manager: field under Item (servers by name, then "Any … server"), and a **Sending to** preview value.

### Bug Fixes
- **Logos page couldn't fetch a logo again** — its Refresh only re-reads the list, and `/api/logo/{key}?force_refresh=1` re-downloaded the file but never updated the saved `logo_url` (its `v=` stamp), so the browser kept the old image. `api_logo()` now updates it (like `api_backdrop()`) and has `meta=1`; the Logos page gained a per-card refresh button like Backdrops.
- **Media Mirror's copies didn't show in Simposter** — after uploading to the target server, the mirror never updated Simposter's own cached poster/logo/backdrop for the target item, so the Movies/Logos/Backdrops pages kept the old image until the target's next scan (any target type; reported with a Silo target, where the images were confirmed on Silo). New `media_server_send.refresh_local_art_cache()`, called after each successful mirror upload and by the Silo client for sibling copies.
- **Silo items wouldn't open in the editor** — `validate_rating_key()` only allowed letters, digits, `-` and `_`, so every `@` Silo key got a 400 from `/api/movie/{key}/tmdb` and `/labels`; without the TMDb id the editor loaded no images and never previewed. `@` is now allowed.
- **Silo box sets** — the client asked for 200 box sets; Silo's maximum is 20 (larger is rejected), so Collections was always empty for a Silo library with box sets on. Now 20, with a log line when the cap is reached. Library ids compared as strings.
- **Silo ratings** — a TMDb score is no longer stored as Silo's audience rating (it was credited to "Silo" in the overlay log); the TMDb rating source covers it.

## v1.8.88 (2026-11-19) — `webui-overhaul-dev` branch

### New Features
- **Sign in with Plex** — new `backend/api/plex_auth.py` (`POST /api/plex-auth/pin`, `GET /api/plex-auth/pin/{id}`, `GET /api/plex-auth/pin/{id}/servers`, `POST /api/plex-auth/pin/{id}/use`) and `PlexSignIn.vue`, in the main Plex card and the "Add another Plex server" form of Settings → Media Servers, and the wizard's Connect step. Plex's PIN flow (`plex.tv/api/v2/pins`, `app.plex.tv/auth`), then the account's servers from `plex.tv/api/v2/resources`; Simposter's server tests every connection (`/identity`, 4 s) and the best reachable one is preselected. The account token stays in server memory (15 minutes) and is never returned; only the chosen server's own token fills the token field, saved with Save. A stable client id is kept in `config/settings/plex_client_id`.
- **Settings on other pages** — new `OtherPagesSettings.vue` at the top of Settings → Advanced: the Changed-outside-Simposter action, Media Mirror and Overlay Refresh counts per group, ratings/lists refresh times, Live Kometa files and the Poster API, each with a link. The Overlays page accepts `?section=scheduler|advanced` to open those sections.

### Bug Fixes
- **Compact preset exports dropped real values** — the old hand-written defaults list came from editor defaults, so values like `matte_height_ratio: 0.22`, `border_px: 14`, `logo_mode: original` or `poster_shift_y: -0.04` were left out and the renderer then used its own default (0, 0, `stock`, 0). New `backend/preset_compact.py`: only the 36 keys with one literal default everywhere in the backend are left out, the export carries `_compact: 2`, and `/presets/import` puts them back (`expand_payload()`). Checked by rendering all 16 of the dev DB's preset configs stored, compacted and restored: identical pixels. Float rounding was dropped: even 10 decimals moved text by a pixel.

### Improvements
- **Kometa Creator disk cache** — new `backend/kometa_assets.py`: texture/logo listings (6 h) and Kometa-Team/Defaults-Image-Creation images (30 days) are kept in `config/cache/kometa_creator/`; `rendering._download_image()` reads/writes the image cache and falls back to a stale copy when a download fails.
- **Phone layout** — overlay editor full screen with one scroll, sticky Save/Cancel, a smaller preview and wrapping layer cards (`.editor-columns` used `1fr`, which let the layer column grow past the screen); Kometa import full screen, no nested scroll, sticky buttons.

## v1.8.87 (2026-11-19) — `webui-overhaul-dev` branch

### Improvements
- **Dependencies** — fastapi 0.162.0 → 0.162.3, apprise 2.1.0 → 2.2.0, pydantic-settings 2.16.1 → 2.16.2, python-multipart 0.0.32 → 0.0.33 (the open Dependabot PRs that weren't already covered). Checked on Python 3.12 (the Docker image's version): settings load/save, upload, presets, request validation, and `apprise.notify()` still returning a falsy `AppriseResult` on failure. The other Dependabot PRs were already superseded (eslint, postcss, @types/node, apprise 2.1.0) or no longer apply (js-yaml isn't installed under ESLint 10). TypeScript 7 is skipped (a major upgrade to plan separately), and `.github/dependabot.yml` now ignores TypeScript major updates.

## v1.8.86 (2026-11-19) — `webui-overhaul-dev` branch

### Improvements
- **What's New for `main` users** — new `majorReleases.ts` milestone at **v1.8.29** ("Overlays, ratings & new connections": starter overlays, server/TMDb ratings, the Ratings & Lists tab, Radarr/Sonarr connections, date rules and countdowns, TMDb content rating/network/streaming rules, Kometa `config.yml` import, Template Manager editing, mobile and update notices). Placed at v1.8.29 so only installs updating from `main` (v1.8.28) cross it. `UpdateAnnouncementModal.vue` now shows up to three milestones (was two), oldest first (was newest first), with a short heading when there are three.
- **Docs** — new `docs/USER_GUIDE.md`; setup wizard section of `docs/GETTING_STARTED.md` rewritten for the 14-step wizard, plus an Unraid section; screenshots in `docs/images/` used across README and every doc.
- **Overlays page** — "(experimental)" removed from the heading; its icon is now 📐, matching the sidebar.

## v1.8.85 (2026-11-18) — `webui-overhaul-dev` branch

### New Features
- **`{countdown}` overlay text value** — new layer field `countdown_to` (`YYYY-MM-DD` fixed or `MM-DD` yearly, on `OverlayElement`). `overlay_engine.countdown_days()` / `overlayEngine.ts` `countdownDays()` (same rules: 0 on the day, yearly rolls to next year, a passed fixed date gives no value, yearly 02-29 → 03-01 in other years); `fill_text()`/`fillText()` take the layer to resolve it, passed by every text caller (plain text, Kometa-placed text, the Overlay Refresh summary, both preview paths). Overlay Manager: a "Countdown to" picker under the Text box once the text uses `{countdown}`, a layer warning when no date is set, the date can't be read (e.g. Feb 30) or a fixed date has passed (`countdownWarning()`; `usesCountdown()` also matches `{countdown#}`-style text), "Insert value" → Dates → Countdown, and the "Pretend today is" preview box now also shows for countdown layers. docs/OVERLAYS.md "Countdowns".
- **Template Manager: Random show / Random season** — the preview panel's "Random" became "Random movie", "Random show" (`/api/tv-shows`, else TMDb trending TV) and "Random season" (a random library show's random non-Specials season from `/api/tv-show/{key}/seasons`; greyed out without a TV library). A season preview sends the preset's base + season options with `season_text`/`season_number` and `season_index`, and `/api/tv-show/{key}/poster` as the background. A picked show/season stays for the next ▶; the "Random" under a preview picks another of the same kind and re-renders with the same preset.

### Bug Fixes
- **TV previews ignored `skip_fallback`** — `/api/preview`'s TV/season branch applied the preset's poster fallback (switching presets) even with `skip_fallback=True`, which the manual editors and Template Manager always send; the movie branch already honoured it (Quirk #7). Now it uses the first available poster, then the season → series poster fallback as before.

## v1.8.84 (2026-11-18) — merged into `webui-overhaul-dev`

### Improvements
- **Merging branches** — `dev-overlayonly` (v1.8.71–v1.8.83: poster modes, Radarr/Sonarr tag rules, setup wizard upgrades, sidebar Artwork/Tools) merged into `webui-overhaul-dev`. New `majorReleases.ts` milestone (v1.8.84) for users crossing it.

## v1.8.83 (2026-11-18) — `dev-overlayonly` branch

### Bug Fixes
- **New show got only a season poster** — the Sonarr webhook (and the Jellyfin/Emby webhook path) decided "new show, also make the series poster" by whether the show was in `tv_cache`. A scheduled scan running at the same time cached the show seconds before the webhook checked, so it was treated as an existing show getting a new season. New `_is_new_show()` (`webhooks.py`): not cached, or the server's `addedAt` is under 24 hours old and History has no poster sent to the show's own key. Found in a user log (Tom Clancy's Jack Ryan).

## v1.8.82 (2026-11-17) — `dev-overlayonly` branch

### Bug Fixes
- **Batch logo uploads failed on DNS hiccups** — `batch.py` re-downloaded each logo with a bare `requests.get()` (no retry) after the render had already downloaded it. New `rendering.fetch_logo_for_upload()` goes through `_download_image()` (byte cache, SVG support, PNG output), used by all four batch logo sends (Plex upload and linked-server sync, movie and TV). `_download_image()` now also retries connection errors (DNS failures), not just timeouts. Found in a user log: 26 logos skipped during one 370-item batch at 8 concurrent renders.
- **Jellyfin/Emby upload timeouts** — `JellyfinClient.upload_image()` used a 20 s timeout and no retry; now `(10, 60)` and one retry on a timeout or dropped connection (re-posting replaces the image).
- **Overlay Refresh 404 on `/movie/<collection id>`** — a collection poster sent to Jellyfin/Emby from the editor was tracked as a movie with the collection's TMDb id, so the TMDb rating lookup asked `/movie/1241` (Harry Potter collection) every run. `record_send()`/`_record_editor_render()` now detect collections (`db.is_collection_key()`), store no TMDb id, and existing rows are fixed at startup. A TMDb 404 for a rating is also stored as "no score" (re-checked daily) instead of retried every render; `TMDBError` now carries `status_code`.

## v1.8.81 (2026-11-16) — `dev-overlayonly` branch

### Bug Fixes
- **Jellyfin lookups missed movies in a collection** — `JellyfinClient.find_item_by_external_id()` queried `/Items` without `CollapseBoxSetItems=false`, so with Jellyfin's "group movies into collections" on, a movie in a BoxSet came back only as the BoxSet and the TMDb match failed. Affected every send-time lookup by id: Batch Edit's linked-server sync, webhook cross-server sync, Media Mirror, stale-id recovery. The scan's `list_items()` already sent the flag, which is why the cache had these movies. Found from a user's batch run: all six titles that reached only Plex were in a Jellyfin collection, none of the 14 that reached Jellyfin were.

## v1.8.80 (2026-11-16) — `dev-overlayonly` branch

### New Features
- **Wizard previews** — `simposter_assets.asset_url()` turns a repo-relative `preview` path (plain image path, no `..`/URL) into a raw.githubusercontent link; `/api/overlay-starters` items get `preview_url`, `/api/presets/default-template` preset entries too (ignored on import). `LookStep.vue` shows a thumbnail per preset/starter with a click-to-enlarge lightbox. The pictures live in simposter-assets `previews/`.
- **Library groups step** (`groups`, after `libraries`) — `onboarding/groupProposals.ts` (`proposeGroups`, `moveMember`, `moveTargets`, `finalizeGroups`, `groupsChanged`; names match ignoring case, spaces, dashes, underscores; one library per server per group; ids `group-{type}-{plexId}` or `group-{type}-{server}-{library}`) and `onboarding/GroupsStep.vue`. Groups are saved on leaving the step; the Finish-time group creation is gone. On a re-run, existing groups can be renamed and receive newly picked libraries; their own libraries stay put. Groups this run saved stay editable after going Back.
- **Group settings step** (`grouprules`, after `arr`) — `onboarding/GroupRulesStep.vue`: per group a Radarr/Sonarr select (starts from the arr step's choice) and `PosterModeRules.vue`; only changed groups are written, then `reevaluatePosterModes()` for groups whose rules changed. Replaces the Finish-time `applyArrLinks()`.
- **Overlay Refresh on the Automation step** — switch, hour and Plex label; on Finish `POST /api/overlay-refresh/config` for every group (first run only when on; re-run only when changed).

### Bug Fixes
- **Wizard re-run lost the Jellyfin/Emby API key** — the connect step left the key blank on purpose (from before test-connection could resolve the mask). It now fills the masked key, sends the saved server's `server_id` with the test (backend uses the stored key, same origin only, Quirk #81) and keeps the saved id so the save restores the key; editing the address clears it (`keyNeedsReentry`). Test errors show the backend's message.
- **Wizard dropped untested servers** — Next on the connect step set `wants*` false for any picked server that wasn't tested, so testing only Plex dropped Jellyfin (no libraries, not saved). Next now runs the test for every picked server that's filled in but untested (`untestedServers()`); a failure stays on the step with its error. Next is enabled when something is connected or ready to test. A picked server left empty is still skipped.

## v1.8.79 (2026-11-16) — `dev-overlayonly` branch

### New Features
- **Setup wizard covers the rest of setup** — three new steps in `OnboardingModal.vue` (`components/onboarding/LookStep.vue`, `ArrStep.vue`, `ExtrasStep.vue`, shared `onboardingForm.css`). Look: default preset (defaults to `simposter-main`) and starter overlays (installed on Next). Radarr & Sonarr: add/test instances (saved on Test & add), a Simposter address, and "Set up webhook", which calls the new `POST /api/arr/{id}/webhook` (`arr_client.create_webhook()`: GET notification schema, POST a Webhook named "Simposter" with only On Import/On Upgrade on; leaves an existing Simposter webhook alone; reports when Radarr/Sonarr can't reach the address). Extras: Maintainerr, MDBList, WeTrakr/SIMKL client id, Floppy, each with Test. At Finish: auto-generate on with the chosen preset for every library group, groups linked to the chosen Radarr/Sonarr instance, ticked overlays added to the preset via new `POST /api/presets/add-overlays` (movie/show list only; a preset with no season overlay list gets an empty one so seasons don't inherit them). Finish screen notes that existing posters need a Batch Edit.
- **Maintainerr starter overlay** — `backend/starter_overlays/maintainerr.json` ("Maintainerr - Leaving Soon", border image linked from netplexflix/Overlays at a fixed commit, "Leaving {leaving}" text; layers only draw when Maintainerr has a removal date).

### Bug Fixes
- **Wizard re-runs changed settings that weren't touched** — a re-run selected every Plex library, re-enabled webhook auto-send, forced retry-until-template-met and rewrote labels to remove. Now only on a first run; auto-generate and Radarr/Sonarr links only change on a re-run when the preset or instance is changed there.

## v1.8.78 (2026-11-16) — `dev-overlayonly` branch

### Bug Fixes
- **Overlay Refresh kept nothing when an item was briefly gone** — on a 404 that `_find_moved_item()`/`refresh_stale_item_id()` couldn't resolve, `refresh_state()` and `run_group()` deleted the `overlay_state` row, so a title replaced by a new file (new Plex rating key / Jellyfin id) that came back later was never tracked again. The row now goes to a new `overlay_state_parked` table (`db.park_overlay_state()`); `restore_parked()` runs at the start of every non-remove run, finds the title's new id in the scan cache by TMDb id (`db.find_cached_key_by_tmdb()`; seasons through their show with `find_season_by_index()`), re-inserts the row and always re-sends it. Rows not back within 60 days are dropped; removing a server clears its parked rows. `remove_state()` still deletes.

## v1.8.77 (2026-11-14) — `dev-overlayonly` branch

### Bug Fixes
- **Season overlays in the TV editor** — `restoreSettingsForCurrent()` called `applyPresetOptions(..., { keepOverlays: true })`, added in v1.8.22 when overlays weren't per-season, so a season shown for the first time kept the series' overlay ticks. Presets have had season overlay lists since v1.8.31, so the option was removed: each target gets the preset's own list (season override, else the series list). Ticks changed by hand stay in `settingsCache` (a deep copy of `options`) and come back via `applySettings()`. In Overlay only mode the preview and the send of the viewed season now use the season's list too.

## v1.8.76 (2026-11-14) — `dev-overlayonly` branch

### Improvements
- **Overlay only uses Simposter's plain poster as the base** — `overlay_only.resolve_base()` used to wait ("waiting for the other app's poster") whenever the server's poster matched Simposter's own send. Now a match only holds back when Simposter knows that poster has overlays (`has_overlays()`: an Overlay Refresh `overlay_state` row exists, which `record_send()` keeps exactly for sends with overlays). A plain Simposter render is used and kept as the clean copy. With overlays and no clean copy or source art: automatic runs skip (`HAS_OVERLAYS`); editor previews draw on that poster anyway (`allow_overlaid`, `OVERLAID_BASE`). `WAITING` now only means the poster couldn't be downloaded.
- **Remove overlays in the editor** — `/api/overlay-only/preview` returns `has_overlays` and `overlaid_base`; new `POST /api/overlay-only/remove-overlays` runs `overlay_refresh.remove_state()` (clean copy for an overlay-only poster, re-render from source art otherwise). Both editors show a notice with a Remove overlays button above the preview.

## v1.8.75 (2026-11-14) — `dev-overlayonly` branch

### Improvements
- **Sidebar: Artwork and Tools** — each library's submenu is now Batch Edit, Collections (movies), Artwork and Tools instead of up to ten entries. New `components/layout/SectionTabs.vue`, rendered by `App.vue` (`sectionTabs`, `ARTWORK_ROUTES`/`TOOLS_ROUTES`) above the page for the Logos/Backdrops/Square Art/Thumb Art routes and the Overlay Refresh/Media Mirror/Local Assets/Backup routes. Square Art shows when the group has Plex, Thumb Art with Jellyfin/Emby, Media Mirror with two or more servers. Routes are unchanged; `activeSubmenu` maps each route to its Artwork/Tools entry. Jellyfin/Emby-only group tabs use the same entries.
- **Settings → Libraries** — `LibraryGroupCard.vue` collapses to a summary (servers Plex-first, auto-generate preset, labels removed, poster mode rules, warnings) with Scan and Edit; Remove Group only while editing; a new empty group opens.
- **Labels to remove per group** — the "Default Labels to Remove" section is gone; each group's Edit view lists its Plex library's labels (`toggle-label`/`refresh-labels` emits; `LibrariesTab.vue` `labelsForLibrary()`/`toggleLibraryLabel()` emit new objects and drop emptied lists). Kometa compatibility is a single checkbox on the page.
- **Kometa compatibility** — now always adds "Overlay" wherever labels to remove are read (`webhooks._get_default_remove_labels()`, new `services/labelsToRemove.ts` used by both editors and both Batch Edit views; shown ticked and locked in the group checklist). The save-time step that ticked "Overlay" for newly added libraries was removed.
- **Logos setting** moved from Libraries to Automation ("Send logos with posters by default").
- **Settings → Media Servers** — `MediaServersTab.vue` is grouped into a "Media servers" area (Plex, Jellyfin, Emby, Silo placeholder), a "Radarr & Sonarr" area marked Optional (two-column, own explanation; `ArrInstancesSection.vue` hint shortened), then "Other" (Poster API). Both grids stack to one column under 900px.
- **Template Manager** — presets first (`orderedTemplates`: uniformlogo "Movie & TV presets", then kometa "Collection presets (Kometa)"); Default Batch Settings collapsed below them.

### Bug Fixes
- **Overlay only preview message** — both editors showed "Tick an overlay to see it on the current poster" whenever there was no preview, even with overlays ticked; the backend's reason (e.g. `overlay_only.WAITING`, "waiting for the other app's poster", when the server's poster is Simposter's own and there's no clean copy or recorded source art) was a small side note. New `overlayOnlyEmptyText` puts the reason in the preview area, with a plain explanation for the waiting case; the side note was removed.
- **Names shown before Save** — the top bar Plex pill and the sidebar's library-group tabs read `mediaServers`/`libraryGroups`, which the Settings page edits in place, so a rename showed up while typing. New store snapshots `savedMediaServers`/`savedLibraryGroups` (set with `recordSavedServerUrls()` on load and after a successful save) feed `TopNav.vue`'s pill labels (Jellyfin/Emby pills too, which otherwise kept the old name until the next 30s status poll) and `App.vue`'s `nonPlexGroupTabs()`/`resolveLibraryTarget()`. Plex library mappings were already staged until Save.
- **TV labels to remove ignored by automation** — `_get_default_remove_labels()` only read `defaultLabelsToRemove`, so labels set for a TV library (`defaultTvLabelsToRemove`) were never removed by webhooks, auto-generate, scheduled scans or resend. It now reads both lists by library id. The TV editor read the movie lists for its pre-ticked labels; it now uses the show's library.

## v1.8.74 (2026-11-14) — `dev-overlayonly` branch

### Bug Fixes
- **Setup wizard on a configured install** — `App.vue` opened the onboarding wizard whenever `onboardingCompleted` was false after `settings.load()`, including when the load failed (it stays at its default `false`). `GET /api/ui-settings` was limited to 30/min and each page load made three calls (router guard, App.vue, the view), so a few refreshes or two tabs got 429s and the wizard (and empty pages) over a live install. Now: the wizard only opens after a successful load; a failed load shows a "couldn't load its settings" banner with Try again. `stores/settings.ts` shares one in-flight load between concurrent callers and retries 429/5xx/network errors (1, 2, 4, 8 s). The limit is now 120/min.
- **What's New behind the wizard** — `UpdateAnnouncementModal` is only mounted once settings loaded and onboarding is done; finishing the wizard marks the current version as seen.
- **Batch Edit logos only with Plex ticked** — both Batch Edit views sent `send_logos_to_plex: sendToPlex && sendLogos`, so a Jellyfin/Emby-only batch never sent logos although `sync_render_to_linked_servers()` takes them. Now `hasAnySendTarget && sendLogos`.
- **Unknown routes** — a catch-all route redirects to `/` instead of rendering an empty page.

### Improvements
- **Help texts** — `LibraryGroupCard.vue` (library picker, Merge items: both wait for Save Changes since v1.8.57) and `LibrariesTab.vue` Logo Defaults (Batch Edit's logo send isn't Plex-only, and the editors no longer have a per-send logo checkbox) corrected.

## v1.8.73 (2026-11-13) — `dev-overlayonly` branch

### Bug Fixes
- **Saved keys only go to their own address** — new `config.url_origin()`/`same_origin()` (scheme, host, port with defaults, path ignored; `frontend/src/services/serverOrigin.ts` mirrors it). `GET /api/test-plex-connection` only falls back to the saved Plex token when `plex_url` is the saved Plex address (it's a GET, so any web page could trigger it); `POST /api/media-server/test-connection` only resolves a masked key for the stored address; `POST /api/ui-settings` drops a masked Plex token or media-server key whose address changed (`_restore_unchanged_secrets()`, `_restore_unchanged_media_server_secrets()`), like Radarr/Sonarr/Floppy/Maintainerr already did; a database restore no longer keeps this install's Plex/Floppy/Maintainerr key when the backup points that service at another address (`_HOST_BOUND_SECRETS`), and media-server keys use the same check.

### Improvements
- **"Enter the key again" hint** — Settings → Media Servers (Plex, Jellyfin/Emby, Radarr/Sonarr cards) shows a note when an address changed while the key is still the saved (masked) one; after saving, such a key shows as empty (`savedServerUrls` in the settings store). The test-connection result shows the reason.
- **TMDb ratings follow the ratings interval** — with the audience source set to TMDb (or TMDb used as the fallback), `server_ratings.tmdb_audience_rating()` read TMDb live on every render (5-minute memory cache only), so each scheduled Overlay Refresh saw the latest score and re-sent posters of new titles whose score crossed a band. The score is now stored in `item_ratings` under `tmdbscore:<movie|tv>:<id>` and reused for "Re-check ratings every N days" (unrated titles: 1 day); a stale value is kept when TMDb can't be reached. "Refresh ratings & lists now" drops the stored TMDb scores of tracked posters (`forget_tmdb_scores()`), which are then read on each poster's next render.
- **Rule match counts load with the page** — the "titles matched" count next to each poster mode rule was only set by the re-check after a Save, so titles a scan matched later (a Sonarr tag added after saving the rule) still showed "0 titles matched". New `GET /api/poster-modes/rule-counts` (`evaluate_group(..., tags_max_age=None, apply=False)`: cached library and the tags read last time, no Radarr/Sonarr call, no mode changes), loaded by `PosterModeRules.vue` when shown.
- **Tested servers are added** — in Settings → Media Servers, a successful Test Connection in an add form (Radarr/Sonarr in `ArrInstancesSection.vue`, Plex/Jellyfin/Emby in `MediaServersTab.vue`) adds the server, as the Add button does. A tested form left open was dropped by the page Save (reported: two Radarr + one Sonarr tested, only one Radarr saved).

## v1.8.72 (2026-11-12) — `dev-overlayonly` branch

### New Features
- **Radarr/Sonarr tags as poster mode rules** — new `arrInstances` setting (`{id, type, name, url, apiKey, enabled}`, key masked like media server keys, kept only for the saved address) edited in Settings → Media Servers (`ArrInstancesSection.vue`), `POST /api/arr/test`, `GET /api/arr/{id}/tags`. `LibraryGroup.arrInstanceId` links one Radarr (movie group) or Sonarr (TV group). `backend/arr_client.py` reads `/api/v3/tag` plus `/api/v3/movie` or `/api/v3/series` into `arr_tags`; read only. Rule source `arr_tag` in `poster_mode.py` (reason `radarr tag "X"` / `sonarr tag "X"`), matched by TMDb id (movies) or TVDB/TMDb id (shows; a TMDb-only show Sonarr doesn't list by TMDb id is looked up once through TMDb, `arr_id_map`).
- **"Lost its rule" heads-up** — `poster_modes` gains `lost_mode`, `lost_reason`, `lost_at`. A title whose rule (label or tag) stops matching and has no hand-set mode drops to Full and keeps a warning (`poster_mode_warning` on list items, amber card icon, editor line with Dismiss, "Lost its rule" in the Poster mode filter, `POST /api/poster-modes/dismiss-warning`). Cleared when the rule matches again, a mode is set by hand, it is dismissed, or a full poster is sent.

### Improvements
- **Outage rule** — when the linked Radarr/Sonarr is missing, disabled, the wrong type or unreachable, tag rules are skipped and each title keeps what its tag rules decided last time (stored apart from the combined mode in `poster_modes.tag_mode`/`tag_reason`, so it also holds for a title a label rule was winning on); label rules still apply.
- **Fresh tags for new arrivals** — webhooks and auto-generate call `poster_mode.gate(..., fresh_tags=True)`, which re-reads the instance at most once a minute and evaluates labels and tags together (`evaluate_item()`). The Settings re-check always reads fresh.
- **Rule editor** — source select per rule, tag suggestions, a note on a rule that can't match (no Radarr/Sonarr linked, no Plex library).

## v1.8.71 (2026-11-12) — `dev-overlayonly` branch

### New Features
- **Poster modes (Full / Overlay only / Leave alone)** — new table `poster_modes` (group id, media type, id type `tmdb`|`tvdb`, item id, `manual_mode`, `rule_mode`, `rule_reason`); effective mode is manual, else rule, else full. `backend/poster_mode.py` holds the lookup (`effective_for_item()`, `gate()`), Plex label rule evaluation (`LibraryGroup.posterModeRules`; Leave alone beats Overlay only, case-insensitive) and the cleanup done when a mode changes (retry-queue rows removed for both non-full modes; `overlay_state` rows removed for Leave alone; drift marks cleared for both). A title in a library with no group uses `group-{type}-{library}` (Plex) or `lib:{server}:{library}`. API: `GET /api/poster-modes`, `POST /api/poster-modes/set`, `POST /api/poster-modes/reevaluate`; `/api/movies` and `/api/tv-shows` return `poster_mode` and `poster_mode_reason`.
- **Overlay-only pipeline** (`backend/overlay_only.py`) — `render_overlay_only()` resizes the clean copy to 2000x3000 and draws only the preset's overlays (below then above). Clean copies live in `config/cache/clean_base/{server}__{key}[__s{season}]`, are never Simposter's own output, and are refreshed from the server's poster whenever it isn't one Simposter sent (also for seasons, and a show poster served for a season counts as ours). After upload the drift fingerprint is recorded, History gets `overlay_only_sent` ("Overlays applied"), and the `overlay_state` row is marked `clean_base` so Overlay Refresh re-renders from the clean copy.
- **UI** — mode icon on grid cards, a Poster mode filter on Movies/TV Shows and both Batch Edit views, Set mode and "Include Leave alone titles" in Batch Edit, a mode line in both editors, a rules editor under each library group.

### Improvements
- **Webhook ignore labels became Leave alone rules** — migration `ignore_labels_to_modes` turns each Plex library's `webhookIgnoreLabels` into Plex label → Leave alone rules on its library group (an ungrouped Plex library gets a one-member group), then empties the field. Titles with those labels are now also skipped by Overlay Refresh, the retry queue, Batch Edit (unless `include_leave_alone`) and Media Mirror (posters), not just webhooks and auto-generate.
- **Gates** — every automatic poster path calls `poster_mode.gate()` first: the Radarr/Sonarr/Tautulli handlers and `process_webhook_poster_generation()`, Jellyfin/Emby webhook resolution, both Plex auto-generate loops, Jellyfin/Emby scan auto-generate, the cached-poster delivery and pending-sync queue, `_run_poster_retry()` and Retry Now, `overlay_refresh.run_group()`, drift detection (`check_after_download()` and put-back/resend), `_execute_batch()` per item, and Media Mirror's poster pass.
- **Cleanup** — new `clean_base` category (also in the scheduled-cleanup lists); `purge_server_cache()` and the Jellyfin/Emby item re-key handle `clean_base/`.

### Bug Fixes
- **A failed Plex label fetch no longer wipes a rule mode** — a webhook whose label request failed used to read "no labels" and clear the mode; it now keeps the stored one.
- **Resend** — a title whose last real send was an overlay-only one is no longer resent from the cache as if it were a full poster.

## v1.8.61 (2026-11-10) — `webui-overhaul-dev` branch

### New Features
- **Maintainerr leaving dates for overlays** — Settings → Ratings & Lists → Maintainerr (address, optional API key sent as `X-Api-Key`, Test). Simposter reads `GET /api/collections/overlay-data` (Maintainerr 3.20+) for movies, shows and seasons and keeps a snapshot (`maintainerr_items`, refreshed after an hour in the background, and always before an Overlay Refresh run). An item's removal date is the earliest `addDate + deleteAfterDays` of its collections, matched by its own id, then TMDb/TVDB id (so Plex and Jellyfin copies agree). Text values `{leaving}` (today / tomorrow / weekday within 6 days / "Nov 12"), `{leaving_date}`, `{leaving_day}`, `{leaving_days}`; Show when fields Removal date, Days until removal, Maintainerr collection. An item in no collection has none of these, so its leaving layers aren't drawn. Overlay Refresh re-sends a poster when the text changes; the Overlay Refresh page and Overlays → Scheduler suggest a daily schedule when an overlay uses these values. Turn off Maintainerr's own overlays for the same items.

### Bug Fixes
- **Overlay preview listed every server's library separately** — "A real movie or show" in the Overlay Manager listed each Plex/Jellyfin/Emby library on its own. It now lists library groups by name (opened through the group's Plex member, else its first member, so items come back merged as on the library pages), with libraries not in any group still listed on their own.

## v1.8.60 (2026-11-10) — `webui-overhaul-dev` branch

### Improvements
- **Merging branches** — `dev-noserver` (Poster API and server-less mode, v1.8.50–v1.8.57) merged into `webui-overhaul-dev`, together with v1.8.39 (overlays carried to fallback posters).

## v1.8.57 (2026-11-10) — `dev-noserver` branch

### Bug Fixes
- **Settings that saved without Save** — the Poster API on/off checkbox (Settings → Media Servers) PUT `/api/poster-api/settings` on every click, and a library group's "Merge items" checkbox POSTed `/api/media-server/library-group/merge-items`. Both now only change the settings store; the page-wide Save sends them. `posterApiEnabled` is in both of SettingsView's snapshots, the watch list and a new `posterApi` section flag (yellow highlight); "Merge items" was already covered by the `libraryGroups` diff. The sidebar reads a new `posterApiEnabledSaved` (set on load, after a successful Settings save and after a Poster API page save), so it only changes after saving. Every other request from Settings is an explicit action (Test, Scan, sign-in, Cleanup, import).
- **Poster API key changed without Save** — Generate and Clear on the Poster API page wrote the key at once. They now set the field only (`keyUnsaved` note); Save stores it.

### Improvements
- **Media server still recommended** — `docs/POSTER_API.md` has a "Why connect a media server" section (file details, server ratings, library posters, scans/Overlay Refresh/webhooks), linked from README and GETTING_STARTED. The v1.8.50 entry in `majorReleases.ts` (shown to `webui-overhaul-dev` users crossing v1.8.50 after the merge) says the Poster API is off by default, where to turn it on, and that it works best with a media server.

## v1.8.56 (2026-11-09) — `dev-noserver` branch

### Bug Fixes
- **"Failed to import preset" at the end of the setup wizard** — `POST /api/presets/import` built every imported preset's overlay effect layer (`overlay_cache.refresh_preset()`) before replying. On a slow CPU that was ~80 s per preset (~7 minutes for the starter set), so the browser or proxy gave up and the wizard showed an error although the presets were saved. It was also an `async def`, so the whole server stopped answering for those minutes. The layers are now built in a background thread (`_generate_overlay_caches_async()`), the endpoint is a plain `def`, and `/presets/import-file` calls it through `run_in_threadpool`. A render before the layer is ready builds it itself.
- **No ratings in TMDb-item previews** — `/api/preview` only gave overlays the item's ids through a library `rating_key`, so Template Manager's TMDb preview and the editor's Poster API mode (whose preview is what Pin stores) never had a TMDb id and drew no rating/list/studio/release-date layers. `PreviewRequest.tmdb_id` is new; used only without a `rating_key`. `TemplateManagerView.vue` sends it with `is_tv`, `render.ts` sends it for `apiMode` items.
- **"Server" rating sources never used MDBList** — with the default "server" source and no media server, `audience_rating` fell back to TMDb and `critic_rating` was never filled, even with an MDBList key. A media-server source with no value now uses MDBList (`server_ratings.MDBLIST_FALLBACK`: IMDb audience, Rotten Tomatoes critic), then TMDb for audience (`fill_after_mdblist()`). An explicitly chosen MDBList source still never falls back to another service. `mdblist_fields_wanted()` counts server sources only when no server is enabled. Settings → General shows the source actually used in server-less mode.
- **Clearer rating notes** — when MDBList returns ratings but not the ones an overlay uses, the render log says which (`_rating_source_name()` in `overlay_engine.py`) instead of "none found".

## v1.8.55 (2026-11-09) — `dev-noserver` branch

### Improvements
- **TMDb/TVDB requests no longer call Plex** — `tmdb_client._apply_rate_limit()` (before every TMDb request) and `tvdb_client._apply_rate_limit()` read the rate limit through `_read_settings()`, which re-applies runtime settings and so runs `resolve_library_ids()`: a live `GET /library/sections` to Plex per request (a warning per request without Plex). Both now use the new `db.get_performance_int()`, which reads the settings table only. `resolve_library_id()` skips the request when no Plex URL is set.
- **Poster API bookkeeping in the background** — the request-history row and hit counter were two commits per request (~130-160 ms each on a slow disk, one writer at a time), so concurrent cache hits queued. `db.poster_api_queue_request()`/`poster_api_queue_touch()` queue them; a daemon thread writes them every second in one transaction (also on exit), and the page's history/tile readers flush first.
- **Measured** (100 movies, 8 at a time): cached 30 s → 3.6 s total (median 2.4 s → 0.25 s); fresh renders 97 s → 79 s; no Plex warnings.


## v1.8.54 (2026-11-09) — `webui-overhaul-dev` branch

### Security
- **Poster API key in the log** — uvicorn's request lines (written to `simposter.log` at every level) showed `?key=` in full: `redact_secrets()`'s pattern didn't match a bare `key=` and `_known_secrets()` didn't include `posterApi.key`. Added `_KEY_PARAM_RE` (`?key=`/`&key=`) and the saved key to `_known_secrets()`.

### Bug Fixes
- **`/poster` ignored `group`** — the root alias in `main.py` didn't accept or pass it.
- **Poster API search with a huge number** — an all-digit search over 18 digits overflowed SQLite's integer and returned a 500; it now only searches titles.

### Improvements
- **Unused API routes removed** — no frontend or backend caller, and not documented for users: the second `GET /tv-show/{id}/select-poster` in `tv_shows.py` (FastAPI only ever used the first; the second was the older Plex-only version), `POST /cache/refresh`, `GET /movies/tmdb`, `POST /presets/link-overlay`, `GET /retry-queue/count`, `POST /retry-queue/apply-settings`, `GET /scheduler/status`, `GET /mdblist/ratings`, `GET /mdblist/lists`, `POST /mdblist/lists/refresh`, `DELETE /mdblist/cache`. Kept `/ping` (uptime monitors) and `/webhook/test` (in docs/WEBHOOKS.md).
- **One Poster API address shown** — `/poster-api/status` `url_templates` now has `movie`/`tv` (both `/poster?...`) instead of `query`/`path`/`root`; the Poster API page, the onboarding Poster API step and `docs/POSTER_API.md` show only `/poster`. `/api/poster` and `/api/poster/{type}/{id}` still work for existing links.

## v1.8.53 (2026-11-09) — `webui-overhaul-dev` branch

### Improvements
- **Text and its image centered** — `_with_addon()` (overlay_engine.py) and the preview top-aligned a text layer's addon image; Kometa's `get_backdrop()` centers the smaller one on the other axis. Now centered by default, with a new `addon_align` (start/center/end, Overlay Manager "Align"). The Side dropdown now shows Left for a stored `left`.
- **MDBList list without a key warned** — a Kometa import kept its MDBList list rules on an install with no key, and the rule editor showed the list name like a working list. The layer's ⚠ list (`layerWarnings()`) and the rule editor now say the list needs a key and the layer never shows until one is added.
- **List-service error wording** — the rule editor's per-service list-loading error (e.g. an expired WeTrakr sign-in) says it only affects that service's lists in the menu.
- **Kometa import logging** — `api_kometa_import()` logs a warning when a file can't be read or imported, or produces no layers (with the first messages), and an info line listing skipped/hidden overlays. Previously the reason was only in the HTTP response.

### New Features
- **Kometa config entries** — `kometa_import.config_overlay_entries()` recognizes a pasted/uploaded `config.yml` snippet (a bare `- default:`/`- file:` list, an `overlay_files:` block, or `libraries: X: overlay_files:`); `expand_config_entries()` expands each entry with its `template_variables` (as `config_vars`) into one overlay, renaming repeated layer names across entries. `default:` files come from `raw.githubusercontent.com/Kometa-Team/Kometa/master/defaults/overlays/<name>.yml` (`safe_get(strict=True)`, name `^[a-z0-9_]+$`), cached in `config/cache/kometa_defaults/` for 7 days with the cached copy as fallback. The import modal's paste check accepts these. A pasted fragment that isn't valid YAML on its own (first line flush left with its children still indented, or the whole block still indented) is retried re-indented/dedented (`_yaml_candidates()`/`_lenient_yaml()`, also used by `_load_yaml()`); only a version that parses is used.
- **Content rating, network and streaming rules** — new condition fields in `overlay_engine.py`/`overlayEngine.ts`: `content_rating` and `streaming` are per country (the condition's `region`, US by default; context keys `content_rating@GB`, `streaming@US` via `regional_key()`), `network` is a list. Content ratings (every country) and networks come from TMDb (`/movie/{id}/release_dates`, `/tv/{id}/content_ratings`, `/tv/{id}` networks) via `_tmdb_facts()`, cached 30 days in new table `tmdb_item_facts`; a rating also matches Plex's `gb/12A` form. Streaming uses `get_watch_providers()` (flatrate, 7-day cache), matched by provider id or name. Importer: `content_rating`/`network` filters and `plex_search`, `tmdb_discover` `with_watch_providers` + `watch_region` → streaming rule; Kometa's per-country rating defaults get their country. Render log, Overlay Refresh reasons ("Content rating (GB) 15 → 12A"), rule editor (country box), preview example values and real-item preview handle them. Kometa's content_rating ×6, commonsense, network and streaming defaults went from all-hidden to working.
- **Rating text formats** — `{x%}` (int(x*10)), `{x#}` (one decimal, trailing ".0" dropped), `{x/}` (x/2, one decimal), as in Kometa's `modules/overlays.py`; `_VAR_RE`/`_format_value()` in `overlay_engine.py` and `fillText()`/`formatValue()` in `overlayEngine.ts` (kept in step). `_kometa_text()` keeps these instead of dropping them, and maps Kometa's old bare `critic_rating%`/`0`/`#` names the way Kometa does.

## v1.8.52 (2026-11-09) — `webui-overhaul-dev` branch

### New Features
- **Poster API request history** — new `poster_api_requests` table (newest 2000 kept), written by `handle_poster_request()` for every lookup and rejected key: `result` = library | pinned | rendered | generated (`Served.generated`, rendered during the request) | redirect | not_found | bad_key, with title, preset, group and duration. `GET`/`DELETE /api/poster-api/requests` (filter by result, search title/TMDb id, per-result counts). Poster API page → Recent requests.
- **Poster API library groups** — `posterApi.movieGroup` / `tvGroup` (default group when a request names none; validated on PUT) and a `group=` query parameter (id or case-insensitive name) on `/api/poster`, `/api/poster/{type}/{id}` and `/poster`. The group limits the library lookup and the rating key used for badges (`find_rating_key_by_tmdb_id(..., members)`, `render_for_tmdb(..., members)`). `CacheKey.group`; stored as `preset_key = "preset@group"` (`store._dbkey()`/`split_dbkey()`), file names get `__g_<group>`. Pinned posters stay group-independent; pinning clears the default render of every group. Unknown group → 404.

### Bug Fixes
- **Poster API rendered titles already in the library** — the "library" step only checked `poster_renders_by_tmdb/`, so a title Simposter never sent (or an install restored without that folder) always rendered. `library_poster_path()` now also checks the resend cache (`poster_renders/{rating_key}.jpg`) and the scan's poster cache (`posters/{rating_key}.*`, `tv_` for shows) of every library copy, Plex first. Movies and whole shows only (no season number in the cache tables).

### Improvements
- **No library tiles** — `touch_served()` no longer records served-from-library posters in `poster_api_cache` (startup deletes existing `source='library'` rows); the Library source filter is gone. They appear in the request history.
- **Poster API toggle** — the sidebar entry only shows when `posterApi.enabled` (or in server-less mode); the switch moved to Settings → Media Servers (saved immediately via `PUT /api/poster-api/settings`), the Poster API page links to it.

## v1.8.51 (2026-11-09) — `webui-overhaul-dev` branch

### Bug Fixes
- **Settings edits that never enabled Save** — about 30 staged fields (General: theme, posterDensity, timezone, deduplicateMovies, defaultSort; Output: every save location and tvShowSaveMode; several Automation, Apprise and Libraries fields) were missing from `SettingsView.vue`'s `watch([...], checkForChanges)` list, so the Save button stayed "No Changes". Inline `hasUnsavedChanges = true` flags could be cleared by the next watched change, and `sendLogosToPlex` was in neither snapshot. Every staged field is now watched and in both snapshots.
- **Wizard Skip overwrote settings** — `skip()` ran the wizard's full `saveSettings()` with untouched defaults (and an empty Plex library list, since Plex is ticked by default). `markOnboardingDone(false)` now only marks onboarding complete.
- **Save before load** — the settings store's `saveSettings()` refuses to save (and reloads) when settings never loaded, instead of sending in-memory defaults.

### Improvements
- **Per-section unsaved highlight** — `checkForChanges()` computes every section flag from the saved snapshot (new `libraryDisplay`, `ratings`, `logoDefaults`, `labels`, `discord`, `apprise`, `cleanupSchedule`, `rateLimits`; `scheduler` is scan-only). Tabs receive them as a `changed` prop and use `section-unsaved`.
- **Wizard re-run** — prefilled from current settings (timezone, performance, image quality, automation, labels, scan schedule, Apprise); keeps the scan library selection; Plex connection, library mappings and labels-to-remove only written when Plex was connected this run, keeping existing per-library settings (`withExistingMapping()`).

## v1.8.50 (2026-11-08) — `dev-noserver` branch

### New Features
- **Poster API** — `GET /api/poster?tmdb_id=&type=&season=&preset=&key=`, `GET /api/poster/{type}/{tmdb_id}` and a root alias `GET /poster` (`backend/api/poster_api.py`, registered before the SPA catch-all in `main.py`). `backend/poster_api.py` `serve()` looks up pinned, then library (the file Simposter already sent), then rendered (`poster_api_cache` table, files in `config/cache/poster_api/`); a cold request renders on a thread pool, waits `waitSeconds` (2-30) and otherwise 302s to `image.tmdb.org/t/p/w780`. Concurrent requests for one key share one render; genuine "no art" results are negatively cached for 10 minutes. Settings live under `posterApi` (`enabled`, `key`, `defaultMoviePreset`, `defaultTvPreset`, `waitSeconds`, `retentionDays`); the key is masked in `/api/ui-settings`. Admin routes `/api/poster-api/*` (status, items, thumb, regenerate, clear, pin, settings, generate-key) and `/api/tmdb/search|trending|tv/{id}/seasons`. New `docs/POSTER_API.md`.
- **Server-less mode** — the setup wizard's "No media server" path (new Poster API step), a reduced nav, route guard and gated library/status calls when onboarding is done and no server is configured (`useServerless.ts`: `serverless = onboardingCompleted && !anyServerConfigured`).
- **Editor API mode** — `EditorPane.vue`/`TvShowEditorPane.vue` open a TMDb title with `apiMode` (`?apiEdit=<type>:<id>`), hide send/save, and add a Pin button that stores the preview as a pinned poster.

### Improvements
- **`backend/tmdb_render.py`** — poster/logo selection and fallback logic extracted from `batch.py` (`load_preset_context`, `select_movie_assets`/`select_tv_series_assets`/`select_tv_season_assets`, `fetch_tv_series_images`) and shared with the Poster API's `render_for_tmdb`. Verified with a before/after golden comparison of the chosen poster/logo/fallback flags.
- **Cleanup** — new `poster_api_renders` category (rendered files not served in `retentionDays`, trash/restore like the others); database export/import carries pinned posters (`poster_api_pinned`).
- **Template Manager / Overlay Manager** previews fall back to TMDb trending and search when there is no library.
- **TMDb rating source** — `server_ratings.TMDB_SOURCE = "tmdb"` fills `audience_rating` from TMDb's `vote_average` (needs only the TMDb key; `vote_count` 0 = no rating); it is also the fallback after the media servers for the `server` source and for an MDBList source with no key. TMDb has no critic score. `tmdb_client` details now include `vote_average`/`vote_count`. In Settings → Ratings & Lists the `tmdb` choice moved out of the MDBList group.
- **Server-less polish** — Backup / Restore (per-library server artwork) removed from the server-less nav and redirected; Settings hides Libraries, Output and Automation; `QuickStartGuide.vue` has a server-less card set; Overlay Manager tags video/audio/edition badges "needs a media server"; Settings → Ratings & Lists hides the media-server rating choices.
- **Poster API bulk actions** — `POST /api/poster-api/bulk` `{action: regenerate|clear, items: [...]}` (max 500; regenerate only touches rendered rows, clear uses each tile's own source, invalid items are skipped and counted). The Poster API page has per-tile checkboxes, Select page / Select all, and bulk Regenerate / Clear.
- **Pin removes the default render** — `POST /api/poster-api/pin` deletes the default-slot rendered row/file/thumbnail for the same title (and season), which is never served while a pin exists; renders for an explicit `preset=` stay.
- **Poster API defaults** — `FALLBACK_PRESET_ID = "simposter-main"` when no default preset is set; `/api/poster-api/status` adds `url_templates_with_key` so Copy gives a working URL; the wizard shows a spinner while importing starter presets.

### Bug Fixes
- `POST /api/ui-settings` with a section missing from the body reset that section to defaults; guarded with `model_fields_set` (found for `posterApi`).
- `db.save_ui_settings()` deletes every settings row; partial saves use `db.set_setting()`.
- Digit-only secrets/preset ids were read back as integers; `posterApi.key`, `defaultMoviePreset`, `defaultTvPreset` added to `_STRING_ONLY_SETTINGS_KEYS`.
- Rate limiting skipped every non-`/api` path, so `/poster` would have been unlimited; `/api/poster` and `/poster` now have their own limit (3000/60 s) and `/api/tmdb` went from 40 to 300.
- Saving a default preset on the Poster API compared against the wrong structure and rejected every non-empty value.
- Poster API serve resolved the default preset before checking pinned/library (404 with no Uniform Logo presets); library PNG files were sent as `image/jpeg`; per-tile Clear could delete a pinned poster; switching from server-less to configured mid-session never started the library loaders.

## v1.8.39 (2026-11-08) — `webui-overhaul-dev` branch

### New Features
- **"Use current overlays on fallback poster"** — new preset option `fallbackKeepOverlays` (default on), Template Manager → Fallback tab, shown when either fallback action is "template". Read from the original preset. On: the fallback poster keeps the original preset's `overlay_config_ids`/`overlay_config_ids_below`. Off: only the fallback preset's own lists (empty if none). `presetFields.ts` `toDisplay()` now honours `default: 'true'` on bool fields.

### Bug Fixes
- **Fallback renders inherited overlays by accident** — every fallback merge was `{**original, **fallback}`, so the original's overlay lists survived when the fallback preset had never stored one and were replaced when it had. All eight merges (`batch.py` movie poster/logo, `/api/batch` TV, TV series, TV season; `preview.py` ×3) now go through `backend/preset_fallback.py` `merge_fallback_options()`. With the default on, the only change is a fallback preset that has its own overlays, which now gets the original's.


## v1.8.38 (2026-11-06) — `webui-overhaul-dev` branch

### Improvements
- **Rating source defaults to the media server** — new source value `server` (the default for `mdblist.audienceRatingSource`/`criticRatingSource`): `server_ratings.server_order()` lists "plex"/"jellyfin" in the order the enabled servers appear in `mediaServers` (Emby counts as jellyfin), and `fill()` takes the first one with a rating for the item. One-time migration `rating_source_server`: on installs with no MDBList key, stored `imdb`/`tomatoes` (the old defaults, saved by every Settings save so indistinguishable from a choice) become `server`; anything else, and every install with a key, is left alone.
- **Ratings & Lists tab** — Settings' General tab was split: `GeneralTab.vue` takes `part="general" | "ratings"` (one component, so the key tests and sign-in flows aren't duplicated) and SettingsView renders it twice. The audience/critic rating dropdowns moved out of the MDBList section into an "Overlay ratings" section at the top of the new tab. In-app hints, log messages and docs say "Settings → Ratings & Lists".
- **Group status on Settings → Libraries** — new `GET /api/media-server/library-groups/status` (Media Mirror on/off, source → targets, schedule/next run, last run; Overlay Refresh schedule/next run, last run; read fresh from the DB since both pages save there directly). Each saved group card shows it read-only with an Open link to the page (same library/server pair the sidebar uses).
- **Default presets from simposter-assets** — `GET /api/presets/default-template` (`build_default_presets()` in `backend/api/presets.py`) reads `presets/defaults.json` from simposter-assets (at most every 10 minutes; `?refresh=true`, sent by onboarding and Template Manager's "Import Simposter defaults", fetches now), keeps the last good copy in `config/cache/default_presets.json`, and falls back to the bundled `_DEFAULT_PRESETS_TEMPLATE`. A preset with a `min_version` newer than the install uses the bundled preset of the same name, or is skipped. Optional `fonts` (added to `_fonts`) and `_overlays` (an overlay bundle, as in preset exports) pass through to the import. A remote file with no presets is ignored.

### Bug Fixes
- **Setup wizard scanned only one library** — on leaving the Libraries step it fired every selected library's scan at once (`/api/scan-library` and each `/api/media-server/{id}/scan`); the backend runs one scan at a time and answers `409` to the rest, which the wizard ignored, so on a fresh Jellyfin install three of four libraries never scanned. New `runInitialScans()` (`OnboardingModal.vue`) awaits them one after another (each request returns when its scan is done), retries a `409` every 5 s for up to 5 minutes, and runs once per wizard.
- **Presets JSON migration error on Windows** — `presets_file.rename()` to `presets.json.migrated` fails on Windows when an older backup is already there (`WinError 183`, logged as "Error loading presets" on a fresh database); now `replace()`.


## v1.8.37 (2026-11-06) — `webui-overhaul-dev` branch

### New Features
- **Ratings from the media server** — new `backend/server_ratings.py` and table `server_ratings` (server_id, rating_key, server_type, media_type, tmdb_id, audience/critic 0-10). Plex scans store `audienceRating`/`rating` from the metadata they already fetch (movies in `_fetch_label_for_movie`, shows in `_fetch_tv_show_data`); Jellyfin/Emby scans store `CommunityRating` and `CriticRating`/10 from `list_items()`. `audienceRatingSource`/`criticRatingSource` accept `plex` and `jellyfin` (Jellyfin or Emby); `build_context()` fills the two fields from the chosen server (matched by TMDb id, else rating key), or from any server when an MDBList source is chosen but there's no key, and only calls MDBList for fields still missing. The render log says "(from Plex)". Batch prefetch skips MDBList when every rating used comes from a server. The Kometa importer no longer warns that `audience_rating`/`critic_rating` need MDBList. Purged and re-keyed with the server's other cache rows.

## v1.8.36 (2026-11-05) — `webui-overhaul-dev` branch

### New Features
- **Logs → Problems** — new `GET /api/logs/problems?date=` (`backend/log_problems.py`) reads the whole log file (the page itself only loads the last 500 lines), groups WARNING/ERROR lines by known kind (TMDb image downloads, Plex/Jellyfin/Emby unreachable or upload failed, Discord/Apprise, TMDb/MDBList/list services, no poster found, Overlay Refresh, webhooks, database locked) with an explanation, and groups anything else by its message with numbers, ids and URLs blanked. `date` must be YYYYMMDD. Panel at the top of `LogsView.vue`, refreshed with the log.

### Improvements
- **Status polling out of the log** — `/api/plex-status` and `/api/media-server/status` added to `_NOISY_POLL_PATHS`; on the user's server they were 4,282 of 8,419 lines in a day at DEBUG.
- **Kometa preview warning** — "Could not find TMDB ID ... trying Plex poster" is DEBUG for the `kometa` template / collections (32 a day on the user's server).

### Bug Fixes
- **Fanart never used for TV batch renders** — `batch.py` called `fanart_client.get_images_for_tv_show()` (twice) but only imports it as `get_fanart_tv_images`, so every TV batch/webhook/auto-generate render logged `Fanart series fetch failed: name 'fanart_client' is not defined` and got no Fanart logos. Found by the new Problems summary on the user's log.

## v1.8.35 (2026-11-05) — `webui-overhaul-dev` branch

### Bug Fixes
- **Retry queue emptied itself** — the "Reuse cached poster for (days)" shortcut (Quirk #41) is meant only for webhooks and auto-generate, but the retry job calls `process_single_movie_poster()`/`process_single_tv_show_poster()` with `source="auto_generate"`, so it took the shortcut too: it re-sent the TMDb-keyed render (the fallback poster the item was queued for) and returned a result with no `needs_retry`, which the retry job read as resolved. Both reuse checks in `batch.py` now skip when `send_only_if_ideal` is set (retry job and Retry Now). Seen on the user's server: 14 items resolved this way on 2026-11-04/05 after the setting was set to 10 days.

## v1.8.34 (2026-11-04) — `webui-overhaul-dev` branch

### New Features
- **Starter overlays** — `backend/starter_overlays/*.json` (first: `jmxd.json`, the user's "MediaInfo - jmxd" and "Audience Rating - jmxd" from their own setup, 81 + 6 layers, with the user's per-layer tweaks and no whole-overlay rules). Image layers carry `url`s to jmxd/Kometa pinned at commit `36e9852`, not `asset_id`s; `POST /api/overlay-starters/{id}/install` (`backend/api/overlay_starters.py`) downloads them with the Kometa importer's `download_remote_image()` + `_AssetSaver` (reuses identical files), fetches listed fonts into `config/fonts`, and saves the overlay under the starter's id with a credit note (409 if added; `replace=true` overwrites it with the shipped version in place, so presets using it stay linked). `GET /api/overlay-starters` reads `starter_overlays/index.json` + its files from simposter-assets (at most every 10 minutes, `?refresh=true` for Check for new), keeps the last good copy in `config/cache/starter_overlays/`, and falls back to the bundled files; a remote starter replaces a bundled one with the same id. Optional `min_version` per starter (listed but not addable on older installs). `StarterOverlaysModal.vue` next to Import Kometa.

## v1.8.33 (2026-11-03) — `webui-overhaul-dev` branch

### Improvements
- **Changed Outside Simposter grouped** — `list_drifted()` adds each item's `library_id` (`db.get_library_id_for_rating_key()`, seasons via their show); `HistoryView.vue`'s `driftGroups` groups by library group (else the library, else "Other"), then Posters / Logos / Backdrops, as collapsible `<details>` sections with counts.

### Bug Fixes
- **Every logo marked as changed** — `poster_drift.fingerprint()` used `convert("RGB")`, which keeps the hidden colour under transparent pixels; the cache shrink (or any resize/re-save) changes it, so a re-downloaded logo scored ~200 against what was sent. Now `_flatten()` draws transparent images on black first (RGB images give the same fingerprint as before). `recheck_art_fingerprints()` (startup thread, once: `drift_fp_alpha_v1`) recomputes stored logo/backdrop fingerprints from `drift_sent/` copies and clears marks that no longer hold against the cached image.

## v1.8.32 (2026-11-03) — `webui-overhaul-dev` branch

### Improvements
- **Live overlay badge** — the Overlay Manager list and editor mark an overlay a live Kometa file writes to (matched by the file's `config_id` from `GET /api/live-kometa-files`, not the `overlay-live-` id prefix), with the file path and interval in the tooltip, and a note in the editor that its layers are replaced when the file changes.

- **Overlay notes & credits** — new `overlay_configs.notes` column (`OverlayConfigSaveRequest.notes`, max 4000 chars). `save_overlay_config(notes=None)` keeps the stored notes, so Kometa re-imports and live file syncs don't wipe them; preset shares and database backups carry them via `overlay_bundle`. The list renders http(s) links without `v-html`; editing notes doesn't offer a poster refresh.

- **Smaller image caches** — new `backend/cache_images.py`. Display caches (`posters` via both `_save_poster_cache()`, and `backdrops`/`square_art`/`thumb_art`/`logos` via `art_cache.save_cache()`) are written downscaled: posters 1000px tall, others 1280px long side, JPEG 85; logos 800px wide PNG (alpha kept). Resend caches (`save_render_cache()`, `save_render_cache_by_tmdb()`) store a PNG render as full-size JPEG 95, 4:4:4. `start_shrink_existing()` (startup thread, once: `applied_migrations` `cache_shrink_v1`) rewrites older files, keeping each file's mtime so cache URLs and thumbnails stay valid. Backup no longer copies the cache: `fetch_and_cache(full_copy_to=...)` writes the full-size original straight to the backup file. Measured on test images: a 17.6 MB poster PNG -> 255 KB display copy; an 8.4 MB render -> 3 MB JPEG.

### Bug Fixes
- **Rename asked to refresh posters** — `saveConfig()` offered Overlay Refresh on any unsaved change. It now compares `renderSnapshotOf()` (the config without its name and without layer names; a layer rename also renames it in hide rules) against the saved one.

## v1.8.31 (2026-11-02) — `webui-overhaul-dev` branch

### New Features
- **Type-in preset editing in Template Manager** — `PresetEditForm.vue` (fields from `services/presetFields.ts`: every option the editors save, grouped Image/Logo/Text/Extras, same ranges and units, `percent` stored 0-1) replaces the read-only summary. Series saves go through the merge endpoint `/api/presets/save` with only the form's fields and both overlay lists (never `season_options`); season saves send the full resolved season object to `/api/presets/save-season-options`, which keeps the diff. Kometa presets get their own field list. Unsaved edits are confirmed before collapsing a card or leaving the page.
- **Only the settings that apply** — `PresetField.showIf`/`isFieldVisible()` hide fields whose switch is off or that don't apply (logo hex unless `logo_mode` is hex; logo box/style/drop shadow with no logo; drop-shadow, text-shadow and outline details while off; every text field while custom text is off; border details while off); hidden fields keep their stored value. Fields sit under `section` sub-headings. Fallback rules (logo source, poster/logo fallback action, template, preset) moved from the ⚙ popup into a Fallback tab (series view only); a non-"template" action clears its target. The popup was removed; it also saved without the preset `name`, which reset a renamed preset to its id.
- **Overlay order per preset** — `PresetOverlayList.vue`: top-first list (stored bottom-to-top in `overlay_config_ids`), add on top, ↑/↓, above/below logo & text, remove; missing overlays are shown and kept. Season view shows "Same as series" until overridden. The editors' Overlays card lists ticked overlays first in draw order with a position number.
- **Refresh prompt after a preset's overlays change** — new `POST /api/overlay-refresh/by-preset` and `/run-preset` (`backend/api/overlay_refresh.py`), `overlay_refresh.preset_overlay_lists()`/`match_preset_states()`, `db.set_overlay_state_overlay_lists()`. Tracked posters whose snapshot equals the preset's old lists are offered; posters with other overlays can be included (checkbox, off by default); posters already on the new lists, or of a kind (series/season) whose lists didn't change, are left out. Run rewrites the chosen snapshots' overlay lists and starts a normal non-forced refresh per library group. Shown by Template Manager and by Save Preset in both editors (`usePresetRefreshPrompt.ts`, `PresetRefreshPrompt.vue`).
- **Unraid template** — `unraid/simposter.xml` (port 8003, appdata → `/config` required; TMDb/Plex/Jellyfin/TVDB/Fanart keys, PUID 99/PGID 100 optional). New `JELLYFIN_URL`/`JELLYFIN_API_KEY`: `db.seed_jellyfin_from_env()` adds the server to `mediaServers` once, recorded in `applied_migrations` as `env_jellyfin:<id>` so a server removed in the UI isn't re-added; the id is `_media_server_id()`, the same FNV-1a hash as `mediaServerId.ts`.
- **Date rules for overlays** — new "Dates" field group: `today` (only `between`/`not_between`), `added_date`, `release_date` (TMDb release / first air date, cached in a new `release_dates` table for 30 days, daily while TMDb has none), `days_since_release`, and `days_since_added` moved into it. `between` takes `[start, end]` (or `a..b`): MM-DD ends are a yearly range that may wrap New Year, YYYY-MM-DD ends a fixed range; `gt/gte/lt/lte` compare dates when the value is a date. Same logic in `overlay_engine.py` and `overlayEngine.ts` (`date_in_range`/`dateInRange`). Rule editor uses `DateRangeInput.vue` (Every year toggle, month/day selects, quick picks). Preview: "Pretend today is" (both modes) and Date added / Release date example values. `today` uses the server's local date; seasonal layers change at the next render or scheduled Overlay Refresh.

### Bug Fixes
- **Template Manager on a phone** — the preset name was squeezed to 0px by the action buttons; the header now wraps.
- **TVDB/Fanart env keys ignored** — `_apply_runtime_settings()` set `TVDB_API_KEY`/`FANART_API_KEY` (and TMDb) to the saved value or `""`, wiping a container env var; it now falls back to the env var when nothing is saved.
- **Sticky previews never stuck on desktop** — `.main-pane` (App.vue) was `overflow-y: auto` but never scrolls (the window does), which disables `position: sticky` inside it; now `overflow: clip` with `min-width: 0`, and `.workspace` uses `minmax(0, 1fr)` (same fix as phones in v1.8.30). Template Manager's preview panel and Batch Edit's preview sidebar now follow the page.
- **Template Manager fallback** — no fallback template dropdown; the fallback preset list is this template's own presets (minus itself) and saving stores the template automatically. The ✎ (rename) button also opens the card.
- **"Resend" re-uploaded stale posters** — with `existingContentMode=resend`, the webhook and auto-generate resend shortcuts re-uploaded whatever image was saved for the Plex item (e.g. a render from before the preset had overlays). New `backend/resend_policy.py` `resend_check()`: resend only when the preset has no overlays, the last real Plex render (skipping `resent_to_plex` rows) used the same template/preset with no fallback, and the preset wasn't edited since; otherwise render fresh, with a log line saying why.

## v1.8.30 (2026-11-02) — `webui-overhaul-dev` branch

### Improvements
- **Mobile layout** — checked every main page at 390px wide (Chrome phone emulation against a copy of the database) and fixed what was clunky. CSS only, all behind `max-width: 900px`/`600px` breakpoints; desktop is unchanged.
  - **Editors** (`EditorPane.vue`, `TvShowEditorPane.vue`): the preview pane moves above the controls and stays pinned to the top (`position: sticky`, image 30vh, or 15vh after "Smaller", remembered in `localStorage` `simposter-mobile-preview-small`); action buttons in two rows with their labels (they were icon-only and one was empty); the controls scroll with the page instead of in their own inner box; the TV editor's rendered-seasons strip is hidden on phones.
  - **App shell** (`App.vue`): on phones `.main-pane` is `overflow: clip` (was `auto`, which made it a scroll container and stopped sticky elements working) with the workspace column at `minmax(0, 1fr)`.
  - **Movies/TV Shows/Batch Edit/History**: sort and filter controls behind a "Sort & filter"/"Filters" button showing the current sort or number of active filters. History rows become cards (title, View, date, badges, library, preset, path or error).
  - **Template Manager, Overlays**: grid columns `minmax(0, 1fr)` so content no longer runs past the screen; **Local Assets, Collections**: header and filter rows wrap; **Settings**: less nested padding.

## v1.8.29 (2026-10-31) — `webui-overhaul-dev` branch

### New Features
- **Update notifications** — new `backend/update_notice.py`: `check_and_notify()` runs every 6 hours (first run 5 minutes after start-up, `schedule_update_check()` in `scheduler.py`), reuses `version_info.check_for_updates()` for the running branch, reads that branch's `frontend/src/releaseNotes.ts` from GitHub (`parse_release_notes()`, `highlights_between()`), and sends `send_app_update_notification()` (Discord embed / Apprise text: new version, running version, highlights, how to update). Announced once per version (one-row `app_update_notice` table; only marked when a notification went out). New "App updates" toggles (`discordNotifyAppUpdates`/`appriseNotifyAppUpdates`, default on, source `app_update`).

### Improvements
- **History merges multi-server rows** — `HistoryView.vue`'s `displayRows` folds rows with the same title, year, template, preset, source and kind of action on different servers within 5 minutes into one row ("Sent to Plex + Jellyfin"), using the Plex row for the preview and title link. Display only; the database keeps one row per server.

## v1.8.28 (2026-10-31) — `webui-overhaul-dev` branch

### Bug Fixes
- **Overlay Refresh failed forever on a removed item** — `_upload_tracked()` only retried a 404 for Jellyfin/Emby. It now also looks a movie up by TMDb id in the tracked library (`_find_moved_item()`, for a Plex rating key that changed) and moves the tracked row; when nothing is found it raises `ItemGone`, and the run deletes the row and counts it as `gone` (page, log and notification).
- **Re-imported Jellyfin/Emby copy announced as auto-generated** — the scan's re-import detection keeps the old id (`reimported_from`); `_deliver_cached_plex_render()` copies the old id's last send (`db.get_last_poster_send()`) source/template/preset into History and skips the notification.

## v1.8.27 (2026-10-30) — `webui-overhaul-dev` branch

### Improvements
- **Small poster thumbnails for grids** — posters Simposter sends are 2000x3000 renders of 4-9 MB and Plex/Jellyfin return them at that size, so the poster cache (and every grid tile) held full renders. New `poster_thumbnail()` (movies.py) writes a 600px-high JPEG to `posters/thumbs/`, regenerated when the source is newer, served by `/api/movie|tv-show/{id}/poster?thumb=1`. `posterThumbUrl()` (`services/posterThumb.ts`) adds it in `MovieCard.vue` and both Batch Edit grids. Cleanup's poster category includes `thumbs/`.
- **Dependencies** — fastapi 0.162.0, pydantic-settings 2.16.1, apprise 2.1.0 (Dependabot #83/#84/#82). Checked against FastAPI's breaking changes since 0.143 (form and body defaults, removed `**extra`); pydantic-settings now needs Python 3.11+ (Docker uses 3.12).

### Bug Fixes
- **Season History titles and library** — `_record_editor_history()` looked a season's title up by its own id, which fell through to `poster_history` and returned the previous row's already-suffixed title. Seasons now use the editor's show title. `get_library_id_for_rating_key()` also maps a season through `season_media_info.show_rating_key`; the Jellyfin row falls back to `library_in_group()`, and `api_plex_send()` prefers Plex's `librarySectionID`.
- **History links didn't open the editor** — `tryOpenEditItem()` (App.vue) compared `?edit=` to the TMDb/TVDB id, but History passes the server's item id. It now tries the item id (own key, then a merged card's `other_servers`) first.

## v1.8.26 (2026-10-30) — `webui-overhaul-dev` branch

### Improvements
- **Tracked posters as one list** — replaces v1.8.25's grouped view. Columns: item, preset (`/overlay-refresh/items` now returns `template_id` and `preset_name`), overlays sent with, server, last sent; sortable headers (title / preset / overlays / last sent, remembered in `localStorage`), preset and overlay filters, and the bulk Re-send/Remove act on the filtered list. The title's tooltip shows what's drawn on the poster now.
- **Log cleanup** — `_log_overlay_summary()` writes one "Not drawn: N (rules didn't match / lost in a badge set / hidden by another layer)" line at INFO, with each layer's reason at DEBUG. Scans collect art changed in Plex into one "Re-downloaded art changed in Plex" line with titles (`_log_changed_in_plex()`), instead of one line per item with only its rating key. Moved to DEBUG: scan progress, label-fetch and fetch-start lines, `[PLEX] Loaded N movies/collections`, `[CACHE] refreshed N ...`, `[FANART] Fetching logos`, and the successful "Poster upload verified" check (a size mismatch is still a warning).

## v1.8.25 (2026-10-30) — `webui-overhaul-dev` branch

### Improvements
- **Tracked posters grouped** — Overlay Refresh's tracked list is grouped by what's on the poster (default), by overlays sent with, or not at all, with title/last-sent sorting and a Re-send per group (remembered in `localStorage`).
- **Clearer refresh reasons** — `_describe_change()` writes "now shows X; no longer shows Y; Resolution: 1080 → 4k; X restyled (position, color)" (changed setting keys mapped to words), joined to the data cause with " → ". The summary notification groups titles by reason.
- **Render log** — `describe_failure()` says "not on any list it checks" instead of "List is unknown" when lists loaded and the item isn't on one.
- **Dependencies** — fastapi 0.143.0 (its one breaking change, opt-in OpenTelemetry setup, doesn't affect Simposter) and numpy 2.5.4 (Dependabot #78/#77).

### Bug Fixes
- **No database backup on upgrade in Docker, and a backup taken after migrating** — `get_app_version()` only read `frontend/src/version.ts`, which the Docker image doesn't contain, so it always returned "v1.0.0" and a version change was never seen. It now falls back to `build-info.json`. The backup moved to `_backup_before_upgrade()`, run at the start of `init_database()` before any migration (it used to run after), and uses SQLite's backup API so writes still in the WAL file are included. The first upgrade from an older image is saved as `simposter_v1.0.0.db.bak`.
- **Changed show-when rules re-rendered unchanged posters** — the per-layer design hash in `overlay_summary()` covered the whole element, including `conditions`, so a rewritten TMDb ID list (e.g. UMTK's daily live-file rewrite) marked every poster drawing that layer as changed. `element_design()` now leaves out selection-only keys; the look settings are stored as `options["_designs"]`. Existing records with the same layers are moved to the new form without a re-render.
- **Batch Edit didn't send to Jellyfin for items shown under their Jellyfin copy** — `sync_render_to_linked_servers()` looked the item up by TMDb id even when the batch item was already the Jellyfin item, and a failed lookup was only logged at debug. New `known_item_ids` sends to the item's own server without a lookup; every skipped target is logged at INFO with the reason.

## v1.8.24 (2026-10-29) — `webui-overhaul-dev` branch

### Bug Fixes
- **Webhook posters that reached Jellyfin/Emby later had no notification and showed as Auto** — when a linked server hadn't imported the item yet, `_sync_poster_to_other_servers()` skipped it and the next scan sent the cached render via `_deliver_cached_plex_render()` as `auto_generate`, without a notification. The sync now queues the target (`_queue_pending_sync()`); a follow-up thread looks again after 1, 2, 5, 10 and 20 minutes and sends it as a webhook send with a notification. A scan that finds the item first takes the entry over (`claim_pending_sync()`) and records/notifies it as the webhook, with its template and preset; other scan deliveries now notify as auto-generate.
- **History's library filter listed each group's libraries separately** — options are now one per library group (`group:<id>`); `GET /api/poster-history` accepts a comma-separated `library_id`.
- **Overlay Refresh listed each title once per server** — tracked posters are grouped by title/year/season/overlays with all servers shown; actions send every copy's key. Check results are merged by title and result.

## v1.8.23 (2026-10-28) — `webui-overhaul-dev` branch

### Bug Fixes
- **Grid resend wasn't in History** — `api_render_cache_resend()` (the card's resend arrow) wrote no History rows. It now records one per server reached: `resent_to_plex`, or a new `resent_to_media_server` for Jellyfin/Emby ("Resent to <server>" in History, with its own filter option and preview), plus one per Plex season (`Show - Season N`), with the template/preset of the last History row for that poster and the library from the scan cache. The new action counts as "sent" for drift tracking, the scan's already-sent check and the Batch Edit status pill.

## v1.8.22 (2026-10-28) — `webui-overhaul-dev` branch

### Bug Fixes
- **Jellyfin/Emby TV "current poster" stayed old after a send** — `media_server_send._cache_poster_after_upload()` always wrote the movie poster cache (`<id>.jpg`, `movie_cache`), but TV shows and seasons are served from the TV cache (`tv_<id>.jpg`, `tv_cache`, `/api/tv-show/<id>/poster`). It now writes the TV cache for a show or season (`is_tv`, or looked up in `tv_cache`); the webhook linked-server sync uses the same helper instead of its own movie-only copy.
- **Search listed a title once per server** — the top search built one section per library from the unmerged `/api/movies`/`/api/tv-shows`, so a title on Plex and Jellyfin showed twice and each result's editor only knew its own server. New `buildSearchGroups()` (App.vue) makes one section per library group and merges copies with the same TMDb id (TVDB first for shows), led by the group's `preferredServerId` (else Plex), with the rest as `other_servers`/`also_on`, so the editor's send picker lists every server. Groups with `mergeItems: false` and libraries in no group are unchanged.
- **History missed editor sends to Jellyfin/Emby, and the Plex row had no library** — `api_send_poster()` wrote no History row; editor sends (those carrying `render`) now get a `sent_to_media_server` row with title (`Show - Season N` for a season), library, template and preset (`_record_editor_history()`). `api_plex_send()`'s row now takes the library from the scan cache first, since an editor opened on the Jellyfin copy sends the Plex copy without a Plex library id.
- **Other servers' grid thumbnails after an editor send** — both editors only refreshed the server on screen; `refreshSentThumbnails()` now re-reads the poster of every other server copy that got it and updates its grid thumbnail.
- **Editor kept the previous preset's overlays** — `applyPresetOptions()` (both editors) and `reloadPreset()` (movie editor) only set `overlayConfigIds`/`overlayConfigIdsBelow` when the new preset had them, so switching to a preset with no overlays left the old ones ticked (and sent). They're now always set from the preset (empty when it has none), as copies, since the checkbox handler splices the array in place and used to edit the loaded preset's own list. The TV editor's season/series switch (`restoreSettingsForCurrent()`) passes `keepOverlays: true`, so overlays ticked but not yet saved survive switching seasons.

## v1.8.21 (2026-10-27) — `webui-overhaul-dev` branch

### Bug Fixes
- **Webhook resend reached only Plex** — with `existingContentMode=resend`, `process_webhook_poster_generation()` re-sent the cached poster to Plex and returned before the linked-server sync, so Jellyfin/Emby in the library group got nothing. The resend now calls `_sync_poster_to_other_servers()` with the exact bytes it sent to Plex (new `image_bytes`/`report` parameters); a server that hasn't imported the item yet gets it on its next scan, as before.
- **Logo/backdrop re-checked every scan when the server has none** — the scans only recorded an asset's version after an image came back, so an item with no logo kept its old version file and was flagged "Logo changed … refreshing" (and re-fetched) on every scan. The version is now recorded whenever the check ran (Plex movies and TV, Jellyfin/Emby).

### Logging
- Jellyfin/Emby uploads: `[JELLYFIN] Sent poster to <server name>: <title> (<size> MB, item <id>, HTTP <status>)` instead of `Upload response for Primary item=<id> … payload_bytes=<base64 size>`.
- Webhook resend: `Resent cached poster for <title> [<key>] to Plex, <servers>` plus "not yet imported on …" when a server doesn't have it.
- `[BATCH] Start` shows the title (or only the key when it isn't cached yet) instead of the key twice.
- A Jellyfin/Emby scan logs when an item was re-imported under a new id (`_scan_one_library()`, matched by TMDb/TVDB id against items that left the library), and auto-generate's delivery line says so and uses the server name.
- Linked-library scans: one line per library (`[SCAN] Jellyfin Movies: 622 movies (1 new)`) instead of a raw dict.
- Drift: one `[DRIFT] N changed outside Simposter this scan: …` line per scan (`poster_drift.flush_notifications()`); the per-item line moved to DEBUG.

### New Features
- **Refresh now in Overlays → Scheduler** — "Refresh ratings & lists now" fetches every list any overlay uses and the ratings of every tracked poster whose overlay uses a rating, ignoring their age (`overlay_refresh.refresh_all_data()` in a background thread, `POST /api/overlay-refresh/data-refresh/now`; `list_sources.refresh_due()` and `mdblist_client.prefetch_ratings()` gained `force`, and one failing list no longer stops the rest). Each library group's row has "Run now" (a normal Overlay Refresh). `GET /api/overlay-refresh/data-refresh` returns the refresh and run states so the card can poll.

### Improvements
- **Ratings fetched in batches before Batch Edit and auto-generate** — when the preset's overlays use a rating, `overlay_engine.prefetch_ratings_for_render()` fetches the items with no fresh cached rating 100 per MDBList request before the renders start (Batch Edit's `_execute_batch()`, Plex and Jellyfin/Emby auto-generate), so the renders find them cached instead of making one request per item. Items with fresh ratings cost nothing; items MDBList doesn't have are remembered until the cache expires. Webhooks and the editor still look up a single item.
- **Ratings kept 45 days by default** (was 7; Kometa uses 60). A stored 7 (the old default) is moved to 45 once (`applied_migrations` 'ratings_days_45'); any other value is kept.
- **Simposter User-Agent** — MDBList, TMDb, Fanart.tv and TVDB requests now send `Simposter/<version> (+https://github.com/PJGitHub9/Simposter)` (`config.api_user_agent()`), so those services no longer list the calls as "python-requests".

## v1.8.20 (2026-10-27) — `webui-overhaul-dev` branch

### New Features
- **Quality overlays for TV shows and seasons** — a show or season has no file of its own, so resolution/codec/audio were always empty for them and "4K" rules and resolution badges never matched on TV. A show now takes its best episode's values (highest resolution, then most audio channels), and each season its own best episode's, matching Kometa (a show is 4K when any episode is). Plex: the TV scan reads `/library/metadata/{show}/allLeaves` (one extra request per show, every episode version counted), and a show/season rendered before a scan reaches it is looked up live (`config.plex_show_media_info()`, from `get_plex_media_info()`). Jellyfin/Emby: the scan lists each series' episodes with their streams (`JellyfinClient.list_episode_media()`), every scan, since an upgraded episode needn't change the series' Etag; the empty series-level metadata fetch is skipped. Season values are stored in a new `season_media_info` table, read by `get_cached_media_info()`. Audio language is only filled where the episode list includes streams (Jellyfin/Emby; Plex's episode list doesn't).
- **Share presets as a file** — a share button on each preset in Template Manager, and "Share N selected", open `PresetShareModal.vue`: include the preset's overlays or not, and leave out default settings or not. `POST /api/presets/share` returns a `.json` when nothing else is needed, or a `.zip` (`presets.json` + `assets/` overlay images + `fonts/`) when overlay images or fonts must go with it. Fonts are taken from `config/fonts` only when the other install can't download them (Simposter's font set and Kometa's fonts are left out). Without overlays, the overlay ids are removed from the shared preset. `POST /api/presets/share-info` feeds the dialog. Import / Export → Open file takes the `.zip` (`POST /api/presets/import-file`, which also takes a `.json`); images go through the normal overlay import (identical overlays reused, conflicting ones renamed), fonts are saved to `config/fonts` unless a font with that name exists.
- **Fonts from simposter-assets** — Simposter now downloads fonts from its own repo (`PJGitHub9/simposter-assets`, `fonts/`): 24 open-license families (180 names, e.g. `Oswald-Bold`, `Raleway-SemiBoldItalic`) indexed by `fonts/fonts.json`. Tried before Kometa's repos (now a backup) in `_load_font()`, the Arial look-alike and `prefetch_fonts()`; the named weight is applied on variable files. Index cached in `config/fonts_cache/simposter-assets/` and re-checked daily; files downloaded on first use. Importing the Simposter defaults downloads the whole set in the background (`_asset_fonts` in the default template, `prefetch_all_asset_fonts()`). The names are in the font list, and the Overlay Manager preview loads them (variable files at their default weight).

### Improvements
- **Overlay Refresh says what changed** — each tracked poster now also stores the values its overlays' rules check (lists it's on, ratings, resolution, file name, labels; `overlay_engine.condition_facts()`, kept outside the change signature). The reason names only the values that flipped a rule, then the layers: "now on list Trending Now: added Trending frame", "Audience rating 8.4 → 8.7: added High score". Posters tracked earlier get the values recorded the next time a check finds them unchanged.

## v1.8.19 (2026-10-27) — `webui-overhaul-dev` branch

### New Features
- **Refresh posters after editing an overlay** — saving a changed overlay in the Overlay Manager looks up tracked posters sent with it (`GET /api/overlay-refresh/by-overlay?config_id=`, per library group) and, when there are any, shows `OverlayRefreshPrompt.vue` listing them by title with their servers. "Refresh posters" calls `POST /api/overlay-refresh/run-overlay`, a normal (non-forced) Overlay Refresh limited to those posters per picked group, so only posters whose overlay now comes out differently are re-sent; a group already running is reported as skipped.

### Improvements
- **Overlay Refresh notification lists each title once** — the same poster on Plex and Jellyfin was two lines and counted twice; `send_overlay_refresh_notification()` now merges by title ("Title: reason (Plex, Jellyfin)") and counts titles.

## v1.8.18 (2026-10-26) — `webui-overhaul-dev` branch

### New Features
- **Kometa import for movies and TV at once** — library type `both` in the import modal and live Kometa files. `kometa_import.expand_file_both()` expands the file as movie and as show (templates and `run_definition` can differ by type) and merges: a layer identical both ways (ignoring the movie/show rule) is kept once without that rule; a one-type or differing layer keeps a `media_type ne …` rule (the TV version of a differing layer is reported as "Name (TV)"). Elements/report entries carry a temporary `_entry_key` so `finalize_elements()` matches each version to its own image/font. Live files with `both` refresh every library group.
- **Overlays → Scheduler** (`OverlayScheduler.vue`, a collapsible card on the Overlay Manager page): "Re-check ratings every N days" and "Re-check lists every N hours", stored in a new one-row `overlay_data_refresh` table (`list_sources.get_refresh_settings()`/`save_refresh_settings()`, `GET`/`POST /api/overlay-refresh/data-refresh`), kept out of the settings table so a Settings save can't reset it. Ratings start from the old `mdblist.cacheDays`; lists default to 24 hours. MDBList ratings use the ratings time, and every list service (MDBList, WeTrakr, SIMKL, Floppy) uses the lists time. The card also lists each library group's Overlay Refresh schedule and next run with a link. The "Keep ratings and lists for" field is gone from Settings → General → MDBList.

### Improvements
- **Overlay Refresh fetches due data first** — `overlay_refresh.prepare_data()` runs before a check/refresh run: it collects the lists and ratings the group's overlays use, re-fetches lists past their time synchronously (`list_sources.refresh_due()`, `get_list(wait=True)`) and prefetches due MDBList ratings in batches. Fresh data comes from the cache with no API call. A render outside a run still serves a stale list and refreshes it in the background.
- **"How overlays work" guide** (`OverlayWorkflowGuide.vue`) at the top of the Overlay Manager: the four steps (make an overlay or live Kometa file, tick it in the editor's Extras → Overlays and Save Preset, send, keep current with Scheduler + Overlay Refresh), with links that open the Scheduler/Advanced cards. Hideable, remembered in `localStorage` (`simposter-overlay-guide-hidden`).
- **Floppy token security** — saving Settings with a changed Floppy address (scheme or host) and the token left masked/blank now clears the stored token instead of keeping it for the new address (`save_ui_settings_endpoint`); the Floppy client compares scheme as well as host and refuses link-local/metadata addresses.
- **TV editor sent only to Plex for a Plex show with linked servers** — `TvShowEditorPane.vue`'s `doSend()` took the multi-server loop only when `isNonPlexItem` (changed from `showMultiServerSend` in `98f2fbc` to allow multi-season sends), so a Plex-sourced show's picked Jellyfin/Emby targets were ignored and the Plex-only loop ran. It now also takes the loop when the show has `other_servers`; `sendPosterToServer('plex-1', …)` passes the season index to `render.send()` like the Plex-only loop.
- **Running without Plex (from an audit)** — the retry queue (scheduled and Retry Now) and auto-generate's helpers built requests with only `send_to_plex`, so a Jellyfin/Emby item's retry rendered and sent nowhere and was still marked resolved; `batch._route_to_item_servers()` now targets the item's own server plus its library group (Plex items unchanged). The retry job's existence check (`scheduler._plex_item_exists()`) asks the item's own server, and returns "unknown" instead of asking an unset Plex. `JellyfinClient.item_exists()` no longer reports a network/server error as "deleted" (which dropped queued items). Overlay Manager's "A real movie or show" picker lists every server's libraries (`/api/media-server/libraries`). `test_plex_connection()` answers `not_configured` without a request when no Plex URL is set. `.env.example` marks Plex optional with its lines commented out.
- **Season sent to Plex titled "Season 2"** — `api_plex_send()` took the title/year from the season item's own metadata, so History, notifications, `{title}` in the rendered poster and the asset-folder save path all used "Season 2" with no year. For a `type="season"` item it now uses `parentTitle`/`parentYear`; History and notifications read "Show - Season 2".
- **Kometa re-import finds library images** — the upload import only matched images against files uploaded with the YAML, so importing a file again with just the `.yml` (e.g. a TV copy of a movie import) reported every image missing and saved layers without images. `library_image_finder()` (api/kometa_import.py) looks up Your images by the name the asset saver gives a file (`assets/<sanitized stem><ext>`) or the asset's name, after the uploads (`chain_finders()`); the returned library path makes the saver reuse the asset. Live Kometa files use it after the disk lookup (`live_kometa._image_finder()`).
- **TMDb requests retry on network errors** — `tmdb_client._tmdb_get()` had no retry, so a DNS lookup that timed out failed the item (a 10-movie batch with 8 workers lost 5 at once to `Temporary failure in name resolution`). It now uses one pooled `requests.Session` (connections reused across workers) and retries connection errors/timeouts and 429/502/503/504 twice (after 2s, then 5s); other HTTP errors fail at once as before.
- **Jellyfin/Emby-only Batch Edit notification said "Saved locally"** — the completion notification's action was `sent_to_plex` when Plex was ticked and `saved` otherwise; a run that only synced to Jellyfin/Emby now uses `sent_to_media_server` (Action "Sent", Servers from the synced list).
- **Posters sent without overlays aren't tracked** — `_has_overlays()` counted any send with a preset; it now needs the send's own overlay lists or the preset's legacy `overlay_config_id`. `prune_without_overlays()` removes the old rows at startup and before each run.

## v1.8.17 (2026-10-26) — `dev-overlays` branch

### New Features
- **WeTrakr, SIMKL and Floppy lists for overlays** — new `backend/list_sources.py` turns any list link or key into one canonical key (MDBList and WeTrakr/SIMKL list URLs, `wetrakr:<status>`, `simkl:<status>`, `floppy:list:<id>`), so the existing "list" condition field works for every service. Clients: `wetrakr_client.py` (app key in the `wetrakr-api-key` header; public lists need only the key, private lists and tracking lists use the device-code sign-in), `simkl_client.py` (AUTH V2 device flow, every list read signed in; watchlist buckets re-fetched only when `/sync/activities` says something changed; custom lists are PRO/VIP and a free account's `premium_only` answer becomes a clear error), `floppy_client.py` (server address + app token, `/api/v1/lists/`). Contents (TMDb ids) share `list_cache` and MDBList's cache days; a stale list is served from cache while a background thread refreshes it.
- Sign-in tokens are kept in a new `list_source_auth` table, not the settings table, so a Settings save never drops them. New settings `wetrakr.clientId`, `simkl.clientId`, `floppy.url`, `floppy.token` (the keys masked like other secrets); `Bearer` tokens and these keys are masked in logs.
- Endpoints: `GET /api/list-sources/status`, `POST /api/list-sources/{provider}/test`, `POST /api/list-sources/{provider}/connect` (+ `/connect/poll`, `DELETE`), `GET /api/list-sources/my-lists`, `POST /api/list-sources/resolve`.
- Settings → General has WeTrakr, SIMKL and Floppy sections with Test and Connect account. The overlay rule editor's "On a list" offers your lists grouped by service, or a pasted link (looked up through `/resolve`).

## v1.8.16 (2026-10-25) — `dev-overlays` branch

### Bug Fixes
- **Several TMDb ids on one Plex item** — `extract_tmdb_id_from_metadata()` used the first `tmdb://` GUID; Plex can keep an old one (seen: an entry for the film's working title). With more than one, `_pick_tmdb_id()` uses the id TMDb's `/find/{imdb}` returns for the item's IMDb GUID (`tmdb_client.find_tmdb_ids_by_imdb()`); no IMDb id or no match keeps the first. Picks are cached per process and logged. Stored rows are corrected by the next Plex scan.

## v1.8.15 (2026-10-23) — `dev-overlays` branch

### New Features
- **Two new starter presets** (`_DEFAULT_PRESETS_TEMPLATE` in presets.py): `budget-mm2k` and `budget-cl2k`, both 26px white border, textless posters and fixed text boxes; mm2k draws `{title}` as text, cl2k uses the logo with a `{season}` caption on season posters. Shipped without overlay links.
- **Starter fonts** — `/api/presets/default-template` now includes `_fonts` (`STARTER_FONTS` in universal.py: Arimo, Roboto, Inter, Montserrat, Lato, Comfortaa, Bebas Neue; all OFL/Apache 2.0, fetched from Kometa's GitHub repos, not shipped). `/api/presets/import` downloads those plus every `font_family` the imported presets use, in a background thread (`prefetch_fonts()`); fonts already on disk or unknown names are skipped.

### Bug Fixes
- **Arial on Docker** — Arial isn't free to ship and isn't in the image, so presets using "Arial"/"Arial Bold" (the starters included) fell back to DejaVu Sans. `_OPEN_SUBSTITUTES` maps Arial/Helvetica to Arimo (metric-compatible, Apache 2.0) when the real font isn't installed; it's tried after local and system fonts.
- Kometa Creator font names: `Bebas-Regular` now points to upstream's renamed `BebasNeue-Regular.ttf`, `Helvetica-Bold` (commercial, removed upstream) falls back to Arimo Bold, and `PlusJakartaSans-Bold` was added. A font already in `config/fonts_cache/` is always used first by exact name, so installs that downloaded `Helvetica-Bold.ttf` or `Bebas-Regular.ttf` earlier keep using them. A failed download isn't retried on every render (until restart).

## v1.8.14 (2026-10-23) — `dev-overlays` branch

### New Features
- **Drift detection for logos and backdrops** — `poster_fingerprints` gains an `asset_type` column (rebuilt once from the v1.8.11-13 `(server_id, rating_key)` key). Logo/backdrop sends are fingerprinted in `PlexClient`/`JellyfinClient.upload_image()` and the direct Plex posts (plexsend, Batch Edit's logo upload, Backup restore); the sent bytes are kept in `config/cache/drift_sent/` so "Put back" can re-upload them. Scans compare a re-downloaded logo/backdrop the same way as posters. History's tab shows the asset type and the right images; `GET /api/poster-drift/{server}/{key}/sent?asset=` serves the kept copy; resend/dismiss take `?asset=`. Notifications say "Art Changed Outside Simposter".
- **"Changed" badges** on Movies/TV Shows cards and the Logos/Backdrops grids (`GET /api/poster-drift/keys`, `useDriftKeys.ts`), linking to History → Changed Outside Simposter (`?tab=drift`).
- **Thumb Art in Media Mirror and Backup** — `thumb_art` asset type (Jellyfin/Emby only: offered in Media Mirror when the source and a target are Jellyfin/Emby; on Backup for a Jellyfin/Emby library, where Plex items are skipped). Backup shows Square Art only for Plex libraries.

### Improvements
- **Scans re-check logos and backdrops** — `asset_changed_on_server()`/`record_asset_version()` generalize the poster version files (`.logover`/`.artver`). Plex: the movie scan reads the `clearLogo` Image URL and `art` from the metadata it already fetches; TV uses the listing's `art` and the poster path (Plex stamps every image of an item with the same update time). Jellyfin/Emby: `ImageTags.Logo` and `BackdropImageTags[0]` from the listing.
- **Overlay Manager preview fonts** — new `GET /api/fonts/file?name=` (same folders as the render, fetches Kometa fonts on first use); the preview loads them with `FontFace` and draws text with them.

### Bug Fixes
- **Kometa text rendered bold** — imported text names Kometa's font files (default `Roboto-Medium.ttf`), which Simposter didn't have, so `_load_font()` fell through to a bold system font (its default weight is 700). Kometa's own `fonts/` folder (117 files, `_KOMETA_REPO_FONTS` in universal.py) is now fetched from GitHub and cached on first use like the Kometa Creator fonts, and listed by `/api/fonts`. Imported text layers get `font_weight: "400"` (new `OverlayElement.font_weight`, used by `_load_element_font()`), so a font that still isn't found falls back to a regular weight. Existing imports need a re-import (live files: Check now).

### Security
- Live Kometa files: the folder picker (`/live-kometa-files/browse`) and `validate_path()` refuse UNC/network paths (`\\host\share`, `//host/share`), since opening one makes Windows connect to that host with the account's credentials; folder errors no longer echo the OS error text.

## v1.8.13 (2026-10-22) — `dev-overlays` branch

### New Features
- **Server file picker for live Kometa files** — new `GET /api/live-kometa-files/browse?path=` lists the subfolders and `.yml`/`.yaml` files of a folder on the Simposter server (hidden entries skipped, max 2000 entries), plus starting points (drives or `/`, and `/config`, `/kometa`, `/umtk`, `/tssk`, `/data`, `/mnt`, home and the config folder when they exist). New `ServerFilePicker.vue`, opened by a Browse… button next to the live-file path.

### Improvements
- Live-file status lists skipped overlays grouped by reason (e.g. text overlays with no `horizontal_offset`/`vertical_offset`).
- The Kometa importer warns when a `backdrop` overlay has no `back_color`, since it draws nothing.
- Overlay Manager: box-only (`backdrop`) layers are named "Background box", their Look tab shows only the box settings, and a layer warning appears when the box has no color or border.

## v1.8.12 (2026-10-22) — `dev-overlays` branch

### Improvements
- **Faster Jellyfin/Emby scans** — the library listing now asks for each item's `Etag` (an MD5 of the item's `DateLastSaved` in Jellyfin's source). New table `media_server_item_etags`; `_fetch_art_and_media_info_for_scan()` skips the metadata/logo/backdrop requests for items whose Etag hasn't changed since the scan that last fetched them (the poster-version check still runs for every item). The Etag is stored only after a successful metadata fetch, so failures are retried.
- Settings → Media Servers has a greyed-out **Silo** section marked "Future update" (placeholder only).
- **Settings → Output redesigned** — save layouts are cards with a live example (movie, show, season) computed by a port of `save_paths.apply_save_location_variables()`/`_sanitize()`/`resolve_save_path()`; templates, clickable variable chips and per-field examples only under Custom; "Send to Plex" folded into the Saving section ("Also save a copy when sending to a media server"); the Path Variable Examples section is gone. Stored settings are unchanged.
- Settings → Media Servers shows a "Testing required" tag and note on the Emby section (Emby support assumes the Jellyfin API and is untested on a real Emby server).

### Bug Fixes
- **Re-imported Jellyfin/Emby items** — when Jellyfin re-imports a file it gives the item a new id, and every send to the old id returned 404 until the next scan. New `upload_with_stale_retry()`/`refresh_stale_item_id()` (media_server_send.py): on a 404 (or a season that can't be found under the cached series id), the item is looked up again by TMDb/TVDB id in the same library, its cached rows are moved to the new id (`db.rekey_media_server_item()`: movie/TV cache, overlay refresh state, poster fingerprints, scan Etags) and the upload is retried once. Used by the poster/logo/backdrop/thumb-art send endpoints, Media Mirror target uploads and Overlay Refresh.
- **Jellyfin/Emby media info in Plex's vocabulary** — resolution is now `4k`/`1080`/`720`/`sd` (was `1080p`/`720p`) and audio language a 2-letter code (`en`, was `eng`), so per-value overlay badges set up in the Overlay Manager match Jellyfin items too. Existing rows are corrected by the next Jellyfin scan.
- **Overlay Manager preview** — studio and streaming badges for a Jellyfin/Emby item (or a TV show) now use the scanned TMDb id instead of asking Plex.
- A Jellyfin/Emby scan with auto-generate on no longer regenerates (or re-sends) a poster for an item that a Radarr/Sonarr webhook or a cross-server sync already sent one to. New `db.poster_already_sent()` checks History for a successful send to that item on that server; `process_new_media_server_content()` skips those items.

## v1.8.11 (2026-10-22) — `dev-overlays` branch

### New Features
- **Poster drift detection** — new `backend/poster_drift.py`. Every successful poster send stores a 16x24 RGB fingerprint per (server, item) in the new `poster_fingerprints` table (hooked into `record_poster_history()` for send actions, `_upload_poster_and_verify()` and the Plex resend paths). When a scan re-downloads a poster whose server version changed (Quirk #152; Plex and Jellyfin/Emby), it is compared with the stored one; a change beyond re-encoding/resizing noise is marked. The action is a preference (own table `poster_drift_config`, so a Settings save can't reset it): off, list, notify (one Discord/Apprise summary per scan) or resend (re-uploads the resend cache via `api_render_cache_resend()`). History has a "Changed Outside Simposter" tab with both posters side by side, "Put Simposter's back" and "Keep server's" (adopts the current poster as the new baseline). Endpoints `GET /api/poster-drift`, `POST /api/poster-drift/config`, `POST /api/poster-drift/{server}/{key}/resend|dismiss`. Items Simposter never sent are never reported.
- **Kometa blur** — `blur(N)` imports as a `blur` layer (`blur_amount`, 1-100, default 50); the strongest blur among a bucket's drawn layers is applied once (`GaussianBlur(N × canvas scale)`) before its other layers. Also addable in the Overlay Manager.
- **Kometa `font_style`** — stored on the layer and applied with `set_variation_by_name()` for variable fonts; other fonts ignore it.
- **Text addon images** — a `text(...)` overlay with an image keeps it (`asset_id`/`url`, `addon_position`, `addon_offset`, `addon_scale`), laid out like Kometa's `get_backdrop` (side by side top-aligned, or stacked and centered). Editable under "Image next to the text".
- **Kometa queues** — `parse_queues()` reads a file's `queues:` (lists, named lists with `settings` position/overlay_limit/default/dynamic_position; conditionals use their defaults), and queued overlays get `queue` + `queue_positions`. At render, selected layers of a queue take its positions by weight (highest first); extra layers aren't drawn. Same logic in the preview (`queuePlacements()`).
- **Remove overlays** (Overlay Refresh) and **Days since added / Show status** text values — see CLAUDE.md Quirk #174.

### Bug Fixes
- Media Mirror config is kept on a Settings save (stored `mirror` preserved per group; a removed server is still dropped).

### Security
- Pillow 13.0.0 on Python 3.11+ (12.3.0 kept for 3.10); `npm audit fix` (vite 8.3.5). A database restore only fills a media server's stored key when its URL matches.

## v1.8.10 (2026-10-21) — `dev-overlays` branch

Numbered 1.8.10 rather than 1.8.1: versions are compared part by part as numbers, so 1.8.1 would sort before 1.8.04.

### Security
- **Secrets in logs and errors** — new `redact_secrets()` (config.py) masks `api_key=`/`apikey=`/`api_token=`/`token=`/`x-plex-token=`/`secret=` values, `Token="..."` headers and every saved credential (settings keys plus each `mediaServers` token/apiKey). Used by `RedactingFormatter` for all log lines (simposter and uvicorn) and by the TMDb/TVDB/MDBList client errors and the key-test endpoints. Before, only the Plex token and TMDb key were masked, and `requests` errors carried the full URL with the key. Plex force-refresh fetches no longer put `X-Plex-Token` in the URL (it is already sent as a header).
- **Redirects re-checked** — new `safe_get()` (middleware/validation.py) follows redirects one hop at a time and runs the SSRF check on each (max 5). Used by the render image download, Kometa remote image downloads, URL badges (and the proxy that uses them), media-server send/notify image URLs and Plex logo/backdrop/square-art URL sends. Before, only the first URL was checked, so a public link could redirect to a LAN or cloud-metadata address.

### Documentation
- New `docs/OVERLAYS.md` (overlay guide). README, GETTING_STARTED, MEDIA_SERVERS, COLLECTIONS_AND_POSTERS, ARCHITECTURE and WORKFLOW updated for overlays, Kometa import, MDBList, Overlay Refresh and live Kometa files.

## v1.8.04 (2026-10-21) — `dev-overlays` branch

### New Features
- **Paste YAML** — the Kometa import modal has a "Paste YAML" box; the pasted text (must have a top-level `overlays:` or `templates:` line) becomes a `<name>.yml` file in the browser and goes through the same import as uploads, so images/fonts/zips can still be added alongside. Pasting again under the same name replaces the earlier paste.
- **Days since added / Show status** — new condition fields `days_since_added` (whole days since the cached `added_at`; `get_added_at_for_rating_key()`) and `show_status` (TMDb TV `status` mapped to continuing/ended/canceled/upcoming; `get_tv_show_details()` now returns `status`). Loaded only when a condition uses them (`needed_data()` keys `added`/`status`), with a reason in the overlay log when missing; listed in Show when, the preview's example values and `/overlay-preview-metadata`.

### Bug Fixes
- **TSSK filters** — `tvdb_status`/`tmdb_status` map to `show_status` (TMDb values translated) and `added: N` to `days_since_added lte N` (`added.not` → `gt`), instead of a hidden `_unsupported_*` condition.
- **Comma-separated filter values** — `label.not: A, B` (and other string/tag filters) are split into separate values as Kometa's `get_list` does; previously the whole string was one value, so the condition never matched. Regex filters are left whole.
- **`backdrop` overlays** — any overlay name starting with "backdrop" becomes a box, matching Kometa's `overlay.py`, instead of an image lookup.
- **Empty overlay files** — an empty/comment-only file, or `overlays:` with nothing under it, returns no layers plus a message instead of an error; an upload import skips it, a live Kometa file saves the empty overlay (clearing its layers).
- **ID-list note** — the "list only updates on re-import" note for `tmdb_movie`/`tmdb_show`/`tvdb_show` is reported as info, so those overlays show as ok.

## v1.8.03 (2026-10-20) — `dev-overlays` branch

### Bug Fixes
- **Remote overlay images** — a Kometa overlay with `url:`/`git:`/default images was imported as a link only: it rendered (fetched each time) but the editor's Image list showed nothing and the link wasn't visible. `finalize_elements()` now downloads it (`download_remote_image()`: SSRF guard, 15 MB cap, image check, once per URL per import) and saves it as an overlay asset (reused on re-import), keeping the link as a fallback; a failed download is reported and the layer keeps the link. Image and full-poster image layers show an "Image link" field in the editor. Applies to uploads and live Kometa files.

## v1.8.02 (2026-10-20) — `dev-overlays` branch

### Improvements
- **Overlays per poster in Overlay Refresh** — Tracked posters shows the overlays each poster was sent with (`state_overlay_ids()`: its stored `overlay_config_ids`, `overlay_config_ids_below` and the preset's legacy link; deleted ones flagged), a filter by overlay with counts, "Re-send these N" for the filtered posters and a per-poster "Re-send" (a forced apply run limited to those keys).
- **Readable overlay logs** — each overlay render logs one block: the item and overlays applied, the data the rules were checked against (resolution, codecs, TMDb/TVDB ID, labels, file name, MDBList ratings used or why they weren't loaded), the layers drawn (badges with their value) and a reason per skipped layer (failed condition with the item's actual value, lost in a badge set, hidden by another layer, or the overlay's own conditions); up to 8 skipped lines at INFO, the rest at DEBUG (`overlay_engine.explain_selection()`, `describe_failure()`, `data_summary()`). A preset pointing at a deleted overlay is warned about once per run with how to fix it. Per-layer drawing details and preview plumbing (option keys, cache flags, injected metadata, TMDb fetches) moved to DEBUG.
- **Overlay effect cache built ahead of time** — new `backend/overlay_cache.py`. At startup (background thread), after a database restore, and on preset save / season save / import, every preset's effect layers are generated from its stored options (series and season settings); deleting a preset removes its files.

### Bug Fixes
- **Wrong cached effects** — the cache file was `config/overlays/{template}/{preset}.png`, one per preset, and a cache miss generated it from whatever was being rendered. A season config with its own matte/fade/vignette, or a Square Art (square canvas) render, could put its layer there and every other render of that preset would then use it. Files are now `{preset}--{signature}.png`, where the signature covers the effect options and canvas size; old-style files are removed at startup and flagged by Cleanup.

## v1.8.01 (2026-10-19) — `dev-overlays` branch

### New Features
- **Live Kometa files** — Overlay Manager → Advanced. A server-side overlay YAML is re-read on an interval (`live_kometa_files` table, `backend/live_kometa.py`, `/api/live-kometa-files`, APScheduler job per file); when its contents change it is re-imported into the same overlay config (whole-overlay conditions kept), and optionally Overlay Refresh runs for every library group of that type. Local images/fonts are found next to the file or in the folders above it.
- **ID-list builders** — Kometa `tmdb_movie`, `tmdb_show` and `tvdb_show` import as `tmdb_id`/`tvdb_id` conditions instead of a hidden layer; the engine fills a missing id from the scan cache when a condition needs it, and "TMDb ID"/"TVDB ID" are Show when fields.

### Changes
- The Kometa importer's image/font matching and validation moved into a shared `finalize_elements()` used by uploads and live files; an image that can't be matched is now reported as "wasn't found".

## v1.8.0 (2026-10-19) — `dev-overlays` branch

### New Features
- **Overlay engine v2** — per-layer conditions (`conditions`: resolution, codecs, channels, language, edition, file path regex, labels, year, title, studio, streaming platform, MDBList ratings and lists), badge sets (`group` + `weight`, first match wins) and hide rules (`suppress`), plus Kometa-style placement (align + offset in a 1000x1500 space) with background boxes and outlines. Shared by `backend/overlay_engine.py` and the preview's `frontend/src/services/overlayEngine.ts`.
- **Whole-overlay conditions** — new `overlay_configs.conditions_json`; when they fail, none of the overlay's layers draw (real renders, Overlay Refresh and preview).
- **Kometa overlay importer** — Overlay Manager → Import Kometa expands Kometa's templates, maps what Simposter supports and reports the rest.
- **MDBList** — ratings and list membership for conditions and text, cached in the database (Settings → General).
- **Overlay Refresh** — per-library-group page that re-renders posters whose overlay would now come out differently, with a schedule, Plex label and log.
- **File paths from scans** — scans store each item's media file path for file-name conditions.
- **Overlay Manager redesign** — tabs for Layers / Badge sets / Show overlay when; per-layer Look / Position / Show when tabs; one pin-and-distance position control in pixels; plain-English layer titles; rename layers; warnings on layers that draw nothing; compare the overlay on several example or real posters; "Insert value" list for text; a larger editor; unsaved-changes prompt.
- **Branch-aware update check** — `/api/version-info` reads the running branch's `frontend/src/version.ts` from GitHub (cached for an hour) and `branches.json` from `main`, so the version badge shows an update on any branch, and a "Move to …" badge when the branch was merged, retired or deleted.

### Bug Fixes
- **Text variables** — plain (non-Kometa) text layers drew `{audience_rating}` literally; they now fill values and skip the layer when one is missing.
- **Preview badge size** — the preview capped image badges at half the canvas width; real renders never did.
- **Update check** — it only ran on `main` and queried a placeholder repository (`YOUR_USERNAME/simposter`), so it never reported anything.

## v1.7.12 (2026-10-16) — `webui-overhaul-dev` branch

### New Features
- **Preset exports carry their overlays** — Export all, Export selected (now `POST /api/presets/export-selected`) and Copy compact include an `_overlays` block: the overlay configs the presets use and their asset files (base64). Import recreates them; an identical existing config is reused, a different one with the same id is saved under a new id and the presets are repointed, and an asset file is never overwritten by a different one with the same name. Template Manager gained Download file / Open file. Shared code lives in `backend/overlay_bundle.py`.
- **Full database backup** — Settings → Advanced export now includes settings, presets, overlay configs and overlay assets (format `simposter-db-backup` v2); media-server keys are left out unless "include API keys" is ticked. Import takes a file, keeps current keys the backup doesn't have, clears the overlay effect cache, and applies settings and schedules without a restart. Caches, history and the retry queue aren't included.

### Bug Fixes
- **Database export/import never worked** — they queried preset columns that don't exist (`template_options`, `is_default`) and a nonexistent `templates` table.
- **Clearing overlays on save** — saving a preset with no overlays selected kept its previous overlays, because the empty list was sent as `undefined` and the backend merges with the stored options. The editors now always send the lists.

## v1.7.11 (2026-10-15) — `webui-overhaul-dev` branch

### New Features
- **Preview overlay** — new `PreviewOverlay.vue` in both editors: a corner toolbar (Boxes, Guides), logo/text boxes drawn on the preview that can be dragged to move or resized from a corner handle (writes back to the same settings as the sliders), and center lines plus a 5% safe-area guide. Replaces the "Show boxes on preview" checkboxes in the Logo/Text tabs.
- **Preview status** — "Rendering..." / "Not up to date" / "Up to date"; the stale state is set when settings change after the shown render.
- **Tidier preview column** — the Current poster/logo column can be collapsed (remembered), and Add to Retry Queue moved into a ⋯ menu after the Send button.

### Bug Fixes
- **Unmerged library on first load** — the root URL redirected to `/movies` with no `?library=`, so the page loaded every movie library without library-group merging (duplicate Plex/Jellyfin cards, no "Show posters from" dropdown) while the sidebar highlighted the first tab. Library pages opened without a library now switch to the first tab of that kind.

## v1.7.10 (2026-10-14) — `webui-overhaul-dev` branch

### New Features
- **Manual editor refresh** — both editors' left panel is now tabbed (Image / Logo / Text / Extras) with the preset bar pinned at the top and Preview pinned at the bottom. Less-used settings are collapsible groups (`EditorCard.vue`) showing a one-line summary when closed; open/closed state and the active tab are remembered. Sliders render on one line, Images/Filter and Logo Mode/Style share rows, per-source counts sit on the TMDb/Fanart/TVDB checkboxes, and the upload drop zones became an Upload button (an uploaded image is the first thumbnail; dropping a file on the thumbnails still works). Labels to remove are pinned above Preview on every tab.
- **Separate logo and text bounding boxes** — Custom Text always fits its own box (`text_box_*`), separate from the logo box (`uniform_logo_*`), each with its own preview outline. One-time migrations (`text_box_split`, `text_box_always`, recorded in a new `applied_migrations` table) give every Uniform Logo preset config an explicit text box that renders the same as before. Kometa presets are untouched.
- **Backdrops as poster backgrounds** — an Images switch (Posters/Backdrops) in the editors, a backdrop text filter, editor-only zoom and left/right pan (`poster_shift_x`), and a "View all" picker for posters and backdrops.

### Bug Fixes
- **Season config reset on save** — Save Preset and Save As no longer overwrite a preset's season config with the defaults (No Logo); a saved season config is marked `season_saved` so an identical-to-series season isn't treated as unset.

### Improvements
- **Starter presets** — text shadow is off in all imported Simposter defaults; simposter-main's season text uses Comfortaa-Medium with letter spacing 0.

## v1.7.08 (2026-10-13) — `dev-jellyfin` branch

### New Features
- **Thumb Art (Jellyfin/Emby)** — a new Thumb Art page for Jellyfin/Emby's 16:9 `Thumb` image, listed in a library's menu only when its group has a Jellyfin or Emby library. It lists the titles that exist on Jellyfin/Emby. The editor renders your template/preset on a 2000×1125 canvas (`canvas_mode: "thumb"`) from a TMDb/Fanart backdrop and logo, with backdrop position and logo size sliders, and sends to Jellyfin/Emby's Thumb slot (`POST /api/media-server/send-thumb-art`) or saves `thumb.jpg` to disk. Tiles load on demand from `GET /api/thumb-art/{id}` and are cached on disk; Thumb Art isn't part of library scans. Plex has no Thumb slot.

### Improvements
- **Server icons on Square Art / Thumb Art** — Square Art shows a Plex icon in its header when the library's group also has Jellyfin/Emby; Thumb Art shows the Jellyfin and/or Emby icon.

## v1.7.07 (2026-10-09) — `dev-jellyfin` branch

### Improvements
- **Scans refresh posters changed on the server** — a normal scan used to skip every item that already had a cached poster, so posters changed by Kometa or by hand only showed after "Force Refresh All Art". The scan now compares each poster's version on the server (Plex's `thumb` timestamp, Jellyfin/Emby's `ImageTags.Primary`) with the one saved when it was cached, and re-downloads only the changed ones. No extra requests: the scan already reads these values. The first scan after updating just records the versions. Logos, backdrops, square art and collections aren't covered yet.

## v1.7.06 (2026-10-09) — `dev-jellyfin` branch

### New Features
- **Media Mirror notifications** — a Discord/Apprise summary when a mirror run finishes or fails: library, source → target servers, and per asset type how many items were copied out of how many the source had (e.g. "Posters: 3/40 copied (37 unchanged)"), plus collections and the unmapped count. Manual runs always notify; scheduled runs only when something was copied or failed. New "Media Mirror" toggle under both Discord and Apprise in Settings → Notifications (on by default).

### Bug Fixes
- **Season rows in History** — posters synced to Jellyfin/Emby by a Sonarr webhook were recorded with only the show name and no year. They now read "Show - Season N" (or "Specials") with the year, like the Plex rows. Same fix for posters delivered to a server after it imports the show, which also now record the preset Plex's copy was sent with instead of "—".

## v1.7.05 (2026-10-09) — `dev-jellyfin` branch

### Bug Fixes
- **Notification thumbnails for picked logos/backdrops** — a logo or backdrop chosen from TMDb/Fanart has no upload bytes, so its notification had no image. `POST /api/media-server/notify-send` gained `image_url` (used only when there's no `image_data`), fetched with the SSRF guard and capped at 8MB. The Logo/Backdrop editors and the movie, TV and Kometa editors' "Send Logo Only" pass it.
- **"Preset: N/A"** — the Preset field is left out of notifications when no preset or template was used (logo/backdrop sends).

## v1.7.04 (2026-10-08) — `dev-jellyfin` branch

### New Features
- **Multi-server Logo/Backdrop send** — `LogoEditorModal.vue`/`BackdropEditorModal.vue` send to the item's own server plus any linked copies (`other_servers`), via a new `useAssetServerSend` composable. With more than one server, Send opens `SendToServerModal.vue`. Uploads go out in parallel with `notify: false`, followed by one combined notification. `PlexBackdropSendRequest` gained `notify`, and `/api/media-server/send-backdrop` now honors it.
- **Local Assets** — resend a saved poster to any server in its library group (`POST /api/local-assets/resend` gained `targets`), rename files (`POST /api/local-assets/rename`), and a thumbnail-size slider.

### Improvements
- **Notification layout** — Discord embeds, Apprise text and batch completion messages now show Library / Preset (the preset's display name) / Action (Sent, Resent, Saved locally) / Servers (every server reached) / Asset, replacing Template and "Also synced to".
- **Late-importing servers** — when a Jellyfin/Emby scan finds a new item that Plex also has, it now uploads the poster Plex last received (series and cached seasons) instead of skipping it. This covers a Radarr/Sonarr webhook that fired before that server had imported the file. The webhook sync also logs when a target doesn't have the item yet.
- **Quieter logs** — the "PNG exceeds Plex's upload size limit, falling back to JPEG" warning is logged at debug level for Jellyfin/Emby-only uploads (Media Mirror and the media-server send endpoints). Encoded output is unchanged.

### Bug Fixes
- Every Sonarr webhook failed with HTTP 500 (`name 'plex_fallback' is not defined`): its target-resolution block had been placed in the Radarr handler instead.
- Local Assets' library filter hid posters saved under another library in the same group, and its no-metadata fallback never matched.

## v1.7.03 (2026-10-07) — `dev-jellyfin` branch

### Improvements
- **One notification per editor send** — the movie, TV and Kometa editors now send each upload with `notify: false` and then call a new `POST /api/media-server/notify-send` once, so a poster + logo sent to Plex and Jellyfin produces a single Discord/Apprise notification (previously up to four). It shows "Sent to" the first server (Plex first when included), "Also synced to" the rest, "Asset: Poster + Logo", the library and template/preset, with the rendered poster attached. `PlexSendRequest`, `PlexLogoSendRequest` and `MediaServerSendRequest` gained `notify` (default `true`), so batch, webhook and other callers are unchanged.
- **Group-aware notification library filter** — a library passes the Discord/Apprise library filter when it or any library in its library group is picked. Previously a Jellyfin/Emby send was dropped when only the group's Plex library was selected.
- **Auto-generate presets** — Kometa (collections-only) presets are no longer offered in a library group's auto-generate preset list.

### Bug Fixes
- Logo sends from the editors didn't pass the library, so their notifications showed "Unknown Library".
- Docker: the entrypoint now creates the settings folder and database before changing ownership, fixing "attempt to write a readonly database" on a fresh install (shipped in the v1.7.02 quick-fix build).
- A group with a Plex library showed a blank auto-generate preset dropdown after picking a preset (shipped in the v1.7.02 quick-fix build).

## v1.7.02 (2026-10-07) — `dev-jellyfin` branch

### Improvements
- **Servers treated evenly** — Plex, Jellyfin and Emby are all just media servers:
  - The setup wizard's separate "Connect your Plex server" and "Connect your media server(s)" steps are now one "Connect your servers" step with identical sections. You need at least one picked server to connect; untested ones are skipped. Its library step lists every server's libraries together, each tagged by server.
  - Library group cards show every server's libraries as identical chips ("Server: Library" with ✕), with one shared "+ Link a library..." picker grouped by server.
  - Help text and wording no longer frame Jellyfin/Emby as add-ons to Plex.
- **Scheduled scans by library group** — Settings → Libraries' schedule picker lists library groups (saved as `group:<id>`) and scans each chosen group on every server it includes. Older Plex-only selections still work. The setup wizard offers a scan schedule without Plex too (it previously hid it).
- **Main Plex server Enabled checkbox** — switches Plex off app-wide while keeping its URL/token, honored by the backend at startup and on save. The "Primary" badge only appears when a second Plex server exists.
- **Docs** — new `docs/MEDIA_SERVERS.md`. README, Getting Started, Webhooks, the Collections guide, WORKFLOW and ARCHITECTURE now cover Jellyfin/Emby.

### Bug Fixes
- A Jellyfin/Emby-only group's Scan button didn't know about other scans, so it stayed clickable during Force Refresh All Art and then failed with "A scan is already in progress". Every group now has one Scan button that follows the shared scan status.
- Scheduled scans ran the linked Jellyfin/Emby libraries' scan twice per run.
- A library from a second Plex server could be linked to a group but was never displayed on it.

## v1.7.01 (2026-10-07) — `dev-jellyfin` branch

### New Features
- **Collection matching** — a "Collection matching" window on the Collections page (shown when the library's group spans more than one server) overrides the automatic name-based matching of collections across servers: pick the matching collection on each server, choose "— none —" to split a wrong match, or reset a row to automatic. Saved per library group as `collectionMatchOverrides` and used everywhere collections are matched across servers: the merged Collections grid, the collection editors' send picker, and Media Mirror's collection mapping.
- **Media Server Maintenance** (Settings → Cleanup) — one subsection per configured server, titled with its name. Jellyfin servers can run their built-in cleanup tasks (Optimize database, Clean Cache Directory, Clean Transcode Directory, Clean Log Directory, Clean Activity Log), showing each task's last run/result and live progress. Emby uses the same API but its task names are unverified.

### Improvements
- Plex maintenance actions now work for additional Plex servers (each uses its own saved URL/token), not only the primary connection.
- Removed the outdated "Kometa Creator can't send to Jellyfin/Emby yet" note from the Collections page.

## v1.7.0 (2026-10-07) — `dev-jellyfin` branch — Jellyfin/Emby Support

First full release of multi-server support (Plex, Jellyfin and/or Emby). Builds on the v1.6.2 beta; Plex is no longer required. Moving to 1.7 also fixes version ordering: `v1.6.2` compared as older than `v1.6.114`, because each part of a version number is compared as a whole number.

### New Features
- **Collections on Jellyfin/Emby** — linked servers' collections are scanned and merged (matched by name, ignoring a trailing "Collection"), with a "Show posters from" switch, search/filter/sort, and a multi-server send picker in both collection editors.
- **Media Mirror** — copies artwork from a source server to the other members of a group; manual or scheduled, paginated mapping tables with Movies/TV and Collections tabs, and change detection so only changed images are re-copied ("Re-copy everything" forces a full pass).
- **Webhooks by library group** — `?group=<name>` (or `group_id=`) looks the item up across the group's libraries and delivers to every library in it, falling back to the group's Jellyfin/Emby libraries if Plex doesn't have the title. The Webhook URL Generator now lists groups instead of individual server libraries.
- **Webhooks without Plex** — a URL that names no server is resolved against your Jellyfin/Emby libraries (from your groups, or directly from the servers if there are none) instead of an unconfigured Plex.
- **Jellyfin/Emby-origin webhooks and auto-generate reach every server in the group**, Plex included.
- **Auto-generate on Jellyfin/Emby scans** — new items found by a Jellyfin/Emby scan (manual or scheduled) get posters automatically, using the group's settings. A library's first scan counts as an import, not new arrivals.
- **Poster/logo upload window** — choose a local file or paste an image URL, with a live preview (from `webui-overhaul-dev` v1.6.111).
- **Removing a media server purges its cache** — its cached posters/logos/backdrops/square art, thumbnails, scan rows, label cache, retry-queue entries and Media Mirror state are deleted after the save. History and saved poster files are kept.

### Improvements
- Library/group names instead of IDs in History, Local Assets, global search, notifications and backup folder names.
- Removing Plex now persists across restarts even when `PLEX_URL`/`PLEX_TOKEN` env vars are set.
- The primary Plex server can be removed from Settings → Media Servers like any other.
- Linking a library to a group no longer needs a separate "+ Add" click.
- Scheduled scans skip Plex quietly when it isn't configured, and wait for a manual scan to finish instead of failing.
- The streaming-provider cache warm-up after a scan runs in the background and only when a streaming badge is in use.

### Bug Fixes
- Webhooks for a single-library group rendered but never delivered.
- A scan with many new items stalled silently after the movies step (the progress bar froze).
- Save Changes appeared to need two clicks when adding a library to a group (the page waited for the follow-up scan before marking itself saved).
- Removing the last media server was silently undone on save.
- The "recently handled by a webhook" check matched the wrong items (a substring match) and never matched real Radarr/Sonarr events.
- "Show posters from" never appeared for a Jellyfin/Emby-only library.
- Local poster/logo uploads could fail with "URL resolves to a blocked network range" (from `webui-overhaul-dev` v1.6.112).
- Kometa presets in Template Manager previewed over a random movie poster.
- Removed dead code: the never-scheduled `check_recently_added()` Plex poll.

## v1.6.2 (2026-09-30) — `dev-jellyfin` branch — Beta: Jellyfin/Emby Support

**First versioned release of the Jellyfin/Emby multi-server work.** Everything below has been building up unversioned on this branch since the previous entry (v1.6.113/114) — see CLAUDE.md Quirks #56 onward for the full, detailed build history. This is a beta: multi-server support is genuinely usable, but has known gaps (see below) and hasn't had extensive real-world testing yet — please report anything that looks wrong.

### New Features
- **Connect one or more media servers** — Plex, Jellyfin, and/or Emby, any combination, all at once (Settings → Media Servers). An install can now run Plex-only (unchanged from before), Jellyfin/Emby-only (no Plex required at all), or any mix.
- **Library Groups** (Settings → Libraries) — link the same logical library across servers (e.g. Plex "Movies" + Jellyfin "Movies") into one group. A group can have any combination of members, including just a single Jellyfin/Emby library with no Plex at all.
- **Merged browsing** — the same movie/show found on more than one linked server shows as a single card by default (toggle per-library via "Show posters from," or per-group via "Merge items" in Settings → Libraries).
- **Multi-server send** — the manual editor, the grid's resend button, and Batch Edit can all send posters/logos/backdrops to Plex and/or Jellyfin/Emby, including for a merged item reaching its counterpart on another server.
- **Media Mirror** — designate one linked server's library as "the truth" and copy its posters/logos/backdrops/square art to other linked servers, either manually ("Run Now") or on a schedule.
- **Scheduled Scans** now cover Plex and/or Jellyfin and/or Emby — a single global schedule scans configured Plex libraries, every linked Jellyfin/Emby library, and every standalone Jellyfin/Emby-only group.
- **Scan All Libraries / a single library's "Scan" button** now both correctly scan any linked Jellyfin/Emby library too, not just the Plex side.

### Known Limitations (beta)
- Webhook-triggered automation (Radarr/Sonarr/Tautulli) and the "recently added" auto-generate poll are still Plex-first-class — a webhook-triggered poster does sync to linked servers afterward, but the initial trigger itself still needs a Plex-anchored library.
- Discord/Apprise notifications are not yet fully multi-server aware.
- TV season-level sends to Jellyfin/Emby are supported; some edge cases around season resolution are still being verified against real servers.
- Labels (removal after sending, Kometa compatibility) remain a Plex-only concept — Jellyfin/Emby have no equivalent mechanism.

### Bug Fixes (this release)
- A genuinely standalone Jellyfin/Emby-only library group was never covered by "Scan All Libraries" or the scheduled scan — only libraries linked to a Plex library were. Both now cover every linked and standalone group.
- The "Rescanning library..." overlay could freeze mid-scan if you navigated away from Settings — the polling that kept it updated was tied to that page's own lifecycle instead of the overlay's actual global visibility. It now updates correctly regardless of which page you're on.
- Linking a Plex library into an existing Library Group from Settings → Libraries could silently create a duplicate/incorrect entry instead of joining the group you picked it from, due to a race between two places independently writing the same data. Fixed to a single, correct writer.
- Testing a Plex connection no longer auto-populates every discovered library as "tracked" — library tracking now only ever happens through the explicit per-group linking picker, matching the "pick what you want tracked" model the rest of Settings → Libraries already uses.
- Onboarding re-runs (Settings → Advanced → "Run Startup Wizard") no longer auto-create or auto-scan Library Groups — that now only happens on a genuine first-time setup; a re-run only touches what you explicitly edit and save.

## v1.6.114 (2026-09-23) — `dev-jellyfin` branch
### New Features
- **Settings → Media Servers**: a new tab to add, enable, test-connect, and remove Plex/Jellyfin/Emby entries in the `mediaServers` setting through the actual UI, replacing the direct-SQL workaround the Phase 3 debug endpoints required.
- **New permanent endpoint `POST /api/media-server/test-connection`** backs the tab's Test Connection buttons — validates a server before it's saved.

### Bug Fixes
- **Found and fixed a real data-loss bug before it could ship**: `mediaServers` had no corresponding field on the `UISettings` Pydantic model, and the settings save path fully rebuilds the `settings` table from that model on every save — meaning saving *any* unrelated setting (a theme change, anything) would have silently deleted the `mediaServers` entry the first time it happened. Added the missing schema field; verified directly that a seeded `mediaServers` value now survives an unrelated settings save.
- Plex/Jellyfin/Emby credentials in `mediaServers` now get the same never-leaked-in-GET, never-clobbered-by-the-mask-placeholder-on-save treatment every other secret field already gets, via dedicated masking logic for the list shape.

See CLAUDE.md Quirk #60 for the full detail.

## v1.6.113 (2026-09-23) — `dev-jellyfin` branch
### Improvements
- **Added `JellyfinClient`** (`backend/media_server/jellyfin_client.py`) — Phase 3 of the Jellyfin-integration plan, the first non-Plex `MediaServerClient` implementation. Also serves Emby via an `is_emby` flag rather than a separate class see CLAUDE.md Quirk #59 for exactly what's confirmed vs. still needs real-instance verification.
- **Added temporary diagnostic endpoints** (`/api/media-server-debug/...`) so `JellyfinClient` can be tested directly against a real Jellyfin server before the rest of the app is wired through it (Phase 4) and before a real Settings UI exists to configure one (Phase 5). Not intended as permanent API surface.
- `ImageType.SQUARE_ART` and label add/remove are deliberate no-ops for Jellyfin/Emby (no confirmed mechanism exists for either — see plan doc §13/§10), rather than guessed-at implementations.

## v1.6.112 (2026-09-23) — `dev-jellyfin` branch
### Improvements
- **Added a `MediaServerClient` abstraction (`backend/media_server/`)** — Phase 2 of the Jellyfin-integration plan. `PlexClient` is the first real implementation, built as a pure-addition delegation layer over Simposter's existing, already-tested Plex code rather than an extract-and-replace refactor — nothing in the running app calls into it yet, so this carries zero regression risk. Verified against mocked Plex responses to confirm it reproduces the app's exact existing endpoint behavior (collection-aware poster uploads, logo uploads always metadata-routed, exact TMDb-GUID matching).
- See CLAUDE.md Quirk #58 for the full detail, including a known, deliberate limitation (only correctly represents the single globally-configured Plex server for now) and the plan for `JellyfinClient` next.

## v1.6.111 (2026-09-23) — `dev-jellyfin` branch
### Improvements
- **Added `server_id` (default `'plex-1'`) to `movie_cache`, `tv_cache`, `collection_cache`, `poster_history`, and `poster_retry_queue`** — Phase 1 of the Jellyfin-integration plan, the database groundwork for the multi-server model. Purely additive: every existing row/query on an upgrading install behaves identically, verified directly against real pre-migration databases (including one with actual data in it), not just a clean-schema check.
- **Seeded a `mediaServers` setting for existing installs** — one auto-migrated entry (`{id: "plex-1", type: "plex", url, token, enabled: true}`) built from the install's existing `plex.url`/`plex.token`, using the same "existing vs. fresh install" seed pattern already established for `onboarding_completed`/`scheduler.cleanupEnabled`. Not yet exposed through Settings — this is DB groundwork only, nothing reads it yet.
- **Deliberately did not change any table's primary key** to a composite `(server_id, rating_key)`, despite that being the plan doc's original literal design — SQLite has no in-place way to do that short of a full table rebuild, which is real risk for a theoretical benefit (a Plex rating_key and a Jellyfin/Emby item GUID essentially can't collide as strings). See CLAUDE.md Quirk #57 for the full reasoning.
- See CLAUDE.md Quirk #57 for the complete detail, including every verification scenario tested.

## v1.6.110 (2026-09-23) — `dev-jellyfin` branch
### Improvements
- **Consolidated 4 duplicated Plex-metadata-injection call sites into one shared function**, `inject_plex_media_metadata()` (`backend/config.py`). `preview.py`, `batch.py` (×2 — movie and TV/season paths), `save.py`, and `plexsend.py` had all independently accumulated the same "fetch Plex media info, merge into `options['metadata']`, also inject `tmdb_id`/`media_type`" logic. No user-facing behavior change — verified directly against 5 mocked scenarios covering every call site's exact prior behavior, not just an import check.
- **`save.py` no longer does a redundant second Plex metadata fetch just to re-derive `is_tv`** — that value was already available on the request (`SaveRequest.is_tv`) and simply never read; now passed straight through instead.
- This is Phase 0 of the Jellyfin-integration plan (see `ai_repo/simposter/jellyfin-upgrade-plan.md`) — a prerequisite so a future `MediaServerClient`/`JellyfinClient` abstraction has one seam to generalize instead of several scattered copies. See CLAUDE.md Quirk #56 for the full detail, including one site (`overlay_config.py`) that turned out on closer read *not* to be a real duplicate and was deliberately left alone.

## v1.6.109 (2026-09-23)
### Improvements
- **Added a new "big update" highlight reel** (`frontend/src/majorReleases.ts`) for anyone crossing the gap from `main`'s last merge point (v1.6.87) up through this version — Square Art, Backdrops, the Cleanup tool, the expanded Backup/Restore (Logos/Backdrops/Square Art), Retry Queue improvements, the Logos/Backdrops/Square Art caching/speed parity pass, the TMDb/TVDB/Fanart.tv/MediUX external-link row, and asset-type-aware notifications. Shown automatically instead of a giant per-version bullet dump, per the mechanism CLAUDE.md's Quirk #27 already established (`UpdateAnnouncementModal.vue`'s version-crossing check) — this is the second entry added under that convention, the first being the v1.6.64 milestone.
- Done ahead of a planned merge of `webui-overhaul-dev` into `main`, so `main` users get an accurate highlight reel the first time they open the app post-merge instead of the modal having nothing curated to show them.

## v1.6.108 (2026-09-23)
### New Features
- **Backup / Restore now supports Logos, Backdrops, and Square Art, not just Posters.** Previously this tool (`backend/api/backup.py`, `BackupRestoreView.vue`) only ever handled posters — it downloads the item's CURRENT asset directly from Plex (not this app's own render output) into a local folder, then can re-upload it back to Plex later as a safety net. The Backup section is now a checklist (Posters checked by default, matching prior single-click behavior exactly; the three new types default unchecked) — check any combination and one click backs up all of them. Restore is a single-select tab bar (Posters / Logos / Backdrops / Square Art) instead, since the match-and-preview flow only ever makes sense for one folder's contents at a time.
- **Logos/Backdrops/Square Art each get their own subfolder** (`config/backups/{library}/logos/`, `/backdrops/`, `/square_art/`) — deliberately NOT the same flat folder posters already use, both to avoid filename collisions (a poster and a logo for the same title would otherwise share an identical "Title (Year).ext" name) and so each type can be backed up/restored/deleted independently. **Posters keep their exact original, un-subfoldered location and existing-vs-legacy-path fallback logic, completely untouched** — this was a deliberate choice to avoid any risk of a real user's existing poster backup silently becoming "not found" after upgrading.
- **Downloads reuse this app's own existing `fetch_and_cache_logo()`/`fetch_and_cache_backdrop()`/`fetch_and_cache_square_art()` functions** (imported from `movies.py`, the same ones backing the Logos/Backdrops/Square Art library-browsing grids) rather than a second, parallel "fetch this asset from Plex" implementation — called with `force_refresh=True` so a backup always reflects what's currently in Plex. This has the same, deliberate side effect a library scan already has: it also refreshes this app's own live cache for that item.
- **Restores reuse the same PIL-normalize-before-upload pattern `plexsend.py`'s manual per-item sends already established** (`normalize_logo_for_plex()`/`normalize_backdrop_for_plex()` from `backend/api/save.py`) for logo/backdrop/square-art restores — never forwarding raw downloaded bytes straight back to Plex unnormalized (see CLAUDE.md Quirk #26 for why that was a real bug the first time this app tried it). Poster restore is intentionally left exactly as it already was — a direct byte-for-byte round trip of bytes that came from Plex's own `/thumb` in the first place, no re-encode needed.
- See CLAUDE.md Quirk #55 for the full design (folder layout, why posters were deliberately left alone, and the reused-function list).

## v1.6.107 (2026-09-23)
### New Features
- **Logos, Backdrops, and Square Art now support Date Added sorting and label filtering**, matching what Movies/TV Shows already offer. No backend changes needed — `GET /api/movies`/`GET /api/tv-shows` (the same bulk endpoints these three views already fetch from via `useArtLibraryCache`) already return `addedAt` and `labels` per item; the three views just weren't using those fields yet. `SquareArtView.vue`'s `fetchItems()` `mapFn` (which whitelists a field subset, unlike Logos/Backdrops which pass the raw response through) needed both fields added to its whitelist — the other two views got them for free.
- **Discord/Apprise notifications now say when a logo, backdrop, or square art was sent, not just posters.** Previously, sending one of these three asset types from its own editor modal (`LogoEditorModal.vue`/`BackdropEditorModal.vue`/`SquareArtModal.vue`, or the standalone "Send Logo to Plex" button) produced zero notification at all — only the main poster-send path (`plexsend.py`'s `api_plex_send()`, plus batch/webhook/auto-generate) ever called into the notification system. `send_discord_notification()`/`send_apprise_notification()`/the shared `_build_notification_embed()` helper all gained an `asset_type` parameter (default `"poster"`, so every existing call site — and its rendered notification — is completely unchanged); a non-poster asset type adds one new "Asset" field to the embed (or one new line to the plain-text Apprise body), using the same emoji this app's own UI already uses for each (🖼️ Logo, 🎞️ Backdrop, 🔳 Square Art). Wired into `api_plex_send_logo()`/`api_plex_send_backdrop()`/`api_plex_send_square_art()` in `plexsend.py`, reusing the existing "manual send" notification toggle (`discordNotifyManual`/`appriseNotifyManual`) rather than adding new settings — these are all manual, single-item sends, same as the existing manual poster send.
- **Deliberately scoped to the standalone/manual send endpoints only** — batch/webhook/auto-generate's own internal logo-send sub-step (the "Also send logos to Plex" option within normal poster processing) was left untouched, since that event already triggers the main poster notification; adding a second, separate notification for the same underlying action would double up rather than add information. If a logo/backdrop/square-art *batch* notification turns out to be wanted too, that's a separate, larger change (those code paths don't currently know how to report per-asset-type sub-results at all).

## v1.6.106 (2026-09-22)
### Bug Fixes
- **Fixed the "Poster Shift Y" slider silently losing its intended "shift off-frame, reveal a black border" behavior on the default (non-square) canvas — a regression from v1.6.98, not a longstanding limitation.** User-reported: changed the slider (confirmed via the browser Network tab that the correct value was reaching the backend), but the rendered poster never moved. Root cause traced via `git log`/`git show` on `backend/templates/universal.py` and cross-checked against CHANGELOG.md's own v1.6.98 entry (several same-day version bumps landed in one git commit, so the commit message alone names only the last of them — CHANGELOG.md's per-version entries are the authoritative source): v1.6.98 changed `_resize_cover()`'s shift math from a raw pixel paste-offset onto the black base canvas to moving the crop window within whatever vertical "slack" the cover-fit resize leaves over, everywhere — a real, correct fix for Square Art (where the old paste-offset approach revealed blank canvas instead of more of the source image) but an *unwanted* change for the normal poster editor, where the black-border-at-extreme-shift look is a deliberate, relied-on effect, not a bug. Since TMDb/Fanart posters are essentially always exactly 2:3, matching Simposter's default 2000x3000 canvas at zoom=1.0, the crop-window approach has zero slack to work with there anyway — so the v1.6.98 change silently killed the slider's effect entirely for the app's own default case, rather than merely changing its *style* the way it did for Square Art.
- **First attempt at this fix was wrong and was reverted at the user's direction**: an initial pass kept the v1.6.98 crop-window approach everywhere and just reserved a small minimum overscan so the shift always had *some* real image content to move into — this restored a visible effect, but not the effect the user actually wanted (revealing real content instead of a black border). Corrected once the user clarified: "the -50/50 range would allow the poster to shift OFF the frame and introduce the black border (which is what I want)."
- **Fix**: `build_base_poster()` (`universal.py`) and `render_with_overlay_cache()` (`rendering.py`) now branch on `options["canvas_mode"]`. Square Art (`canvas_mode == "square"`) keeps the v1.6.98 crop-window approach unchanged — verified unaffected by this fix. The default canvas now calls `_resize_cover()` with no shift (plain center-crop) and pastes the result onto the black base canvas at a raw pixel offset (`shift_px = int(poster_shift_y * canvas_h)`) — the exact pre-v1.6.98 behavior, restored. Verified numerically: at `shift_y=-0.5`/`+0.5` on the default canvas, a canvas-edge row now samples as pure black (the exposed base canvas), while the same shift values on a square canvas still never expose pure black (real content only, matching Square Art's own established behavior, unaffected).
- **This is the single shared `_resize_cover()` function** — used by both the live-preview/normal render path (`build_base_poster()` in `universal.py`) and the cached/batch-fast-path (`render_with_overlay_cache()` in `rendering.py`, which imports the same function rather than duplicating it) — so the same `canvas_mode` branch had to be added to both call sites to keep them in lockstep (Quirk #19's established pattern), not just one.
- See CLAUDE.md Quirk #53 for the full mechanism, including the false-start lesson.

## v1.6.105 (2026-09-21)
### New Features
- **Added quick external links (TMDb, TVDB, Fanart.tv, MediUX) under the title in the manual editor** — movies, TV shows, and collections — matching what PosterTools shows for the same purpose: a fast way to jump to the source page for an item's metadata/artwork instead of searching manually. New shared `frontend/src/components/editor/ExternalLinksRow.vue`, used by both `EditorPane.vue` and `TvShowEditorPane.vue`.
- **URL schemes per media type** (verified live against real IDs before shipping, not assumed): TMDb (`themoviedb.org/movie|tv|collection/{tmdb_id}`) and TVDB (`thetvdb.com/dereferrer/series/{tvdb_id}`, TV only) were confirmed by fetching real pages (Breaking Bad, The Matrix). Fanart.tv (`fanart.tv/movie|series/{tmdb_id|tvdb_id}/`) couldn't be verified the same way — it returns a 403 to automated fetches — but matches the long-established convention other Plex poster tools use, and the id kind per media type (tmdb for movies, tvdb for TV) matches what `fanart_client.py`'s own API calls already use internally. MediUX (`mediux.pro/movies|shows/{tmdb_id}`) was confirmed live for both media types.
- **Collections only get a TMDb link** — Fanart.tv has no collection-level API resource at all (see CLAUDE.md Quirk #21), and TVDB/MediUX have no verified collection URL scheme, so those three are simply omitted rather than guessed at for that media type.

## v1.6.104 (2026-09-21)
### Improvements
- **An item with genuinely no poster art anywhere (TMDb/Fanart) — most commonly an unreleased movie/show TMDb has a page for but hasn't gotten key art uploaded for yet — no longer generates a "failed" History entry on every retry cycle.** User asked why "The Beekeeper 2" (a real, correctly-matched movie — TMDb confirms it as an unreleased Jan 2027 title still missing poster/video data) kept appearing as `FAILED`/`AUTO` in History every 6 hours. Root cause: `_process_single_movie()`'s `raise Exception("No valid poster found (even after fallback).")` (and the TV-series equivalent, `_render_tv_series_poster()`'s `"No poster found for series"`) were caught by the same broad `except Exception` block used for genuine, unexpected errors — which unconditionally logs at ERROR level and writes a `db.record_poster_history(..., action="failed", status="failed", ...)` row. Functionally this isn't a failure at all — the source simply doesn't have art yet, and it may well succeed once TMDb/Fanart catches up, so the retry queue was already correctly leaving it pending (confirmed the v1.6.85 retry-forever-recurrence fix wasn't in play here, since the Plex item genuinely still exists) — the only real problem was the misleading History noise.
- **Fix**: both raise sites now use a new `NoPosterAvailableError` (`backend/api/batch.py`), caught by a dedicated `except` clause *before* the generic `except Exception` in both `_process_single_movie()` and `_process_single_tv_show()` — logs a plain `logger.info(...)` line ("No poster found for X (rating_key) — will retry at next interval") instead of `logger.error(...)`, skips the History write entirely, and returns `status: "no_poster_available"` (not `"error"`) so the retry queue still correctly treats it as needing another attempt later, without misfiring the existence-check logic that's specifically for confirmed-deleted items.
- **Found and fixed a real, separate bug in the same code path while tracing this through**: `backend/api/history.py`'s manual "Retry Now" button computed a TV show's `still_needs_retry` as `any(r.get("needs_retry") for r in sub_results)` with no fallback for a missing/empty `results` list — `any([])` is `False`, so any TV-show-level hard failure (this one included, but not limited to it — the pre-existing "No TMDb ID found" case had the identical exposure) would incorrectly mark the item "resolved" instead of leaving it pending. `backend/scheduler.py`'s automatic retry job already had the correct fallback (`else: still_needs_retry = True`) for exactly this reason; `history.py`'s manual retry path was just never brought in line with it. Fixed to match.
- **If you add another "no source data available yet" case anywhere in the render pipeline, raise `NoPosterAvailableError` (or a similarly-scoped new exception) rather than a bare `Exception`** — the generic handler's failure/History-write behavior is correct for genuinely unexpected errors and would misreport this class of "nothing's actually broken" case as a fail again.

## v1.6.103 (2026-09-20)
### New Features
- **Added a Cleanup tool** (Settings → Cleanup), modeled on Kometa-Team's ImageMaid but scoped entirely to Simposter's own disk cache and DB rows — never needs a second filesystem mount into Plex's server data directory the way ImageMaid itself does. **Scan** (dry-run, never modifies anything) reports orphaned poster/logo/backdrop/square-art cache (including the generated thumbnails added in v1.6.102), stale overlay effect renders, unused uploaded images, unused overlay badge assets, and old History entries — with a count and reclaimable size per category. **Clean Selected** moves matched candidates into a reversible trash (`config/cache/_cleanup_trash/`) rather than deleting anything outright; a separate **Cleanup Trash** section lists every batch with **Restore** and **Empty** actions, so nothing is ever permanently gone until you explicitly empty it.
- **Added one-click Plex Server Maintenance buttons** (Empty Trash, Clean Bundles, Optimize Database) in the same tab — plain calls to Plex's own maintenance API, verified against `python-plexapi`'s real source rather than guessed (`PUT /library/optimize?async=1`, `PUT /library/clean/bundles?async=1`, and `PUT /library/sections/{key}/emptyTrash` looped over every section, since Plex has no single server-wide empty-trash call).
- **Added an "ImageMaid Integration — Coming Soon" section** naming the one real gap neither the cache cleanup nor the Plex maintenance buttons close: pruning old, no-longer-selected poster/art versions sitting inside the metadata bundle of an item still active in your library (e.g. leftover images from past Kometa runs). "Clean Bundles" only removes a bundle entirely, and only for items gone from every library — it doesn't touch that. Closing it for real would require the same Plex-server-filesystem access ImageMaid itself needs, which this whole feature was deliberately built to avoid; noted here rather than silently left unaddressed.
- **Cleanup can now run on a schedule** (Settings → Cleanup → Scheduled Cleanup) — cron-based (same mechanism as the existing library-scan scheduler), default weekly (`0 3 * * 0`) if enabled, with a category checklist and a configurable History-age threshold. A scheduled run only ever scans and moves matches to the trash — it never auto-empties the trash, exactly like a manual run.
- **Global search now asks "what do you want to edit?"** — Poster, Logo, Backdrop, or Square Art — instead of always opening the full poster editor. Works from any page, since global search always has. Logo/Backdrop/Square Art route straight into the same per-item editor modals the Logos/Backdrops/Square Art library views already use; no new editor UI was built.

### Improvements
- **Existing installs upgrading into this version get Scheduled Cleanup turned on automatically; fresh installs don't.** A deliberate, one-off exception to this app's otherwise universal "every automation feature defaults off" rule — justified because an existing install has already had real time to accumulate genuine orphaned cache bloat by the time it upgrades, while a fresh install has nothing to clean yet. Detected via the same "is Plex already configured" signal this codebase already used once before for the `onboarding_completed` default, applied as a one-time, idempotent database seed — never re-applies, and never overwrites a choice you've since made yourself. Change or disable it anytime in Settings → Cleanup.

See CLAUDE.md Quirks #50 and #51 for the full design writeup, including what was verified against real data and real Plex API source before shipping.

## v1.6.102 (2026-09-19)
### Improvements
- **Logos, Backdrops, and Square Art now genuinely match Movies/TV Shows on caching and load speed**, in response to a direct comparison question ("how is the poster frontend so snappy vs logo/squareart/backdrops") plus a real production log confirming the caching *logic* was already correct (nothing was actually re-fetching from Plex per-item) — the gap was entirely in image size and HTTP caching:
  - `Cache-Control` on `/api/logo/{id}`, `/api/backdrop/{id}`, and `/api/square-art/{id}` changed from `no-cache` (forces the browser to revalidate with the server on *every* load, even for an unchanged image) to `public, max-age=31536000, immutable` — the same header posters already use. Safe because every URL is already versioned with `?v=<mtime>` (a content change always produces a new URL), so once the browser has an image it now never asks again.
  - Backdrops and Square Art grid tiles now load a small generated thumbnail (480px, JPEG) instead of the full-resolution cached file — posters get this for free from Plex's own `/thumb` endpoint, but `/art`/`/squareArt` have no equivalent, so Simposter previously cached (and every grid tile downloaded) the original asset in full. For Square Art this was especially costly once an item had been sent even once, since the cache then holds the full 2000×2000 Simposter render itself.
  - Those thumbnails are now pre-generated during a library scan and immediately after a Send to Plex — piggybacking on a fetch/upload that's already happening, so the marginal cost is small — rather than only being generated lazily on first request. This closes the last real gap versus Posters: previously, the *very first* view of a new page of Backdrops/Square Art still paid a one-time thumbnail-generation delay Movies/TV Shows never have.
  - Logo was deliberately left without the thumbnail step: converting a transparent clearlogo to JPEG would drop its alpha channel (a visibly broken black box instead of transparency), and logos don't have the same size problem to begin with — mostly-transparent, low-complexity PNGs compress well regardless of resolution. Logo already matches on every other axis (cache-first list, pagination, `immutable` headers).

See the CLAUDE.md Quirk #49 follow-ups for the full investigation, including what was ruled out along the way.

## v1.6.101 (2026-09-19)
### Improvements
- **Added a per-card "refresh from Plex" button to the Backdrops grid**, matching the one Movies/TV Shows posters already have (`MovieCard.vue`'s `.refresh-btn`) — user-requested parity ("each backdrop should have a refresh (similar to posters - to update based on whats in plex)"). Re-checks just that one item against Plex instead of requiring a full page-level re-fetch. New `meta=1` JSON mode on `GET /api/backdrop/{rating_key}` (mirroring `/api/movie/{id}/poster`'s existing `meta`/`raw` pattern) returns `{"url": ...}` so the frontend can refresh a single grid tile without downloading-then-discarding the actual image bytes.
- **The page-level "Refresh" button on Logos/Backdrops/Square Art now shows a busy state for the entire operation**, even when it's instant-loading from cache (the common case after the previous release's cache-first fix) — previously the busy flag only activated on a genuine cache miss, so clicking Refresh on an already-populated page gave zero visual feedback while it silently re-fetched in the background, inviting repeated clicks that could fire duplicate overlapping requests.

### Bug Fixes
- **Fixed Square Art's grid never updating after a successful Send to Plex, in any session.** Root cause was more fundamental than Backdrop/Logo's equivalent bug (fixed last release, CLAUDE.md Quirk #45): `SquareArtModal.vue` never declared an `updated` event on `defineEmits` at all, so there was nothing for `SquareArtView.vue` to listen for even if it had tried — a send only ever updated the modal's own local "Current Square Art" display. Added the missing emit and a new `onSquareArtUpdated()` handler wired up in `SquareArtView.vue`.
- **Fixed Logos/Backdrops/Square Art showing a stale image again after navigating back within the same session, even immediately after a successful send.** The sessionStorage cache added for instant-load in v1.6.100 is only ever written by a real list re-fetch — none of the three views' "item was updated" handlers touched it, so a send would correctly update the *live* in-memory grid but leave the *persisted* cache on the pre-send value, ready to repaint stale on the next cache-first visit. New `updateItem(key, patch)` on `useArtLibraryCache` patches an item and immediately re-persists to the same cache entry `fetchItems()` last populated; all three views' update handlers now go through it instead of mutating `items.value` directly.
- **Fixed a real, separate backend gap found while adding the backdrop per-card refresh above**: `api_backdrop()`'s `force_refresh` path never wrote the refreshed `art_url` back to `movie_cache`/`tv_cache` at all — the exact same "live re-check without sending" DB-write gap already fixed for Square Art's equivalent endpoint back in v1.6.99 (see CLAUDE.md Quirk #44), just never backported to Backdrop. Added the same `is_tv` param + DB-write-on-success logic, matching Square Art's endpoint shape.
- Investigated a report of the "Refresh" button "taking forever and slowing down other pages" — `GET /api/movies`/`/api/tv-shows` (what it actually calls) is a synchronous DB-only read with no Plex/TMDb calls, identical to what Movies/TV Shows/Logos already use, so no Backdrop-specific slow path was found in that request itself. The busy-state fix above addresses the one real related gap found (no feedback → repeated clicks → duplicate requests); if slowness persists, it's more likely a library *scan* (a genuinely Plex-heavy, 4-way-per-item operation) being conflated with this page's own Refresh button, which never triggers one.

See the new CLAUDE.md Quirk #48 for the full root-cause writeup.

## v1.6.100 (2026-09-19)
### Improvements
- **Logos, Backdrops, and Square Art now paginate, matching Movies/TV Shows.** Previously all three fetched-and-rendered every item in the library on every page load, no matter how large — a real production log showed a single page view of Backdrops firing enough `/api/backdrop/{key}` requests to blow straight through the rate limiter. New `frontend/src/composables/usePagedItems.ts` (`usePagedItems(sourceItems)`) provides `page`/`totalPages`/`pagedItems`/`nextPage`/`prevPage`/`resetPage`, sized from the same `settings.posterDensity` ("Poster Density," Settings → General) Movies/TV Shows already use — so page size stays consistent across every library view instead of each one picking its own number. `LogosView.vue`/`BackdropsView.vue`/`SquareArtView.vue` all now render `pagedItems` instead of the full filtered/sorted list, with a Prev/Next pagination bar below the grid (page resets to 1 on any filter/search/sort change).
- **Logos, Backdrops, and Square Art now load instantly on repeat visits, same as Movies/TV Shows** — the sessionStorage cache-first pattern added in the previous release (`useArtLibraryCache`) combined with pagination means a typical revisit now renders from cache immediately and only fetches a page's worth of art, instead of a full cold list fetch plus every item's art request at once.

### Bug Fixes
- **Fixed "Rate limit exceeded" (429) errors when browsing Backdrops or Square Art**, reported directly from a production log showing `/api/backdrop` hitting `300/300 requests in 60s` and every request past that failing. `/api/backdrop` and `/api/square-art` (`backend/middleware/rate_limit.py`) had no dedicated `endpoint_limits` entry — the same gap `/api/movie`/`/api/tv-show`/`/api/logo` already had fixed for them back in v1.6.63 (see CLAUDE.md Quirk #26), just never extended to these two newer endpoints when they were added. Both are the same trust class (cheap per-item disk-cache reads, not live external API calls) as Logo, so both now get the same 1500/60s limit. Combined with the pagination fix above — which removes the underlying full-library request burst that triggered this in the first place — but fixed independently, since a large-enough single page (or the "In Plex"/"Missing" filters, which don't reduce the per-item art-fetch count) could still exceed the old default on its own.
- **Fixed the "Current Backdrop"/"Current Logo" preview in `BackdropEditorModal.vue`/`LogoEditorModal.vue` not updating after a successful Send to Plex** — both modals read `props.item` directly, a snapshot object taken when the modal opened and structurally distinct from the grid's own copy of that item (which a successful send *does* update, via its `updated` emit). Fixed with a local override ref (matching the pattern `SquareArtModal.vue` already used) that takes priority over the stale prop once a send succeeds.
- Fixed a Docker build failure (`vue-tsc --build` type-check errors in `SquareArtModal.vue`, both real `T | undefined` array-index-access cases under `noUncheckedIndexedAccess`) that had been passing local `vue-tsc --noEmit` checks — that command is a materially different check from this project's actual `npm run build`/`"type-check"` script (`vue-tsc --build`, project-reference/incremental mode). See the new CLAUDE.md Quirk #46 for the verification-method lesson this left behind.

## v1.6.99 (2026-09-19)
### New Features
- **Square Art now shows "Current Square Art (in Plex)"** when you open a title — user-reported: "the current square art posters in simposter dont match whats in plex," since the modal only ever generated a fresh candidate-based preview with no way to see what was actually already active in Plex. New `square_art_url` column on `movie_cache`/`tv_cache` (mirroring `art_url`/`logo_url` exactly through every read/write path this project already has established for that shape), a new `GET /api/square-art/{rating_key}` serve endpoint, and a third `make_art_cache()` instance (`SQUARE_ART_CACHE_DIR`, `direct_endpoint="squareArt"`, image type `backgroundSquare`) reusing the exact factory built for Backdrops.
- **Deliberately not populated by library scans** (unlike Logos/Backdrops) — square art is a niche, manually-triggered asset that most items will never have, so adding a 4th parallel Plex request per item to every scan wasn't worth it. Instead: (1) `POST /api/plex/send-square-art` now caches the just-uploaded bytes locally and returns the new `square_art_url` directly, so `SquareArtModal.vue` can show what was just sent without re-fetching from Plex (which might not have finished processing the upload yet — the same race backdrop's post-upload caching already exists to avoid); (2) the modal's default "Current Square Art" load always falls through to a genuine live Plex fetch the first time (no local cache existing yet is exactly when `fetch_and_cache()`'s `force_refresh=False` path still hits Plex), so square art set by another tool is picked up correctly too; (3) an explicit refresh button re-checks Plex on demand for anything that might have changed since.
- Verified against mocked Plex responses: the direct `/squareArt` GET convenience path is tried first (matching the same pattern that proved necessary for Backdrops), a second call reuses the local cache without hitting Plex again, and `square_art_url` survives the full DB round-trip and the `Movie` response-model serialization (the same silent-field-stripping trap documented for `art_url`).

## v1.6.98 (2026-09-19)
### New Features
- **Square Art can now Send to Plex.** Initially shipped save-to-disk only after concluding Plex had no square-art upload slot — the user pushed back twice. First-pass research (Fanart.tv resource types, Plex's local-media-assets docs) still came up short; the actual proof came from `python-plexapi`'s real source (`SquareArtMixin` in `plexapi/mixins/resources.py`, fetched directly from GitHub): Plex has a genuinely separate, dedicated slot — `POST /library/metadata/{ratingKey}/squareArts` (image type `backgroundSquare`), fully distinct from both the regular poster (`/posters`) and background/art (`/arts`). New `POST /api/plex/send-square-art` (`backend/api/plexsend.py`, new `PlexSquareArtSendRequest` schema) mirrors the existing backdrop-send endpoint's shape (resolve bytes from `art_data`/`art_url`, normalize via the same `normalize_backdrop_for_plex()`, upload) targeting this new path. `SquareArtModal.vue` gained a "Send to Plex" button alongside Save to Disk — since the slot is genuinely separate, sending square art can never overwrite the item's actual poster or backdrop, which had been the whole reason it was held back.
- **Backdrop's upload endpoint simplified while confirming the above**: the same `python-plexapi` source confirms `ArtMixin.uploadArt()` only ever POSTs to `/library/metadata/{ratingKey}/arts` (plural) — no singular `/art` write path exists at all. The v1.6.95 dual-attempt fallback (`/arts` then `/art`) was a reasonable hedge without firm evidence at the time; now removed in favor of the single confirmed-correct path. This also fully explains the original dropped-SSL-connection failure: `/art` (singular) was never a real Plex write route to begin with.

### Bug Fixes
- **Fixed the "Poster Position (Up/Down)" slider not actually revealing more of the source image.** `_resize_cover()` (`backend/templates/universal.py`) cropped the poster down to *exactly* the target canvas size first, then a separate step pasted that already-fixed-size image at a vertical offset — with zero slack left after the initial crop, any shift just clipped the poster's own edge and revealed empty canvas on the opposite side, never more of the actual source image. The shift is now applied *during* the cover-crop itself, moving the crop window within whatever vertical slack the cover-resize actually left over — substantial for a 2:3 poster going into a 1:1 square canvas, which is why this was so visible in Square Art specifically, though the identical bug affected the normal editor's own "Poster Shift Y %" slider too (just less noticeably, since a 2:3 poster on the default 2:3 canvas has little slack to begin with). Fixed in both call sites (`build_base_poster()` and `rendering.py`'s overlay-cache fast path, which duplicates the same logic). Verified with a row-fingerprinted gradient test image confirming a full-range shift reaches the source's actual top/bottom edge, and that `shift=0` is mathematically identical to the prior behavior (no regression for existing renders).

## v1.6.97 (2026-09-19)
### Improvements
- **Added a "Poster Position (Up/Down)" slider to Square Art** (`SquareArtModal.vue`) — no new backend logic needed, since this reuses the exact same `poster_shift_y` option (`-0.5..0.5`, already consumed by `build_base_poster()`) the normal editor's "Poster Shift Y %" slider has always driven, just exposed in Square Art's UI too. A square crop discards proportionally much more of a source poster's height than the normal 2:3 canvas does, so recentering which part of the image survives the crop matters more here — this is the direct follow-up to the "some posters don't work well with the ratios" feedback that also led to the v1.6.96 candidate-picker rebuild. Re-seeds from the selected preset's own saved value on template/preset change, then freely adjustable; debounced (400ms) the same way `EditorPane.vue` debounces its own slider-driven re-renders. Verified end-to-end with a real pixel-diff render test confirming the option actually moves content on a 2000×2000 canvas, not just that it's wired up.

## v1.6.96 (2026-09-19)
### Bug Fixes
- **Square Art was compositing over an already-composited image — fixed with a real poster/logo picker.** User caught this from a screenshot: v1.6.93's Square Art used `item.poster` (the grid's current-Plex-poster field) as the render background. For a Simposter-managed library, that "current poster" is almost always *already a Simposter-rendered poster* — a photographic background with a logo already baked in by a prior normal render. Squashing that into a square canvas and then compositing *another* logo (`item.logo_url`) on top of it produced a broken double-composited result, not just a badly-cropped one — which is what the earlier "some posters don't work well with the ratios" report was actually describing.
- **Fix**: `SquareArtModal.vue` now fetches raw TMDb/Fanart poster and logo candidates for the title (`GET /api/tmdb/{id}/images` or the TV equivalent — the exact same source `EditorPane.vue`'s background always uses, never Plex's current poster) and shows them as clickable galleries, mirroring `LogoEditorModal.vue`'s candidate-grid pattern (including its TMDb-thumbnail-404 fallback handling). Defaults to a textless poster candidate when one exists, and the first available logo (or none) — both fully overridable by clicking a different tile. Since TMDb/Fanart URLs are already public, absolute URLs, this also removes the need for the internal-cache-URL-prefixing dance the old `item.poster`/`item.logo_url` reuse required.
- `SquareArtView.vue`'s browsing grid (pick-a-title) is unaffected — it still shows the current Plex poster purely as a "which movie is this" visual aid when choosing what to open, which was never the bug; only what got fed into the actual render was wrong.

## v1.6.95 (2026-09-19)
### Bug Fixes
- **"Add to Retry Queue" UI polish from direct user testing**: moved the button out of the Save/Send row and placed it below "Current Plex Logo" (`preview-existing` sidebar) in both `EditorPane.vue` and `TvShowEditorPane.vue` — visually separated from the save/send actions since it's a genuinely different kind of action. `AddToRetryQueueModal.vue`'s template dropdown now excludes `kometa` (a `EXCLUDED_TEMPLATES` set) since it's a collections-only template (Quirk #21) and retry-queue items are never collections. `SquareArtModal.vue` gets the identical exclusion for the same reason.
- **Backdrop uploads to Plex were failing 100% of the time** with a dropped SSL connection (`SSLEOFError`), reproduced twice by the user against a real server. Root-caused by pattern-matching this codebase's own already-working poster/logo uploads: both use a **pluralized** write endpoint (`/posters`, `/clearLogos`) even though the read-side convenience path is singular (`/thumb`) — v1.6.94's backdrop fix confirmed the singular `/art` GET works for *reading* the current backdrop, but the matching *write* path was never actually verified and was almost certainly supposed to be `/arts` (plural) to match the established convention. `api_plex_send_backdrop()` (`backend/api/plexsend.py`) now tries `/arts` first, falling back to `/art` if that fails, logging which one actually succeeds — resilient to either being wrong, and a fresh connection attempt on the fallback also sidesteps a possibly-poisoned pooled connection regardless of which path is correct.

## v1.6.94 (2026-09-19)
### Bug Fixes
- **"Add to Retry Queue" didn't let you pick a different template — fixed with a real picker.** User feedback: the whole point of queuing an item is "I'm sending a text poster right now, but I want it automatically switched to my textless+logo template once a textless poster exists" — the v1.6.91 button instead silently reused whatever template/preset was *currently selected in the editor* (which, in that exact scenario, is the non-ideal one). New `AddToRetryQueueModal.vue` opens on click, loads all templates/presets (`GET /api/presets`), pre-fills with the editor's current selection as a starting point but lets the user pick a genuinely different one before confirming. No backend change — still the same `POST /api/retry-queue` endpoint from v1.6.91.
- **Backdrops never actually cached during a scan, despite the scan reporting it fetched them.** Root cause: `fetch_and_cache_backdrop()` (via `make_art_cache()`, `backend/api/art_cache.py`) looked for a `type == "art"` entry inside Plex's `/library/metadata/{id}` JSON response's `Image[]` array — which, per a real user log, apparently doesn't reliably include a background-art entry at all (the array only reliably has `clearLogo`, which is why Logos worked and Backdrops silently didn't). Fixed by adding a `direct_endpoint` option to `make_art_cache()`: for backdrops, it now tries `GET {PLEX_URL}/library/metadata/{rating_key}/art` **first** — the same direct-fetch convention `fetch_and_cache_poster()` already uses via `/thumb`, and the exact path `plexsend.py`'s upload already POSTs to successfully — falling back to the old `Image[]` lookup only if that fails. Verified via mocked-request tests: both the direct-endpoint success path and the Image[]-fallback path behave correctly.
- **Square Art's preview failed with `"Private/internal network URLs are not allowed for this host"` whenever Simposter is reached via a LAN IP (not localhost).** `_SAFE_INTERNAL_PATH_PREFIXES` (`backend/middleware/validation.py`, the SSRF allowlist for this app's own local-disk-served endpoints) covered `/api/movie/` and `/api/tv-show/`, but not the sibling `/api/logo/` or the new `/api/backdrop/` — both top-level routes, not nested under `/api/movie/`. Every prior feature only ever sent a `/api/movie/.../poster`-shaped URL through the render pipeline's `background_url`; Square Art is the first to also reuse a title's cached **logo** (`/api/logo/{key}`) this way, which is what exposed the gap. Added both missing prefixes — verified via `check_ssrf_safe()` directly.
- A backdrop upload failure in the same user report (`SSLEOFError` against a `plex.direct` remote-access hostname) was traced to a transient network/TLS drop during the upload itself, not a code bug — `POST /api/plex/send-backdrop` uses the identical `plex_session`/`timeout=20` pattern already used for posters and logos. No code change; flagged here in case it recurs specifically for backdrop-sized uploads over a slow/remote connection.

## v1.6.93 (2026-09-19)
### New Features
- **Added a "🔳 Square Art" library section** (movies and TV shows) — generates square (1:1) art from a title's existing template/preset, rather than a new template. New `options["canvas_mode"] = "square"` render-time flag (`backend/templates/canvas.py`, never persisted onto a preset) — chosen over a new `template_id` since a new id would require touching the renderer registry, multiple `if template_id ==` dispatch branches, and ~13 frontend literal-comparison sites, plus fragmenting presets into a separate namespace the user would have to hand-sync with their normal poster preset.
- **Canvas width stays identical (2000px) across every mode — only height changes**, which is what keeps this a small, surgical change: `resolve_canvas_size(options)` now backs every previously-hardcoded `2000x3000` site (`build_base_poster()` in `universal.py`, the kometa flat-color background synthesis and `render_with_overlay_cache()`'s fast path in `rendering.py`), and because canvas width never changes, the large majority of existing options (matte/fade/vignette ratios, `uniform_logo_offset_x/y`, `uniform_logo_max_w`, `kometa_logo_width`, badge positions) stay correct unmodified. Only two height-anchored absolute-pixel fields needed rescaling for a non-default canvas height — `uniform_logo_max_h` and `kometa_logo_offset_y` — handled by a small `scale_options_for_canvas()` helper called at the top of both template renderers.
- **New `SquareArtView.vue`/`SquareArtModal.vue`** — pick a title, choose a template/preset, live-preview at the square canvas size, Save to Disk (a separate `square-art.jpg` filename so it never overwrites the title's normal saved poster, using `SaveRequest`'s existing `filename` override). No Send to Plex — Plex has no upload slot for a square-aspect asset, called out explicitly in the UI rather than left looking unfinished.
- Verified with real (non-network) render tests: both `uniformlogo` and `kometa` templates produce a correct 2000×2000 canvas end to end with `canvas_mode=square`, an unmodified 2000×3000 canvas otherwise, and `uniform_logo_max_h`/`kometa_logo_offset_y` rescale proportionally (e.g. 240px → 160px at the 2:3 canvas's default height ratio) while width-anchored fields are left untouched.

## v1.6.92 (2026-09-19)
### New Features
- **Added a "🎞️ Backdrops" library section** (movies and TV shows), mirroring the existing Logos tab's architecture: reuses the existing `GET /api/movies`/`GET /api/tv-shows` list endpoints (no new list endpoint), a per-item disk cache (`config/cache/backdrops/`), a `GET /api/backdrop/{rating_key}` serve route, and a `POST /api/plex/send-backdrop` upload route (Plex's `/art` endpoint — the backdrop counterpart to `/posters` and `/clearLogos`). New `BackdropsView.vue`/`BackdropEditorModal.vue` components (near-copies of `LogosView.vue`/`LogoEditorModal.vue`), sourcing candidate backdrops from the `backdrops` array `GET /api/tmdb/{id}/images` already returns (previously used only as a poster-template background source, not exposed as a Plex-syncable asset).
- **Extracted a shared `make_art_cache()` factory** (`backend/api/art_cache.py`) for "single-image-per-item Plex asset synced via the metadata Image[] array" — the Logo cache helpers (`_logo_cache_path`/`_logo_cache_url`/`_save_logo_cache`/`fetch_and_cache_logo`, previously bespoke in `backend/api/movies.py`) now come from the same factory as the new backdrop ones, rather than duplicating that logic a second time. New `normalize_backdrop_for_plex()` (`backend/api/save.py`) reuses `encode_poster_for_plex()`'s RGB-flatten + tiered-PNG-then-JPEG-fallback logic (backdrops are opaque, multi-MB photographic images, unlike small transparent logos, so `normalize_logo_for_plex()`'s always-PNG approach was the wrong fit).
- **New `art_url` column** on `movie_cache`/`tv_cache` (`backend/database.py`), threaded through every existing read/write path that already handles `logo_url` (`upsert_movie_cache`/`upsert_tv_cache`, `bulk_refresh_cache`/`bulk_refresh_tv_cache`, `get_cached_movies`/`get_cached_tv_shows`, new `update_movie_art_url`/`update_tv_art_url`) and populated during every library scan alongside the existing parallel poster/logo fetch. `schemas.py`'s `Movie` model also gained `art_url` — required since `GET /api/movies` is declared `response_model=List[Movie]`, which silently strips any field not on that class regardless of what the underlying dict contains.

## v1.6.91 (2026-09-19)
### New Features
- **Added "Add to Retry Queue" to the manual editor** (movies and TV shows). Motivating case: no textless poster exists yet for a title, so you manually pick a different poster right now to get something live, but want Simposter to automatically pick up a proper textless render later once TMDb/Fanart actually has one — using whatever template/preset is currently selected in the editor. New `POST /api/retry-queue` endpoint (`backend/api/history.py`) wraps the existing `db.add_to_retry_queue()` upsert with a new `manual_textless_pending` reason (`RETRY_REASON_MANUAL_TEXTLESS`, `backend/database.py`) — no schema change needed, the table's `reason` column was already free text.
- **Closed a real gap in the existing retry-resolution logic while wiring this up**: `needs_retry` only ever flagged a missing textless poster when the preset's `fallbackPosterAction` was `"template"` — the far more common `"continue"` case (the effective default whenever unset) silently fell through, meaning a manually-queued "waiting for textless" item could have been marked resolved on its very first retry pass even though nothing had changed. Fixed with a new opt-in `require_textless_poster` flag (`MovieBatchRequest`/`TVShowBatchRequest`, `backend/schemas.py`) that forces `needs_retry=True` until the actually-selected poster has `has_text=False`, independent of `fallbackPosterAction` — threaded through `_process_single_movie`/`_render_and_save_poster` (`backend/api/batch.py`) and both existing resolvers (`scheduler.py`'s scheduled retry job, `history.py`'s manual "Retry Now" button), each deriving the flag from the retry-queue row's own `reason`. Additive only — defaults `False` everywhere except this one path, so existing retry behavior for the auto-generated reasons (`no_logo`, `poster_fallback`, etc.) is unchanged.

## v1.6.90 (2026-09-19)
### Bug Fixes
- **Fixed retry queue items appearing twice after a delete-then-re-add in Plex.** User-reported and confirmed via a History screenshot: several titles (e.g. "Star Wars: Starfighter," "Shrek 5," "The Beekeeper 2," "A Quiet Place Part III," "Jumanji: Open World") each showed both a `PENDING` row and an `ABANDONED` row for the same movie. Root cause: `resolve_retry_queue_item(rating_key, "abandoned")` (`backend/scheduler.py`) only ever updated the row's `status` column — it never deleted it, despite its own log line claiming "removed from retry queue." A movie/show whose Plex item is deleted then later re-added gets a brand-new `rating_key` (same mechanism as Quirk #41's poster-reuse cache), so the old, now-stale abandoned row for the old `rating_key` just sat there permanently next to the fresh pending row created for the new one.
- **Fix**: all three `resolve_retry_queue_item(rating_key, "abandoned")` call sites in `backend/scheduler.py`'s `_run_poster_retry()` now call `db.remove_from_retry_queue(rating_key)` instead — an abandoned item is deleted outright, matching what the log message already claimed was happening. `get_retry_queue()` (`backend/database.py`) no longer needs to filter for `'abandoned'` status in its default view, and a one-time startup cleanup (`DELETE FROM poster_retry_queue WHERE status = 'abandoned'`, idempotent, runs every `init_database()`) sweeps out any stale abandoned rows already sitting in an existing install's database from before this fix — including the exact rows from the reporting user's screenshot.

## v1.6.89 (2026-09-04)
### Bug Fixes
- **Corrected the age model for v1.6.88's "Reuse Cached Poster For (days)" feature.** The initial implementation tracked staleness via the cached poster file's own mtime — which really means "days since this poster was last (re)rendered," not "days since this title was last confirmed present in the library." The user caught the flaw directly: a movie that's sat untouched (no reason to re-render it) for a year would incorrectly lose reuse eligibility purely from disuse, even though it never actually left the library — the opposite of the intended protection. As put by the user: *"the cache should have it and then it should be removed from cached folder after x-days... the x-days gives a grace period of saying 'oh its been more than x-days, so obviously that item has been removed for good.'"*
- **Fix**: a new DB table, `tmdb_last_seen(media_type, tmdb_id, season_index, last_seen_at)` (`backend/database.py`), tracks the last time each TMDb-identified title was seen in a library scan, fully decoupled from rendering/sending. `season_index` defaults to `-1` rather than `NULL` in the composite primary key — SQLite treats every `NULL` as distinct for uniqueness purposes, which would have let duplicate rows silently accumulate instead of one row correctly upserting. `api_scan_library()` (`backend/api/movies.py`) touches this table for every currently-present movie/show with a known `tmdb_id` after each library refresh; `load_render_cache_by_tmdb()` (`backend/config.py`) now checks days-since-last-seen from this table instead of file mtime, and a purge sweep (`purge_stale_render_cache_by_tmdb()`, run once per scan) actually deletes both the DB row and the on-disk cache file once the grace period fully elapses, rather than merely no longer serving it.
- Season-level reuse remains conservative on purpose: the scan only records a series-level "last seen" (not per-season), so a specific season's cache always falls back to a fresh render unless/until per-season tracking is added — erring toward correctness over completeness given this project's prior experience with the TV rendering path's fragility (see CLAUDE.md Quirk #13).

## v1.6.88 (2026-09-04)
### New Features
- **Added a "Reuse Cached Poster For (days)" setting (Settings → Automation, `reuseCachedPosterDays`, 0 = disabled by default).** User-reported: a batch of movies with manually-tuned posters got auto-regenerated at 2:55 AM, overwriting the existing work. Root-caused directly from the production log (`config/logs/simposter.log`): a scheduled scan found 25 movies with `rating_key`s Simposter's own cache had never seen before (`[SCAN] Cached 645 movies for library 1 (25 new)`), and — because Auto-Generate was enabled — treated all 25 as genuinely new library additions. Every one had zero pre-existing Plex labels (`Add-label ... kept 0 existing`), ruling out a Simposter reprocessing bug; the actual cause (confirmed by the user) was a tool re-grabbing/re-downloading files (UMTK re-fetching trailers, though the same thing happens with a plain Radarr/Sonarr upgrade), which can cause Plex to re-match an item under a brand-new internal `rating_key` — indistinguishable, from Simposter's rating_key-keyed cache's point of view, from a movie it's never touched before.
- **How it works**: a new disk cache (`config/cache/poster_renders_by_tmdb/`, `backend/config.py`'s `save_render_cache_by_tmdb()`/`load_render_cache_by_tmdb()`) tracks the most recently sent poster keyed by `(media_type, tmdb_id, season_index)` instead of `rating_key` — populated on **every** successful Plex send (manual, batch, webhook, auto-generate alike, so a manually-tuned poster is exactly as reusable as an auto-generated one), using file mtime for age tracking rather than a new DB table. When a webhook or scheduled scan encounters a `rating_key` it's never cached before, and this setting is > 0, it checks this cache first: if a poster for the same TMDb ID (and season, for TV) was sent within the configured window, that poster is resent to the new `rating_key` instead of a fresh TMDb/Fanart fetch + render + upload.
- **Deliberately scoped to `source in ("webhook", "auto_generate")` only** — the two paths that passively *discover* items (a scan noticing an unfamiliar rating_key, or an import webhook) rather than a user explicitly choosing to (re)generate something via manual batch/save/send, which must always produce a fresh render regardless of this setting. New helper functions `_resend_cached_bytes_for_movie()`/`_resend_cached_bytes_for_tv()` (`backend/api/batch.py`) handle the actual resend (upload, label remove/add, history, cache refresh), mirroring the shape of the existing resend-fast-paths already in `auto_generate.py`/`webhooks.py` rather than routing through the full render pipeline — there's nothing to render, the bytes already exist.
- **TV note**: the reuse check sits inside the shared `_render_and_save_poster()` (used for both series and season posters), which only receives already-resolved `poster_url`/`logo_url` from its caller — so this skips the render + upload for a hit, but not the TMDb/Fanart fetch (which already happened one level up before this function was even invoked). Still meaningfully faster and, more importantly, correctly avoids overwriting a season poster whose show got a new rating_key.

## v1.6.87 (2026-09-02)
### Improvements
- **Added PNG app icons alongside the SVG favicon.** User provided rendered PNGs (192px, 512px, and a 180px Apple touch icon variant) of the fanned-poster-cards logo; added as `frontend/public/icon-192.png`, `icon-512.png`, `apple-touch-icon-180.png`, referenced from `index.html` via `<link rel="icon" type="image/png" sizes="...">` (both sizes, ahead of the existing `favicon.ico` fallback) and `<link rel="apple-touch-icon">`. Gives browsers/contexts that don't reliably render an SVG favicon (see Quirk #39/#40's favicon saga) a proper raster fallback, and gives mobile "Add to Home Screen" a real icon instead of a screenshot of the page.
- **The Apple touch icon needed an opaque background, unlike the other icons.** The user's source PNG had the same transparent background as the SVG/other icons (intentional there — see Quirk #40's light/dark theme work), but iOS doesn't apply any background behind an apple-touch-icon itself, so a transparent one typically renders oddly (commonly as solid black) on a home screen. Composited it onto the icon's own dark navy (`#0F172A`) background via Pillow before saving — pure raster compositing, no SVG rasterization involved, so this didn't hit the `cairosvg`/native-`cairo`-library gap noted elsewhere in this project. The 192px/512px PNG icons and the SVG favicon are unchanged (transparent is correct for those, since browsers/OSes do provide their own background behind a regular favicon).
- **Also added `.github/icon-512.png`** (same source image) as a plain repo asset — not wired into anything automatically, just a ready-to-grab file for manually uploading as the GitHub repo's social-preview image (Settings → General → Social preview), which GitHub only accepts as a raster upload through its own UI, not a file reference in the repo.

## v1.6.86 (2026-09-02)
### Bug Fixes
- **Webhook-triggered TV season renders could report "FAILED" in History even when nothing was actually wrong** — reproduced from a real production log: a Sonarr episode-import webhook for a season whose poster had *already been sent* correctly determined there was nothing to do ("Season poster already sent for X - Season N, skipping"), then crashed on its own final summary log line with `NameError: name '_show_start' is not defined`, which the webhook handler reported up as a failed action. Root cause: `_render_all_tv_seasons()` (`backend/api/batch.py`) referenced `_show_start` in its closing `logger.info(...)` call, but that variable is only ever defined inside a *different* function, `_process_single_tv_show()` — leftover from a refactor that split that function's logic out into helper functions (`_render_tv_series_poster()`, `_render_all_tv_seasons()`) without carrying the timer variable along. Any call into `_render_all_tv_seasons()` that reached its final log line hit this unconditionally; it only surfaced as a *user-visible* problem on the "already sent, skip everything" path specifically, since that's the one path with no earlier exception/return to short-circuit past the broken log line first.
- **Fix**: `_render_all_tv_seasons()` now sets its own `_seasons_start = time.time()` at the top and uses that in its closing log line, instead of reaching into a sibling function's local variable. Also removed the now-fully-dead `_show_start` from `_process_single_tv_show()` — confirmed via a full search of the function body that it was never actually read there either, since that function just tail-returns whatever `_render_all_tv_seasons()`/`_render_tv_series_poster()` produces rather than doing its own timing.
- **If you split a function into helpers, grep the original function's local variables for any that only make sense at the very end (timers, accumulators) and make sure they either move with the logic that uses them or get re-declared in the new function** — this is exactly the kind of gap a refactor leaves behind, and it can sit invisible until a specific, less-common code path exercises the exact line that references the now-out-of-scope variable.

## v1.6.85 (2026-09-01)
### Bug Fixes
- **A movie/show removed from Plex could retry forever in the background, generating a fresh "failed" History row every retry cycle indefinitely.** This was previously fixed once already (a `_plex_item_exists()` existence check in `_run_poster_retry()`, `backend/scheduler.py`), but the fix only ran inside the `except Exception as retry_err:` branch — i.e. only if the render call itself raised an exception up to the scheduler. The actual real-world failure mode ("No TMDb ID found," which is what happens when a Plex item's rating_key 404s) is caught *internally* by `_process_single_movie()`/`_process_single_tv_show()`'s own broad `try/except` and returned as a normal `{"status": "error", ...}` dict — it never raises past that point, so the existence check built to catch exactly this case was never reached for it. User-reported ("what are all these in the history?") after noticing a specific movie repeating in History every 6 hours; confirmed directly from `config/logs/simposter.log`: a real `404 Client Error: Not Found` from Plex, immediately followed by `No TMDb ID found`, immediately followed by `still pending ... will retry again` (never `Error retrying...`, the log line the existence check is gated behind) — at **attempt #72**, roughly 18 days of retrying a permanently-deleted item every 6 hours.
- **Fix**: added a second check for this in `_run_poster_retry()`, alongside the existing one — when the render result is a dict with `status: "error"` (a hard failure, not just "needs a better logo/poster match," which is expected and should keep retrying under "retry until template met"), the existence check now also runs there before falling back to "still pending." A `None` result from the existence check (network blip, timeout) still correctly leaves the item pending rather than abandoning it.
- **Immediate relief for anyone hitting this today, no code change needed**: History → Retry Queue has a per-item **Dismiss** button (already existed) — use it to remove a specific stuck entry right away rather than waiting for the fix to reach a running deployment.
- **If you add another place that decides whether a background job "gives up" based on a render result**, check whether that call's failure mode returns a normal-looking error dict instead of raising — an `except Exception` handler alone won't see it, exactly as this gap demonstrated.

## v1.6.84 (2026-09-01)
### Bug Fixes
- **The browser tab icon (and any other file dropped directly in `frontend/public/`) never loaded when running Simposter in Docker, despite working fine with `npm run dev` locally.** `backend/main.py`'s catch-all SPA route (`serve_spa()`, registered as `@app.get("/{full_path:path}")`) unconditionally returned `index.html` for every request that wasn't under the explicitly-mounted `/assets` path — including `/favicon.svg` and `/favicon.ico`. A browser request for the favicon got `index.html`'s HTML bytes back (with `Content-Type: text/html`) instead of the actual image, so it silently failed to render — no error, no 404, just no icon. This backend code only runs in the built/Docker app (`if (frontend_path / "index.html").exists()`); running the Vite dev server locally serves `frontend/public/*` directly and never touches this route at all, which is exactly why it "worked locally."
- **Fix**: `serve_spa()` now checks whether the requested path resolves to a real file under `frontend_path` first (resolved and verified to still be inside `frontend_path` — traversal attempts like `../../etc/passwd` fall through safely to the existing `index.html` fallback, not the requested file) and serves it directly if so; only a path with no matching file falls back to `index.html`, which is the correct behavior for genuine Vue Router routes (`/movies`, `/settings/output`, etc.). Verified against a simulated `dist/`-shaped directory: `favicon.svg`/`favicon.ico`/`assets/app.js` all now resolve to the real file, `/movies`/`/settings/output` still correctly fall back to `index.html`, and a traversal attempt is blocked.
- **If you add another file to `frontend/public/`** (a `robots.txt`, a `manifest.json`, etc.), this fix means it'll now be served correctly in Docker without needing its own dedicated backend route — the same `frontend_path`-relative file check picks it up automatically.

## v1.6.83 (2026-08-31)
### Bug Fixes
- **The browser tab icon (`favicon.svg`) showed up completely blank.** User-reported immediately after v1.6.82's fix added an embedded `<style>` block with an `@media (prefers-color-scheme: dark)` rule (to keep the sparkle accent visible against a light tab bar). A favicon is rendered through a separate, more restrictive code path than a normal embedded page image in a number of browsers — it's a known, if inconsistently-documented, gap that embedded `<style>`/CSS (including media queries) in an SVG favicon isn't reliably honored there the way it is for an `<img>`/inline SVG on a page, and the safest assumption is that it can silently fail to render at all rather than gracefully falling back.
- **Fix**: removed the `<style>` block and the sparkle accent entirely from `favicon.svg` (the one element the styling existed to fix) rather than trying to route around the rendering gap — the remaining fanned poster-cards are all mid-tone colors (slate/blue) with no light/dark contrast problem in the first place, so nothing else needed the same treatment. `Sidebar.vue`/`TopNav.vue`'s icons (real DOM SVG, not a favicon) are unaffected — they keep the `var(--text-primary)` sparkle fix from v1.6.82, since that's a completely different rendering context without this restriction. `.github/logo.svg` (used in the README, rendered via a normal `<img>` tag by GitHub, not as a favicon) also keeps its `prefers-color-scheme` version for the same reason.

## v1.6.82 (2026-08-31)
### Bug Fixes
- **The v1.6.81 logo mark looked wrong in light theme.** User-reported with a screenshot: the icon's dark `#0F172A` rounded-square background sat as a harsh, disconnected block next to the wordmark, and (found while investigating) the sparkle accent — the one detail element that sits directly on the surrounding nav background rather than on one of the colored poster-cards — was a fixed near-white (`#F8FAFC`), which goes invisible against light theme's light background. The other near-white elements (the text-bar lines, the mini art-scene highlight circle) were unaffected, since those always sit on top of the icon's own blue front card, not the page background.
- **Fix**: dropped the background rect from `Sidebar.vue`/`TopNav.vue`'s inline icon SVGs entirely — just the floating poster-cards now, no square behind them. The sparkle's fill was changed to `var(--text-primary, #F8FAFC)`, so it automatically tracks whichever of the app's 6 themes is active (all of which already define `--text-primary` with real light/dark contrast against their own `--bg-primary`) instead of a value hardcoded for the dark themes only.
- **The two static SVG files** (`frontend/public/favicon.svg`, `.github/logo.svg` — outside the Vue app, so no CSS custom properties available) got the equivalent fix via an embedded `<style>` block using `@media (prefers-color-scheme: dark)`: the sparkle defaults to a dark fill (safe for the common light-mode case — a browser tab bar or GitHub README on light) and only switches to near-white when the OS/browser is actually in dark mode. `.github/logo.svg`'s background square was dropped too, matching the app icons.

## v1.6.81 (2026-08-31)
### New Features
- **Added a real logo mark to the brand** — `TopNav.vue`'s header logo and `Sidebar.vue`'s header (expanded state only) now show a small inline SVG icon (dark rounded-square badge, layered poster-stack + film-strip motif) next to the "Simposter" wordmark, replacing plain text alone. Inlined directly as SVG markup in both components (no new asset file/network request) — same icon reused in both places for consistency, sized 24px in the top bar and 28px in the sidebar. Collapsed-sidebar behavior is unchanged (icon and text both stay hidden there, matching the pre-existing collapsed-state design); mobile's existing `.logo-text { display: none }` breakpoint also unchanged, so the icon alone becomes the compact mobile brand mark there.

## v1.6.80 (2026-08-31)
### Bug Fixes
- **"Test Connection" (Settings → Libraries and the setup wizard's Plex step) failed with a trailing slash on the Plex URL.** `test_plex_connection()` (`backend/api/movies.py`) builds `f"{test_url}/library/sections"` from whatever `plex_url` query param the caller sends — both `SettingsView.vue`'s `testPlexConnection()` and `OnboardingModal.vue`'s `testPlex()` pass the live, currently-typed field value straight through, with no normalization. A URL with a trailing slash (e.g. `https://.../32400/`, easy to end up with from copy-pasting a Plex remote-access URL) produced a double-slash path (`.../32400//library/sections`) that Plex rejects — while the *initial* connection during setup could still succeed depending on whether that specific attempt happened to go through a path that stripped it (`_apply_runtime_settings()` already `.rstrip("/")`s the value it copies into the runtime `settings.PLEX_URL`, but that's a separate in-memory copy from the raw value this endpoint's query param uses), which is what made it look like it "connects fine" initially but fails on a later re-test.
- **Fix, two layers**: (1) `test_plex_connection()` now strips a trailing slash from `test_url` itself before building the path, fixing the immediate symptom regardless of caller. (2) `_normalize_plex_payload()` (`backend/api/ui_settings.py`) now also strips it from the *saved* `plex.url` value on every settings save — previously only the separate runtime `settings.PLEX_URL` copy was ever cleaned, so the raw DB-stored value (and whatever `GET /api/ui-settings` echoes back into the Settings field on every page load) kept the trailing slash indefinitely, silently re-feeding it into anything that reads the raw value directly instead of `settings.PLEX_URL`.

## v1.6.79 (2026-08-31) — Docs
- **`docs/GETTING_STARTED.md` incorrectly said "Simposter isn't published to a container registry"** — stale as of the `.github/workflows/publish-ghcr.yml` CI (added earlier, alongside the repo-hygiene pass in v1.6.44) that's been publishing images to `ghcr.io/pjgithub9/simposter` on every push all along, tagged both by branch name and `latest` (main only). The Docker Compose section now documents both real options: pulling the pre-built GHCR image (a ready-to-use `docker-compose.yml` snippet, no clone/build required) as Option A, and building from source (the existing instructions, and what the repo's own shipped `docker-compose.yml` does by default) as Option B — including how to pin to a non-`main` branch's image tag if that branch is ahead. `README.md`'s Quick Start got a one-line pointer to the same GHCR image for anyone who'd rather skip building locally.

## v1.6.78 (2026-08-31)
### Bug Fixes
- **`plex_add_label()` still didn't actually apply the label, even after v1.6.77's verification logic caught and reported the failure.** Live-tested log confirmed the real root cause: both PUT attempts using `label[].tag.tag+` (the syntax used for the whole feature, mirroring `plex_remove_label()`'s working `tag.tag-`) returned a clean `200`, but the label never actually attached — and `PUT /library/metadata/{id}/labels` (the endpoint that supports `DELETE` for removal) returned a flat `404`, confirming it has no PUT/add equivalent. Plex's tag-diff query syntax turns out to only support *removing* a value this way; there's no matching "append one value" operator on the real API, despite `-` implying `+` should exist symmetrically.
- **Fix**: `plex_add_label()` no longer tries to diff-append a single label. It now fetches the item's current `<Label>` tags first, and — only if the target label isn't already present — PUTs back the **complete** list (existing + new) as indexed params (`label[0].tag.tag=A&label[1].tag.tag=B&...`) plus `label.locked=1`, matching the pattern python-plexapi's own `_edit_tags()` uses for non-remove edits. Sending only the new label (without the existing ones) would have silently wiped out anything else on the item (a personal rating tag, `4k`, etc.) — the fetch-then-full-write approach was mandatory, not just a nicety. Still verifies the result by re-fetching afterward (kept from v1.6.77, now actually confirms real success instead of catching a real failure every time).

## v1.6.77 (2026-08-31)
### Bug Fixes
- **`plex_add_label()` (v1.6.74) could report success without the label actually being applied.** User reported "Label to Add After Sending" set to "Simposter" and confirmed saved (verified directly against the live DB — `automation.labelToAdd` was correctly persisted, ruling out a settings-plumbing bug), but the label never showed up on the sent item in Plex, with no error in the logs. Root cause: unlike `plex_remove_label()` (where trusting a bare `200`/`204` status is safe — removing something already absent is harmless either way), `plex_add_label()` trusted the same bare status for an *add*, and Plex can return a success status for one of the three fallback PUT endpoints without the label actually ending up attached (the exact mechanism is still unconfirmed — plausibly the bulk `/library/sections/{id}/all` "multi-edit" endpoint, method 1, silently no-opping for a single-item field-diff edit it wasn't really designed for). Since method 1 "succeeded" by status code, the function returned immediately and never tried methods 2/3, which might have actually worked.
- **Fix**: `plex_add_label()` now re-fetches the item after each attempt that returns a success status and checks whether the label genuinely appears in its `<Label>` tags before considering it done; if verification comes back `False` (confirmed not present), it moves on to the next fallback method instead of stopping. A verification fetch that itself fails (network hiccup, not a real signal) doesn't count against the attempt — the success status is trusted in that specific case, same as before. Also elevated all attempt/result logging from `debug` to `info` so a future report like this is diagnosable straight from the normal log level instead of requiring code changes just to see what happened.
- **The user's own live `budget-daps` preset was separately cleaned up** (local DB, not a code change) — it held a leftover `overlay_config_ids: ["overlay-1773153797981"]` reference to an overlay config that no longer exists in their `overlay_configs` table at all (confirmed empty), which is what caused the recurring `[OVERLAY] Overlay config overlay-1773153797981 not found` warning on every render. Anyone else hitting this warning should check their preset's Overlay Config selection in Template Manager and clear any config that no longer exists.

### Improvements
- **Removed the redundant "Labels to Remove After Sending" field from Settings → Automation** (`AutomationTab.vue`) — duplicated Settings → Libraries' per-library "Default Labels to Remove," which is more precise (scoped per library) and is what's actually relied on. The underlying `webhookAutoLabels` setting and its backend merge logic are untouched for any install that already has a value stored there — it's just no longer editable from this tab.

## v1.6.76 (2026-08-31)
### New Features
- **Added "Kometa Compatibility" (Settings → Libraries, in the "Default Labels to Remove" section).** The startup wizard's "Using Kometa?" toggle only ever auto-checked "Overlay" for the libraries selected *at that moment* during onboarding (`labelsToRemove` written once into `defaultLabelsToRemove` for `allLibIds`) — a library added afterward through Settings never got it, with no way to apply it after the fact short of manually re-checking the box per library. New `automation.kometaCompatibility` setting (persisted from onboarding's `usingKometa` toggle too, so it carries forward automatically for existing "Using Kometa" users) drives new logic in `SettingsView.vue`'s `saveSettings()`: right before the save request, any library present now but absent from the last-saved `savedLibraryIds`/`savedTvShowLibraryIds` gets "Overlay" appended to its `defaultLabelsToRemove`/`defaultTvLabelsToRemove` entry (only if not already present) when the setting is on — reusing the exact same newly-added-library detection the v1.6.69 auto-scan-on-save feature already computes.

### Improvements
- **Refreshed the "budget-daps" starter preset.** `_DEFAULT_PRESETS_TEMPLATE` (`backend/api/presets.py`): `vignette_strength` 0.25→0.1, `uniform_logo_max_h` 461→360, `uniform_logo_offset_y` 0.85→0.91. Deliberately did **not** carry over the source preset's `overlay_config_ids: ["overlay-1773153797981"]` — that references a specific overlay config from the requesting user's own install (which their own logs show as already-deleted/not-found on their end), and baking a dangling overlay-config reference into a preset every new install imports would reproduce that same "Overlay config not found" warning for everyone, not just them.

## v1.6.75 (2026-08-31)
### New Features
- **Added "textless-border" and refreshed "budget-daps" in the starter-preset bundle.** `_DEFAULT_PRESETS_TEMPLATE` (`backend/api/presets.py`) now has 4 Uniform Logo presets (`simposter-main`, `budget-daps`, `textless-border`, `stock-poster`) instead of 3 — `textless-border` is a plain white-border textless-poster look with no logo. `budget-daps`'s options were overwritten with an updated look (Comfortaa-Medium font, uppercase text, a text bounding box, top matte/fade, a thicker stroke, and a larger/repositioned logo box) — same name/id, so existing installs that already imported the old version keep it until they re-import via Settings → Advanced → onboarding rerun or Template Manager's "Import Simposter defaults" button.

## v1.6.74 (2026-08-31)
### New Features
- **Simposter can now actually add a label to Plex items after sending a poster.** Previously the only label-related feature was removal (`defaultLabelsToRemove`/`webhookAutoLabels` — strips a label an external tool like Kometa/Radarr/Sonarr applies beforehand to mark "needs a poster"); there was no way to tag an item *after* Simposter successfully sends its own poster, despite the onboarding wizard's UI implying this already existed (see Bug Fixes below). New `plex_add_label()` (`backend/config.py`) mirrors `plex_remove_label()`'s 3-method-fallback shape, using Plex's append syntax (`label[].tag.tag+`) instead of its remove syntax (`tag.tag-`). New `automation.labelToAdd` setting (Settings → Automation → "Label to Add After Sending", blank = disabled) drives it, read fresh from the DB via a new `get_label_to_add()` helper (not the possibly-stale pydantic `settings.*` object — same "read fresh from DB" pattern `plexsend.py`/`scheduler.py` already use for `webhookAutoLabels`, deliberately not the stale one `webhooks.py`'s own handlers use).
- **Wired into every place a poster actually gets sent to Plex**, mirroring the existing `plex_remove_label()` call sites one-for-one: `backend/api/batch.py` (`_process_single_movie`/`_render_and_save_poster` — covers manual batch, webhook-triggered generation, auto-generate, scheduled retry, and manual "Retry Now", since all of these funnel through these two shared functions), `backend/api/plexsend.py` (manual Send to Plex, plus all three resend paths — single resend, TV season resend, and bulk Local Assets resend, via a new shared `_add_label_for_key()` helper alongside the existing `_remove_labels_for_key()`), `backend/api/webhooks.py` (the webhook handlers' own "resend cached poster" fast path, before falling through to `batch.py`), and `backend/auto_generate.py` (its own separate "resend cached poster" fast path, movie and TV loops both).

### Bug Fixes
- **The onboarding wizard's "Apply a label after sending a poster?" toggle did nothing.** `OnboardingModal.vue` wrote `sendLabel`/`labelName` into `webhookAutoLabels` — the label-*removal* setting — instead of a real "add a label" field, which didn't exist until this release. Since most users never had that label already applied, "removing" it was a silent no-op: the toggle looked like it worked (no error) but never tagged anything. Now writes to the new `labelToAdd` setting instead, matching what the toggle's own description always said it would do.
- **Settings → Automation's "Default Labels for Webhook Posters" field was misleadingly named** — same root confusion as the wizard bug above, just in the always-visible Settings UI rather than a one-time wizard step. Relabeled to "Labels to Remove After Sending" with a description that explicitly says it strips labels rather than applying them, and points to the new "Label to Add After Sending" field for the feature users were probably expecting.

## v1.6.73 (2026-08-31)
### New Features
- **Added a "Run Startup Wizard" button to Settings → Advanced.** Onboarding (`OnboardingModal.vue`) was previously only reachable automatically, gated on `settings.onboardingCompleted` being `false` (`App.vue`'s `onMounted`) — a user who skipped it, or wants to redo Plex/library setup or re-import the starter presets, had no way back in short of manually clearing that DB flag. Since `OnboardingModal` is mounted at the `App.vue` level (outside `<router-view>`, so it can float above any page) but the new button lives in a routed view (`Settings → Advanced`, several component layers deep), added a tiny shared counter ref (`frontend/src/composables/useOnboardingLauncher.ts`) instead of threading a prop/emit chain through `SettingsView.vue` → `AdvancedTab.vue` and back up — `App.vue` watches it and flips `showOnboarding` on any increment. Existing settings aren't cleared; the wizard already prefills Plex URL/token from `settings.plex.value` on mount (`OnboardingModal.vue`'s own `onMounted`), so reopening it is a genuine "redo the same screens," not a wipe.

## v1.6.72 (2026-08-31)
### New Features
- **Added an "Import Simposter defaults" button to Template Manager's Import/Export section.** Previously the 5 starter presets added in v1.6.71 (`_DEFAULT_PRESETS_TEMPLATE`, `backend/api/presets.py`) were only reachable via onboarding's fire-and-forget finish-step import — no way to pull them back in later (e.g. after deleting one, or if onboarding was skipped/failed for an existing install). New `handleImportDefaults()` (`TemplateManagerView.vue`) calls the exact same `GET /api/presets/default-template` → `POST /api/presets/import` pair onboarding uses; import is a merge (`db.merge_presets`), so clicking it more than once is safe — it re-applies the same content rather than duplicating.

## v1.6.71 (2026-08-31)
### New Features
- **Onboarding's default-preset import now ships 5 starter presets instead of 1.** `GET /api/presets/default-template` (`backend/api/presets.py`) previously returned a single hardcoded `uniformlogo`/`default` preset; replaced with a `_DEFAULT_PRESETS_TEMPLATE` dict covering both `uniformlogo` (`simposter-main` — this project's own reference look, previously developed under the name "pj"; `budget-daps`; `stock-poster`, used as the fallback target for the other two's `fallbackPosterPreset`/`fallbackLogoPreset`) and `kometa` (`Plex-Requests`, `LEAVING-SOON` — Kometa Creator presets for the two most common Overlay-collection use cases). Preset IDs are generated from each display name via a new `_slugify_preset_name()` helper rather than hardcoded, so the data only needs a name. Onboarding's finish-step import remains fire-and-forget and is never triggered for an existing install — same mechanism as before, just more content.

### Bug Fixes
- **"Copy Compact" (Template Manager) and the webhook URL copy button (Settings → Automation) threw "Cannot read properties of undefined (reading 'writeText')" instead of copying.** `navigator.clipboard` is only defined in secure contexts (HTTPS, or `localhost`) — both call sites accessed it directly, which fails immediately on the plain-HTTP LAN address most self-hosted users reach this app through. Added a shared `copyToClipboard()` helper (`frontend/src/services/clipboard.ts`) that checks `window.isSecureContext` first and falls back to the legacy `document.execCommand('copy')` (via a temporary offscreen textarea) when the modern API isn't available, returning `true`/`false` instead of throwing so callers can show their own error toast. Both call sites now route through it.

## v1.6.70 (2026-08-28)
### Bug Fixes
- **TV editor's "Save As" (create new preset) always failed with "Cannot save season options as new preset" whenever attempted while viewing a season poster, not just when actually trying to save it as a season-specific override.** `saveAsNewPreset()` (`TvShowEditorPane.vue`) unconditionally blocked the season case with an error toast instead of following the same pattern already used for "Save Preset" (overwrite): a *new* preset has no `season_options` of its own to diff against yet, so there was never a real reason to block this — the currently-focused season's fully-resolved effective options (already what's displayed while viewing a season, via the same `resolve_season_options()` merge the backend uses for reads) are a perfectly valid base `options` payload for a brand-new preset. Fixed by removing the block; saving as new from a season tab now creates the new preset using that season's effective settings as its base template, with a toast clarifying that's what happened (rather than creating a season-specific override, which isn't possible for a preset that doesn't exist yet).

## v1.6.69 (2026-08-28)
### Bug Fixes
- **TV editor's `doSave()` was missing the `saveCurrentSettings()` call every other save/switch path in the file already has.** Saving right after a live change (e.g. setting Logo Mode to "No Logo") without navigating away first used stale cached settings, since the currently-focused season/series' live UI state was never flushed into `settingsCache` before `doSave()` read from it.
- **The series poster's own edits were never detected as "modified" at all.** `markFieldModified()` (`TvShowEditorPane.vue`) only ever tracks changes for actual seasons (`isSeason` check) — `userModifiedFields` is deliberately empty for the series key. `doSave()`'s and the background renderer's `hasUserModifications` check read that same tracking Set for the series too, so it was always `false` regardless of what was changed, silently discarding live series edits (including Logo Mode) in favor of the saved preset's defaults. Fixed by special-casing the series: since `saveCurrentSettings()` already caches its full live state unconditionally (no preset-field stripping, unlike seasons), whether cached data exists at all is now the correct signal for the series, instead of the field-level tracking Set that was never populated for it.
- **The real root cause of both bugs above, and a wider class of bug: `seasonOptions` was built from the currently-focused item's full live options, not the target season's own state.** `doSave()`'s and `renderAllSelectedSeasons()`'s season loops both started `seasonOptions` as a copy of whatever the *currently-focused* season/series showed (`{...optionsPayload.value}`), then patched only a hand-picked handful of fields per season (`logo_mode`, `text_overlay_enabled`, `custom_text`, `font_size`, `font_family`). Every other season-customizable field — text color, position, letter spacing, per-season matte/fade/vignette/grain overrides, logo drop shadow — silently leaked through from whatever the currently-focused item happened to show, meaning editing Series could appear to also change a season's rendered poster in unrelated ways. Fixed with a new shared `applyCachedPresetFields()` helper that applies the *complete* set of season-customizable fields (matching `saveCurrentSettings()`'s own `presetFields` list, the same set the backend's season_options diffing already tracks) instead of the narrow hand-picked subset, used consistently in both functions.
- **The "Rendered Posters" strip could show a stale thumbnail indefinitely.** `renderAllSelectedSeasons()`'s "already rendered, skip" check only tested whether *any* preview existed for a season key, not whether it matched the *current* poster/logo/options — so once a season had been rendered once, later settings changes for it never showed up in the strip until you manually clicked into that season. Fixed to check against the actual settings-aware cache key instead.
- **Adding or removing a Plex library in Settings silently didn't save.** `localLibraries`/`localTvShowLibraries` (`LibrariesTab.vue`) are writable `computed()`s whose getter returns freshly-spread copies of the props on every read — `v-model="lib.id"` on the Library ID dropdown (and the Display Name input) mutated a throwaway clone that was discarded on the next re-render, never reaching the parent's state or the save payload. The `autoGenerateEnabled`/`autoGeneratePresetId` fields in the same component already had an explicit `@change="updateLibraries"` workaround for this exact gotcha (force-reassigns the array to trigger the computed setter) — the two fields that actually matter for adding a library just never got it. Added the same trigger to both.
- **The TV "Flat" save layout put every show in its own subfolder instead of being genuinely flat.** `OutputTab.vue`'s "Flat" and "Asset folders (Kometa)" presets used the *identical* TV template (`{title} ({year})/{filename}.jpg`), by design — the code comment even said "Kometa has no flat season-poster naming, so Flat and Asset folders necessarily produce the same TV layout." Renamed "Flat (Kometa)" to "Flat" (it was never actually a Kometa convention) and gave it a real flat template (`{title} ({year}) {filename}.jpg`, space instead of `/` before `{filename}`) producing `Show Name (Year) poster.jpg` / `Show Name (Year) SeasonNN.jpg` with no subfolder. "Asset folders (Kometa)" is unchanged.
- **Season posters could save with the season's own display label (e.g. "Season 1") instead of the show's name, in both save modes.** `TvShowEditorPane.vue`'s `doSave()` and `doSend()` both built a temporary movie object for each season using `season.title` (a UI display label) as the `title` sent to the backend — `doSave()` only for non-series entries, `doSend()` unconditionally. Since the season itself is already conveyed separately via `seasonIndex`, and the save-path template's `{title}` substitution has no other source, this meant the "folder"/filename portion of Flat and Asset-folder templates showed the season's own label instead of the real show name. Fixed to always use `props.movie.title` (the real show name) in both functions.

### New Features
- **Removing a library actually works now, with confirmation and cache cleanup.** New `DELETE /api/library/{library_id}` (`backend/api/movies.py`) purges `movie_cache`/`tv_cache`/`collection_cache` rows for that library, deletes the on-disk poster/logo cache files for every item that was cached there, and clears pending retry-queue entries (new `db.clear_retry_queue_for_library()`). Deliberately leaves `poster_history` and on-disk saved output files untouched — History stays as a record of past activity, and output files are the user's actual exported posters, a different and more destructive thing to delete than "cache". The Library ID dropdown itself is still locked once saved (unchanged) — only the Remove button's `disabled` restriction was lifted. Clicking it shows a `window.confirm()` (matching this app's existing confirmation style elsewhere in Settings) explaining what will happen; the actual purge is deferred until the page's Save button succeeds, so a removal isn't "final" until saved, consistent with every other change on this page.
- **Adding a library now auto-scans it on save.** `saveSettings()` (`SettingsView.vue`) captures which library IDs are newly-added (present now, weren't in the last-saved set) before saving, and after a successful save, sequentially scans each one via the existing `scanLibrary()` — the same call an individual library's Scan button already makes — instead of leaving a freshly-added library empty until the next scheduled scan or a manual click.
- **Settings' "unsaved changes" highlight is now per-section, not one shared flag.** The single `sectionsWithChanges.connections` flag (Plex URL/token *and* both library lists all bundled together) is now three independent flags — `plexConnection`, `movieLibraries`, `tvLibraries` — computed separately in `checkForChanges()` and passed as separate props, so each section only highlights when its own data actually changed instead of all three highlighting together for any one of them changing.

## v1.6.68 (2026-08-27)
### Bug Fixes
- **Logo thumbnail tiles could show up blank in the logo picker, in all three places it appears (`EditorPane.vue`, `TvShowEditorPane.vue`, `LogoEditorModal.vue`).** Every logo `<img>` rendered `l.thumb || l.url` with no error handling. `tmdb_client.py`'s `_build_image_entry()` sets `thumb` to a resized `w300` PNG and `url` to the `original` file — for SVG-sourced or newly-added logos, the resized variant can 404 (a known TMDb CDN propagation quirk) even though the original loads fine, and with no fallback the tile just stayed permanently blank. Flagged as a secondary, lower-confidence note in the same bug report as the v1.6.67 fix below ("not sure if related") — traced separately through `tmdb_client.py` and confirmed unrelated. Fixed by adding a shared `failedLogoThumbs` tracking ref + `@error` handler to all three files that falls back to the full-size `url` once a thumb fails to load. `EditorOverlay.vue` has the identical unfixed pattern but is dead code (not imported anywhere) and was deliberately left alone. See CLAUDE.md Quirk #29.
- **Logo tiles in the "🖼️ Logos" tab could also show up blank, for a completely different reason.** After applying the fix above, the user asked whether the bug might actually be in the Logos tab (`LogosView.vue`) rather than the editor — a genuinely different feature (one cached clearlogo tile per library item, not a picker of candidates). It was: `batch.py`'s batch/webhook/auto-generate logo-upload path (`_process_single_movie()`/`_render_and_save_poster()`) cached the raw external TMDb/Fanart source URL in the DB's `logo_url` field instead of a locally-cached copy — unlike a fresh library scan or the standalone "Send Logo to Plex" button, both of which correctly save the uploaded bytes locally and serve them via `/api/logo/{rating_key}`. Since batch/webhook/auto-generate is the primary way most users' logos get sent, this was the more consequential of the two bugs. Fixed by caching the just-uploaded bytes locally (no extra fetch — they're already in hand from the upload) instead of the external URL, via a new `logo_url_for_cache` variable. Deliberately does not re-fetch from Plex to get this URL, matching an existing comment in `plexsend.py` explaining why that would be unsafe ("Plex may not have processed the upload yet, so re-fetching would return the old logo"). See CLAUDE.md Quirk #30.
- **A fourth `<img>` with the identical no-fallback gap, in the same modal as the first fix above.** `LogoEditorModal.vue`'s "Current Logo" preview at the top of the modal (distinct from the "Select Logo" candidate grid below it, which the first fix already covers) also rendered `item.logo_url` with no `@error` handler. Caught after the user pointed out that clicking a Logos-tab tile opens this modal to change the logo — prompting a check of every `<img>` in the modal, not just the one already found. Fixed with a `currentLogoFailed` ref that swaps to the existing "No logo cached yet" placeholder on failure, matching `LogosView.vue`'s own grid.

## v1.6.67 (2026-08-27)
### Bug Fixes
- **"No Logo" mode was ignored when using Save to Disk for TV show posters (fixes #37).** `doSave()`'s per-season loop in `TvShowEditorPane.vue` is the one save/send path in this file that never switches the live editing context per season the way `doSend()` does via `restoreSettingsForKey()` — instead it hand-derives each season's logo URL as `cachedSettings?.selectedLogo || logoUrl.value`. When a season's Logo Mode was explicitly set to "No Logo" but the user hadn't separately picked a specific logo file (the normal case — there's no dedicated "no logo" value for `selectedLogo`, it's simply left unset), this fell through to `logoUrl.value`, the *live* computed logo for whatever season currently has editor focus, not the season actually being saved in that loop iteration — so a logo could get added back in despite "No Logo" being selected. Reported by an external user with a clean repro; movies are unaffected (no per-season loop exists there), and Send to Plex was never affected, since it always sent an empty logo URL for a no-logo season and so never exercised whether the backend would incorrectly honor a stale one. Fixed by checking `cachedSettings?.logoMode === 'none'` first and forcing `seasonLogoUrl = null` in that case, matching what the live `logoUrl` computed already does elsewhere in the file. See CLAUDE.md Quirk #13 for the general pattern this bug follows.

## v1.6.66 (2026-08-27)
### Performance
- **PNG encoding for Plex uploads (manual send and batch) now tries a fast pass before paying for a slow one.** `encode_poster_for_plex()` (`backend/api/save.py`) previously always encoded at `compress_level=9` (max effort) to keep grain/matte-heavy posters under Plex's ~10MB upload cap — measured taking up to ~5 seconds on its own in a real production trace, the single largest chunk of a ~9s "Send to Plex" click. Since PNG compression level is a pure lossless effort/size tradeoff (never a pixel/quality difference), it now tries `compress_level=6` first (same default the save-to-disk path already uses) and only escalates to `compress_level=9` if that fast attempt doesn't already fit under the size cap — which the overwhelming majority of posters do. The JPEG fallback (the one genuinely lossy step, used only as a last resort) is unchanged. Measured effect on a real send: encode dropped from ~5s to ~1s, cutting total send time from ~9.2s to ~4.85s.
- **Trimmed a redundant Plex round-trip after every send.** Both manual editors (`EditorPane.vue`/`TvShowEditorPane.vue`) were calling `fetchExistingPoster(true)` right after a send completed, forcing a second fresh Plex poster fetch on top of the one `/api/plex/send` already does internally as part of the send itself. Now reuses the already-fresh cache instead (`fetchExistingPoster()`, no force).
- **Plex upload/download calls were bypassing the app's own connection pool.** The poster and clearLogo upload calls in `backend/api/plexsend.py` and `backend/api/batch.py` used a bare `requests.post()`/`requests.get()` instead of the shared, pooled `plex_session` — meaning the single most expensive, most frequent Plex call (the actual poster upload) paid for a fresh TCP+TLS handshake every time instead of reusing an open connection. Switched every Plex-URL-targeted call in both files to `plex_session`.
- **Label removal no longer re-fetches metadata it just fetched moments earlier.** `plex_remove_label()` (`backend/config.py`) always did its own `/library/metadata/{rating_key}` fetch just to detect movie/show/season/episode type — even when the caller (manual send, or the movie-batch path, which is always type "movie" by construction) already knew or had just parsed that. Added an optional `content_type` parameter so those callers skip the redundant round-trip; every other caller keeps the original auto-detection behavior unchanged.
### Improvements
- **Backend logs across the send/batch/webhook/retry pipeline now show real movie/show titles and per-item timing instead of just a bare rating_key.** `preview.py`, `plexsend.py`, `batch.py` (both the movie and TV batch paths), `webhooks.py`, `scheduler.py`'s automatic retry job, and `history.py`'s manual "Retry Now" button all now resolve a display title (via a cheap local DB cache lookup — never an extra network call, same helper `get_title_for_rating_key()` already used for History's fallback titles) and log it alongside the rating_key, plus a `done in X.Xs` summary line per item/send. This was a direct, real debugging need — tracing a single item through interleaved concurrent batch log output was previously only possible by rating_key, which made it hard to follow multiple items rendering at once.
- **Plex server status indicator** (see v1.6.65) and this release's logging work together surfaced a stale doc: CLAUDE.md's FAQ claimed `concurrentRenders` caps at 4, but the actual UI slider (`PerformanceTab.vue`) goes up to 10 with no backend-enforced ceiling at all. Confirmed via real before/after batch logs that raising it from 2→~9 cut a 9-movie batch's total wall-clock time roughly in half (~27s → ~12s), at the cost of higher per-item latency from CPU/network contention — a good trade for total throughput. Doc corrected.

## v1.6.65 (2026-08-27)
### New Features
- **Plex status indicator in the top bar.** New `GET /api/plex-status` (`backend/api/movies.py`) pings Plex's cheap `/identity` endpoint (not the heavier `/library/sections` `test-plex-connection` uses) with a 5s timeout, polled every 30s by `TopNav.vue`. Shows a small colored dot + label (green/pulsing red/gray) with a tooltip, collapsing to just the dot on mobile — so a downed Plex server shows up immediately instead of surfacing as a string of confusing failures elsewhere in the app.
- **Fanart.tv API key now explicitly called out as needed for Collection logos**, in both Settings → General and the onboarding wizard's Fanart step — TMDb has no artwork endpoint for Collections at all (see CLAUDE.md Quirk #21), so without a Fanart key, Collection posters can't auto-find a logo.
- **A "major release" highlight-reel modal** for big version jumps. New `frontend/src/majorReleases.ts` holds curated big-picture highlights, separate from the granular per-version `releaseNotes.ts`; `UpdateAnnouncementModal.vue` shows this instead of a huge per-version bullet dump whenever a user's last-seen version predates a listed milestone (fresh installs skip it — onboarding already covers their intro). First entry covers the `webui-overhaul-dev` → `main` merge.
### Performance
- **Plex uploads (poster + clearLogo) were opening a brand-new connection for every single request** instead of reusing the app's existing pooled `requests.Session` (`plex_session`, already used elsewhere in the codebase) — meaning every manual send and batch item paid for a fresh TCP+TLS handshake to the Plex server on top of the actual upload. Fixed in `backend/api/plexsend.py` and `backend/api/batch.py`.
- **Label removal re-fetched metadata it had often just fetched moments earlier.** `plex_remove_label()` (`backend/config.py`) always did its own `/library/metadata/{rating_key}` fetch to detect movie/show/season/episode type — even when the caller (manual send, or the movie-batch path, which is always type "movie" by construction) already knew or had just parsed this. Added an optional `content_type` parameter so those callers can skip the redundant round-trip; unaffected callers keep the existing auto-detection behavior unchanged.

## v1.6.64 (2026-08-24)
### Bug Fixes
- **The manual "Retry Now" button (History → Retry Queue) always re-uploaded a poster to Plex, even when the render still didn't meet the template.** `POST /api/retry-queue/{rating_key}/retry-now` (`backend/api/history.py`) called `process_single_movie_poster()`/`process_single_tv_show_poster()` without passing `send_only_if_ideal=True` — both default that parameter to `False`, so a manual retry unconditionally uploaded whatever it rendered (missing logo, poster/logo fallback used, etc.), stripping labels and recording a "sent to Plex" history entry regardless of whether ideal template conditions were actually met. The automatic background retry job (`scheduler.py`'s `_run_poster_retry()`) already passed this flag correctly since v1.6.09 — this manual, one-off retry path was simply never updated to match. Fixed by adding `send_only_if_ideal=True` to both calls in `api_retry_now()`. A manual retry now behaves identically to the automatic one: it re-renders and checks whether the template is actually met, and only uploads if so — otherwise it just records the attempt and leaves the item pending in the queue.

## v1.6.63 (2026-08-24)
### Bug Fixes
- **Cycling through library pages could rate-limit poster loading, leaving posters stuck failing to load.** Per-item endpoints (`/api/movie/{id}/poster`, `/api/tv-show/{id}/poster`, `/api/logo/{id}`) had no entry in the rate limiter's `endpoint_limits` (`backend/middleware/rate_limit.py`), so they fell through to the low `default_limit` (300 requests/60s) meant for unlisted, mostly-expensive endpoints. Each visible grid card fires two poster requests (`?meta=1` + `?raw=1`), and "Poster Density" (Settings → General) allows up to 100 items per page — a single max-density page already uses roughly two-thirds of that 300 budget, so flipping through more than one page inside a minute tripped the limit and every subsequent poster 429'd. Added explicit, much higher limits for `/api/movie` (2000/60s), `/api/tv-show` (2000/60s), and `/api/logo` (1500/60s) — safe to raise generously since these mostly serve already-disk-cached files, not external API calls; `/api/movie` still isn't fully exempted, since it also covers `/api/movie/{id}/tmdb`, which does hit TMDb.

## v1.6.62 (2026-08-24)
### Performance
- **Live preview and rendering could take anywhere from ~300ms to over 10 seconds for what looked like identical requests — root-caused to two compounding issues, neither about the render itself.** (1) Every `/api/preview` call re-fetched movie/show details, images, and Fanart logos from TMDb/Fanart.tv from scratch, even when nothing but a slider value had changed since the last request for the same item — Fanart.tv's own latency alone was observed spiking to 4+ seconds per call in production logs. (2) That redundant call volume was enough to trip TMDb's own client-side rate limiter (`_apply_rate_limit()`, default 40 requests/10s), which sleeps *synchronously* inside the request when the window fills — so a burst of slider changes during active editing could turn into several seconds of blocked rendering, compounding with the first issue. Added a short-lived (5 minute) in-memory response cache to `tmdb_client.py`'s `_tmdb_get()` and `fanart_client.py`'s `_fanart_get()` — the two low-level functions all TMDb/Fanart lookups funnel through — so repeated requests for the same item reuse the already-fetched data instead of hitting the network (or the rate limiter) again. A "no artwork found" (404) result is cached too, since that's one of the most common Fanart responses and was being re-fetched just as wastefully as a hit; genuine transient failures (timeouts, connection errors) are deliberately never cached, so those still get a real retry. This is purely an I/O-timing change — no rendered pixel, encoding, or quality setting is touched (see CLAUDE.md Quirk #17's hard boundary on this).

## v1.6.61 (2026-08-24)
### Bug Fixes
- **Fixed the movie/collection manual editor (`EditorPane.vue`) showing a stale preview render** in two related ways: (1) switching to a different movie/collection while a preview was still rendering could let that slower, now-stale response land after the switch and overwrite the new item's preview with the previous item's poster; (2) rapidly changing slider values could fire several overlapping preview requests, and an older, slower response landing after a newer one would visually "jump" the preview back to an earlier slider state. `doPreview()` now captures the target item's identity and a monotonically-increasing request sequence number before each render, and only applies a response if both are still current when it resolves — matching the identical protection `TvShowEditorPane.vue` already had for switching seasons (see CLAUDE.md Quirk #13, fixed v1.6.31), which was never applied to the movie/collection editor. The TV editor's existing season-identity guard also got the same request-sequence check added, since it only protected against switching seasons, not against two overlapping renders *for the same season* resolving out of order (the identical rapid-slider-jumping symptom, just not yet reported for TV specifically).

## v1.6.60 (2026-08-24)
### Bug Fixes
- **Fixed Radarr/Sonarr/Tautulli webhooks matching the wrong Plex item when one TMDb/TVDb ID is a numeric prefix of another.** `find_plex_movie_by_tmdb_id()`/`find_plex_show_by_tvdb_id()` (`backend/api/webhooks.py`) matched Plex's GUID with `f"tmdb://{tmdb_id}" in guid_id` — a substring check, not an exact match. Since `"tmdb://58"` is a literal string prefix of `"tmdb://5825"`, a Radarr webhook for TMDb ID 58 ("Pirates of the Caribbean: Dead Man's Chest") matched and needlessly reprocessed a completely unrelated movie whose real TMDb ID was 5825 ("Christmas Vacation") — stripping its labels and re-sending it to Plex — while the actual target movie was never touched, since the loop returns on first match and stops searching. (The wrongly-matched movie's own poster/logo artwork came out correct, since the render pipeline re-resolves TMDb data from the matched rating_key rather than trusting the webhook's original ID — the real damage is the pointless reprocessing and the intended movie being silently skipped.) Root-caused directly from a user's production log showing the payload's TMDb ID (58) and the subsequently-fetched TMDb ID (5825) disagreeing. Fixed both functions to require an exact GUID match (`guid_id == f"tmdb://{tmdb_id}"` / `f"tvdb://{tvdb_id}"`). Any Plex library where one TMDb or TVDb ID happens to be a numeric prefix of another was exposed to this on every matching webhook call.

## v1.6.59 (2026-08-23)
### Bug Fixes
- **Kometa Creator gave no confirmation when a preset was saved.** `saveCurrentPreset()`/`saveAsNewPreset()` (`KometaCreatorPane.vue`) called `presetService.savePreset()`/`savePresetAs()` but never checked the result or showed a toast, unlike the matching functions in the movie/TV editors. Added the same `success('Preset saved!')` / `notifyError(...)` pattern already used there.
- **Kometa Creator presets didn't save the selected logo at all** — reselecting or reloading a preset never restored its logo, since `optionsPayload` (what actually gets written to a preset's `options_json`) never included the logo URL in the first place; `applyPresetOptions()` had nothing to read it back from either. Unlike the movie/TV editors, where a preset is a reusable style applied across many different items (so the item-specific logo is deliberately *not* saved into the preset), a Kometa preset is normally built for one specific collection — its logo is part of that poster's design. New `kometa_logo_url` option key (same explicit-`''`-on-clear pattern already used for `kometa_texture_url`, so clearing the logo and re-saving actually clears it in a preset too, rather than silently keeping the old value via the backend's options merge).

## v1.6.58 (2026-08-23)
### New Features
- **`{folder}` save-path variable now works for TV shows**, not just movies — resolves to the real on-disk show folder name (e.g. from `/data/tv/Fallout (2024)/Season 01/ep.mkv`, resolves to `Fallout (2024)`), independent of Plex's display-language title. Show-level only, not per-season (a season's episodes always live under the same one show folder, so resolving it once per show — not once per season — avoids redundant Plex lookups for an identical value). New `get_show_folder_name()`/`extract_show_folder_name_from_episode_metadata()` in `backend/config.py`, handling both `Show/Season NN/episode.ext` and flat `Show/episode.ext` layouts, unified behind a new `get_media_folder_name(rating_key, is_tv)` entry point that's byte-identical to the existing movie behavior when `is_tv=False`. Wired into `save.py`, all five `SaveContext` sites in `plexsend.py`, and (as a follow-up fix beyond the original PR's scope) `batch.py`'s shared movie/TV/season renderer, so batch and webhook-triggered TV renders get it too, not just manual Save/Send. Contributed by romquenin (PR #36) — thank you!
### Bug Fixes
- **Fixed TV series-level saves including a stray "(Series)" in the `{title}` variable.** `TvShowEditorPane.vue` builds the series tab's display object with `` `${title} (Series)` `` for the season list UI, but `doSave()` was reusing that decorated title directly when saving — producing filenames like `Show Name (Series).jpg` instead of `Show Name.jpg`. Fixed to use the real show title for the actual save request, keeping the "(Series)" suffix only where it's meant to be (the tab label). Contributed by romquenin (PR #36) — thank you!

## v1.6.57 (2026-08-21)
### Bug Fixes
- **Retry queue items whose Plex item had been deleted/reorganized retried forever**, generating a fresh "failed" History entry every retry cycle indefinitely (worse when `retryMaxAttempts` is 0/unlimited, since the built-in abandon-after-N-attempts logic never kicked in). Root-caused via a live production log: the failure was `get_movie_tmdb_id()` returning `None` after Plex genuinely 404'd on `/library/metadata/{rating_key}` — confirmed directly against the reporting user's own server that both stuck rating keys return a real `404 Not Found` from Plex (not a network/auth issue; `/identity` on the same server responds normally). New `_plex_item_exists()` (`backend/scheduler.py`) does a definitive existence check — `True`/`False` on a clear answer, `None` on any network hiccup so a transient failure is never mistaken for a deletion — and `_run_poster_retry()`'s exception handler now calls it after any retry error, immediately abandoning the queue entry (`db.resolve_retry_queue_item(rating_key, "abandoned")`) when Plex confirms the item is gone, instead of waiting on `retryMaxAttempts` (which may never trigger).
- **Failed History entries for early-failing items (e.g. "No TMDb ID found") showed an opaque `(rating key 12345)` instead of the actual title**, since `title_hint` only ever advanced past the raw rating key after a successful TMDb lookup — exactly the case that doesn't happen when the failure *is* the TMDb/Plex lookup itself. `_process_single_movie`/`_process_single_tv_show` (`backend/api/batch.py`) now fall back to the already-existing `db.get_title_for_rating_key()` (reads the last scan's cached Plex title from `movie_cache`/`tv_cache`, independent of any TMDb match) before falling back to the bare rating key placeholder.

## v1.6.56 (2026-08-21)
### New Features
- **Kometa Creator now has full logo parity with the Simposter Creator.** Added a "Current Plex Logo" panel (same `/api/logo/{rating_key}` endpoint the movie/TV editors use — reads a collection's clearLogo via Plex's generic `/library/metadata/{id}` JSON metadata, which works identically for a collection's rating key), a "Send logo" toggle, and a standalone "Send Logo" button (`/api/plex/send-logo`, no `is_collection` handling needed — verified empirically that Plex's `/library/metadata/{id}/clearLogos` upload path already works for a collection rating key the same as a movie's). Also fixed `doSend()` silently hardcoding the send-logo flag to `false`, meaning the combined "Send to Plex" action could never send a logo even with the toggle on.
### Bug Fixes
- **The Collections "Choose your creator" popup could land off-screen, requiring a scroll to find it**, if you'd scrolled down a sufficiently long collections list before clicking one. Root cause: the popup's `.view` ancestor has the shared `.glass` class, whose `backdrop-filter` creates a new CSS containing block for `position: fixed` descendants — so the popup's "fixed, centered" positioning was actually centering itself relative to `.view`'s entire (page-length) box, not the true viewport. Fixed by wrapping the popup in `<Teleport to="body">`, escaping the containing-block issue entirely. The same `.modal-backdrop`-inside-a-`.glass`-container pattern exists in several other views' modals in this app — not touched here, but worth knowing if the same symptom shows up elsewhere.
- **API rate-limiting returned a generic `500 Internal Server Error` instead of the intended `429 Too Many Requests`** when a client exceeded its limit. `RateLimitMiddleware.dispatch()` (`backend/middleware/rate_limit.py`) `raise`d an `HTTPException` on the over-limit path, but that code runs inside Starlette's `BaseHTTPMiddleware`, which executes `dispatch()` in its own `anyio` task group *outside* FastAPI's normal exception-handling layer — a raised `HTTPException` there never reaches the handler that converts it into a proper response, it just becomes an unhandled exception, and Starlette reports a generic 500. This wasn't specific to any one endpoint — any endpoint hitting its configured rate limit anywhere in the app would have hit this; caught via a real production log showing it for `/api/logo`. Fixed by `return`-ing a `JSONResponse(429, ...)` directly instead of raising, preserving the same status code, body, and `Retry-After` header the client should have gotten all along.

## v1.6.55 (2026-08-21)
### New Features
- **Collections gained two dedicated poster creators**, replacing what was previously an accidental fallback (selecting a collection opened the plain movie editor because `App.vue` ignored the emitted media type, not by design). Choosing a collection now shows a creator picker:
  - **Simposter Creator** — the existing manual editor, now genuinely collection-aware: pulls real poster/backdrop candidates from TMDb's `/collection/{id}/images` endpoint (resolved via a one-time title search cached in `collection_cache.tmdb_collection_id`, since Plex collections carry no TMDb ID of their own), and sources a logo two ways (see below).
  - **Kometa Creator** — a new, independent template (`backend/templates/kometa.py`, registered as `"kometa"`) modeled on bullmoose00's `create_poster.ps1` / Kometa-Team's `Defaults-Image-Creation` conventions: flat color or a background texture (referenced live from Kometa-Team's GitHub repo, not vendored), a 5-style gradient-fade dropdown, a centered logo (upload, Kometa's categorized logo library — also live-referenced — or a Fanart franchise logo), text, and a border. Deliberately **not** a wrapper around `uniformlogo` — its own small option-key surface (`kometa_base_color`, `kometa_white_wash`, `kometa_logo_width`, `kometa_logo_offset_y`, `kometa_texture_url`, `kometa_center_fade_strength`, plus the generic text/border/matte/fade/vignette/grain options already shared with `uniformlogo`), so a Kometa preset's stored JSON stays small and self-describing instead of silently carrying ~45 unrelated uniformlogo fields. Fonts referenced by the Kometa repo's own defaults are fetched-and-cached-on-first-use (`config/fonts_cache/`, gitignored) since PIL needs a real file on disk, not a URL.
- **Collection logos, without any manual upload needed in the common case**: TMDb's collection API has posters/backdrops but no logos at all — however, Fanart.tv's contributor community tags franchise-wide art (logo, clearart, background, banner, poster, thumb) under the **TMDb collection ID itself**, retrievable through the same `/v3/movies/{id}` endpoint used for individual films (Fanart's API doesn't care what kind of TMDb ID it's given). Verified live against the LOTR collection (TMDb id 119): 12 `hdmovielogo` + 3 `hdmovieclearart` entries, none belonging to any single film. New `GET /api/tmdb/collection/{collection_id}/fanart-logos` calls the *already-existing* `get_logos_for_movie()` unmodified — no new Fanart client code needed. Both creators load these automatically; if a collection has none (studio/curated collections with no representative single logo), a fallback lets you import a logo from any individual movie in the collection instead (new `GET /api/collection/{rating_key}/movies`, listing members via Plex's `/library/metadata/{id}/children`, same pattern already used for TV seasons).
- **Collections gained their own Save Location** (Settings → Output → `collectionSaveLocation`), Send-to-Plex support (`/library/collections/{id}/posters` instead of `/library/metadata/`, via a new `is_collection` flag threaded through `PreviewRequest`/`PlexSendRequest`/`SaveContext`), a "Refresh Cache" button, and a working per-card refresh button (previously never wired to an event handler at all — clicking it silently did nothing).
### Bug Fixes
- **Collection cache could accumulate duplicate/zombie entries with a `NULL` rating_key.** `bulk_refresh_collection_cache()`'s orphan-cleanup query used a plain `WHERE rating_key NOT IN (...)`, and SQL's three-valued logic means `NULL NOT IN (...)` is neither true nor false — so a previously-corrupted `NULL` row could never be matched and deleted by that query, regardless of how many times a good row was re-inserted alongside it. Fixed the query (`WHERE rating_key IS NULL OR rating_key NOT IN (...)`) in both the SELECT and DELETE, and added a defensive insert-time filter dropping any collection with no `rating_key` before it reaches the DB.
- **Some collections resolved to the wrong TMDb collection** — e.g. a documentary ("The Making of The Lord of the Rings Collection") instead of the real trilogy. TMDb's collection search ranking isn't franchise-priority, and every real match's title always has "Collection" appended by TMDb's own naming convention, so a naive exact-match-or-first-result approach failed. New `_best_collection_match()` (`backend/api/movies.py`) normalizes away the "Collection" suffix and prefers the shortest starts-with/contains match.

See CLAUDE.md Quirk #21 for the full Collections architecture writeup, including why the Kometa template is fully independent rather than a uniformlogo variant, and the Fanart franchise-logo mechanism.

## v1.6.54 (2026-08-20)
### Bug Fixes
- **Onboarding wizard's TMDb/TVDB "Test" buttons failed with a generic error instead of validating the key.** `testTmdb()`/`testTvdb()` in `OnboardingModal.vue` were still sending GET requests with the key in the query string, left over from before the v1.6.10 security pass made `/api/test-tmdb` and `/api/test-tvdb` POST-only with the key in the request body. `testFanart()` in the same file was already correct; its two siblings were missed. Settings page key tests were unaffected (already used the correct pattern).

## v1.6.53 (2026-08-19)
### Improvements
- **Logo drop shadow's Size/Blur slider max raised from 150px to 250px.** The backend (`add_drop_shadow()`) never had an upper bound on this value — the 150 cap was frontend-only — so this is a pure UI change, no backend clamp to touch.
### New Features
- **New Custom Text template variable: `{season number}`** — resolves to just the season's number (e.g. `3`), separate from the existing `{season}` variable which always resolves to the full English phrase (`Season 3`, `Specials`). Lets users write season text in other languages or formats — e.g. `Temporada {season number}`, `S{season number}`, or a bare `{season number}` with no "Season" word at all. Empty for series-level posters, same as `{season}`. Wired through every place `season_text` already flows (live preview, batch/webhook renders, background season pre-rendering) — see CLAUDE.md Quirk #13 for why this file has so many separate call sites that all needed the same treatment.

## v1.6.52 (2026-08-19)
### Improvements
- **Moved the logo Drop Shadow controls from the Bounding Box section into the Logo section** (both editors) — the shadow only ever applies to the logo (never Custom Text, which also uses the Bounding Box section for its optional fit-to-box mode), so it belongs with the other logo controls rather than the shared geometry section. Still gated to Uniform Logo templates only; no functional change, UI placement only.

## v1.6.51 (2026-08-19)
### Bug Fixes
- **Movie editor never saved overlay config selections into presets.** `TvShowEditorPane.vue`'s `saveCurrentPreset()`/`saveAsNewPreset()` already included `overlay_config_ids`/`overlay_config_ids_below` when writing a preset, but `EditorPane.vue`'s (movie) equivalent two functions never did — enabling an overlay config and saving a preset from the movie editor silently didn't persist that selection at all, so reloading the preset (or triggering a batch/webhook render from it) never applied the overlay. Fixed by adding the same two fields to both functions, matching the pattern already used everywhere else in both files.
### New Features
- **Deleting an overlay config now warns which presets use it, by name**, instead of a generic "this will unlink it from any presets" message regardless of actual usage. New `GET /api/overlay-configs/{id}/usage` endpoint (`db.get_presets_using_overlay_config()`) checks presets' live `overlay_config_ids`/`overlay_config_ids_below` selections (plus the legacy singular `presets.overlay_config_id` column for older data) and lists the actual preset names in the confirmation dialog. `delete_overlay_config()` was also fixed to actually strip the deleted id out of every preset's saved `overlay_config_ids`/`overlay_config_ids_below` arrays — previously it only nulled a legacy column with no live write path, leaving deleted ids to linger silently in every preset that had used them (harmless at render time — a missing config is already skipped with a warning — but confusing stale state with no way for a user to know).

## v1.6.50 (2026-08-19)
### New Features
- **Full Cover overlay image type.** A new `full_cover_image` overlay element (Overlay Manager) stretches an uploaded asset to fill the entire poster canvas — no position/scale/anchor controls, unlike the existing Custom Image type — for pre-made gradient/vignette PNGs that don't need Kometa or other external processing to apply.
- **"Place below logo & text" per overlay config.** Each overlay config selected in the manual editor's "Overlay & Border" section can now be individually flagged to render *below* the logo and custom text instead of above (the previous, still-default behavior). Implemented as a two-bucket split in the render pipeline — below-flagged overlays render right after the base poster (matte/fade/vignette/grain), everything else renders in its original position (last, after logo/text/border) — rather than three independently-orderable stages. Mirrored in both the live render path (`uniformlogo.py`) and the cached-overlay batch-render path (`rendering.py`), which reimplement logo/text compositing independently and have to be kept in sync by hand.
- **Logo drop shadow.** A Photoshop-style drop shadow (Color/Opacity/Angle/Distance/Size) for the rendered logo itself, in the Bounding Box section of both editors. New `backend/drop_shadow.py` blurs and offsets the logo's own alpha silhouette behind the sharp logo. No "Spread" control — found to cause multi-second/timeout-length renders on poster-sized images with no fast PIL alternative.
- These three features originated from an external contributor's PR (#35) — reimplemented against the current codebase (the PR was based on a commit from months earlier and wasn't mergeable as-is) with one deliberate design change from the original: the "place below" flag is relative to the logo *and* text as one group, not the logo alone, so text's position in the pipeline can't end up ignoring the flag the way it did in the original PR.

## v1.6.49 (2026-08-18)
### Improvements
- **Manual editor decluttering pass** (movie and TV editors), following up on user feedback that the editor felt "overwhelming":
  - **Renamed the Logo "Preference" dropdown to "Logo Style"** — it sat right below "Logo Mode" (whose options include "Color Match Poster"), and "Preference"/"Colored Logos" echoed that wording for an unrelated setting (which logo variant to preview vs. an automated recolor). "Manual Selection" is now "Preview Logo (Manual Selection)". An earlier draft of this change also added a hint claiming Logo Mode's recolor options "don't affect this preview" — that turned out to be incorrect (choosing Color Match Poster does recolor the logo actually shown/sent), so that hint and the "Recolor for Batch/Webhook" heading text were reverted; only the "Preference" → "Logo Style" rename shipped.
  - **Preset section now starts collapsed** by default (Poster and Logo stay open, since they're used almost every session) — cuts the default-visible control count on a fresh session. Existing users' own open/closed state (saved to localStorage) is unaffected.
  - **Poster section's asset-selection controls are now sub-grouped** ("Source", "Upload & Selection") to match the existing slider sub-groups (Position/Top Fade/Bottom Fade/Effects), instead of sitting flat above them.
  - **Fixed a real TV editor bug**: clicking a season row you were already viewing silently removed it from the render batch instead of doing nothing — a previously-reported, unfixed issue. Re-clicking the focused season is now a no-op; deselecting a focused season requires its checkbox, which already did the right thing. The season-selection function was renamed `toggleSeasonSelection` → `focusSeason` to match its narrower, clearer responsibility. A dashed/dimmed style was added for the one remaining "focused but deselected" state (only reachable via the checkbox now).
  - TV editor: "None" (season selection) renamed to "Series Only" — it never actually cleared the selection to zero, it reset to the series poster; the season-navigation arrows' tooltips now say "Previous/Next selected season" since they only cycle the selected subset, not every season in the list; TVDB source checkboxes get a tooltip clarifying they're TV-specific.
  - **"Rendered Posters" strip is no longer clickable.** Its "active" highlight didn't reliably track which season/series was actually focused in the left panel (screenshotted by the user — the strip highlighted "Season 2" while the banner and preview showed "Series"), so clicking a thumbnail could jump to a different poster than expected. Rather than chase that sync bug, the strip is now a read-only "what's been rendered this session" reference — removed the click handler, the now-dead `switchToRenderedPreview`/`cycleRenderedPreviews`/`onPreviewWheel` functions, the hover/pointer-cursor affordance, and the stale "Click to load • Scroll to cycle" hint text (the scroll-to-cycle half was already dead code, never actually wired to a wheel event).
- **Deliberately out of scope this pass**: `posterZoom` (has no UI control despite being used by the render pipeline) and `overlayFile`/`overlayOpacity`/`overlayMode` (confirmed dead — only appear in preset defaults, never read by the render pipeline) are untouched. The user wants to build real UI for the overlay-image feature separately rather than adding a slider for zoom or removing the dead fields as part of a cleanup pass.

## v1.6.48 (2026-08-18)
### Bug Fixes
- **"Save As" preset names containing spaces (or other non-slug characters) saved successfully but then permanently 400'd on every subsequent preview/render.** `POST /api/presets/save` never validated `preset_id` before writing it to the database and using it in a filesystem path (`overlays/{template_id}/{preset_id}.png`) — but `/api/preview` and other render/save paths validate it against `^[a-zA-Z0-9_-]+$` (no spaces) via `validate_preset_id()`. A preset saved as e.g. `"top overlay"` would save without error, then fail every preview afterward with a 400 that had no server-side logging (the validator raises `HTTPException` directly, which the preview route's `except HTTPException: raise` re-throws silently) — making it look broken with no visible cause.
- Fixed at the source: `api_save_preset()` (`backend/api/presets.py`) now calls `validate_preset_id()` itself, so an invalid ID is rejected immediately with a clear error instead of silently succeeding and breaking later. The "Save As" input in both editors (`EditorPane.vue`, `TvShowEditorPane.vue`) now also slugifies the entered name client-side (spaces → hyphens, other invalid characters stripped) before submitting, with a toast telling the user if their input was changed — so a natural-language name like "Top Overlay" just becomes `Top-Overlay` instead of failing later with no explanation. `/api/presets/delete` deliberately keeps accepting any `preset_id` unvalidated, so a preset already saved with an invalid legacy ID can still be deleted through the UI.

## v1.6.47 (2026-08-18)
### New Features
- **Top Matte + Fade** — a mirrored, fully independent counterpart to the existing bottom matte/fade effect. New `top_matte_height_ratio`/`top_fade_height_ratio` options (same 0–0.5/0–1 ranges and clamps as their bottom counterparts) darken the top of the poster instead of, or in addition to, the bottom. Both are `0.0` by default, so no existing preset or saved poster changes appearance unless a user explicitly turns it on.
- Implemented in lockstep in both places the matte/fade math lives: `build_base_poster()` (`backend/templates/universal.py`, the live vectorized-numpy render path used by every actual render) and `generate_overlay()` (`backend/rendering.py`, the cached-overlay path baked on preset save for fast batch rendering). Both combine their bottom and top alpha contributions via `max()` per row rather than addition, so a poster with both sliders cranked high never exceeds full black in the overlap region and the two sliders behave independently of each other's value.
- Manual editor: the "Poster" section's previously-flat "Adjustments" group (Poster Shift Y, Matte Height, Fade Height, Vignette, Grain, all undifferentiated) is now split into four labeled sub-groups — Position, Top Fade, Bottom Fade, Effects — using the same `sub-section-title` pattern already used in the Logo section. The existing bottom sliders are relabeled "Bottom Matte Height %"/"Bottom Fade Height %" for clarity now that a top counterpart exists. Applied to both `EditorPane.vue` (movies) and `TvShowEditorPane.vue` (TV shows); the two new fields are also wired into the TV editor's per-season field-modification-tracking system (`markFieldModified`/`presetFields`) so a season's top-matte/fade value correctly falls back to the preset's saved value when untouched, rather than freezing at whatever was last on screen (the same mechanism documented in CLAUDE.md's TV editor season-state notes).

## v1.6.46 (2026-08-18)
### Bug Fixes
- **`{folder}` never resolved on any "Send to Plex" path — always fell back to the plain, possibly Plex-localized, title with no year.** Reported by an external contributor (PR #28/#29) with two clean repro cases: a same-title movie losing its year ("Toy Story 5" instead of "Toy Story 5 (2026)"), and a French-localized title resolving to the Plex display title ("L'impasse") instead of the real on-disk folder name ("Carlito's Way (1993)"). Root cause: `backend/api/save.py` (manual Save to Disk) and `backend/api/batch.py` (batch/webhook save *and* send) both correctly resolve the real on-disk folder name via `get_movie_folder_name()` before building a `SaveContext`, but `backend/api/plexsend.py` (manual Send to Plex, and the resend/preview endpoints that need to find a file saved that way later) had six separate `SaveContext` constructions that never called it at all — not gated behind a setting, just entirely missing.
- Fixed by resolving `folder_name` in all six, matching `batch.py`'s existing gating exactly (movies only; only when "save to asset folder on send" is enabled, since that's the only thing that reads it — the setting is off by default, so this doesn't add a Plex round-trip to a plain Plex send for most users). The one bulk-lookup site (`/api/render-cache/cached-keys`, which checks every cached movie for a resendable file) additionally only pays for the per-movie Plex fetch when the user's actual save template contains `{folder}` at all, checked once up front — otherwise a large library would mean one live Plex call per movie on every page load for no reason.
- Verified directly against both of the reporter's repro cases: `{folder}` now resolves to `Toy Story 5 (2026)` and `Carlito's Way (1993)` respectively, matching what Save to Disk already produced.

## v1.6.45 (2026-08-17)
### New Features
- **Local Assets: bulk delete.** The multi-select checkboxes (previously limited to resendable posters, for bulk-resend) now work on any asset, and a "Delete N" button sits next to "Resend N to Plex" in the selection bar. New `POST /api/local-assets/delete-bulk` endpoint, sharing the same per-file delete + empty-folder-cleanup logic as the existing single-file `DELETE` endpoint (extracted into `_delete_local_asset_file()`).

### Performance
- **Two render-pipeline speedups, both purely about I/O timing — no change to rendered pixels, encoding, or quality settings:**
  - `render_with_overlay_cache()` (the batch/webhook render path when the overlay cache is enabled) had its own bespoke image downloader instead of reusing the shared `_download_image()` helper — meaning it got none of that helper's LRU byte cache, retry/backoff on slow connections, SSRF validation, or SVG logo support. Switched it over: same decode, same bytes, but repeated renders of the same poster/logo now skip the network entirely after the first fetch, and SVG logos (previously a latent crash in this specific path) now work correctly too.
  - `render_poster_image()` (the path live preview always uses) downloaded the poster and logo **sequentially** instead of in parallel, unlike the batch path which already fetched both at once. Parallelized it the same way — measured 4.4x faster on a cold cache (no visible poster/logo yet fetched this session), which is exactly the "opening the editor for a new movie" moment most likely to feel slow. Once both are cached from the first fetch, this made no difference either way.

## v1.6.44 (2026-08-13)
### Security
- **Follow-up dependency audit**, triggered by GitHub Dependabot alerts after enabling dependency graph/security scanning on the repo. Applied what actually had a fix available:
  - Backend: `requests` 2.32.5 → 2.34.2.
  - Frontend: `npm audit fix` (no `--force`) resolved `js-yaml` (quadratic CPU consumption in `!!omap` resolution) and `nanoid` (non-terminating loop with negative/zero size) — both down to 0 vulnerabilities per `npm audit`.
- **Not fixed, no action available yet**: `pillow` (12.3.0), `cairosvg` (2.9.0), and `python-multipart` (0.0.32) are already pinned at the newest version published on PyPI for each — the GitHub alert doesn't have a fixed version to move to yet. Nothing to do but wait for upstream.
- **Still deliberately deferred**: the `starlette` CVEs (pulled in transitively via FastAPI) still have no fix within FastAPI 0.122.0's allowed range — same root cause documented in v1.6.23, unchanged. Fixing requires bumping FastAPI to 0.141.1+, a large jump that needs its own dedicated testing pass.
- **Discrepancy worth noting**: GitHub's alert list also flagged `shell-quote`, `postcss`, `brace-expansion`, `vite`, `flatted`, `minimatch`, and `rollup` in `frontend/package-lock.json` — a fresh `npm ci` + `npm audit` against the exact committed lockfile shows none of these as vulnerable at their current pinned versions. GitHub's Advisory Database and npm's own audit registry don't have full parity in coverage; this isn't a contradiction so much as two different databases disagreeing. All of these are frontend *build tooling* (not shipped in the built bundle users' browsers load), so real-world exposure is limited to the dev/CI environment even if the alerts turn out to be accurate — worth revisiting via the specific GHSA advisory IDs if they don't clear on their own after GitHub's next scan.

## v1.6.43 (2026-08-13)
### New Features
- **Added a `{folder}` save-path variable** (Settings → Output) that resolves to the real on-disk folder name Plex knows for a movie — parsed from Plex's own file path, not derived from the display-language title — for save-location templates that need to match folder names created by Radarr/Sonarr/Kometa rather than Plex's metadata title. Falls back to `{title}` for TV shows/seasons or whenever it can't be resolved. Thank you romquenin for the suggestion!

### Bug Fixes
- **Fixed the filename sanitizer stripping valid punctuation** (commas, apostrophes, ampersands, etc.) from saved poster filenames, causing them to drift from the real on-disk names Radarr/Sonarr/Kometa use — e.g. "Widow's Bay" was being saved as "Widows Bay". The sanitizer now only strips characters that are actually illegal in Windows/Linux filenames instead of whitelisting a narrow allowed set.

### Other
- Docker builds no longer need `.git` in the build context — the branch name is now passed in explicitly as a `GIT_BRANCH` build-arg instead of being detected via `git rev-parse` at build time (which required copying `.git` into the image and installing/removing `git`+`jq`). Local build scripts and the GHCR CI workflow were updated to pass it.

## v1.6.42 (2026-08-13)
### Improvements
- **Changing the preset in the TV show editor now refreshes every other selected season/series, not just the one you're currently viewing.** `watch(selectedPreset, ...)` previously only applied the new preset to the currently-focused poster — every other season/series kept its `settingsCache` entry (and rendered preview thumbnail) from whatever preset was selected before, so switching to one of them showed stale settings until something else happened to trigger a fresh render. It now clears all cached settings and rendered previews (except the one you're actively viewing, which the normal preview flow already handles) and triggers a background re-render of everything else, matching how "Select All Seasons" already works.

## v1.6.41 (2026-08-13)
### Bug Fixes
- **"Restrict Custom Text to this box" could silently ignore a season's saved preset value.** `TvShowEditorPane.vue` tracks which season-specific fields the user has explicitly customized (`userModifiedFields`) so an untouched field falls back to the preset's own saved value instead of whatever happens to be on screen — `textBboxEnabled` was never added to that tracking (or to its `presetFields` allowlist) when the bbox feature shipped, so it was always treated as "explicitly modified," meaning a season's local session cache permanently froze whatever bbox state was on screen the first time you viewed that season, silently overriding the preset's actual saved value on every subsequent visit or save. Also missing from the two (duplicated) `fieldsToRemove` lists used when background-rendering other selected seasons, which had the same effect for seasons you hadn't directly opened in the current session. Fixed by adding `textBboxEnabled` to all three lists, matching how `textOverlayEnabled`/`logoMode`/etc. already work.

## v1.6.40 (2026-08-13)
### Bug Fixes
- **Text could render outside the bounding box when top/bottom-aligned.** `_render_text_overlay()` (`backend/templates/universal.py`) measured each line's height/position using PIL's *tight* glyph bounding box, but drew the text using PIL's default anchor, which positions relative to the font's ascender line — a gap that varies with content (~18px for all-caps text, ~38px+ with descenders, at 100px Arial Bold). That gap barely showed with the old always-centered behavior (slack on both sides absorbed it), but v1.6.39's top/bottom alignment has zero slack on the aligned edge, so the text visibly overflowed past the box. Fixed by measuring and compensating for each line's actual top offset at draw time, so the real rendered pixels land where the box-fit math intends. Verified: bottom/top-aligned text (including a case with descenders) now stops exactly at the box edge instead of overflowing, and center alignment is now slightly more precisely centered too (same fix, just less visually obvious there since it was smaller before).

## v1.6.39 (2026-08-13)
### Bug Fixes
- **The Bounding Box section's Horizontal/Vertical Align buttons had no effect on Custom Text.** They were only ever consumed by the logo renderer (`backend/templates/uniformlogo.py`) — `_render_text_overlay()`'s bbox mode (`backend/templates/universal.py`) always centered the text block on the box's center point regardless of what those buttons were set to. Fixed by positioning the text block (using its actual measured size, which is often smaller than the box after the auto-shrink-to-fit font search) within the box the same way the logo already does, only when Horizontal/Vertical Align isn't left at "center" — `text_align` (left/center/right per-line justification) continues to work exactly as before within whatever width that leaves. Verified against all 9 alignment combinations and confirmed no change to existing center-aligned or non-bbox rendering.

## v1.6.38 (2026-08-13)
### Improvements
- **"Show bounding box" moved from the preview toolbar into the new Bounding Box section** (movie and TV editor), alongside "Restrict Custom Text to this box" and the box's geometry sliders — everything about the bounding box now lives in one place instead of being split between the preview toolbar and an accordion section.

## v1.6.37 (2026-08-13)
### Bug Fixes
- **TV show editor: settings (bounding box and everything else) didn't update when navigating between series/seasons with the ‹ › arrow buttons.** Every other way of switching focus (clicking a season in the list, clicking a thumbnail in the rendered-posters strip) flushes the outgoing target's edits and loads the incoming target's cached settings — `nextSeason()`/`prevSeason()` (the arrow buttons) did neither, just changing `currentSeasonIndex` directly. Fixed by having both call `saveCurrentSettings()` before switching, and adding `restoreSettingsForCurrent()` to the shared `watch(currentSeason, ...)` handler so any path that changes the current season — including these two — reliably loads the right settings, rather than requiring every switch function to remember to do it itself.

## v1.6.36 (2026-08-13)
### Improvements
- **"Bounding Box" is now its own accordion section** in the manual editor (movie and TV), between Custom Text and Overlay & Border, instead of living inside Logo. Direct follow-up to v1.6.35: that fix kept the box's Position & Size sliders visible regardless of Logo Mode, but they still lived under the Logo heading, which was a confusing home for something that's really shared geometry between Logo and Custom Text, not a logo-only setting. The section (Max Width/Height, Box X/Y%, alignment, plus the "Restrict Custom Text to this box" toggle — moved out of the Custom Text panel) only appears for Uniform Logo templates, since the box concept doesn't apply otherwise. `TextOverlayPanel.vue`'s `bboxEnabled` prop/emit was removed since the toggle no longer lives inside it.

## v1.6.35 (2026-08-13)
### Bug Fixes
- **Enabling "Restrict to Logo Bounding Box" on Custom Text left you with no way to adjust the box.** The Logo section's "Position & Size" controls (Max Width, Max Height, Logo Box X/Y%, alignment) were wrapped in the same `v-if` as the logo picker (preference, source filters, upload, thumbnails) — all of it hidden whenever Logo Mode is set to "No Logo". But that's exactly the setup text-bbox mode is meant for (text taking the place of a logo), so turning it on made the very sliders that define the box disappear along with the logo picker. Moved "Position & Size" out from under that condition in both `EditorPane.vue` and `TvShowEditorPane.vue` — it now stays visible for Uniform Logo templates regardless of Logo Mode, since it's shared, dual-purpose geometry (logo box when there's a logo, text box when there isn't).

## v1.6.34 (2026-08-13)
### Bug Fixes
- **Editing a season poster's settings (e.g. the logo bounding box) could bleed into the series poster too, permanently.** `selectedPosterType` (`frontend/src/components/editor/TvShowEditorPane.vue`), the flag that decides whether "Save Preset" writes into the series' base `options` or the season's `season_options`, was a `ref` kept in sync with `currentSeason` by a separate `watch()` callback rather than being derived synchronously. That left a window where code could read a stale `selectedPosterType` right after switching between series and a season but before the watcher had actually run — and if a save happened to land in that window, a season-specific edit (like a custom bounding box) could get written into the series' shared base `options` instead of the season's own diff, corrupting the series poster's settings too, not just that season's.
- Fixed by making `selectedPosterType` a `computed()` derived directly from `currentSeason` instead of a separately-synced `ref` — it's now always correct at the instant it's read, with no window where it can lag behind which poster is actually in focus.

## v1.6.33 (2026-08-13)
### Bug Fixes
- **TV show editor: the rendered-posters strip could highlight the wrong thumbnail.** Clicking a season in the left season list that was already selected and already had a cached render (e.g. switching between Series and Season 2 after both had been previewed) correctly swapped the big preview image, but left the highlighted thumbnail in the "Rendered Posters" strip below pointing at whichever season was rendered most recently rather than the one now actually being viewed. `toggleSeasonSelection()` (`frontend/src/components/editor/TvShowEditorPane.vue`) now updates `activePreviewIndex` alongside `lastPreview` when switching to an already-rendered season.

## v1.6.32 (2026-08-12)
### Improvements
- **TV preset ("template") bloat fix — second of the season-poster improvements from Quirk #13.** TV presets store two option blobs, `options` (series) and `season_options` (seasons), and `season_options` was always saved as a full duplicate of every field (~45 keys) even though only ~8 typically ever differ from the series preset (`logo_mode`, `text_overlay_enabled`, `custom_text`, `font_size`, `letter_spacing`, `position_y`, `shadow_enabled`, `shadow_blur`). This roughly doubled preset size for no reason, and that duplication propagated through every duplicate/rename/export of a TV preset — the exact "templates get way too large to copy/move" complaint.
- `season_options` is now stored as a **diff** — only the fields that actually differ from `options` — reconstructed via a new `resolve_season_options()` merge wherever season posters are actually rendered or displayed (batch rendering, live preview, the manual editor, and the Template Manager's season tab). All four of those consumers previously picked `season_options` *wholesale* instead of merging it with `options`, which would have silently broken season rendering once storage went sparse — fixed as part of this change, not left as a follow-up risk.
- **Existing presets are migrated automatically on startup** — a preset saved before this release with a full-copy `season_options` gets shrunk in place to a diff the first time the app starts on v1.6.32, with no change in rendered output (verified: merging the new diff back onto `options` reconstructs the exact original season values). The migration is idempotent, so it's safe to run on every startup.
- `GET /api/presets/export-compact` (used by "Copy Compact" in Template Manager) now exports `season_options` as a true diff against `options` instead of the previous "include the whole block unless byte-identical" check — compact exports of TV presets are substantially smaller.
- No frontend save-path changes were needed — the diffing is centralized server-side (`db.diff_season_options()`, called from every write path: `/presets/save`, `/presets/save-season-options`, import/merge, and the startup migration), so any caller sending a full options blob gets it reduced automatically before it touches the database.

## v1.6.31 (2026-08-07)
### Bug Fixes
- **TV show manual editor: a stale season preview could land on the wrong season.** Switching seasons while a preview render was still in flight — e.g. the "delayed render" case where a slow response arrives after you've already moved on — could cause that response to overwrite whatever season you'd since switched to, since the result was attributed to "whatever season is currently focused when the response arrives" rather than "the season the request was actually for." `doPreview()` (`frontend/src/components/editor/TvShowEditorPane.vue`) now captures the season at request time and, once the response arrives, only updates the visible preview if that season is still the one in focus — otherwise the result is still cached (so it's instant if you click back to it) but doesn't clobber the currently-displayed poster. This is the first of a few season-poster UX improvements planned — see CLAUDE.md Quirk #13 for the full mechanism and what's still on deck (the season-selection click/checkbox behavior, and preset bloat from duplicated season options).

## v1.6.30 (2026-08-07)
### Bug Fixes
- **"Simposter Asset" studio/streaming badges (`badge_mode: "asset"`) failed to render in the Overlay Manager preview** with a `502` and a log line like `[OVERLAY] Refused to fetch URL badge: Refusing to fetch URL (Private/internal network URLs are not allowed): http://<host>:8003/api/asset-image?slug=a24`. The preview canvas (`OverlayConfigManagerView.vue`) built the correct, same-origin `/api/asset-image?slug=...` URL, then unnecessarily routed it through `/api/proxy-image` — a generic CORS-relay endpoint meant for genuinely external URLs (`badge_mode: "url"`). That endpoint's SSRF guard (`assert_external_fetch_safe`, strict mode, no private-network exceptions) correctly refused to fetch a URL pointing back at the app's own LAN address. This only started failing after v1.6.10's SSRF hardening closed the private-IP loophole the double-proxy had been silently relying on since the "asset" preview mode was added — actual poster rendering (`backend/templates/universal.py`) was never affected, since it resolves and fetches the real `raw.githubusercontent.com` asset URL directly, with no proxy involved. Fixed by loading the same-origin `/api/asset-image` URL directly in the preview (new `loadDirectImage()` helper), skipping the proxy relay entirely — it was never needed for a same-origin request.

## v1.6.29 (2026-08-07)
### Bug Fixes
- **The retry queue could silently empty itself on a transient failure** — e.g. a brief TMDb DNS/network blip during a scheduled retry pass. `_run_poster_retry()` (`backend/scheduler.py`) determined whether an item still needed retrying by reading a `needs_retry` key off the render result, but when `process_single_movie_poster()`/`process_single_tv_show_poster()` catch an internal exception they return an error dict with no such key (or, for TV, no populated `results` list) — `.get("needs_retry", False)` then defaulted to "doesn't need retry," so the item was marked resolved and removed from the queue even though nothing was actually fixed. A single bad retry pass (e.g. one DNS lookup failure affecting every pending item at once) could wipe the whole queue in one run. Fixed by defaulting to "still needs retry" when the result doesn't clearly say otherwise, matching the already-correct logic in the manual "Retry Now" button (`backend/api/history.py`).
- **"Unknown"-titled FAILED entries in History** were a symptom of the same class of failure: when a render errors out before the movie/show title is ever fetched from TMDb (e.g. that same network blip, on the very first API call), the history entry was recorded with `title=None`, which the History table renders as the generic "Unknown" — with no way to tell which library item it was. Both `_process_single_movie` and `_process_single_tv_show` (`backend/api/batch.py`) now fall back to `(rating key {rating_key})` instead, so a failed entry with no title is still identifiable.

## v1.6.28 (2026-08-05)
### Bug Fixes
- **v1.6.26's logo-cropping fix only covered the standalone "Send Logo to Plex" button** (`POST /api/plex/send-logo`) — the same raw-passthrough bug (fetched logo bytes uploaded to Plex's `clearLogos` endpoint completely untouched, no PIL re-encode) was independently duplicated in `backend/api/batch.py`'s logo-upload logic, which is what actually runs for batch renders, webhooks, the retry queue, and auto-generate — i.e. the "Also send logos to Plex" checkbox in day-to-day use, not just the standalone button. That path was untouched by v1.6.26 and would still have produced cropped-looking logos in Plex.
- Extracted the normalization into a shared `normalize_logo_for_plex()` helper (`backend/api/save.py`) and routed both of `batch.py`'s duplicated logo-upload blocks (movie batch and TV/season batch — same code, verified byte-identical between the two) through it, alongside the already-fixed standalone endpoint. All logo-to-Plex paths now go through one function. Verified directly: a synthetic indexed-palette PNG normalizes correctly to clean RGBA, and unparseable bytes fall back to the original bytes/content-type rather than failing the upload.

## v1.6.27 (2026-08-04)
### New Features
- **Text overlay bounding box**: custom text overlays can now be restricted to a bounding box, so font size automatically shrinks (down to a configurable floor, default 20px) instead of overflowing. Rather than adding a new, separate box size/position setting, "Restrict to Logo Bounding Box" reuses the *same* box the Uniform Logo template already reserves for the logo (Logo section → Max Width/Height/Position) — no new parameters to configure. This is deliberately convenient for the common case of a season poster or similar with Logo Mode set to "No Logo" and text taking its place: the text now fills exactly the space the logo would have used. The existing "Show bounding box" preview toggle (previously nested inside the Logo section, only relevant to the logo) moved out to the preview toolbar next to "Send logo," since it's now equally relevant whichever content — logo or text — currently occupies the box. Off by default; existing presets/text overlays are unaffected. Implemented as a binary search over candidate font sizes in `_render_text_overlay()` (`backend/templates/universal.py`), re-using the existing line-wrap/measure logic at each candidate size so it fits the *actual* wrapped line count rather than assuming a linear relationship between font size and block height.

### Documentation
- **Clarified the scope of Settings → Output → Image Quality**: these settings (format, JPEG/PNG/WebP quality) only govern the live Preview and "Save to Disk" — they were easy to mistake for also controlling Send-to-Plex quality. A fresh "Send to Plex" always uses the best quality that fits regardless of this setting (PNG when it's under Plex's upload size limit, otherwise a high-quality JPEG — see `encode_poster_for_plex()`, v1.6.19–v1.6.24). The one exception is *resending* an already-saved file (e.g. bulk resend from Local Assets), which reuses that file's original on-disk bytes as-is — so a file saved at a lower quality here will still resend at that lower quality later. Added this explanation directly into the Image Quality section (`OutputTab.vue`).

## v1.6.26 (2026-08-04)
### Bug Fixes
- **Standalone "Send Logo to Plex" could appear cropped once uploaded**, even though the same logo looked correct in preview and when composited into the poster. Traced to the standalone send path forwarding the raw source bytes (from TMDb/Fanart/upload) completely untouched, unlike every other image path in the app which always re-encodes through PIL. `POST /api/plex/send-logo` now normalizes the logo through PIL (decode → convert to clean RGBA → re-encode as PNG) before upload, ruling out source format quirks (indexed/palette color, ICC profiles, interlacing, unusual bit depth) without touching dimensions or aspect ratio at all. Verified against a synthetic indexed-palette PNG with transparency — correctly normalizes to clean RGBA, preserving both opaque content and transparent regions.

## v1.6.25 (2026-08-04)
### Bug Fixes
- **Selecting an item from the global search bar while already editing something could silently bounce back to the library grid** instead of opening the newly selected item, or intermittently fail to navigate at all. Root cause: `handleSearchSelect()` (`App.vue`) navigated via `router.push({ name: ... })` without setting the `edit` query param that a separate `watch(() => route.query.edit, ...)` watcher depends on to know whether the editor should be open — when that watcher saw the param disappear (dropped by the incomplete navigation), it treated it as "user closed the editor" and cleared the selection right after search had just set it. Fixed to build the same `{ ...route.query, edit: itemId }` navigation that the normal grid-click handler already uses correctly.

## v1.6.24 (2026-07-31)
### Bug Fixes
- **Root cause found for the `500 Internal Server Error` some users hit when sending to Plex after v1.6.22's always-PNG change: Plex's `/posters` endpoint rejects uploads over roughly 10MB.** At the app's fixed 2000x3000 render canvas, a PNG (lossless) encode of a poster with a lot of fine detail or heavy grain can cross that threshold, and Plex responds with a bare 500 rather than a clear "too large" error — which is exactly why it could work fine on one server/poster and fail on another with the same code: it depends on how large that specific poster's PNG happens to be, not on the Plex server itself.
- **Fix**: `encode_poster_for_plex()` (`backend/api/save.py`) now encodes PNG at maximum compression and checks the actual output size — if it's still over the limit (leaving headroom under Plex's real cap), it automatically falls back to a high-quality JPEG (quality floor 98, no chroma subsampling) for that poster instead of sending something Plex will reject. Most posters stay PNG (verified: a synthetic poster using this app's actual max-intensity grain effect at full 2000x3000 resolution encoded to ~3.75MB, well under the limit); only unusually large/detailed ones fall back automatically. Also flattens to RGB before encoding either way, dropping a functionally-meaningless alpha channel that the render pipeline leaves in.
- Bulk resend from Local Assets gets the same size-aware fallback: an on-disk PNG over the limit re-encodes as JPEG at upload time instead of failing; on-disk JPEG files are unaffected (JPEG file sizes were never the problem) and still upload as-is with zero extra generation loss.
- Verified: backend imports cleanly; a pure-noise pathological test image (PNG far over the limit) correctly triggers the JPEG fallback; a realistic max-grain poster stays PNG and well under budget.

## v1.6.23 (2026-07-31)
### Security
- **Dependency audit and patch**: ran `pip-audit` against `requirements.txt` and `npm audit` against the frontend. Applied all low-risk, same-major-version fixes and verified them (package imports, JPEG/PNG encode round-trip, full backend import):
  - Backend: `requests` 2.32.3→2.32.5, `python-dotenv` 1.0.1→1.2.2, `python-multipart` 0.0.20→0.0.32, `pillow` 12.0.0→12.3.0, `cairosvg` 2.7.1→2.9.0.
  - Frontend: `npm audit fix` (no `--force`) resolved the critical (shell-quote) and moderate (ajv) findings plus most highs (vite, rollup, postcss, @babel/core) — all devDependencies (build tooling), none shipped to end users.
- **Two findings deliberately deferred, not fixed in this release**:
  - **Starlette** (pulled in transitively via FastAPI) has several known CVEs, but none are patched within FastAPI 0.122.0's allowed range (`starlette<0.51.0`) — the fixes only exist in starlette 1.x. Getting them requires bumping FastAPI itself to 0.141.1 (a 19 minor-version jump), which touches routing/middleware behavior across every API router in the app. This needs its own dedicated testing pass, not a same-session bundle with five other fixes.
  - **ESLint 9.x's dependency tree** has a `minimatch` ReDoS (15 "high" npm audit findings, all inside eslint/typescript-eslint/eslint-plugin-vue). Pure lint tooling, never shipped to users, low real-world exploit risk. Fixing requires forcing ESLint to a major version bump (9→10) with config/plugin compatibility risk — deferred until a deliberate ESLint 10 upgrade.

## v1.6.22 (2026-07-31)
### Improvements
- **Send-to-Plex now always uploads a lossless PNG, regardless of the configured local save format** — a direct follow-up to v1.6.21, after a user confirmed they could still see faint artifacts on a sent poster even with that fix in place. Rather than continuing to chase the "right" JPEG quality/subsampling combination, `encode_poster_for_plex()` (`backend/api/save.py`) now skips JPEG entirely for freshly-rendered Plex uploads (manual send, batch, and the two batch send paths) — a Plex upload is a one-time transfer, not a disk-space-constrained archive copy, so there's no good reason to introduce any lossy generation there at all. Bulk resend from Local Assets is unchanged (still uploads the exact bytes already on disk — if that file was originally saved as JPEG, converting it to PNG post-hoc wouldn't recover any lost quality, so it stays as-is).
- **Still experimental**: as with v1.6.21, it's unconfirmed whether all Plex Media Server versions handle PNG poster uploads without issue. If this introduces new problems (upload rejections, broken thumbnails), the fix is reverting `encode_poster_for_plex()` to a JPEG encode again.

## v1.6.21 (2026-07-31)
### Bug Fixes / Improvements
- **Send-to-Plex could still show visible JPEG artifacts even after the v1.6.19 chroma-subsampling fix**, for users comparing against manually re-uploading their saved poster through Plex's own UI. Root cause: every Plex-upload code path unconditionally force-converted the render to JPEG, regardless of the user's configured local save format — so a user saving as PNG (lossless) and manually uploading that file to Plex themselves got a genuinely lossless poster, while Simposter's own "Send to Plex" always introduced a fresh lossy JPEG generation on top, even at high quality. Send-to-Plex (manual send, batch, and bulk resend from Local Assets) now uploads PNG when the user's output format is set to PNG, matching what a manual re-upload already produced. WEBP has no native Plex poster support, so WEBP-configured users still get JPEG, same as before. For users staying on JPEG, the Plex-bound copy's quality now floors at 98 (previously tied 1:1 to the local-save quality setting, which some users have lower for disk-space reasons) since this copy also goes through Plex's own thumbnail generation — a second lossy pass on top of ours. Bulk resend from Local Assets now uploads the exact bytes already on disk instead of re-encoding them at all, for zero additional generation loss on either format.
- New shared `encode_poster_for_plex()` helper (`backend/api/save.py`) replaces four separate, slightly-diverged inline JPEG-encode blocks across `plexsend.py` and `batch.py`.
- **This is a partial-confidence fix, not a guaranteed one** — Plex uploads were locked to JPEG-only in an earlier version for a reason that wasn't clearly documented, so it's possible (though unconfirmed) that some Plex Media Server versions handle PNG poster uploads worse than JPEG. Worth confirming with affected users that PNG sends actually look correct in their Plex library before considering this fully closed.

## v1.6.20 (2026-07-31)
### Bug Fixes
- **Docker build could fail with `Unable to connect to deb.debian.org` / `E: Unable to locate package fonts-dejavu-core`**: the Dockerfile ran two separate `apt-get update && apt-get install` passes (one for `git`/`jq`, a later one for `fonts-dejavu-core`/`fonts-liberation`/`gosu`), each a fresh opportunity for a transient DNS/connection blip to Debian's mirror network to hard-fail the whole build. Merged into a single `apt-get update`/`install` pass covering all five packages, and added `-o Acquire::Retries=5` so a transient blip retries within the build instead of failing it outright. Verified with a full local `docker build` — image builds successfully, fonts/gosu install correctly, and `git`/`jq` are still purged afterward as before (they're only needed transiently to detect the git branch and generate `build-info.json`).

## v1.6.19 (2026-07-31)
### Bug Fixes
- **Visible artifacts (color bleeding/blockiness) appeared on posters only after sending to Plex, not in the preview or a local save**: every JPEG encode in the render pipeline (`preview`, `save`, `batch`, `send-to-Plex`) relied on Pillow's default JPEG chroma subsampling (4:2:0 — halves color resolution), which is normally not very noticeable but becomes visible as color bleeding around saturated edges (colored clearlogos, badges, title text) and interacts badly with this app's grain/noise effects. Because posters sent to Plex are *always* re-encoded as JPEG regardless of your configured local save format (a deliberate, pre-existing choice — Plex's poster upload endpoint is JPEG-only in practice), anyone saving locally as PNG (lossless) would only ever see the subsampling artifact on the copy that actually reaches Plex, never in preview or on disk. All JPEG encodes now use full 4:4:4 chroma (no subsampling); measured on a synthetic saturated-edge test image, this cut average color error at a hard color boundary by ~60% (mean abs error 7.3 → 2.8, max 45 → 16) at the cost of roughly 2x JPEG file size — a reasonable tradeoff for final poster artwork. No settings changed; this applies automatically to all future sends/saves.

## v1.6.18 (2026-07-31)
### New Features
- **Logo upload**: the manual editor's Logo section (movies and TV shows) now has a drag-and-drop / click-to-upload zone, matching the existing custom poster upload. Uploaded logos can be selected, replaced, or removed just like an uploaded poster, and are sent through the same preview/save/send pipeline as any TMDb/Fanart-sourced logo. The shared upload endpoint (`POST /api/upload/background`) now takes an optional `kind` field so uploaded logos are saved with a `logo_` filename prefix instead of `bg_`, purely for readability if you ever browse the `uploads/` folder directly — existing callers are unaffected.

## v1.6.17 (2026-07-31)
### Bug Fixes
- **Uploading a custom poster (or a custom background from the editor) failed with `API preview failed (400): Private/internal network URLs are not allowed for this host`**: the upload endpoint (`POST /api/upload/background`) serves files back from `GET /api/uploaded/{filename}`, but the SSRF allowlist that grants an exception for the app's own known-safe local endpoints still listed a stale `/uploads/` path that has never actually existed as a route — so as soon as the frontend built the full URL (`http://<your-host>:8003/api/uploaded/...`) and the backend tried to fetch it for preview/save/send, it got flagged as an unrecognized private-network host and rejected. This affected every self-hosted deployment, since the app is always reached over a LAN/localhost address. Allowlist corrected to the real `/api/uploaded/` path — uploaded posters and backgrounds now preview, save, and send normally again.
### Documentation
- **README Quick Start rewritten**: previously showed `docker run ... simposter:latest` and a Docker Compose example with `image: simposter:latest` as the primary paths — both implied there's a published image to pull, but Simposter has never been published to a registry; the shipped `docker-compose.yml` builds locally (`build: .`). Quick Start now leads with `docker-compose up -d --build` (matches the shipped compose file exactly), explains updating is `git pull` + rebuild, and moves the `docker run` + build-script flow to a clearly-labeled alternative for people managing the container manually. Settings tab table also updated to match the v1.6.13 Output/Automation reorg (was still describing the old Save Locations/Performance split).
- **`build-docker.sh` fixed to match `build-docker.bat`**: the Linux/Mac script only ever passed `--build-arg GIT_BRANCH=...`, which the Dockerfile doesn't declare or use (branch is auto-detected via `git` inside the build) — and never passed `DOCKER_TAG`, so Mac/Linux-built images always reported `docker_tag: unknown` and silently never showed the "unmaintained tag" warning banner that Windows builds (via the `.bat` script) do. Now accepts the same optional tag argument and passes `DOCKER_TAG` the same way.

## v1.6.15 (2026-07-27)
### Bug Fixes
- **Library scan progress looked stuck at 0 for movie libraries**: `POST /api/scan-library` only updated its progress counter in the final "assemble the cache" loop — but that loop runs after labels, posters, and logos have already been fetched (sequentially for labels, in parallel via a thread pool for posters/logos), which is where nearly all of a scan's time is actually spent. The progress counter (and the polling endpoint the UI reads every few seconds) never moved during that real work, so the UI sat at "0/N" for the whole scan and then jumped to done almost instantly once the slow phase finished. Progress now updates live as each label fetch and each poster/logo download completes, so the counter climbs smoothly through the whole scan instead of appearing frozen. TV show scanning was unaffected (it was already sequential and already reported per-item progress).

## v1.6.14 (2026-07-23)
### Bug Fixes
- **Local Assets was slow to refresh**: `GET /api/local-assets` re-opened and re-parsed every single saved poster file on every single request (list or resend) — on network-backed storage (NFS/SMB volumes, common for these self-hosted setups) this made "Refresh" visibly slow, worse the more posters you have saved. Metadata reads are now cached in memory per file, keyed by the file's modified time and size, so unchanged files are served instantly on repeat requests instead of being re-opened — automatically invalidated the moment a file actually changes (re-saved, edited, replaced). In local testing this cut a 20-file repeat listing from ~290ms to ~10ms; the effect scales with library size.

## v1.6.13 (2026-07-23)
### Improvements
- **Settings reorganized**: related settings that had drifted across tabs are now grouped together. New **Output** tab combines Save Locations with Image Quality (both are "what gets written to disk" concerns). New **Automation** tab combines the Webhook URL Generator (previously in Libraries) with Automatic Poster Generation (previously in Performance) — everything about webhooks and auto-generation now lives in one place instead of three. Performance is trimmed down to rendering concurrency, memory, API rate limits, and cache management. No settings were removed or reset — this only changes which tab each control lives in.
- Fixed a small existing bug where the "save to asset folder on send" toggle (added in v1.6.12) wasn't included in the Output tab's unsaved-changes detection — changing only that field wouldn't highlight the tab as dirty (the Save button still worked correctly).

## v1.6.12 (2026-07-23)
### New Features
- **Kometa-compatible save presets**: Settings → Save Locations now has four quick-select presets — Default, Flat (Kometa), Asset folders (Kometa), and Custom. The two Kometa presets produce `Movie Name (Year)/poster.ext` and `Show Name (Year)/SeasonNN.ext`, matching Kometa's asset-folder convention exactly, via a new `{filename}` template token. Custom keeps full manual control of the template strings.
- **Save to asset folder on send**: new toggle (Settings → Save Locations) that makes "Send to Plex" also write the render to your configured save-location template, instead of (or in addition to, previously) an internal-only cache — so tools like Kometa can pick up the file, and "save now, push to Plex later with something else" becomes a real workflow. When enabled, the asset-folder file becomes the resend source directly.
- **Resend confirmation preview**: clicking resend on a movie/TV card now shows a small popup comparing the saved poster against what's currently live in Plex before anything is sent, instead of sending immediately.
- **Bulk resend from Local Assets**: Local Assets now supports selecting multiple saved posters (checkbox per card, "select all resendable") and resending them to Plex in one action, with a per-item success/skipped/failed summary. Only files saved after this release carry the Plex reference needed to resend — older files are reported as skipped rather than guessed at.

### Improvements
- **Consolidated save-path resolution**: the save-location template logic that had drifted into four separate, slightly different copies (manual save, movie batch, TV batch, Local Assets browsing) is now one shared resolver. Along the way this fixed: TV batch saves silently missing the `/output`↔`/config` path remapping and the path-traversal safety check that manual save already had; Local Assets browsing/deleting from a stale legacy settings field even when the newer per-media-type fields were set; and `saveBatchInSubfolder` not working for TV batches and not actually being timestamped despite the UI saying so (now genuinely one shared `batch-<timestamp>` folder per run, movies and TV alike).
- **Fixed TV save-path ordering bug**: the default TV template produced `"Show - series (2008).jpg"` instead of the documented `"Show (2008) - series.jpg"` because the season/series suffix was baked into the `{title}` substitution. Existing templates are unaffected (still resolve exactly as before); the new `{filename}` token-based presets don't have this issue.
- **JPEG local assets for TV/season batch saves now carry embedded metadata**: previously only PNG output embedded library/title metadata for this render path — JPEG (the default output format) silently saved with none, which also broke Local Assets library filtering for those files.

## v1.6.11 (2026-07-14)
### Bug Fixes
- **Numeric-looking secret values broke settings entirely**: `get_ui_settings()` guessed a stored value's type from its shape (all-digits → `int`), which is correct for genuine numeric settings but wrong for string fields that happen to be all-digits — e.g. a webhook secret of `"123"`. That silently turned it into an `int`, which then failed `UISettings` validation on every single settings read, breaking any endpoint that touches settings, including the scheduler (`POST /api/scheduler/library-scan` would 500). Known string-only fields (Plex token, TMDb/TVDB/Fanart keys, webhook secret, webhook labels, Discord webhook URL) are now always read back as strings regardless of their content. Fixes itself on restart — no manual database edit needed.
- **Webhook secret setup instructions were wrong for Radarr/Sonarr**: the in-app help text (added in v1.6.10) suggested adding the secret as a custom header in Radarr/Sonarr, but their webhook connection UI has no custom-header field — only URL, method, and optional basic auth. Corrected to point at the actually-supported method: append `?secret=your-secret` (or `&secret=...` if the URL already has a `?`) to the webhook URL configured in each app.

## v1.6.10 (2026-07-14)
### Security
- **SSRF hardening**: URL-fetching endpoints (poster/logo render pipeline, badge image proxy, Plex logo upload) now resolve the target host and block private/internal/link-local ranges — including the `169.254.169.254`-style cloud metadata range, which was previously unrestricted everywhere. A private-network exception remains for the configured Plex server and the app's own local-asset paths; the image-proxy endpoint (which reflects fetched bytes back to the caller) allows no private-network exception at all. Closes a bypass where a crafted URL could smuggle an allowed substring (e.g. `/library/metadata/`) past the old regex-based check while actually pointing at an arbitrary internal host.
- **Path traversal fix in `/api/save`**: the save-path sanitizer allow-listed `.` and `/`, so a crafted movie title could escape the intended output directory once `..` components were resolved by the filesystem. The final resolved path is now required to stay within the configured output/config roots, matching the containment check already used by local-assets and backup file serving.
- **Webhook shared secret is now enforced**: `WEBHOOK_SECRET` existed as a config field but was never actually checked by the Radarr/Sonarr/Tautulli webhook endpoints. It's now enforced when set (via `X-Webhook-Secret` header or `?secret=` query param), configurable from Settings → Performance → Automatic Poster Generation → Webhook Secret. Off by default to preserve existing webhook configs.
- **Rate limiting enabled**: the per-endpoint sliding-window rate limiter existed but was commented out. Now active (e.g. batch render initiation: 5/min, webhooks: 10/min, preview: 120/min). Frequently-polled status endpoints (`/api/batch-progress`, `/api/scan-progress` — polled every 200ms/3s while a job runs) are exempted; also fixed a matching bug where those same endpoints would have inherited the much stricter `/api/batch` limit due to a shared text prefix (`batch-progress` starts with `batch`), which would have broken the live batch progress bar within a couple seconds of starting any batch job.
- **CORS**: disabled `allow_credentials` on the wildcard-origin CORS policy — removes a dangerous wildcard-origin-plus-credentials combination flagged by security review. No functional change since the app doesn't use cookie/session auth.
- **Secrets no longer returned in plaintext**: `GET /api/ui-settings` previously returned the raw Plex token and TMDb/TVDB/Fanart API keys to any caller. It now returns a masked placeholder, and saving only overwrites a credential field if it was actually changed (the "Test API Key" and "Test Plex Connection" buttons resolve the placeholder back to the real stored key server-side). `GET /api/database/export` now excludes credentials by default, with an explicit "Include API keys and tokens" checkbox in Settings → Advanced for full-migration backups. `test-tmdb`/`test-tvdb` moved from GET query-parameter to POST body so keys stop appearing in access logs (matching the existing `test-fanart` pattern).
- Note: Simposter still has no authentication gate on the API itself — this release closes concrete SSRF/traversal/secret-exposure/webhook-trust bugs, but anyone who can reach the configured port still has full read/write access to the app. Keep it behind your own network boundary (VPN, reverse-proxy auth, firewall) if it's reachable beyond a trusted LAN.

## v1.6.09 (2026-07-08)
### Improvements
- **Retry queue only sends when the poster is actually ready**: Previously, every retry attempt re-uploaded a poster to Plex regardless of whether the new render still needed a fallback (missing logo, poster fallback, etc.) — so items stuck in the queue got re-sent unnecessarily on every pass. The retry job now renders and checks whether the ideal template conditions are met *before* uploading, and only sends to Plex if they are. Items that still don't meet spec are left pending for the next retry without an upload. For TV shows this is evaluated per season/series poster, so a show with some seasons ready and some not will only send the ready ones.

## v1.6.08 (2026-07-06)
### New Features
- **Resend cached poster to Plex**: Hover any movie or TV show card to reveal a send button (bottom-left of the poster). Movies resend immediately; TV shows prompt whether to include cached season posters. No re-render — uses the previously saved render.
- **"Cached only" filter**: New toggle button in the Movies and TV Shows toolbars filters the grid to items with a locally cached render. Shows a live count while active and stacks with the existing label and search filters.

### Bug Fixes
- **Resend removes labels**: Cached-poster resend now removes configured auto-labels (e.g. Simposter, Overlay) from Plex and updates the label cache, matching the full render pipeline. Applies to card resend, webhook resend, scheduler resend, and auto-generate resend paths.
- **Resend refreshes thumbnail**: After a successful resend the grid card fetches the updated poster thumbnail from Plex automatically.

## v1.6.07 (2026-06-30)
### Bug Fixes
- **Retry queue did not remove labels on success**: When the retry job resolved an item (e.g. a logo became available after several attempts), it uploaded the poster to Plex but never removed the configured labels. Labels (`Simposter`, `Overlay`, etc.) are now removed and the label cache is updated, matching the behaviour of auto-generate and webhook renders.
- **Resend mode did not remove labels**: When `existingContentMode=resend` was active and a cached poster was re-uploaded, the webhook handler, scheduled scan movie path, and scheduled scan TV path all returned/continued before the label removal block could run. All three paths now remove labels after a successful resend.

## v1.6.06 (2026-06-26)
### New Features
- **Preset duplication**: Click the ⎘ button on any preset card to create a copy with all options preserved.
- **Preset rename**: Click the pencil icon on a preset card to rename it inline. The internal ID never changes so history records, webhook configs, and settings stay linked correctly. Rename is instant (optimistic update).
- **History search box**: Filter the history table by title in real time without triggering a new API request.
- **Retry queue thumbnail**: Hover or click View on any retry queue item to preview the current Plex poster for that title.
- **Compact preset export**: "Copy compact" button in Template Manager → Import/Export copies a minified preset JSON to the clipboard with all default values stripped (typically 80–90% smaller). Designed for sharing presets with others.
- **Preset name in History/Retry Queue**: The Preset column now shows the display name instead of the internal ID. Renames are reflected in past records.

### Improvements
- **Export never includes internal IDs**: Both regular and compact exports now omit the internal preset ID entirely. On import, Simposter always generates a fresh ID from the preset name — imported presets can never conflict with or silently overwrite existing ones.
- **History resolves preset names at render time**: Fetches the current presets list on load and maps IDs to display names, so renamed presets show the new name everywhere.

## v1.6.05 (2026-06-24)
### New Features
- **Clickable titles in History and Retry Queue**: Movie and TV show titles are now links — clicking one navigates directly to that item's editor, bypassing the library grid search entirely.

### Bug Fixes
- **Retry queue not populated after logo fallback**: When auto-generate or a scheduled scan found no logo and switched to a fallback preset, the item was not enqueued for retry. Fixed in both movie and TV render paths.

## v1.6.02 (2026-06-22)
### Bug Fixes
- **Retry queue not populated after logo fallback**: When auto-generate or a scheduled scan found no logo and switched to a fallback preset (e.g. `stock-poster`), the fallback preset's `logo_mode: none` overwrote the original mode — causing `logo_was_expected` to evaluate `False` and `needs_retry` to remain `False`. Items using a logo or poster fallback are now correctly enqueued for retry.

## v1.6.01 (2026-06-19)
### Bug Fixes
- **Timezone blank after onboarding**: Settings timezone dropdown now includes the full timezone list from the onboarding wizard, and any saved or browser-detected timezone not in the standard list is prepended automatically so the select never appears blank
- **Kometa label not auto-applied**: Default Labels to Remove was saved with a `"default"` key instead of per-library IDs — fixed to use actual library IDs so the "Overlay" label appears correctly in Settings after setup
- **Scheduled scan no libraries selected**: Onboarding now saves all configured library IDs into `scheduler.libraryIds` so the scan schedule covers all selected libraries from the start
- **Retry not enabled by default**: New installs now have "Retry Until Template Is Met" enabled by default (set during onboarding's settings save)

## v1.6 (2026-06-19)
### New Features
- **Onboarding wizard**: First-run setup modal walks new users through Plex connection, library selection, API keys (TMDb/TVDb/Fanart with inline test buttons), automation preferences (Kometa compatibility, scan schedule, timezone, label tracking), performance defaults (concurrent renders, output format/quality), and Apprise notifications — all in one guided flow
  - Library scan starts immediately after the libraries step so content is ready by the time setup finishes
  - Default preset (Uniformlogo) is automatically imported on completion — no manual step needed
  - Existing users are detected via DB flag and skip the wizard entirely
- **Quick start guide**: Post-onboarding feature overview showing all key areas of the app (Libraries, Batch Edit, Template Manager, Overlay Manager, Local Assets, Backup & Restore) as a scannable card grid

## v1.5.998 (2026-06-18)
### Bug Fixes
- **existingContentMode not saving**: `AutomationSettings` Pydantic schema was missing `existingContentMode`, `retryUntilTemplateMet`, `retryIntervalHours`, and `retryMaxAttempts` fields. Pydantic silently stripped them on every POST, so the setting always reverted to `regenerate` after a page refresh.
- **Batch runs not enqueuing retries**: When a batch run used a fallback preset, the item was never added to the retry queue. Batch results are now evaluated for retry eligibility (matching webhook and auto-generate behaviour).
- **Resend not tracked in History**: Resent posters were logged to the application log file but never written to the history database. They now appear in History with a "Resent to Plex" action badge and hover thumbnail preview, and can be filtered via the Action dropdown.

## v1.5.997 (2026-06-17)
### New Features
- **Retry Until Template Is Met**: New automation setting that queues items for automatic retry when the ideal poster can't be generated (no logo found, or no textless poster available). Items retry on a configurable interval until the ideal poster is produced, then are saved, uploaded to Plex, and removed from the queue. Toggle, retry interval (hours), and max attempts (0 = unlimited) configurable in Settings → Performance.
- **Retry Queue in History**: New "Retry Queue" tab in the History page shows all pending retries with reason, attempt count, last tried time, and per-item Retry Now / Dismiss actions.
- **Manual send clears retry queue**: Sending a poster manually (from the editor, batch, or via direct Plex send) automatically removes the item from the retry queue — the manual poster takes precedence.
### Diagnostics
- Added `[AUTO_GEN] sendLogosToPlex=` log line on each auto-generate run to help diagnose why logos may not be sent with auto-generated posters.
- Added `[BATCH] Logo upload check:` info log in both movie and TV logo upload paths to surface whether `send_logos_to_plex` or `logo_url` is the failing condition.

## v1.5.996 (2026-06-11)
### New Features
- **Resend existing poster setting**: New automation setting "Existing Content — Poster Behaviour" (Settings → Performance → Automatic Poster Generation)
  - `Regenerate` (default): always creates a new poster — existing behaviour unchanged
  - `Resend`: when a webhook or scan fires for a title that already has a Simposter-generated poster, the cached render is pushed straight back to Plex without regenerating. Protects manually tuned posters from being overwritten by future Radarr/Sonarr events.
- **Poster render cache**: Every poster sent to Plex (manual, batch, webhook, auto-scan) is now cached to `/config/cache/poster_renders/{rating_key}.jpg`. Cached in `/config/cache/` so clearing the cache directory gracefully falls back to full regeneration.

## v1.5.995 (2026-05-08)
### New Features
- **Logo send wired into all paths**: "Send logos to Plex by default" setting now applies to webhook triggers and automatic scan sends, not just manual/batch
- **Current Plex Logo in editors**: Both movie and TV show manual editors now show the current Plex clearlogo below the poster preview, with a refresh button
- **Logos page improvements**: Sort (title A–Z, title Z–A, year), filter (all / has logo / missing), and search box

### Bug Fixes
- **Custom text font rendering**: Font picker now shows actually available fonts; Liberation Sans/Serif/Mono and DejaVu fonts are bundled in Docker so selections render correctly

## v1.5.991 (2026-05-01)
### New Features
- **Logo Editor**: New dedicated Logos page (Movies & TV Shows) showing all library clearlogos in a grid
  - Cards display the cached clearlogo, or a placeholder for items missing a logo
  - Toggle to show/hide items with missing logos
  - Click any card to open the Logo Editor — browse TMDb/Fanart.tv logos or upload a custom PNG/JPG
  - Send selected or uploaded logo directly to Plex's clearLogo slot
  - UI updates immediately after send (no full page reload required)
- **Send Logo to Plex — Manual Editor**: Both movie and TV show editors now have a standalone **Send Logo** button
  - Sends the currently selected logo to Plex independently of poster send
  - Separate loading/success state from the poster send flow
- **Send Logo with Poster**: New "Send logo" checkbox modifier in both manual editors
  - When checked, the selected logo is sent to Plex automatically after each poster send
- **Batch Logo Send**: "Send logos to Plex" checkbox in both Batch Edit views
  - Sends each item's rendered logo to Plex alongside its poster in the same batch run
- **Global Logo Default**: New "Send logos to Plex by default" toggle in Settings → Libraries
  - Pre-populates the batch and manual editor checkboxes on load

### Bug Fixes
- **Movie logos not showing in Logos view**: FastAPI `response_model` was stripping `logo_url` from movie responses because the `Movie` schema was missing the field
- **Plex clearlogo fetch**: Fixed `fetch_and_cache_logo` which was using XML parsing on a JSON endpoint — now correctly requests `Accept: application/json` and parses `MediaContainer.Image[]`
- **Logo cache stale after send**: After uploading a logo to Plex, the uploaded bytes are now written directly to the local cache file so the UI reflects the new logo immediately (no delay waiting for Plex to process the upload)
- **Logo Editor modal positioning**: Fixed modal appearing halfway down the page — wrapped in `<Teleport to="body">` to escape ancestor CSS transforms

## v1.5.72 (2026-03-18)
### New Features
- **Apprise Notifications**: Send poster generation events to 70+ services (Slack, Telegram, Pushover, Gotify, ntfy, email, and more) via Apprise URL schemes
  - Configured in Settings → Notifications alongside existing Discord integration
  - Multiple URLs supported — all services notified simultaneously
  - Per-library and per-event-type filtering (batch, manual, webhook, auto-generate)
  - Test button fires to all configured URLs
  - Discord and Apprise fire independently — both can be enabled at the same time
### Bug Fixes
- **Text Shadow Default**: "Enable Text Shadow" no longer defaults to on when enabling the custom text overlay

## v1.5.71 (2026-03-14)
### Bug Fixes
- **Manual Editor Fallback**: Movie editor and Template Manager previews no longer apply logo/poster fallback logic — the selected preset always renders as-is, even when no logo is available
  - Previously, fallback could silently switch to an alternate preset (e.g. a text-only fallback), overwriting the user's selected options and rendering the wrong result
  - Added `skip_fallback` flag to manual editor preview requests
- **Text Shadow Default**: "Enable Text Shadow" no longer turns on by default when enabling the text overlay

## v1.5.7 (2026-03-13)
### New Features
- **Streaming Platform Badge**: New overlay element type that auto-detects the streaming platform from TMDb watch providers
  - Supports Netflix, Prime Video, Disney+, Max, Hulu, Apple TV+, Paramount+, Peacock, Tubi, Crunchyroll, Shudder, MUBI
  - Per-platform badge modes: None, Text, Image (Simposter Asset), or URL
  - Region selector on overlay config (US, GB, CA, AU, DE, FR, ES, IT, JP, KR, BR, MX)
  - Watch provider results cached in DB for 7 days to avoid redundant API calls
- **Studio Badge**: New overlay element type that shows the primary production studio / network
  - Auto-detected from TMDb production_companies (movies) or networks (TV shows)
  - Same per-value badge modes as streaming badge
- **Simposter Asset Badge Mode**: New `asset` mode for badge elements that pulls logos directly from the simposter-assets GitHub repo
  - Live `logos.json` index refreshed hourly with 60-second retry cooldown on failure
  - TMDb company ID column (`tmdb_production_company_id`) in logos.json for reliable studio matching regardless of name variations
  - Slug alias system: per-element mappings for edge cases where TMDb returns an unexpected company name
  - Thread-safe cache with double-checked locking to prevent race conditions during prewarm
- **Unmaintained Branch Warning**: Logo in the top-left turns amber/red and shows a pulsing warning badge when running a Docker tag that is not `latest` or `webui-overhaul-dev`
  - Docker tag is baked into `build-info.json` at build time via `--build-arg DOCKER_TAG=...`
  - Can also be set at runtime via `DOCKER_TAG` environment variable

### Improvements
- `/api/version-info` now includes `docker_tag` field
- Studio company ID cached alongside studio name so asset lookup by TMDb ID works immediately on subsequent renders
- Stale studio cache entries (pre-dating company ID tracking) are automatically re-fetched from TMDb on next render

## v1.5.51 (2026-03-01)
### Bug Fixes
- **Version API Docker Fix**: Fixed API crash in Docker containers due to incorrect subprocess exception handling
  - Changed `subprocess.SubprocessTimeoutExpired` to `subprocess.TimeoutExpired` (correct Python stdlib name)
- **Branch Detection in Containers**: Fixed git branch detection failing when `.git` directory is not present
  - Added build-time branch capture via Docker build args
  - Creates `build-info.json` file in image with git branch information
  - Backend now falls back to `build-info.json` when git commands fail
  - Added `build-docker.sh` and `build-docker.bat` scripts to automate branch capture

## v1.5.5 (2026-03-01)
### UI Improvements
- **Navigation Emoji Icons**: Added emojis to all page headings and navigation items for better visual distinction
  - Movies 🎬, TV Shows 📺, Batch Edit ✏️, Template Manager 🎨, Overlay Manager 📐
  - Local Assets 🗂️, History 📜, Logs 📝, Collections 📚, Settings ⚙️, Backup/Restore 💾
  - Removed duplicate SVG + emoji icons from sidebar (was rendering both)

### Overlay System Enhancements
- **Overlay Element Type Refactor**: Reorganized element types for clearer metadata organization
  - **New types**: `video_badge` (resolution, codec), `audio_badge` (codec, channels, language), `edition_badge` (theatrical, extended, etc.)
  - **Legacy support**: `resolution_badge` and `codec_badge` still work (aliased to new types)
  - **Removed from UI**: `label_badge` (still renders for backwards compatibility)
  - **Metadata field dropdowns**: Now restricted to relevant fields per badge type
    - Video badges: video_resolution, video_codec only
    - Audio badges: audio_codec, audio_channels, audio_language only
    - Edition badges: fixed to edition field (theatrical, extended, director's cut, unrated, imax)
  - **Case-insensitive label matching**: `show_if_label` and `hide_if_label` now case-insensitive
  - **Consolidated rendering**: Backend uses unified `_apply_metadata_badge` function for all badge types

### Technical Improvements
- Simplified overlay badge rendering pipeline with type-to-defaults mapping
- Canvas preview rendering now uses lookup table for badge colors (blue for video, purple for audio, amber for edition)
- Updated schema documentation with new element types

## v1.5.4 (2026-02-27)
### Bug Fixes
- **Fallback Settings Reset Fix**: Fixed fallback preset settings being reset to blank after v1.5.3 template consolidation
  - `fallbackPosterTemplate` and `fallbackLogoTemplate` references to removed 'default'/'universal' templates now automatically migrate to 'uniformlogo' on startup
  - Applies to both main preset options and season-specific options
- **Overlay badge rendering fixes**: Fixed multiple issues preventing overlay badges from appearing on posters
  - Fixed metadata not being injected when background URL was a direct TMDB link (rating_key now sent explicitly from frontend)
  - Fixed overlay badges not rendering in Send to Plex, Save, and Batch paths — all render paths now inject preset_id and Plex media metadata
  - Fixed resolution value mismatch: frontend badge values now match Plex's actual `videoResolution` format (e.g., `1080` instead of `1080p`)

### New Features
- **Overlay Config Manager**: Create reusable overlay templates with draggable elements (early testing)
  - Resolution badges, codec badges, custom images, text labels, and label badges
  - Overlay asset library — upload and manage badge images (4K, Atmos, etc.)
  - Live canvas preview with drag-to-position, poster search, and value switcher
  - Badge per-value mode selector: None (skip), Text (with custom display text and font settings), or Image (from asset library)
  - Percentage-based and pixel-based sizing for overlay elements
- **Dynamic Plex media metadata**: Overlay badges use real media info (resolution, codec, channels) fetched from Plex instead of hardcoded values
  - Media info is cached in the database for fast subsequent lookups
  - Cached automatically during library scans and label fetches

### Improvements
- Increased logo bounding box max height (thanks chadwpalm)
- Detailed overlay rendering logs for easier debugging

## v1.5.0 (2026-01-11)
### Major Features
- **Poster Generation History Tracking**: Complete audit log of all poster operations
  - New History page with filterable table view
  - Tracks manual and batch poster generations
  - Source column distinguishes between manual/batch operations
  - Color-coded badges (purple=batch, gray=manual)
  - Library-aware filtering with display name resolution
  - Template, preset, and action filtering capabilities
  - Records save path and timestamps for all operations

### Removed Features
- **Radarr/Sonarr Integration Polling** (removed in v1.6.0): Integration polling and webhooks have been removed
  - Simposter now focuses on core poster generation with scheduled Plex library scans
  - Use scheduled scans in Settings → Automation for keeping poster library in sync
  - Manual batch processing remains the primary workflow

- **Automatic Cache Cleanup** (`backend/database.py`):
  - Orphaned entries are automatically removed when items are deleted from Plex/Radarr/Sonarr
  - Cleans up database cache (`movie_cache`, `tv_cache`, `collection_cache`)
  - Removes orphaned label cache entries (`label_cache`, `tv_label_cache`)
  - Deletes orphaned poster files from disk
  - Triggered automatically during library scans and cache refreshes
  - Prevents stale data from showing in the UI

- **Database Schema Updates**:
  - Added `source` column to `poster_history` table (manual/batch/auto)
  - Automatic migration for existing databases
  - Integration settings stored in UI settings
  - Last poll timestamps stored per integration instance

- **History API** (`backend/api/history.py`):
  - Enhanced filtering by library, template, and action
  - Pagination support (up to 2000 records)
  - Status endpoint for bulk poster status queries

### Frontend Enhancements
- **UI Polish & Modern Interactions** (`frontend/src/assets/main.css`):
  - Smooth transitions on all interactive elements (buttons, inputs, panels)
  - Enhanced button hover effects with lift animations
  - Improved input focus states with accent-colored glow
  - Refined glass panel hover effects
  - Better disabled states with visual feedback
  - Card hover animations with shadow depth
  - Accessibility improvements (focus-visible outlines)
  - Custom scrollbar styling across all themes
  - Loading and badge pulse animations
  - Smooth scroll behavior

- **History View** (`frontend/src/views/HistoryView.vue`):
  - Full-featured history table with sortable columns
  - Multi-filter support (library, template, action)
  - Library name resolution from settings
  - Real-time refresh capability
  - Clear filters button
  - Results count display
  - Clock icon in sidebar navigation

### Technical Improvements
- Batch operations record source='batch' in history
- Manual operations record source='manual' (default)
- Settings store exports LibraryMapping type for reuse
- Router includes /history route with component import
- Sidebar icon system extended with clock SVG

## v1.4.9 (2026-01-07)
### Major Features
- **Separate Save Locations for Movies and TV Shows**: Enhanced local asset saving with media-type-specific save locations
  - Split single save location into `movieSaveLocation` and `tvShowSaveLocation` settings
  - Movie save location supports variables: `{library}`, `{title}`, `{year}`, `{key}`
  - TV show save location adds `{season}` variable for season-specific saving (formats as `s01`, `s02`, etc.)
  - Automatic cleanup of empty variables to prevent dangling punctuation in filenames
  - Library folder names now use display names instead of numeric IDs
  - Full backwards compatibility with legacy `saveLocation` field
  - Settings UI shows separate inputs with available variable hints

### Bug Fixes
- **TV Show Save to Disk**: Fixed critical issue where `/api/save` endpoint didn't support TV shows properly
  - Updated SaveRequest schema to include `season_index` and `is_tv` fields
  - `/api/save` now uses correct media type and passes season to path variables
  - `/api/save` now loads preset season_options for season-specific rendering (matching preview behavior)
  - Frontend render service updated to pass library_id and season_index
  - TV show editor builds season-specific options for each season (poster, logo, text overlay)
  - TV show editor correctly retrieves library_id from route and passes season index
  - Fixes "wrong library", "Season X.jpg" filename, and "all seasons same poster" issues

- **Library Cache Contamination (FIXED)**: Resolved persistent issue where movies/shows from one library appeared in another
  - Root cause: `hydratePostersFromSession()` was loading from hardcoded global cache key instead of library-specific keys
  - Removed composable's `hydratePostersFromSession` calls, using library-specific poster cache directly
  - Fixed poster hydration to only apply posters from the current library's cache

- **Library Parameter Loss**: Fixed critical bug where library parameter was removed from URL when applying filters/sorting
  - URL sync watcher now preserves the `library` query parameter
  - Prevents switching to "all libraries" view when changing sort order or filters
  - Applied to both MoviesView and TvShowsView

- **Save Location Settings Change Detection**: Fixed unsaved changes indicator not showing when editing save location text fields
  - Added proper event handlers to trigger change detection on input

### UX Improvements
- **Browser Navigation Support**: Added URL state management for filters, sorting, pagination, and edit mode
  - Browser back/forward buttons now work correctly when editing items
  - Filters, sort order, and page number preserved in URL
  - Edit mode includes item ID in URL (e.g., `?edit=12345&library=1`)
  - URL state restored when using browser navigation

- **Conditional Navigation**: Navigation sidebar now adapts to Plex configuration state
  - Only Settings shown when Plex not configured
  - Full navigation restored once Plex configured
  - Automatic redirect to Settings on fresh instances

### Technical Improvements
- Added comprehensive debug logging to track cache operations and library switches
- Added `library_id` field to Movie type definition
- Removed unused `hydratePostersFromSession` imports from both view components
- Settings page now checks Plex configuration before attempting to load labels
- Enhanced `resolve_library_label()` to load from database instead of settings module
- Updated `apply_save_location_variables()` with regex-based cleanup for empty variables
- Improved `get_save_location_template()` to accept media_type parameter
- Enhanced batch save logging with absolute paths for better file location visibility

## v1.4.8 (2026-01-06)
### Bug Fixes
- **Library Switching Cache Contamination**: Fixed critical issue where items from one library appeared in another
  - Deferred initial cache load until route is fully ready
  - Added immediate display clear when switching libraries (`movies.value = []`, `tvShows.value = []`)
  - Strengthened library ID validation to strictly filter by current library
  - Eliminated race conditions between cache loading and route resolution

- **Settings Labels Not Populating**: Fixed inconsistent label loading in Settings
  - Added loading state with spinner indicator
  - Made label fetching properly await completion before displaying
  - Added "Refresh Labels" button when no labels found
  - Better error logging and empty result caching
  - Shows clear "Loading labels..." state during fetch

### UX Improvements
- **Template Manager Fallback Clarity**: Improved wording and added visual fallback chain
  - Changed "If X logo missing" to "If X logo not found" for clarity
  - Added numbered fallback priority chain showing exact order of operations
  - Clarified that global white logo fallback applies between preset preference and preset fallback
  - Better explanation of when fallback settings apply (batch edit mode only)

### Performance & Reliability
- Strict library filtering prevents cross-contamination in multi-library setups
- Cached empty label results prevent repeated failed API calls
- Improved timing of cache operations for more reliable data display

## v1.4.7 (2026-01-06)
### Major Features
- **TV Show Seasons Support**: Enhanced TV show rendering with season-specific poster generation
  - Season suffixes in local asset filenames (e.g., `Show Name_s01.jpg` for Season 1)
  - Season metadata passed through rendering pipeline with proper schema validation
  - Settings checkbox for season-specific local asset saving
  - "Coming Soon" badge support for unreleased seasons via TVDB integration

- **Scheduled Library Scans**: Automatic cron-based library scanning to keep Simposter synced with Plex
  - Configure cron schedule in Settings (e.g., "0 2 * * *" for daily 2 AM scans)
  - Optional library-specific scans or scan all libraries
  - APScheduler background daemon with proper initialization and restoration
  - Schedule status and next run time visible in Settings
  - Comprehensive cron validation (supports wildcards, ranges, steps, lists)

### Performance Optimizations
- **Database Indexing**: Added 6 new database indexes for 5-10x faster queries
  - `idx_movie_cache_tmdb`, `idx_movie_cache_composite` (library + rating_key)
  - `idx_tv_cache_tmdb`, `idx_tv_cache_tvdb`, `idx_tv_cache_composite`
  - `idx_poster_history_template_preset` for faster history filtering

- **Smart SessionStorage Caching**: LRU eviction system prevents quota errors
  - 4MB cache limit with automatic eviction of least-recently-used items
  - Access time tracking for intelligent cache management
  - Graceful QuotaExceededError handling
  - Cache statistics API (`getCacheStats()`)
  - Integrated in SettingsView with plans for full rollout

- **Debounced Editor Saves**: 300ms debounce on localStorage writes
  - 60-80% reduction in storage operations during slider adjustments
  - Eliminates UI stuttering when dragging sliders
  - Applied to both MovieEditorPane and TvShowEditorPane

- **Memory Leak Fixes**: Eliminated interval/timer memory leaks
  - Fixed scanPoller leak in SettingsView (interval continued after navigation)
  - Added proper cleanup in `onBeforeUnmount` hooks

### API & Security
- **Enhanced Rate Limiting**: Added rate limits for scheduler endpoints
  - `/api/scheduler/*` limited to 10 req/60s
  - Updated API_SECURITY.md documentation with scheduler endpoints

- **Improved Error Handling**: More specific network error handling
  - Separate handlers for `ConnectionError`, `RequestException`, and `Timeout`
  - Better logging with stack traces for unexpected errors

- **Cron Expression Validation**: Comprehensive validation for scheduler
  - Validates individual fields (minute: 0-59, hour: 0-23, etc.)
  - Supports wildcards (*), ranges (1-5), steps (*/5), lists (1,3,5)
  - Clear error messages for invalid expressions

### Technical Improvements
- **Simplified Library ID Handling**: Reduced complexity in scheduler API
  - Single-line normalization instead of verbose type checking
  - Pydantic already ensures correct types

- **Settings Architecture**: Unified scheduler settings persistence
  - Scheduler settings integrated into main settings store
  - Proper change detection with unsaved changes indicator
  - Settings snapshot system tracks all scheduler fields

### Documentation
- **Updated README**: Performance & Caching section highlights all optimizations
  - Smart caching, indexed database, debounced saves, memory leak protection
  - Updated Performance tips section with new best practices

- **Architecture Documentation**: Added scheduler initialization flow
  - Scheduler startup process documented
  - API router descriptions for all scheduler endpoints

- **PRD Updates**: APScheduler added to tech stack and architecture diagrams

### Bug Fixes
- Scheduler settings now persist correctly across page refreshes
- Scheduler shows unsaved changes indicator when modified
- SessionStorage operations no longer throw uncaught errors
- Scan polling properly stops when navigating away from Settings

## v1.4.6
### Major Features
- **Overlay Caching for Fast Rendering**: Pre-generated template effect overlays (matte, fade, vignette, grain, wash) for rapid batch poster generation
  - Composites cached PNG overlays with posters instead of rendering effects from scratch
  - 3-5x speed improvement for `uniformlogo` templates with or without logos
  - Configurable via "Use Overlay Cache" toggle in Performance settings (enabled by default)
  - Full uniformlogo support: logo positioning, text overlays, and borders all work in fast path
  - Other templates fall back to full render when logos present (future enhancement)

### Performance
- **Logo Selection Optimization**: Drastically faster logo selection in preview and batch operations
  - Analyzes only top 6 logo candidates (sorted by size/source priority) instead of all logos
  - Uses TMDb thumbnail images (w300) instead of full-resolution downloads
  - Concurrent color analysis via ThreadPoolExecutor instead of serial processing
  - Batch logo selection now completes in seconds instead of 20+ seconds
  - Batch rendering speed improvements: 3-5x faster with overlay cache, 2-3x faster logo selection

### Improvements
- **Batch Edit Fallback Logic**: Batch now correctly re-selects posters/logos after applying template fallback (matches preview behavior)
  - Respects fallback template and preset options in correct order
  - Re-picks logo after fallback to ensure compatibility with new template
- **Settings Labels UI Consolidation**: Unified "Default Labels to Remove" section displays both movie and TV libraries with type badges
  - Type badges (Movies/TV) clearly distinguish library type
  - Single organized section instead of separate movie/TV sections
  - Labels auto-refresh after library scan without manual "Refresh Cache" click

### Technical
- Added `useOverlayCache` field to PerformanceSettings schema (default: true)
- New `generate_overlay()` function in `rendering.py` extracts effect pipeline
- Optimized `pick_logo()` and `analyze_logo_color()` with thumbnail-based concurrent analysis
- Preset save endpoint generates and caches overlay PNG automatically
- Batch rendering checks overlay cache before falling back to standard render

## v1.4.5
### Major Features
- **TV Show Library Support**: Full TV show library integration with TVDB as metadata source, poster rendering, and library management
- **TVDB Integration**: Added TVDB API client for TV show metadata, logos, and poster fetching with language preference support
- **Fanart.tv Logo Fallback**: Enhanced logo source selection with TMDB/Fanart priority modes and automatic fallback when logos are missing
- **Preset Fallback System**: Template/preset fallback logic for missing posters and logos (e.g., switch to text-based template when logo unavailable)

### Improvements
- **Cache Reliability**: Fixed stale poster cache on app startup after inactivity; movies now refresh properly without manual cache clear
- **Library Switching**: Improved library switching to prevent cross-library contamination; display clears immediately when changing libraries
- **Library ID Handling**: Fixed "default" library errors; backend now correctly handles empty/default library IDs
- **Preview Rendering**: Preview endpoint now respects fallback templates and preset options (text overlay, logo mode) matching batch behavior
- **Settings UI**: Reorganized performance/quality settings; concurrent rendering functional (JPEG quality setting currently unused)

### Testing & In Progress
- **Batch Edit**: Continued refinements and testing for bulk poster operations

## v1.4.4
- **Database Tweaks**: Optimized the SQLite settings/presets path (initial migration landed in 1.4.2) for smoother reads/writes.
- **Template Manager**: New UI to manage presets plus poster/logo fallback logic (currently in testing).
- **Fanart Integration**: Added Fanart.tv logo source option and merge/fallback behavior alongside TMDB logos.
- **Batch Edit History**: Recorded actions/history groundwork to surface within batch edit (iterating on UI merge next).
- **Settings UI Cleanup**: Reorganized sections, clearer controls, better state handling.
- **Logo Selection Tweaks**: Improved white-logo preference and selection heuristics for clearer marks.

## v1.4.3
- **Multiple Library Support**: Enhanced UI with separate movie libraries subsection in Settings, improved library mapping management
- **Scanning Improvements**: Added 10-second cooldown to prevent multiple scan button clicks, backend protection against duplicate simultaneous scans
- **Cache Management**: Added "Clear Backend Cache" button with proper scan state protection, improved cache clearing UX
- **Docker Environment**: Environment variables now copy to database on container startup for initial setup, users can modify via UI afterwards
- **Performance**: Bulk API optimization for movie labels (50% reduction in API calls), better session storage caching
- **UI Polish**: Reorganized Settings page structure, improved button disable states, better visual feedback during operations

## v1.4.2
- Added SQLite-backed cache for Plex movies (labels/tmdb/poster metadata) with new `/api/cache/*` endpoints and incremental updates from live calls.
- Improved concurrency by pooling Plex HTTP connections (faster label/poster fetches on unRAID).
- Batch edit tab updates and local asset tab improvements.
- Settings persistence now centralized in the SQL db (legacy JSON migrated automatically).
- Version badge bumped to v1.4.2.

## v1.4.1
- Added visible version badge (top nav and Settings) and centralized version constant.
- Fixed presets: text overlay state and fields now reset/apply correctly; reload pulls fresh values.
- Preview/batch rendering now merges preset options with live slider values so UI tweaks reflect in renders.
- Batch mode improvements: preview caching when cycling movies; status overlay while batch runs; saves honor `saveLocation` and optional batch subfolder.
- Save-to-disk fixes: paths mapped under `/config/output`, template filename respected, frontend shows saved path.
- Settings: new “save batch runs into subfolder” toggle; scan library overlay shows progress/items.
