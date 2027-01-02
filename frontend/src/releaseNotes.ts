export interface ReleaseNote {
  version: string
  date: string
  sections: {
    title: string
    items: string[]
  }[]
}

// Update this array with each release. Keep the last ~5 versions for users who skip updates.
export const releaseNotes: ReleaseNote[] = [
  {
    version: 'v2.3.0-beta.24',
    date: '2027-01-02',
    sections: [
      {
        title: 'Changed',
        items: ['The docs cover v2.3, with new screenshots and a table of where things moved.'],
      },
      {
        title: 'Fixed',
        items: ['Backdrops no longer lists titles from your other libraries, or the same title twice.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.23',
    date: '2027-01-02',
    sections: [
      {
        title: 'Changed',
        items: [
          "Keep mine keeps the poster you sent and its overlays keep updating. Don't touch is still the choice for stopping everything.",
          '"Waiting" is now "Waiting for MediUX" and "Waiting for art".',
          'Picking a library filter shows one line that says what it means.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.22',
    date: '2027-01-01',
    sections: [
      {
        title: 'Added',
        items: ["Refresh at the top of a title's page reads it from all its servers again. Nothing is sent."],
      },
      {
        title: 'Fixed',
        items: [
          'A season poster you just sent shows right away, on the page and in the designer.',
          "Closing a show's designer goes back to the show's page.",
          'A poster sent by hand to a title that is only on Plex so far also goes to your other servers once they have it.',
          '"On your servers" and History name the design that was really used.',
          'When a server is off, its overlay updates wait for the next run, and the scan no longer says its titles were removed.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.21',
    date: '2027-01-01',
    sections: [
      {
        title: 'Fixed',
        items: [
          '"Fix: add overlays" and "Preview and send" work again on titles that follow an imported MediUX set, and say where the poster was sent.',
          'A title your server lists under a new id gets its poster and overlays back by itself.',
          '"If missing" posters (MediUX has none yet) keep their overlays up to date, and go to every server, not only Plex.',
          'Titles that missed out are under "Needs a look": select them and press Fix.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.20',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: [
          "On a title's Poster tab you can choose which server's poster you see.",
          'Season posters show their pictures there. Click one to see it big.',
          'Following lists every piece of a title and the creator it follows, title cards included.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.19',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: [
          "A title's Poster tab shows what your overlays see: resolution, audio, ratings, runtime, edition and more, which overlays draw on it, and why the others don't.",
        ],
      },
      {
        title: 'Fixed',
        items: ['The top bar shows the whole version and the tag you run.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.18',
    date: '2026-12-31',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Home counts titles from all your servers, not only the preferred one. New titles show up there from every server too.",
          'The debug package keeps overlay rules readable.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.17',
    date: '2026-12-31',
    sections: [
      {
        title: 'Changed',
        items: ['Everything from v2.2.2 is in this version too: library updates and reviewed documentation.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.16',
    date: '2026-12-31',
    sections: [
      {
        title: 'Changed',
        items: ['To keep finished posters on another share, map it to /config/posters. A folder mapped to /posters keeps working.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.15',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: [
          'Keep finished posters on another share: map a folder to /posters. Yours move over by themselves.',
          "With a Silo server, previews can show Silo's rounded corners.",
        ],
      },
      {
        title: 'Changed',
        items: [
          "Clean originals moved out of the cache folder, so deleting the cache can't lose them.",
          'System, Storage tells what is safe to delete and what is not.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.14',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: [
          'Designs show a picture of each design, drawn on one of your own titles.',
          'Storage can clean up records of titles that left your libraries.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Jellyfin and Emby: a new backdrop is now the one you see, and replaces the old ones. You can keep the others with a switch per server.',
          'A backdrop that fails to upload no longer leaves the title without one.',
          'Pages no longer say "None yet" while they are still loading.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Batch Edit: titles first, options and preview beside them, one button at the bottom.',
          'Library pages are calmer: no filters that count 0, rarer pages under More, no buttons over posters on phones.',
          'Discord and Apprise messages all have the same shape.',
          'UI animations (Settings, General) share one smoother feel.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.13',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: ['Setup lists overlays for posters and for title cards apart, and you can pick both.'],
      },
      {
        title: 'Fixed',
        items: [
          'A library called "Library 2" in the menus shows its library group\'s name.',
          'The setup preview no longer goes blank while it redraws.',
        ],
      },
      {
        title: 'Changed',
        items: ['Set plan is optional when you select titles: Preview and send alone uses the plan each title already has.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.12',
    date: '2026-12-31',
    sections: [
      {
        title: 'Added',
        items: ['Smaller images, under MediUX in Settings, Artwork sources: sends its much smaller JPGs. Off by default.'],
      },
      {
        title: 'Security',
        items: ['Ids sent to a webhook are checked before they are used, and webhook errors keep their details in the log.'],
      },
      {
        title: 'Changed',
        items: [
          'Setup shows a picture of every overlay, and says when two cover each other or have nothing to show.',
          'A poster sent from setup also reaches servers whose library is read later.',
          'A title opened during the first scan shows its poster plan and MediUX sets right away.',
          'History says when a whole MediUX poster was sent, not just overlays.',
          'A search with no match in this library says where to look.',
          'Plainer words: "your top creator" and "Check overlays".',
        ],
      },
      {
        title: 'Fixed',
        items: ['Scan progress no longer covers the Preview and send button.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.11',
    date: '2026-12-31',
    sections: [
      {
        title: 'Changed',
        items: [
          'Home has a big picture of your newest posters, rows that slide, new titles and a card for each library.',
          'Overlays and Designs are separate entries in the menu. Activity is now History.',
          'MediUX import, Batch Edit, Overlay check, Media Mirror and backups are tabs on each library, no longer in a Library tools menu.',
          'Each library group in Settings shows Overlay check and Media Mirror, with a button to set them up.',
          'Media Mirror says what is missing before it can copy, and copies what is on the screen.',
          'System, Storage starts with cleaning up; folder sizes are folded at the bottom.',
          'Settings, System, Logs and Help are at the bottom of the menu.',
          'Settings shows what is set up in each section. Login and security is its own section, and library groups are shorter.',
        ],
      },
      {
        title: 'Fixed',
        items: ['Radarr and Sonarr that can\'t be reached say so in plain words.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.10',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'Poster plan: pick From, Overlays and If missing first, then press Change and send once.',
          'Set plan on several titles, and in Batch Edit, lets you pick the overlays first too.',
          'Overlays lists what each design draws, with a link to edit it.',
          'The title page follows a send and says when each server has the poster.',
          'Radarr and Sonarr cards say when webhooks are missing, with a button to add them.',
          'MediUX is on by default on new installs. Yours keeps its setting.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Changing a plan and its overlays sends one poster, with the right overlays.',
          'Changing If missing now also reaches titles that already had their If missing poster.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.9',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'Overlay data: every service has its own open card with its key, status and a Test button.',
          'Titles you switch to Simposter design use the group\'s If missing or Overlays design, so there is no extra design to set.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'On a wide screen, Settings sections no longer pile up below each other.',
          'A title switched to Simposter design gets its poster automatically when the group names no design of its own.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.8',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'Home is redesigned: numbers on top, the latest posters and title cards, and what happened since your last visit by day.',
          'Library groups are cards you can edit. Click a line to open the group at that step.',
          'Plex labels to remove are set on each group\'s page.',
          'Artwork sources is one list, in the order the sources are tried.',
          'Tag rules say what each choice does.',
          'Pick and send backdrops, logos, square art and thumb art right on the title page.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Send by plan now is called Send poster now, is only on the Poster tab, and works when the group\'s Auto-send is off.',
          'An error in one Settings section no longer stops the others from opening.',
          'Tag rules no longer list the group\'s design twice, or offer thumb art no server takes.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.7',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'A new library group shows which steps are required and what is still missing.',
          'Every button that makes a group opens its page.',
          'Each server has its own library picker. A library in another group is greyed out, with that group\'s name.',
          'The list of groups shows the poster, title cards, backdrop and thumb art of each group, or Off.',
          'Library groups is always in the Settings menu, and a new install says what comes next.',
          'Add a Radarr or Sonarr from a group and go straight back to it.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Libraries of a server you just added show up in Library groups without a reload.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.6',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'The Settings menu follows the order you set things up, from Connections to General and security. Every option is still there and your settings carry over.',
          'Webhooks are set up on the library group, next to its Radarr or Sonarr. Schedules are only in System, Tasks.',
          'Ratings and lists have their own section, Kometa has one card, and the Poster API switch is on its page in System.',
          'Settings, Library groups is one list of library groups: the library on each server, its Radarr or Sonarr, its artwork and its tag rules.',
          'A group opens on its own page in four steps: Libraries, Radarr or Sonarr, Artwork, Tag rules. Beside them you see what titles end up with.',
          'Pick a group\'s Radarr or Sonarr on the group itself. With several, a new 4K group starts on the 4K one.',
        ],
      },
      {
        title: 'Added',
        items: [
          'Same library? points out groups that look like one library, like Shows and TV Shows, and puts them together.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'In the light theme, switches that are on no longer look off.',
          'A group only says new titles are sent by themselves when they really are.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.5',
    date: '2026-12-30',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Pages no longer stay blank until you refresh.',
          'A year in a title is no longer shown twice.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Logs has its own entry in the side menu.',
          'Settings and title pages use the full width of a large screen.',
          'Shorter text in Settings and on title pages. The details are under More.',
          'The poster designer fits the window: settings on the left, the preview in the middle, your server\'s poster on the right.',
          'MediUX import is three steps, and each overlay choice sits with the poster or the title cards it is for.',
        ],
      },
      {
        title: 'New',
        items: ['Title cards show pictures of every available set before you pick one.'],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.4',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'The poster designer looks the same for movies and shows, with a much larger preview, seasons in a row above it and Send in one place. On phones, Send stays at the bottom.',
          '"Failed sends" in Activity is now "Waiting for art", with pictures and Retry all.',
          '"Overlay Refresh" is now called "Overlay check". Your schedules are the same.',
          'Shorter Settings and Tasks pages: empty cards and unused rows are folded away.',
          'Batch Edit starts with the library\'s design and says what is still missing.',
          'Setup uses the same names as the rest of the app.',
        ],
      },
      {
        title: 'New',
        items: [
          'Previous and Next on a title\'s page, also with the arrow keys.',
          'Movies and TV Shows: jump to a letter, and pick a poster size under More.',
          'After you change a library\'s design, one link previews sending it to the titles you already have.',
          'A title\'s page warns when a poster you sent by hand can be replaced, with Keep mine.',
          'Help explains what decides a poster, and lists the keyboard shortcuts.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Titles whose design says "Leave the current poster" are now tried again when Retry is on.',
          'Waiting titles use the library\'s current design, not the one you replaced.',
          'Poster setup guide: with automatic posters off, webhooks no longer make posters.',
          'Backdrops and Logos no longer show another library after a quick switch.',
          'System no longer lists raw log lines as warnings.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.3',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          '"Preset" is now "design" everywhere, for posters, title cards, thumb art, backdrops and collections. Your saved designs, webhook addresses and Poster API links work as before.',
          'Batch Edit asks before it sends. If a restart cuts a run off, the titles already done stay listed.',
          'The designer opens with the design from the title\'s poster plan.',
          'MediUX: you can follow one creator for the poster and another for the title cards. The tab shows who each piece follows.',
          'Preview and send works on several titles at once.',
        ],
      },
      {
        title: 'New',
        items: [
          'Without a TMDb key, Home and the send dialogs say that designs go on top of the poster your server has now.',
          'Overlays being drawn after a plan change show in the activity list, with Stop.',
          'Silo shares one poster between its libraries: the title page and send preview say which others a send changes.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Jellyfin and Emby: sending posters, logos and backdrops works again. Every send had failed since v2.2.0-beta.32.',
          'Sending says which servers got the poster and which didn\'t, and why. It used to say "Sent" either way.',
          'If Plex can\'t be reached, your other servers still get their poster.',
          'Failed sends show in Activity with their reason.',
          'Sorting a Jellyfin, Emby or Silo library no longer switches to Plex.',
          'Setup: a reload keeps your choices, and you can skip waiting for the artwork backup.',
          'Collections made with a Kometa design start with the collection\'s own name.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.2',
    date: '2026-12-30',
    sections: [
      {
        title: 'New',
        items: [
          'Home: recently sent posters, your numbers, what needs you and what runs next.',
          'A page for each title, with its poster plan, why it has this poster and what each server shows. Backdrop, logo, thumb art, square art, title cards and MediUX import are tabs there.',
          'Select on Movies and TV Shows: pick titles, see what will change and on which servers, then send.',
          'System, Tasks: one row per job and library, each with its own schedule.',
          'Saving an overlay or preset that titles already use first shows how many would change. You can save without sending.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'The menu is Home, Movies, TV Shows, Designs, Activity, System and Settings. Pick a library at the top of Movies or TV Shows; its other pages are under Library tools. Old addresses still work.',
          'Server status, running tasks and warnings are in the top bar.',
          'Settings has 8 sections, a search and a Show advanced switch. No option was removed.',
          'The first-run setup is four steps.',
        ],
      },
      {
        title: 'Good to know',
        items: [
          'Your settings, designs and posters are as you left them, and updating sends nothing.',
        ],
      },
    ],
  },
  {
    version: 'v2.3.0-beta.1',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'First step of the v2.3 redesign: shared colours, spacing and components for every page. The menu and the pages themselves are still where they were.',
          'Questions such as "Delete this backup?" open in a Simposter window instead of a browser pop-up. Where Simposter knows it, the window says how many titles and which servers are affected, and whether it can be undone. Escape cancels, and Cancel is selected first when something would be deleted or replaced.',
          'Errors and results that used to be browser pop-ups are now notifications in the corner.',
          'Every page starts with the same kind of title. Movies and TV Shows now have one too.',
          'The Inter font is part of Simposter, so the text looks the same on every device.',
        ],
      },
      {
        title: 'Good to know',
        items: [
          'Only the look changed in this version: posters, overlays, schedules and saved settings work as in v2.2.0-beta.33, and updating sends nothing.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.2',
    date: '2026-12-31',
    sections: [
      {
        title: 'Changed',
        items: [
          'The documentation has been checked and brought up to date, including the developer page on how Simposter is built and how a poster is made. Nothing in the app changed.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.1',
    date: '2026-12-31',
    sections: [
      {
        title: 'Changed',
        items: [
          'Updated backend libraries (FastAPI, python-multipart, APScheduler) and frontend build tools (Tailwind CSS, PostCSS, Prettier, eslint-plugin-vue, @vue/tsconfig, minimatch). Nothing changes in how Simposter works.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0',
    date: '2026-12-31',
    sections: [
      {
        title: 'Before you update',
        items: [
          'Once your database is upgraded to v2.2, v2.1.x can\'t read it. To go back, restore the upgrade backup Simposter makes (settings/simposter_<old version>.db.bak).',
        ],
      },
      {
        title: 'Added',
        items: [
          'Optional login in Settings > Security, with Simposter\'s own login page or your reverse proxy\'s (Authelia, Authentik). With the login on, webhooks need a webhook secret and the Poster API needs its key.',
          'The List view flags titles that should have overlays but don\'t, with Fix and This is fine, and a Needs a look filter. You can change poster plans from the List view too.',
          'Title cards upload as JPEG (quality 85) by default, and posters can be sent as JPEG if you turn it on.',
          'Download logs and a Debug package button on the Logs page.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Much faster Overlay Refresh and title cards, and TMDb answers are cached.',
          'A smaller database and cache: MediUX data is compressed, old History and logs are tidied daily, and only the newest 5 upgrade backups are kept.',
          'One set of poster plan names everywhere, a shorter first-run wizard, clearer logs and shorter docs.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Many editor, webhook and security fixes from the v2.2.0 betas. See CHANGELOG.md for all of them.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.34',
    date: '2026-12-30',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Jellyfin and Emby: sending posters, logos, backdrops and title cards works again. Every send had failed since v2.2.0-beta.32. Plex and Silo weren\'t affected.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.33',
    date: '2026-12-30',
    sections: [
      {
        title: 'Changed',
        items: [
          'Faster Overlay Refresh: presets, overlays and settings are read once per run instead of once per poster copy, a title\'s poster plan is decided once instead of once per server, and copies that look the same on Plex, Jellyfin and Silo share one render.',
          'Title cards: each server\'s sent-card records are read once per run, with a new index for each show\'s cards.',
          'TMDb answers are kept: missing seasons are asked about once a day instead of hundreds of times, and show details survive a restart.',
          'Maintainerr and Seerr data is fetched when it\'s over an hour old instead of on every run (Force and Refresh now still fetch it).',
          'The log shows each run\'s step and a progress line about every minute.',
          'Smaller database: MediUX answers are compressed, image fingerprints are stored as bytes, and overlay looks are kept once. Older rows are moved in the background after start-up, then the file is compacted once (201 MB to about 112 MB on a large library). History lines from overlay refreshes are kept 30 days.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Fewer "database is locked" errors when several jobs run at once: the database waits up to 30 s for a lock instead of 10 s.',
          'Don\'t go back to v2.1.x with this database: restore the upgrade backup instead.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.32',
    date: '2026-12-29',
    sections: [
      {
        title: 'New',
        items: [
          'Debug package on the Logs page: one .zip to send when you ask for help, with a cleaned copy of the database, the last two days of logs and the size of each cache folder. API keys, tokens, passwords, server addresses, IP addresses, e-mail addresses, usernames and the folders of your files are taken out.',
          'Logs: Level has a Warnings and errors choice.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Every log line has one category, with one name per service: Silo, Jellyfin, Emby and Plex lines that named a server had none, and lines with no tag get one too. Older log days get the same categories on the Logs page.',
          'Quieter logs: one line per overlay render (what was drawn and from which overlays), a title\'s poster plan only when it changes, TMDb\'s missing seasons and the overlay rule details at DEBUG. Each send says what it sent (a title card names its episode instead of "untitled item") and how long it took.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'The Level in the log settings now takes effect when you save it; it used to be saved and never used.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.31',
    date: '2026-12-29',
    sections: [
      {
        title: 'Changed',
        items: [
          'After you edit an overlay or a title card preset, the refresh Simposter offers only checks the title cards the edit can change, instead of every card that uses the preset. The offer says how many shows were left out. Cards not checked since this version are checked once more as before.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Overlay Refresh no longer reads every title card\'s kept copy from disk when nothing changed, and a card that would come out exactly the same isn\'t sent again.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.30',
    date: '2026-12-29',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Brings over dev\'s v2.1.24 (PR 130 by Xornop, thank you!).',
          'Title cards made without a TMDb key now use each episode\'s own still from your media server instead of the show\'s backdrop. If a card already replaced the still, Jellyfin or Emby looks it up again. Cards are still drawn several at a time.',
          'Overlay Refresh draws your overlays on a title card again after a metadata refresh on the server replaced its image.',
          'Batch Edit now works for shows without a TMDb key: it uses the posters your media server has.',
          'Maintainerr leaving dates no longer go missing on title cards and season posters when a show\'s TMDb or TVDB ids differ.',
          'The predicted size of a full backup now comes from your last backup, so it\'s much closer.',
          'A preset with its logo turned off now says No logo instead of Any.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.29',
    date: '2026-12-29',
    sections: [
      {
        title: 'Fixed',
        items: [
          'On a disk that can\'t make hard links (for example a Windows folder or an SMB share), cached copies are kept as separate files, as before. Nothing breaks, the log says so, and Simposter tries again on a later start in case you turn hard links on.',
        ],
      },
      {
        title: 'Docs',
        items: [
          'Files and folders explains how to check how much space the cache really takes, and what to do when hard links aren\'t supported.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.28',
    date: '2026-12-29',
    sections: [
      {
        title: 'Added',
        items: [
          'History shows title cards: a title card line\'s picture is its first card, and clicking it opens up to ten of the cards it sent. For a run of more than ten, Open the show shows every card. Lines from before this version have no cards.',
        ],
      },
      {
        title: 'Less disk space',
        items: [
          'History thumbnails are smaller (300px wide instead of 400px). The ones you have are shrunk once on the first start.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.27',
    date: '2026-12-29',
    sections: [
      {
        title: 'Less disk space',
        items: [
          'The clean copy of a title card is kept once when Plex and Jellyfin have the same card, instead of once per server. Copies you already have are shared on the first start.',
          'Copies kept for resending a poster are saved at JPEG quality 90 instead of 95 (same size in pixels), about 30% smaller, and the two copies of each poster are one file.',
          'Settings, Cleanup has a new Leftover title card bases category, for shows that are no longer in your library.',
          'Your file manager may still show the old sizes, since it counts shared files twice. du -sh shows the real size.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.26',
    date: '2026-12-29',
    sections: [
      {
        title: 'Changed',
        items: [
          'The docs are shorter: 63 pages became 30, one page per idea. Old page addresses still work and point to the new place.',
          'One Poster plans page explains the plan box, which plan a title gets, rules, Aura and other apps\' posters, and what\'s never touched. A new Common setups page has the four setups people ask for most.',
          'The Poster doctor has answers for "a title should have overlays but has none" and "a title has the wrong poster plan".',
          'The docs use the same plan names as the app, and say plainly that a Plex label rule beats a tag rule on a tie, and that a title whose rule stops matching follows the library default.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'A title whose label or tag rule stopped matching no longer says it is treated as "Full"; it says it follows the library default now.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.25',
    date: '2026-12-29',
    sections: [
      {
        title: 'Changed',
        items: [
          'Poster plans have one set of names everywhere: MediUX + overlays, MediUX no overlays, Simposter design, Server\'s poster + overlays, and Don\'t touch. A followed set still reads "MediUX: creator\'s set".',
          'Older, rarely used options are folded under Advanced. They still work and open on their own when in use: the library map, a rule\'s other pieces and Try a title, MediUX retrying and set switching, rendering and rate limits, custom file names, and the poster setup guide for every library.',
          'Radarr and Sonarr webhooks are set up on their card in Media Servers. Automation points there; making a webhook URL by hand is under Advanced.',
          'The rule order is said in one place: set by hand beats rules, and rules beat the library default. When two rules tie, a Plex label rule beats a tag rule, then the higher rule wins.',
          'The first-run setup is shorter. The Performance step is gone (its defaults suit most setups, and Settings has them), and each library shows one poster plan box. Rules and the other pieces are set later in Settings.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.24',
    date: '2026-12-29',
    sections: [
      {
        title: 'Added',
        items: [
          'A title that should have overlays but has none is flagged with the reason, like "Imported from MediUX without overlays" or "Sent without overlays: no preset with overlays". It shows in the List view (filter "Should have overlays, doesn\'t", and Needs a look) and in the editor\'s Poster plan card.',
          'Fix sends a flagged poster again with the overlays its plan wants, after one confirm. A set imported without overlays keeps being followed, now with overlays. "This is fine" stops flagging a title until its plan changes. Both work on ticked rows too.',
          'The editor\'s Poster plan card can set "If missing" for one title: the rule\'s or library\'s choice, Keep the server\'s, or any design preset.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Importing a MediUX set starts with "Poster overlays" ticked when the library\'s default plan draws overlays. Unticking it is still a normal choice, and such titles aren\'t flagged.',
          'A plan set by hand now remembers who set it (the editor, the list, an import, the setup wizard or Poster Import). Plans set by an older MediUX import are noted once, so those titles can be flagged and fixed.',
          '"Why this poster" says when MediUX is off, and when a MediUX title keeps the server\'s poster because no backup design is set.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.23',
    date: '2026-12-29',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A MediUX title that none of your ranked creators has yet now gets the library\'s design preset when its "If missing" was never set, whether or not scans make posters. Before, with scans off it got nothing and nothing said why.',
          'MediUX with overlays now sends the MediUX poster even when no preset with overlays is set, and says so. Once a preset with overlays is there, the next run sends it again with them. Before, nothing was sent at all.',
          '"If missing: Keep the server\'s" with overlays on now draws the plan\'s overlays on the server\'s poster, once.',
          'Webhooks and new Jellyfin or Emby items for "Server\'s poster + overlays" titles draw the same overlays as the first draw and Overlay Refresh: the preset last drawn, the tag rule\'s, the last one sent, then the library\'s. Before, they used the design preset.',
          'The "Send webhook posters to your media servers" switch in Settings, Automation now works. Before, only the WEBHOOK_AUTO_SEND environment variable counted, and it still wins when it\'s set.',
          'Titles that were skipped before this update wait for their own webhook or a plan change. The daily MediUX check, library scans, Overlay Refresh and the retry queue keep the older rules, so nothing is sent to a whole library at once.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.22',
    date: '2026-12-29',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A new show on Jellyfin or Emby now gets its poster from Sonarr\'s webhook. Simposter also looks for it by its TMDb and IMDb ids and by its name and year, keeps looking for about 10 minutes, and a lookup that gives up no longer blocks the show\'s next episode events.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.21',
    date: '2026-12-29',
    sections: [
      {
        title: 'Fixed',
        items: [
          'The Overlays box beside From in Settings, Libraries and in tag rules no longer cuts off preset names. It grows to fit the name, and moves under From when there isn\'t room.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.20',
    date: '2026-12-29',
    sections: [
      {
        title: 'Changed',
        items: [
          'Brings over dev\'s v2.1.14 and v2.1.17 to v2.1.21.',
          'One poster plan box in Settings, Libraries, in each tag rule and in the editor: From (MediUX, Simposter design, Server\'s poster or Don\'t touch), Overlays beside it for MediUX or the server\'s poster, and If missing under MediUX. "While MediUX has none" and "Fill gaps in followed MediUX sets" are now If missing.',
          'Overlays are drawn with the library\'s design preset even when scans don\'t make posters, and a title set to keep the server\'s poster with overlays gets them drawn about a minute later (once after updating for titles with none yet).',
          'A plan changed in the editor starts at once, with no Apply step. "Why this poster" says where the plan comes from, which tag won when two disagree, and when Simposter last sent the poster. Hover over a title in the List view to see it too.',
          'A "Server\'s poster" tag rule can pick which preset\'s overlays are drawn.',
          'A batch press runs once, even if the browser sends it again.',
          'Jellyfin-only setups no longer try to add Plex labels; clearer library artwork settings.',
          'Nothing you\'ve set changes, and nothing is sent again because of the update.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.19',
    date: '2026-12-28',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A movie your Jellyfin or Emby server knows only by IMDb id now gets a poster when no TMDb key is set. Batch Edit and webhooks draw the preset on the server\'s own poster instead of failing with "No TMDb ID found". Seerr\'s TMDb id is used when the movie was requested, and with a TMDb key it is matched on TMDb.',
          'No TMDb key set is no longer listed as "TMDb request failed" on the Logs page.',
          'Overlay Refresh now draws a changed Seerr requester picture, and requester names and pictures show on movies with no TMDb id. Posters with a requester picture are redrawn once on the first refresh after this update.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.18',
    date: '2026-12-28',
    sections: [
      {
        title: 'Added',
        items: [
          'Title card uploads: Settings > Output now has a format for title cards on their own, JPEG (default) or PNG, with its own quality (85 by default; TitleCardMaker uses about 70). Posters keep their own setting, PNG by default.',
          'A 1920x1080 title card goes up as a JPEG of about 350 KB instead of a PNG of about 2 MB, so cards upload faster and take less room on your server.',
          'It covers every title card send: Batch Edit, MediUX, cards sent by hand, webhooks and Overlay Refresh. A card that is already a smaller JPEG goes as it is.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Title cards now go as JPEG at 85 on existing installs too. Pick PNG under Title card uploads to keep them lossless.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.17',
    date: '2026-12-28',
    sections: [
      {
        title: 'Added',
        items: [
          'Download logs: a Download button on the Logs page saves the day you\'re viewing as a .log file, or every kept day as one .zip, so you can send a log from your phone or any device without opening the log folder.',
          'Keys, tokens and passwords are hidden in the downloaded copy, so it\'s safe to attach to a bug report.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.16',
    date: '2026-12-28',
    sections: [
      {
        title: 'New',
        items: [
          'List view: click a title\'s poster plan to change it, or tick titles and set the plan for all of them from the bar at the bottom.',
          'A poster you sent by hand that the plan will replace shows "Will be replaced" (MediUX) or "Can be replaced" (Simposter design), with a Keep mine button.',
          'An Overlays column names the overlay preset on the poster, the seasons and the title cards, and says "none yet" when the plan adds overlays that aren\'t drawn.',
          'Filter the list by overlay preset, and use Needs a look to see only the titles that need you.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'The Rules column shows the rule that decides the plan. +N opens every matching rule with what it decides for that title.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.15',
    date: '2026-12-28',
    sections: [
      {
        title: 'Fixed',
        items: [
          'MediUX imports with overlays now send season posters the overlay preset draws nothing on, as the set made them. Before, they weren\'t sent and each one showed as a "preset has no overlays" error on every server.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Logs page: Problems starts closed, and your open or closed choice is remembered in this browser.',
          'Problems groups the same kind of line on different shows and servers into one row with a count.',
          'TMDb not having a season yet is logged as a note, not a "TMDb request failed" warning.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.14',
    date: '2026-12-28',
    sections: [
      {
        title: 'Faster',
        items: [
          'Title cards for a whole show go out several times faster: the next cards are drawn while earlier ones upload, and each card goes to all your servers at the same time.',
          'Batch Edit\'s Title cards mode shows which card it is on ("card 120 of 278"), and the bar moves during a big show.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.13',
    date: '2026-12-28',
    sections: [
      {
        title: 'New',
        items: [
          'Custom text can use {season name}: the season\'s own name, such as "Murder House". A season without one gets "Season 1".',
        ],
      },
      {
        title: 'Changed',
        items: [
          '{season} is now always "Season 1" (or "Specials"), in Batch Edit and webhooks as well as the editor. Use {season name} if you want the name on your posters.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.12',
    date: '2026-12-28',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Shows Plex knows only by TVDB id keep their artwork, MediUX sets and title cards after you open them in the editor.',
          'The first scan no longer picks the wrong movie when Plex lists two TMDb ids. If a title has the wrong artwork, scan its library again.',
          'Batch Edit says so when a show\'s posters fail, and keeps that show ticked so you can run it again.',
          'Save to disk in the movie editor uses the library\'s folder, and shows up in History.',
          'Saving square art or thumb art to disk no longer replaces the saved poster.',
          'Opening another show in the editor no longer starts with the last show\'s poster, and Back after a search shows the title\'s own library.',
          'Batch Edit no longer changes the current logo shown on the Logos page unless it sends one.',
          'Season thumbnails show in the editor for Jellyfin, Emby and Silo.',
          'The editor starts on the same logo Batch Edit uses.',
          'The logo and backdrop editors show the current artwork when opened from a title.',
          'Square art, thumb art and Plex label choices are hidden when you have no server that uses them.',
          'The activity pill no longer covers buttons at the bottom of the page.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.11',
    date: '2026-12-28',
    sections: [
      {
        title: 'Changed',
        items: [
          'Includes dev\'s v2.1.11 to v2.1.13: same size for every logo, Batch Edit for shows with only a TVDB id, and TMDb ids for those shows.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.13',
    date: '2026-12-28',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A show your media server knows only by its TVDB id now gets its TMDb id from TMDb when a scan, a webhook or Batch Edit sees it, so title cards, MediUX and sending a poster to the same show on your other servers work for it. Existing shows pick it up on the next scan.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.12',
    date: '2026-12-28',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Batch Edit no longer fails a show that has only a TVDB id (common on Jellyfin for a new show). It finds the show on TMDb by its TVDB id, or uses TVDB and Fanart art when TMDb has no match.',
          'Make posters is no longer greyed out after a Batch Edit run until you leave the page. Titles that failed stay ticked with their preset, so you can run them again.',
          'Batch Edit shows the Plex box only when the library has a Plex server.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.11',
    date: '2026-12-27',
    sections: [
      {
        title: 'Added',
        items: [
          'Network and streaming logo layers have a Same size for every logo option: a long wordmark and a square logo get the same area, so no logo looks much bigger than another. The starter logo overlays use it.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'A streaming service sold as another service\'s channel, such as HBO Max Amazon Channel, now shows the service\'s own logo instead of a stacked channel logo.',
          'The starter overlays that ship with Simposter (Ratings & info pills, Awards season, Spoiler blur) use the new, slimmer sizes from simposter-assets.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.10',
    date: '2026-12-27',
    sections: [
      {
        title: 'Security',
        items: [
          'While the login is on, the Poster API needs its key: with none set, its requests are refused. Set a key on the Poster API page and add it to the address in the apps that use it.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.9',
    date: '2026-12-27',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings → Security: the proxy field is now "Reverse proxy IP (NPM, Traefik…)", with a note that it\'s the proxy\'s IP, not your domain. Your domain goes in Public address.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.8',
    date: '2026-12-27',
    sections: [
      {
        title: 'Added',
        items: [
          'Public address in Settings → Security: enter the name you reach Simposter by through your reverse proxy, and you no longer need the ALLOWED_HOSTS container variable while the login is on.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.7',
    date: '2026-12-27',
    sections: [
      {
        title: 'Security',
        items: [
          'Fixes from an audit of the login and reverse proxy code. If you use the login, update.',
          'While the login was off, anyone on your network could remove its saved password through Local Assets. Fixed.',
          'A crafted login link could send you to another site after logging in. Fixed.',
          'The login stays on when its settings file can\'t be read, and the proxy method refuses headers that every request has.',
          'Stronger password hashing, a Secure cookie behind any https proxy, and no typed user names in the log.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Settings → Security: list your reverse proxy with Simposter\'s own login page too, so failed logins only lock out the visitor who made them.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.6',
    date: '2026-12-27',
    sections: [
      {
        title: 'Removed',
        items: [
          'The API key for scripts in Settings → Security. The webhook secret and the Poster API key are unchanged.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.5',
    date: '2026-12-27',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings → Security: the login\'s user name, password and proxy settings only appear once Ask for a login is ticked.',
          'The API key for scripts only appears while the login is on.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.4',
    date: '2026-12-27',
    sections: [
      {
        title: 'Added',
        items: [
          'Settings → Output: Send posters to media servers as JPEG (off by default). About 6 times smaller on the server; very sharp text can show faint smudging up close.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.3',
    date: '2026-12-27',
    sections: [
      {
        title: 'Changed',
        items: [
          'While the login is on, webhooks need a webhook secret (Settings → Automation). Without one they are refused.',
          'Only the newest 5 database copies made before upgrades are kept. Copies made before a restore stay.',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.2',
    date: '2026-12-27',
    sections: [
      {
        title: 'Fixed',
        items: [
          'This test build now includes the newest dev changes (docs visual guides, starter tests).',
        ],
      },
    ],
  },
  {
    version: 'v2.2.0-beta.1',
    date: '2026-12-27',
    sections: [
      {
        title: 'Added',
        items: [
          'Optional login in Settings → Security (off by default): Simposter\'s own login page, or your reverse proxy\'s login, plus an API key for scripts. Webhooks and the Poster API keep working.',
        ],
      },
      {
        title: 'Security',
        items: [
          'Images in shared overlay files must be real PNG, JPEG or WebP images, so a shared file can\'t carry a script.',
          'With the login off, Simposter only answers to home-network addresses. Add your own domain to ALLOWED_HOSTS.',
          'Safer image fetching and SVG drawing, and security headers on every response.',
        ],
      },
      {
        title: 'Faster and smaller',
        items: [
          'TV List view, vignette, font loading, History and library scans are faster, and replies are gzipped.',
          'The first page loads half the JavaScript.',
          'Resend copies of sent posters take about half the disk space, and old logs are trimmed every day.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.10',
    date: '2026-12-27',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Tests for the Ratings & info pills and Spoiler blur starters use the copies that ship with Simposter, so a change in simposter-assets can no longer break the build.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.9',
    date: '2026-12-27',
    sections: [
      {
        title: 'Docs',
        items: [
          'The docs site has visual guides: The big picture (diagrams you can click), What should I use? (question-by-question guides), a Poster doctor in Troubleshooting, clickable tours of the main screen and the poster editor, and a Starter overlay gallery.',
          'Every diagram in the docs can be opened full screen, and the How it works diagrams link to their pages.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.8',
    date: '2026-12-27',
    sections: [
      {
        title: 'Changed',
        items: [
          'Logos are back to the transparent set in simposter-assets, for network and streaming logo layers and for studio, network and streaming badges. TMDb\'s logos often had a background.',
          'Help → Credits names where the logos come from and their licence (CC BY-SA 3.0 US).',
        ],
      },
    ],
  },
  {
    version: 'v2.1.7',
    date: '2026-12-26',
    sections: [
      {
        title: 'Changed',
        items: [
          'Studio, network and streaming badges in logo mode now use TMDb\'s logos. The mode is called TMDb logo (it was Simposter Asset).',
        ],
      },
    ],
  },
  {
    version: 'v2.1.6',
    date: '2026-12-26',
    sections: [
      {
        title: 'Changed',
        items: [
          'Network and streaming logos in overlays now come from TMDb, as TMDb lists them for each title. Studio badges are unchanged.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.5',
    date: '2026-12-26',
    sections: [
      {
        title: 'Added',
        items: [
          'Starter overlays: Show on one of your own movies or shows. Every picture is drawn on that title with its own values, so you see what an overlay adds before you add it.',
          'Starter overlays: a Community group with overlays other Simposter users shared, and who made each one.',
          'Submit to simposter-assets asks for your GitHub account and puts everything in one folder named after it. The picture can be the overlay on one of your own titles.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.4',
    date: '2026-12-26',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A title with no poster art on TMDb or Fanart yet said it would retry but was never queued. It now goes into the retry queue as No poster art yet, from Batch Edit, webhooks and the new-title scan, and is tried again until art exists.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.3',
    date: '2026-12-26',
    sections: [
      {
        title: 'Added',
        items: [
          'Starter overlays you added now say Update available when there\'s a new version, on the Overlays page and in Starter overlays, where Update replaces the old Replace button. Keep mine keeps your own copy.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.2',
    date: '2026-12-26',
    sections: [
      {
        title: 'Changed',
        items: [
          'Layer queues are now stacks: they start at a corner and go down, up, right or left, with a space you set between layers. A layer that isn\'t shown leaves no gap, and the order is the layer list\'s order.',
          'Distances on the Position tab are in pixels of a 1920×1080 title card or thumb art (posters stay 2000×3000).',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Premiere and finale flags: series premieres, specials and season finales are worked out correctly, and the real show preview uses the picked episode\'s own air date and flag.',
        ],
      },
    ],
  },
  {
    version: 'v2.1.1',
    date: '2026-12-26',
    sections: [
      {
        title: 'Added',
        items: [
          'Starter overlays from Simposter, with a picture of each and tabs for posters, title cards and backdrops: ratings and info pills, awards season, network and streaming logos, library flags, Leaving soon, show status, quality corner and episode overlays.',
          'New values for text and rules, such as runtime, subtitles, audio language, awards, HDR and Atmos, the next episode date and episode ratings.',
          'Spoiler blur for title cards until a chosen person has watched the episode.',
          'Poster looks (duotone and halftone) and the title behind the subject (an opt-in add-on).',
          'Layer queues in the overlay editor, Where used on each overlay card, and Submit to simposter-assets to share an overlay.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'If you set an OMDb key in a 2.1.0 beta and saved Settings on v2.0.3, enter it again in Settings > Ratings & Lists.',
        ],
      },
    ],
  },
  {
    version: 'v2.0.3',
    date: '2026-12-24',
    sections: [
      { title: 'Changed', items: ['The 2.1.0 betas (Ratings & info pills, poster looks and the 3D logo, spoiler blur) moved to their own test image, v2.1-test, so the dev image stays steady. They come back to dev when 2.1.0 is ready.'] },
      { title: 'Fixed', items: ['If you ran a 2.1.0 beta: overlays and rules from the beta starters stay hidden here instead of showing on every poster or title card, and this note shows once.'] },
    ],
  },
  {
    version: 'v2.0.2',
    date: '2026-12-24',
    sections: [
      { title: 'Changed', items: ['The docs website now has its version picker live: the stable docs open by default and the dev docs are one click away. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v2.0.1',
    date: '2026-12-24',
    sections: [
      { title: 'Added', items: ['The docs website gets a version picker: stable docs for the latest image and dev docs for webui-overhaul-dev. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v2.0.0',
    date: '2026-12-24',
    sections: [
      {
        title: 'Changed',
        items: [
          'Simposter v2 is now the stable release: the latest image moves from v1.8 to v2.0.0. Nothing changes for installs already on webui-overhaul-dev.',
          'Coming from v1.8? The Upgrading page in the docs now says to make a Full backup first and how to go back to v1.8 (the v1.8-stable image) if you need to.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.180',
    date: '2026-12-24',
    sections: [
      { title: 'Added', items: ['The docs website has a new How it works tab: flowcharts of what Simposter does when a webhook, a scan, Batch Edit or a retry runs, including poster plans, MediUX, fallbacks and upgrades. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.179',
    date: '2026-12-24',
    sections: [
      {
        title: 'Added',
        items: [
          'A new starter title card preset, simposter-titlecardcoded: the simposter-titlecard look with the episode code (S01E05) under the episode name, using the second text box. Get it with Presets \u2192 Import \u2192 Import Simposter defaults.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.178',
    date: '2026-12-24',
    sections: [
      { title: 'Fixed', items: ['A few lists on the docs website showed as numbered steps by mistake. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.177',
    date: '2026-12-24',
    sections: [
      { title: 'Changed', items: ['The docs website is easier to scan: long paragraphs are now tables, lists and diagrams, and the comparison with Posterizarr is up to date. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.176',
    date: '2026-12-23',
    sections: [
      { title: 'Changed', items: ['The docs website has screenshots for the last few pages that had none: the v2 tour, Silo, the Retry Queue and collections. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.175',
    date: '2026-12-23',
    sections: [
      { title: 'Changed', items: ['The docs website has new screenshots of the current version, including pages that had none, like Backups and Title cards. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.174',
    date: '2026-12-23',
    sections: [
      { title: 'Added', items: ['A script that takes the docs website\'s screenshots from a demo setup with made-up titles. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.173',
    date: '2026-12-23',
    sections: [
      { title: 'Changed', items: ['The README on GitHub is now short and points to the docs website for everything else. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.172',
    date: '2026-12-23',
    sections: [
      { title: 'Changed', items: ['The Help page\'s Docs button (it was called User guide) opens the new docs website.'] },
    ],
  },
  {
    version: 'v1.9.171',
    date: '2026-12-23',
    sections: [
      { title: 'Changed', items: ['The Simposter docs are now online at pjgithub9.github.io/Simposter, with search. No changes in the app itself.'] },
    ],
  },
  {
    version: 'v1.9.170',
    date: '2026-12-23',
    sections: [
      {
        title: 'Added',
        items: [
          'The docs are reorganized into short pages and set up as a searchable website: getting started, every page of the app, overlays, servers and automation, a settings reference and troubleshooting. New pages cover title cards, backups and upgrading to v2. No changes in the app itself.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.169',
    date: '2026-12-22',
    sections: [
      {
        title: 'Added',
        items: [
          "Title cards can have a second text box, with its own text, font, size, weight, color, case, letter spacing and position. Use it for the episode name big and the episode code small, or anything else. Turn it on in the title card designer under Text \u2192 Second text box; its box shows on the preview as Text 2. A style you leave empty follows the main text, and both share the shadow and outline. Existing title card presets look the same until you turn it on.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.168',
    date: '2026-12-22',
    sections: [
      { title: 'Changed', items: ['Simposter v2 is now on the webui-overhaul-dev branch. Coming from v1.8, your settings, presets and posters carry over, and a short tour shows what changed.'] },
    ],
  },
  {
    version: 'v1.9.167',
    date: '2026-12-22',
    sections: [
      { title: 'Changed', items: ['The welcome tour, What\'s new and Settings now say "Simposter v2" instead of "Simposter 2".'] },
    ],
  },
  {
    version: 'v1.9.166',
    date: '2026-12-22',
    sections: [
      {
        title: 'Fixed',
        items: [
          "If Simposter restarts during the setup's artwork backup, a message now says your existing titles weren't done, and the unfinished copy shows as \"Stopped early\" in Backup & Restore, where you can delete it.",
          "Settings \u2192 Media Servers: removing an older webhook before adding the new one no longer loses its preset. Libraries without a design preset take it over.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.165',
    date: '2026-12-22',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Setup wizard: your existing posters are only replaced when the artwork backup really saved them. A title whose artwork couldn't be saved is left as it is, and if the backup doesn't start or finish, nothing is changed. A message says what was left alone.",
          "Switching from an older webhook to one per library keeps the look: a library with no design preset now takes over the preset the older webhook used. Libraries that still have none are marked in the v2 tour and in Settings \u2192 Libraries.",
          "Setup wizard: a change you make after going Back from a later step is now saved.",
          "A new title whose poster comes from a boxset you follow also gets its library's backdrop and thumb art.",
          "Settings \u2192 Libraries: Discard no longer leaves \"Unsaved Changes\" on when Labels to remove was empty.",
          "Restoring title cards no longer writes \"duplicate column name\" errors to the log.",
          "The v2 tour's last page reads as proper sentences.",
        ],
      },
      {
        title: 'Added',
        items: [
          "The wizard's Radarr & Sonarr step says that something downloaded before you press Finish may already get a poster.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.164',
    date: '2026-12-21',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Updated libraries: FastAPI, Uvicorn, Apprise, pydantic-settings, PyYAML and Vue Router, plus build tools (the same updates as main v1.8.105 and v1.8.106). No changes to how the app works.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.163',
    date: '2026-12-21',
    sections: [
      {
        title: 'Changed',
        items: [
          "Library settings \u2192 Artwork \u2192 Backdrop now works like Thumb art: pick \"Simposter design\" under From, then the backdrop preset under Preset. \"TMDb (first textless)\" sends the backdrop as it is. With MediUX (auto pick), Until then can make the backdrop with one of your backdrop presets. Libraries set up with a backdrop preset in v1.9.161 show as Simposter design with that preset, and nothing about what they send changes.",
          "Batch Edit: the backdrop choice next to Backdrops reads \"Backdrop: TMDb, as it is\" or the backdrop preset's name.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.162',
    date: '2026-12-21',
    sections: [
      {
        title: 'Changed',
        items: [
          "Collection posters never get overlays, whether you make them with a poster preset, a Collection (Simposter) preset or Kometa. The editor hides Overlays for collections, Collection (Simposter) presets have no Overlays tab, and a collection poster is drawn without overlays even if its preset has some.",
          "Overlay Refresh no longer tracks or redraws collection posters. Collections it was tracking are dropped from it on its next run.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.161',
    date: '2026-12-21',
    sections: [
      {
        title: 'New',
        items: [
          "Presets → Backdrop: presets for a title's backdrop, the wide background every server shows (Plex, Jellyfin, Emby and Silo). A new one starts as the plain backdrop, and the backdrop designer adds a fade, vignette, grain, logo, text or thumb art overlays on the same 16:9 canvas as thumb art. Pick one under a library's Artwork (Backdrop, Design) for automatic sends, or next to Backdrops in Batch Edit. Without one, backdrops are sent as they are. MediUX backdrops always go as the creator made them.",
          "Presets → Collection (Simposter): saved looks for collection posters you make in the poster editor, kept apart from your poster presets. Start one from a poster preset on the Presets page, or open a collection, choose Simposter and click Save As. The editor lists collection presets first for collections, and poster presets still work there. Collection posters are still only made by hand: no webhook or scan touches them.",
        ],
      },
      {
        title: 'Changed',
        items: [
          "Boxsets: with Follow boxset ticked, the button reads \"Apply and follow boxset\". How many titles it applies to is in its tooltip.",
        ],
      },
      {
        title: 'Fixed',
        items: [
          "Settings → Libraries: ticking or unticking a Plex label under \"Labels to remove when sending to Plex\" now marks the library Unsaved like any other change (the section and side menu show it, closing asks to save), and Discard puts the labels back as saved.",
          "The thumb art editor's preset list no longer offers title card presets as poster presets.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.160',
    date: '2026-12-21',
    sections: [
      {
        title: 'New',
        items: [
          "Setup wizard, Your existing titles: \"Back up the artwork your servers have now\" (ticked on a new install) saves every library's posters, season posters, logos, backdrops, square art and thumb art, and with \"Include episode title cards\" every episode's title card, before Simposter changes anything. The step shows a rough size and your free space. It runs in the background after Finish, and the existing-titles run of each library waits for its backup.",
          "Backup / Restore, Full backups: every library's artwork in one copy that later backups never overwrite. The wizard's copy is called Before Simposter, and \"Back up everything now\" makes another. Restore the titles you tick, one library or everything, choosing which kinds of art; each file goes back to the item it came from.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.159',
    date: '2026-12-21',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Library scans make no automatic posters until the setup wizard is finished. Before, the wizard's own scan could start making posters while you were still on the later steps, before the TMDb key, presets and your choice for the titles already there were saved.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.158',
    date: '2026-12-21',
    sections: [
      {
        title: 'Changed',
        items: [
          "Setup wizard → Performance: \"Send the saved copy (faster)\" is now the default for new installs. Existing installs keep the choice they have.",
        ],
      },
      {
        title: 'Fixed',
        items: [
          "New titles only: a library's first Plex scan now only records the titles already there. Before, on a new install the first scan could count every title as new and make a poster for each one, even with New titles only picked. The same goes for a Plex library added later. Jellyfin, Emby and Silo scans already worked this way.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.157',
    date: '2026-12-20',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Setup wizard: when Radarr or Sonarr can't reach Simposter to add its webhooks, the Group settings step now says which and why, and the Finish page reminds you. Before, a short-lived message was easy to miss.",
          "Welcome to Simposter 2 tour: the Radarr and Sonarr step is now the same as the wizard's. You can add both Radarr and Sonarr, tick the libraries each one serves, and add a webhook for each library.",
          "Settings → Media Servers → Webhooks: the Simposter address starts as the one your existing webhooks use, not your browser's.",
          "Clearer wording in a few Radarr/Sonarr webhook messages.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.156',
    date: '2026-12-20',
    sections: [
      {
        title: 'Changed',
        items: [
          "Settings → Media Servers: each Radarr and Sonarr card has a Libraries list. Tick the libraries it serves there. Each library uses one Radarr or Sonarr, so ticking one that's on another moves it, and unticking it leaves it with none.",
          "The webhook dropdowns on the card are gone. Each ticked library gets its own webhook, drawn with its library's design preset: Add webhook adds the missing ones, and once a Radarr or Sonarr has webhooks, saving after a tick or untick moves or removes that library's webhook.",
          "A library's page (Rules) shows its Radarr or Sonarr with its address and an Edit link to the card, instead of a dropdown. Its rules still use that one's tags.",
          "Setup wizard: the Radarr & Sonarr step has the same Libraries checkboxes, and the Group settings step shows what you ticked.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.155',
    date: '2026-12-20',
    sections: [
      {
        title: 'Changed',
        items: [
          "Changed Outside Simposter now tells you when a collection poster is changed on your server. Collection posters are made by hand, so Simposter only lists it (and notifies you if you chose notify or put back) and never puts one back on its own.",
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Setup wizard: with "Add a webhook for each library" ticked and no Simposter address, Next now asks for the address instead of moving on and adding no webhooks.',
          "Switching to one webhook per library: if one Radarr or Sonarr can't be reached, the others still switch over, and the message says which one failed. That one keeps its older webhooks.",
          "Settings → Media Servers: says why Add webhook is greyed out when the Simposter address is missing.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.154',
    date: '2026-12-20',
    sections: [
      {
        title: 'Security',
        items: [
          "An image download now goes to the exact address Simposter's safety check approved. Before, a site could pass the check with a public address and then point the download at a device on your home network.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.153',
    date: '2026-12-19',
    sections: [
      {
        title: 'Faster',
        items: [
          "Image downloads look up the site's address once every two minutes instead of four times per image. On a network whose DNS sometimes stalls, each extra lookup could add 5 seconds to a preview.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.152',
    date: '2026-12-19',
    sections: [
      {
        title: 'Faster',
        items: [
          "Picking a white logo remembers each logo's colour, so previews and thumb art previews no longer download and check the same logos every time.",
        ],
      },
      {
        title: 'Changed',
        items: [
          'The preview log line now says how long choosing the art and drawing took, and a slow image download is logged with its size.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.151',
    date: '2026-12-19',
    sections: [
      {
        title: 'Faster',
        items: [
          "Previews no longer wait for MDBList lists that are due a refresh: the saved copy is used and the list is refreshed in the background, like the other list services. Overlay Refresh still gets the latest lists first.",
          'Batch Edit sends one preview after you change the template, preset or title, instead of one per change.',
          'If the same preview is asked for again while it is still being drawn, both get the one picture instead of drawing it twice.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.150',
    date: '2026-12-19',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Changed Outside Simposter: putting back a poster on Jellyfin, Emby or Silo no longer fails with "No cached poster" when the poster was first made for Plex. Simposter draws it again instead.',
          "Following a MediUX set: the log now says what each error was, not just how many.",
        ],
      },
      {
        title: 'Faster',
        items: [
          'Overlay Refresh draws a poster once for all your servers instead of once per server, so a big refresh (like a daily countdown overlay) takes about a third of the time.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.149',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          'Overlays: the Poster, Title card and Thumb art tabs are bigger and sit on their own row under Your overlays, styled like the Settings tabs.',
          'Overlays: Scheduler and Advanced (live Kometa files) are open by default, as full sections like the others.',
          'Live Kometa files: each file is a clearer card, with its buttons shown as buttons and a dot beside its status.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.148',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Radarr/Sonarr webhooks are never added next to an older webhook for every library, so a title is never sent twice. A note says how to switch that Radarr/Sonarr to one webhook per library.',
          "Changing a library's Radarr/Sonarr in Settings only moves that library's webhook.",
          'Setup wizard: a library moved to another Radarr/Sonarr takes its webhook with it, even with the webhook tick off.',
          'Setup wizard: a changed Simposter address also updates your existing webhooks, and http:// is added if you leave it out.',
          'Setup wizard: the address field no longer depends on which Radarr/Sonarr answered last, and says when they use different addresses.',
          'The note after a webhook change says exactly what was added, moved or removed.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.147',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Presets: when you have no thumb art (or title card) overlays yet, a preset's Overlays tab says so and links straight to the right part of the Overlays page.",
          'The Overlays tab on a preset shows how many overlays it carries.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.146',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          "The wizard checks older webhooks again before removing them, so a library you moved never ends up without one",
          'Unticking "Add a webhook for each library" now adds none',
          'The wizard shows the address your webhooks already use, and uses yours if you change it',
          'The "On Import is off" warning is back in the wizard',
          "Changing a library's Radarr/Sonarr in Settings moves its webhook when you save",
          "A library's webhook can only go in the Radarr/Sonarr it uses; addresses show their path too",
        ],
      },
    ],
  },
  {
    version: 'v1.9.145',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          'The wizard\'s Radarr/Sonarr step only connects them now, each shown with its address (host:port); one tick adds a webhook for each library after the next step',
          'Each library uses exactly one Radarr or Sonarr: "Not linked" is gone, and a new library starts on the first enabled one',
          'Radarr/Sonarr lists in the wizard and Settings show "Name (host:port)" so you can tell them apart',
          'Older Simposter webhooks can be ticked for removal in the wizard; they go once the new per-library ones are in',
        ],
      },
    ],
  },
  {
    version: 'v1.9.144',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Older webhooks (no library in the address) search Plex first, then your Jellyfin/Emby libraries, so Jellyfin-only titles get their poster',
          "A title found earlier no longer stops the older webhook on a later download when every library's webhook misses",
          'A library webhook that arrives after the older one already ran for a title is skipped, so nothing is drawn twice',
          'The setup wizard reads switched-off Radarr/Sonarr webhooks too, so unlinked libraries keep their webhook',
          'Webhook docs and hints: "first enabled" Radarr/Sonarr, per-library test address, 401 for a wrong secret',
        ],
      },
    ],
  },
  {
    version: 'v1.9.143',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Re-running the setup wizard no longer leaves a library you moved to another Radarr or Sonarr without a webhook.",
          "A kept older webhook no longer draws a title a second time when one library's webhook missed it.",
          "Setting a library back to Not linked removes its webhook from the Radarr or Sonarr that no longer serves it.",
          "A webhook for a library that's gone searches every library instead of blocking the title.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.142',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          "Re-running the setup wizard moves a library's webhook when you link the library to another Radarr or Sonarr.",
          "A library that isn't linked gets its webhook from the first Radarr or Sonarr only, and the wizard says so.",
          "Webhooks with a library id in their address are recognised, and a title still gets its poster when a kept older webhook was skipped.",
          "The webhook URL maker in Settings, Automation now needs a library.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.141',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          'An older Simposter webhook kept next to the per-library ones no longer draws a title twice.',
          "Libraries not linked to a Radarr or Sonarr get a webhook from the first one, and the wizard moves webhooks to match the links you set.",
          "With one Radarr for two libraries, the other library's webhook stops quietly instead of logging an error.",
          "Settings, Automation's webhook address uses the library's id, and older addresses by name are recognised.",
          'MediUX title cards with no creators ranked also work for shows whose poster is from MediUX.',
          "Wizard re-runs keep each library's Radarr/Sonarr link; Set up webhooks no longer needs a default preset.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.140',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          "Radarr and Sonarr get a webhook for each library, named after it. There's no all-libraries webhook any more; older ones keep working and are offered for removal.",
          "The wizard's last page lists the presets you really have and names your default poster preset.",
        ],
      },
      {
        title: 'Fixed',
        items: [
          "The wizard's title card and thumb art ticks name the preset they use, and stay off without one. Silo shows the thumb art tick when it sends thumb art as the backdrop.",
          'MediUX title cards with no creators ranked take the most popular set that has title cards.',
          "What's new no longer pops up right after the v2 tour, and the tour's preset import keeps starter presets you edited.",
          'Saving the scan schedule starts or stops it right away, and it keeps running after a restart.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.139',
    date: '2026-12-18',
    sections: [
      {
        title: 'Added',
        items: [
          "The setup wizard's look step can turn on title cards for new episodes, thumb art and backdrops.",
          'The wizard can rank MediUX creators when a library uses MediUX, and has a Silo switch to send thumb art as the backdrop.',
          'After adding one webhook for every library, Radarr/Sonarr setup offers to remove your older webhooks.',
          "What's new remembers the last version you saw on the server, so it doesn't show again in another browser.",
        ],
      },
      {
        title: 'Changed',
        items: [
          "The wizard's group settings show one line per library, with Walk me through it and Edit.",
          'TVDB is optional in the wizard. Skip setup still imports the starter presets.',
          'MediUX (auto pick) with no creators ranked takes the most popular set.',
          "A preset named in a webhook address now wins over the library's preset.",
          'The v2 tour names the two scheduling changes and only ticks starter presets for Simposter-design libraries.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Re-running the wizard no longer overwrites starter presets you changed.',
          'The poster setup guide no longer pops up right after the wizard.',
          'Upgrading from v1 no longer changes where TV posters are saved.',
          'Radarr and Sonarr webhooks for the same id no longer share a cooldown.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.138',
    date: '2026-12-18',
    sections: [
      {
        title: 'Added',
        items: [
          'Import from MediUX can fill missing thumb art with a thumb art preset or the rule\'s or library\'s choice (Jellyfin and Emby).',
          'A short note on thumb art versus backdrops where you pick them: the backdrop is the wide background on every server; thumb art is the wide tile Jellyfin and Emby show in rows, and Plex has none.',
        ],
      },
      {
        title: 'Changed',
        items: [
          '"What the import will do" is a few short lines now.',
          'Movie libraries no longer mention title cards in Import from MediUX.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.137',
    date: '2026-12-18',
    sections: [
      {
        title: 'Added',
        items: [
          'Overlays on the thumb art Jellyfin and Emby already have: in a library\'s Artwork box, set Thumb art to Keep the server\'s and pick Overlays from a thumb art preset, or do it per label or tag rule. Overlays are always drawn on a clean copy, and turning it off puts the server\'s image back. Thumb art Simposter made itself is left alone.',
          'Overlay Refresh has a Thumb art part with its own buttons, and a scheduled refresh runs it after posters and title cards.',
          'Saving a thumb art preset or overlay offers to refresh the titles that use it.',
        ],
      },
      {
        title: 'Removed',
        items: ['Batch Edit > Title cards: Check overlays is gone. The library\'s Overlay Refresh does the same.'],
      },
    ],
  },
  {
    version: 'v1.9.136',
    date: '2026-12-18',
    sections: [
      {
        title: 'Added',
        items: [
          'Thumb art overlays: make them in Overlays, under Thumb art overlays, with a 16:9 preview. Pick them for a thumb art preset on the Presets page or in the thumb art designer (Extras). They go on all thumb art made with the preset, with each title\'s own values.',
          'With UI animations on, History rows slide in when the page opens.',
        ],
      },
      {
        title: 'Changed',
        items: ['The UI animations setting is now in Settings > Performance.'],
      },
      {
        title: 'Fixed',
        items: ['Batch Edit > Title cards: the preview shows the show\'s first episode card made with the picked preset, instead of the poster.'],
      },
    ],
  },
  {
    version: 'v1.9.135',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          'Thumb art and title cards work without a TMDb API key: the designers, the Thumb art window and Batch Edit use the backdrop and logo your media server already has, and say so. This fixes "Couldn\'t load images (error 400)".',
          'Title card episode images still need TMDb, so without a key title cards use the show\'s backdrop.',
          'When neither TMDb nor your media server has a backdrop, the message now says that plainly.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.134',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          'More animations, with Settings > Advanced > UI animations on: buttons give under a press, Batch Edit\'s mode cards lift, its bottom bar slides up and its count pops, and a light sweeps across a running import.',
          'Batch results slide in as each title finishes, the closing line glows, and errors give a small shake.',
          'Unsaved marks pop in and a changed library section\'s amber edge draws in; the Saved line in Settings rises in with a glow.',
          'Settings sections fade in, the accent bar beside the open page grows in, list rows and title cards appear a few at a time, and success ticks draw themselves.',
          'Batch Edit\'s Import button keeps its progress line to one line while it runs.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.133',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          'The MediUX import now shows which title it\'s on and what it\'s doing (finding a set, sending the poster, title cards and so on), and ends with what it did: how many got a set, were filled or skipped, and how many pieces were sent.',
          'A library\'s walkthrough step "When should new shows get their artwork?" is now "What happens when a new show is added?", with plainer options. The poster switch only shows for Simposter design posters, since MediUX and server posters are always sent for new titles.',
          'The same wording is used in a library\'s Artwork settings, the library map, Help and the docs.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.132',
    date: '2026-12-18',
    sections: [
      {
        title: 'Changed',
        items: [
          'Batch Edit\'s three tabs now look alike: the same tick boxes, help text, spacing, dropdowns and buttons, lined up the same way.',
          'The TV page title is Batch Edit, as in the side menu, and some wording on the tabs is clearer.',
          'Batch Edit\'s run summary uses the theme\'s text colours.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.131',
    date: '2026-12-18',
    sections: [
      {
        title: 'Fixed',
        items: [
          'A library\'s Walk me through it now opens in front of the library\'s window, and Escape closes only the walkthrough.',
          'Changes in a library\'s window now show as unsaved: each changed section is marked Not saved yet, and Done, Escape or a click outside asks to save, keep editing or discard.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'Batch Edit, Import from MediUX: pick the titles, check What the import will do, then press Import in the bar at the bottom. Every option is folded under All options, in the walkthrough\'s order.',
          'The walkthrough waits until titles are picked, and is also in the bottom bar.',
          'New starting choices: your creator order only, every piece, gaps and titles with no set filled with the rule\'s or library\'s choice, and Start over.',
          'The walkthrough and form now warn that filling gaps can mix title cards from different creators and presets.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.130',
    date: '2026-12-17',
    sections: [
      {
        title: 'Changed',
        items: [
          'Every walkthrough now looks like the rest of Simposter: the Poster setup guide, a library\'s Artwork walkthrough and Batch Edit\'s Import from MediUX walkthrough share one frame with the app\'s buttons, a step count with a progress bar, and choices that light up in your theme colour when picked.',
          'With UI animations on (Settings, Advanced), walkthroughs fade in, each step rises in and the progress bar slides along.',
          'First-run setup, What\'s new in Simposter 2 and Tour of the pages now follow your theme instead of fixed dark colours.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.129',
    date: '2026-12-17',
    sections: [
      {
        title: 'Added',
        items: [
          'Walk me through it for a library\'s Artwork (Settings, Libraries, Edit): one question at a time, from where posters come from to title cards, backdrops and rules, ending with what the library will do in plain words. It fills in the Artwork box; Save Changes keeps it.',
          'Walk me through it in Batch Edit\'s Import from MediUX: whose sets, which pieces, what fills the gaps and what happens to titles that already have artwork, with a plain summary. It fills in the form; nothing is sent until you press Import.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.128',
    date: '2026-12-17',
    sections: [
      { title: 'Added', items: ['Batch Edit, Import from MediUX: Fill gaps from your other creators first. With Your creator order, a piece the picked set lacks comes from the next ranked creator who has it, and only what none of them has gets the fill.', 'Batch Edit, Import from MediUX: Include titles on MediUX (auto pick). Off by default, so titles already on auto pick are left alone.', 'The Poster plan card says when a title follows a MediUX set for its season posters or other pieces while the show poster gets the plan.', 'Batch Edit, Import from MediUX: Replace pieces from creators not in your ranking. With Your creator order, a fill ticked and the most popular fallback off, a gap that follows a creator who isn\'t in your ranking (say what a most popular set pick left behind) gets the fill and then waits for your creators. Results list what was replaced.', 'Shows filled with Batch Edit\'s Import from MediUX keep their Fill with choice for posters and title cards. A new season or episode the set has nothing for gets the same fill right after Sonarr reports it or a library scan finds it. A show with no set yet is checked for one on MediUX at that moment too, not only once a day.', 'Followed MediUX sets can switch to a better creator: turn on Switch followed sets to a higher-ranked creator under Preferred MediUX creators (Settings, Sources). When a creator higher in your list posts a set for a title that follows someone else\'s, the nightly check imports it and follows it instead, and tells you. Pieces you changed by hand stay, and sets you import in a title\'s window stay unless you allow those too.', 'Batch Edit\'s Import from MediUX has Start over with these choices, under What Simposter sent before. With a fill ticked, every selected title gets its set and your Fill with choices as if nothing was sent before: pieces that follow another set, earlier fillers and title cards Simposter made are replaced, and the fillers wait for the creator. Use it to resend a new title card preset to many shows until MediUX has their cards. Title cards you picked by hand in a title\'s window are kept. Results list what was started over.', 'Title card overlays, first built by Xornop (pull 116). Thank you! Overlays on the server\'s own title cards. Overlays has two lists now, Poster overlays and Title card overlays. Put title card overlays in a title card preset (Presets, its Overlays tab), then pick that preset for a library (Settings, Libraries, Artwork, Title cards: Keep the server\'s, Overlays from) or in a label or tag rule (Title cards: Keep the server\'s, with overlays). Title cards Simposter designs with the preset get them too: add them on the title card designer\'s Extras tab, and its preview shows them on the episode you pick.', 'Overlay Refresh keeps them up to date, and new episodes get them shortly after Sonarr or Tautulli reports them. Saving a title card overlay or preset offers to refresh the shows that use it.', 'Maintainerr episode collections (like Episodes Leaving Plex) count now: an episode\'s title card is checked against its own collections first, then its season\'s and show\'s.', 'Text layers can use {episode_code}, {episode_title}, {episode} and {season_number}. A title card overlay previews on a TV show you pick, on the episode you pick, using that episode\'s own title card and its code and title.', 'For a frame or border over the whole title card, use a Full-card image layer. Picking a full-size image for an Image layer switches it to one, so it reaches every edge.', 'MediUX title cards can have Simposter overlays too, separate from the poster\'s. Pick a title card preset under Card overlays when you import a MediUX set, for a library (Artwork, Title cards: From MediUX, Overlays), or in a MediUX rule (Title card overlays). A MediUX + overlays rule can also pick its own poster overlay preset. The creator\'s cards stay followed, and Overlay Refresh keeps their overlays up to date.', 'A library\'s title cards can come From MediUX with any poster choice (Settings, Libraries, Artwork, Title cards), with optional overlays from a title card preset. With a Simposter design poster, turn on Auto-send: new shows and episodes get your ranked creators\' cards, checked daily for a better one.', 'Label and tag rules can take a title\'s backdrop, thumb art and title cards From MediUX too (the rule\'s Other pieces), whatever its poster. While none of your ranked creators has the piece, the title gets what the library would send. MediUX thumb art goes to Jellyfin and Emby only, and title cards From MediUX can have overlays from a title card preset.', 'Movies and TV Shows have a List view (View: List). Each title gets a row with a small poster, coloured chips for where its poster came from, its overlays, its poster plan and rules, the MediUX set it follows (whole set, posters only or title cards only, with the creator) and, for shows, its title cards and their overlays. Sort by any column. The Filter menu shows only, for example, a poster plan, MediUX + overlays or posters sent by hand. Click a row to open the title.', 'Each title card in a show\'s Title cards has a refresh button in its corner. A followed MediUX card checks MediUX and brings in the creator\'s newest card. A card made with a title card preset is made again with the episode\'s newest picture and name. The server\'s own card is read again from your server and its overlays checked; Simposter can\'t bring in a newer image for it.', 'Batch Edit has a Title cards tab for TV libraries. Pick shows, then make their title cards with a title card preset (its overlays included), or check the overlays on the server\'s own cards. Cards that follow a MediUX set are left alone unless you untick that. Import from MediUX can also pick Title card overlays for the creators\' cards.', 'Batch Edit\'s Import from MediUX can fill a set\'s gaps. When a set has no show poster, misses some seasons or episode cards, or has no backdrop, pick what those get now: keep the server\'s, the rule\'s or library\'s choice, or a preset (TMDb for the backdrop). The set stays followed, so when the creator adds the missing piece it replaces the filler. Each title\'s result now says what was filled, what is waiting for the creator and any error.', 'Import from MediUX can also fill titles that have no set yet. Two tick boxes say which titles get filled, and both can be on: gaps in a set that was found, and titles with no set. A title with no set gets your choice for every ticked piece, and Simposter looks for a set each day from the same source. The first set found replaces the fillers.'] },
      { title: 'Changed', items: ['One name for MediUX\'s best-creator plan everywhere: MediUX (auto pick). The artwork plan and Batch Edit explain how it differs from following one creator\'s set.', 'Pieces you stopped or replaced by hand (a season poster you changed, a title card you made) are kept by Batch Edit and the gap fill, unless you start over.', 'Sets from Batch Edit\'s One creator count as picked by hand, so the higher-ranked creator switch leaves them unless Sets I picked myself too is on.', 'Clearer wording for Fill gaps in followed MediUX sets, the rule choices for backdrop, thumb art and title cards, and title cards made for episodes a followed set lacks.', 'Batch Edit is easier to follow. Import from MediUX reads top to bottom: Whose sets, Pieces, Gaps and titles with no set, What Simposter sent before, Overlays, then Import, with shorter help and options greyed or hidden when they don\'t apply. Create posters uses the same boxes: Preset, Send to, What to make, Plex labels to remove.', 'Overlay Refresh (each library\'s Tools) has separate Posters and Title cards parts for TV libraries that draw overlays on title cards, each with its own Check, Refresh and Re-send all.', 'The refresh offer after saving an overlay or preset says which shows use it and through which title card preset, and shows the library\'s name instead of an internal id.', 'The overlay editor\'s preview has an Enlarge button in its corner. It opens the preview as big as your window allows, and you can still drag layers there. Esc or a click outside closes it.'] },
      { title: 'Fixed', items: ['Batch Edit, Import from MediUX: titles where a set was found now list what was filled or left as is.', 'Thumb art and title cards follow the preset\'s logo choice now, like posters (White logos picks a white logo, using your White logo fallback setting). Before, they always took the first logo from TMDb. The thumb art and title card editors start on that logo too.', 'On the Overlays page, an overlay\'s ⋯ menu no longer opens behind the next section.', 'The blur preview in the overlay editor blurs right to the edges, like the poster that gets sent.'] },
    ],
  },
  {
    version: 'v1.9.127',
    date: '2026-12-17',
    sections: [
      {
        title: 'Changed',
        items: [
          'Code housekeeping: the batch, webhook and movie scan code is split into smaller files, and the History and Batch Edit pages now share their logic. No change in behaviour.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.126',
    date: '2026-12-17',
    sections: [
      {
        title: 'Security',
        items: [
          'Vite updated to 8.3.7 to fix a dev server security flaw (GHSA-p4f5-76q4-ffq7). Only the frontend dev server was affected; the Docker image only uses Vite to build, so it was not.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.125',
    date: '2026-12-17',
    sections: [
      {
        title: 'Changed',
        items: [
          'Docs: the guides now match the app, with poster plans and how rules stack, Collection type, Presets import and export, Follow again, the setup wizard\'s Your existing titles step, and new env vars (ALLOWED_ORIGINS, WEBHOOK_SECRET, MDBLIST_API_KEY).',
        ],
      },
    ],
  },
  {
    version: 'v1.9.124',
    date: '2026-12-16',
    sections: [
      {
        title: 'Changed',
        items: [
          'Presets: every template (poster, thumb art, title card and collection) has the same kind of card with a New preset button, and a bar at the top jumps to each one.',
          'Presets: Import and Export sit at the top of the page, and Import opens in a window. Clicking Edit on a preset also shows it in the preview.',
          'Presets: choose what to preview on (a random movie, show or season, or a movie you pick) and click Another for a different one. The preview updates straight away.',
          'Presets: fallback tags say what happens in words, like "No logo: skip".',
          'Overlays: Your overlays and Your images are full width. Each image shows which overlays use it, you can upload several at once or drag them onto the box, and deleting one in use tells you where it is used first.',
          'Boxsets: the button says "and follow boxset" when Follow boxset is ticked.',
        ],
      },
      {
        title: 'Added',
        items: [
          'More effects with Settings → Advanced → UI animations on: menus grow from their button, opened presets and forms rise in, image tiles pop in and out, cards lift under the pointer and the Presets preview fades in. All of it stays off with the setting off and on computers set to reduce motion.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.123',
    date: '2026-12-16',
    sections: [
      {
        title: 'Changed',
        items: [
          'One rule for two words: a template is a kind of image (poster, thumb art, title card or collection) and a preset is a look you save for one of them. Labels across Simposter now follow it.',
          'Template Manager is now called Presets, and lists your presets grouped by template. Old links to it still work.',
          'Collections have a type: Kometa (with its own presets, shown as "Collection (Kometa)", was "Collection art") or Simposter (uses your poster presets). The collection picker says "Collection type" with Simposter and Kometa.',
          'History shows the fallback preset by name, not the template id (for example "Poster: stock-poster" instead of "uniformlogo/stock-poster").',
          'The Poster API page calls its copyable links "URL formats" (was "URL templates"), and MediUX First messages say "made with your preset".',
          'Nothing you saved changes: presets, settings, exports, webhook URLs and History keep working as before.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.122',
    date: '2026-12-16',
    sections: [
      {
        title: 'Added',
        items: [
          'More effects with Settings → Advanced → UI animations on, so you can see what changed: a poster that was just replaced glows on its card, the poster plan badge pops when it changes, a resend\'s tick draws itself, and a new editor preview fades in.',
          'The activity tray slides jobs in and out, lights up a job when it finishes and pulses once (red if it failed). Messages slide away when they go and show a bar for how long they\'ll stay.',
          'Movies and TV Shows show placeholder posters while the library loads, and the "Try a title" table lights up the rows your ticks changed.',
          'All of it stays off with the setting off and on computers set to reduce motion.',
        ],
      },
      {
        title: 'Changed',
        items: [
          'The "Try a title" table says what the Library default gives a piece no rule sets, for example "Library default (Server\'s + overlays)".',
        ],
      },
    ],
  },
  {
    version: 'v1.9.121',
    date: '2026-12-16',
    sections: [
      {
        title: 'Changed',
        items: [
          'Label and tag rules now add up piece by piece. A title with several labels or tags gets each piece (poster, season posters, backdrop, thumb art, title cards) from the rules that set it. "Same as library" leaves a piece to other rules or the library. When two rules disagree, the hands-off choice wins ("Keep the server\'s" or "Don\'t send"), then the higher rule. Handy for Aura labels: one rule per piece Aura already made.',
        ],
      },
      {
        title: 'Added',
        items: [
          'A rule\'s poster plan can be "Poster: same as library", so the rule only changes its other pieces.',
          'The rules screen shows how rules combine: numbered rules, a "How rules work together" list, lit and dimmed chips for what each rule sets, and a "Try a title" box that shows which rule decides each piece.',
          'The title window\'s Poster plan card has a Plan list: each piece, what it gets and which rule or library default decided it.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.120',
    date: '2026-12-16',
    sections: [
      {
        title: 'Added',
        items: [
          'A season poster you stopped following has a "Follow again" button in the title window. It sends that season\'s poster from the set again and follows it, without touching the other seasons. Other pieces you stopped following get a "Follow again" link under their tile.',
          'Title cards in the title window show where they came from: a "Set followed" badge on cards that follow a MediUX set, and "Made in Simposter" or "Server\'s own" on the rest. A card you made reads "pending set upgrade" when the creator you follow will replace it once they add that episode\'s card.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.119',
    date: '2026-12-16',
    sections: [
      {
        title: 'Changed',
        items: [
          'Notifications list each item under its library, so you can tell Movies from TV Shows at a glance (MediUX First, MediUX Following, boxsets, Art Changed Outside Simposter and the Auto-Generate summary). Title card notifications name the library too.',
          'MediUX creators show their place in your creator ranking, e.g. "from Koltom (#3)". Creators you haven\'t ranked show the name alone.',
        ],
      },
      {
        title: 'Security',
        items: [
          'Other websites can no longer make changes in Simposter or read its API. If you open Simposter through another address (a reverse proxy with its own domain), it still works; for a separate front end, add its address to the new ALLOWED_ORIGINS setting.',
          'Backup and cleanup paths, server address checks, preset ids and Discord/Apprise URLs are locked down.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Failed sends and saves no longer show as successful, and a server that refuses a poster is named with its reason.',
          'Schedules follow your Timezone setting, and weekly cron schedules run on the right day.',
          'Scheduling the library scan no longer clears the cleanup schedule, and saving Settings keeps your log settings.',
          'Adding the Radarr/Sonarr webhook explains why it failed, including when Radarr can\'t reach Simposter.',
          'Settings → Sources has a MediUX "Check now" button, and MediUX switched off says so.',
          'Many smaller fixes to backups, cleanup, batch Stop, the editors and error messages.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.118',
    date: '2026-12-16',
    sections: [
      { title: 'Added', items: ['Import Simposter defaults now includes thumb art and title card presets.'] },
      { title: 'Changed', items: ['Exported thumb art, title card and collection art presets no longer include unused season settings.'] },
    ],
  },
  {
    version: 'v1.9.117',
    date: '2026-12-16',
    sections: [
      { title: 'Changed', items: ['Template Manager: Export presets lets you tick posters, collection art, thumb art and title cards and download them as one file. Copy compact is gone.'] },
    ],
  },
  {
    version: 'v1.9.116',
    date: '2026-12-16',
    sections: [
      { title: 'Fixed', items: ['Preset previews work on Jellyfin and Emby without a TMDb key: they use the poster the title has on your server.'] },
    ],
  },
  {
    version: 'v1.9.115',
    date: '2026-12-16',
    sections: [
      {
        title: 'Added',
        items: [
          "Seerr: {requested_seasons} (e.g. \"S1–S3\") and Show when rules for the number of requested seasons and whether this season was requested.",
          "Season posters now use that season's own Seerr requester and status.",
          "A \"Poster\" Show when rule (series, season or movie poster), to keep a layer on the series poster or on season posters only.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.114',
    date: '2026-12-15',
    sections: [
      {
        title: 'Added',
        items: [
          "Seerr: show who requested a movie or show. Connect Seerr (or Overseerr/Jellyseerr) in Settings → Ratings & Lists, then use {requested_by} in a text layer or a \"Requested by\" Show when rule.",
          "Also from Seerr: the requester's avatar as an image (or next to a text), how many people asked for it, days since the request, who approved it, Seerr's status (e.g. \"Partially available\") and whether it was requested in 4K.",
        ],
      },
    ],
  },
  {
    version: 'v1.9.113',
    date: '2026-12-15',
    sections: [
      { title: 'Fixed', items: ['A newly added library group shows its Artwork settings straight away instead of an empty box.'] },
    ],
  },
  {
    version: 'v1.9.112',
    date: '2026-12-15',
    sections: [
      { title: 'Fixed', items: ['The UI animations setting now waits for Save, shows as changed, and applies in every browser.'] },
    ],
  },
  {
    version: 'v1.9.111',
    date: '2026-12-15',
    sections: [
      { title: 'Changed', items: ['The sidebar lists every library\'s Batch Edit, Boxsets, Collections and Tools links again.'] },
      { title: 'Added', items: ['UI animations: turn them on in Settings > Advanced. Pages slide in and posters lift when you point at them.'] },
    ],
  },
  {
    version: 'v1.9.110',
    date: '2026-12-15',
    sections: [
      { title: 'Fixed', items: ['History is no longer cut off in the sidebar, and History shows library names instead of IDs.', 'The History table and the Logs filters fit the page.'] },
      { title: 'Changed', items: ['Batch Edit keeps a Process bar at the bottom once titles are ticked.', 'Template Manager has labelled Preview and Edit buttons, with the rest in a More menu.'] },
    ],
  },
  {
    version: 'v1.9.109',
    date: '2026-12-15',
    sections: [
      { title: 'Changed', items: ['The library editor is split into numbered sections with a side menu.', 'Every Settings page has a short header with links to its sections.'] },
    ],
  },
  {
    version: 'v1.9.108',
    date: '2026-12-15',
    sections: [
      { title: 'Changed', items: ['Editing a library in Settings, Libraries opens a pop-out window with its own Save button, instead of a long page.'] },
    ],
  },
  {
    version: 'v1.9.107',
    date: '2026-12-15',
    sections: [
      { title: 'Changed', items: ['Options that use the library design preset now show its name.'] },
    ],
  },
  {
    version: 'v1.9.106',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['Library map (Settings, Libraries, Show the map): what each rule\'s titles and every other title end up with, piece by piece.'] },
    ],
  },
  {
    version: 'v1.9.105',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['MediUX poster plan rules have "Until then": what those titles get while no ranked creator has the piece (keep the server\'s, or make it with a preset).'] },
    ],
  },
  {
    version: 'v1.9.104',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: [
        'Season posters can come from somewhere else than the show poster: Simposter design with a preset, or keep the server\'s (Settings, Libraries, Library default).',
        'Poster plan rules have "Other pieces": season posters, backdrop, thumb art and title cards for the titles they match.',
      ] },
    ],
  },
  {
    version: 'v1.9.103',
    date: '2026-12-15',
    sections: [
      { title: 'Fixed', items: ['Batch Edit no longer shows titles from other libraries when opened straight from the sidebar.'] },
    ],
  },
  {
    version: 'v1.9.102',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['Thumb art presets: choose a textless, with-text or any backdrop, with a fallback (use the first, skip, or another thumb art preset) like poster presets.'] },
      { title: 'Fixed', items: ['Thumb art, title card and collection art presets no longer show a "Season config" tag.'] },
    ],
  },
  {
    version: 'v1.9.101',
    date: '2026-12-15',
    sections: [
      { title: 'Changed', items: ['Batch Edit progress now shows in the Activity tray at the bottom right, with a Stop button, instead of a box at the top.'] },
    ],
  },
  {
    version: 'v1.9.100',
    date: '2026-12-15',
    sections: [
      { title: 'Fixed', items: ['Posters you sent with Batch Edit were reported as "changed outside Simposter" when an overlay shows differently per server. Each server now remembers the poster it actually got. Dismiss the ones already listed, or send the batch again.'] },
    ],
  },
  {
    version: 'v1.9.99',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['Welcome to Simposter 2: a short tour, once, for installs set up before v2. Add the new starter presets, set up Radarr and Sonarr webhooks and tags, and check each library\'s artwork plan. Open it again from Settings, Advanced.'] },
      { title: 'Changed', items: ['Setup wizard: the Radarr and Sonarr step adds one webhook for every library and can tag the titles Simposter manages.'] },
    ],
  },
  {
    version: 'v1.9.98',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['Silo: a new switch in Settings, Media Servers, "Send thumb art as the backdrop". Silo shows its backdrop as the thumb, so with it on, thumb art goes to Silo as the backdrop.'] },
    ],
  },
  {
    version: 'v1.9.97',
    date: '2026-12-15',
    sections: [
      { title: 'Added', items: ['Thumb Art: a Missing filter (and Has thumb art), with a count of the titles that have none.'] },
      { title: 'Fixed', items: ['Phones: the menu no longer shows only icons when the sidebar is collapsed on a computer.'] },
    ],
  },
  {
    version: 'v1.9.96',
    date: '2026-12-15',
    sections: [
      {
        title: 'Added',
        items: ['Setup wizard: the Group settings step now sets each library\'s artwork plan (poster, backdrop, thumb art, title cards), the same as Settings, Libraries.'],
      },
      {
        title: 'Fixed',
        items: ['Phones: Settings, Libraries shows movie and TV libraries one above the other, and the artwork plan\'s choices are no longer cut off.'],
      },
    ],
  },
  {
    version: 'v1.9.95',
    date: '2026-12-15',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings, Libraries: the artwork plan is tidier. Each piece is one box with an Auto-send switch and short rows (From, Preset, Until then). Point at a label for more detail.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.94',
    date: '2026-12-15',
    sections: [
      {
        title: 'Added',
        items: [
          'Backdrops from MediUX: in a library\'s artwork plan, pick MediUX for the backdrop. Your best-ranked creator\'s backdrop is sent and followed, and swapped when a higher-ranked creator posts one. Until then it sends the TMDb backdrop or keeps the server\'s, your choice.',
          'Keep pieces from one creator when possible: an option for MediUX titles, so the poster, backdrop and title cards come from the same creator when their set has them.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.93',
    date: '2026-12-15',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings, Libraries: the Library default is laid out piece by piece. Pick what is sent automatically (poster, thumb art, backdrop, title cards), then where each comes from: Simposter design with a preset, MediUX, or keep the server\'s. Your current settings carry over as they are.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.92',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Automatic sends can make title cards: a new show gets cards for every episode with your title card preset, and new episodes get one too.',
          'MediUX libraries: If no creator has it yet sets what is made for posters and title cards none of your creators has, and can add a backdrop and thumb art.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.91',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'MediUX libraries can make the title cards no creator has with a title card preset (Settings, Libraries, Library default). A creator\'s card replaces it when one posts.',
          'Fill gaps in followed sets: a new season or episode a followed set doesn\'t have yet gets your design preset poster or title card, until the creator adds theirs.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.90',
    date: '2026-12-14',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings, Libraries: the box next to the Poster plan now fits the plan. MediUX asks what to do when no creator has a poster yet (keep the server poster or make one with a preset). Plans with overlays ask which overlays. Keep server poster asks for nothing.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.89',
    date: '2026-12-14',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings, Libraries: each library has a Library default with its Poster plan, Design preset and "Make posters for new titles a scan finds". Webhooks and scans draw with the design preset.',
          'One webhook per Radarr or Sonarr is enough: each title uses its library\'s design preset. Add webhook in Settings, Media Servers makes one for every library. Older webhooks with a preset keep working.',
        ],
      },
      {
        title: 'Added',
        items: [
          'A poster plan rule can be "Simposter design" with its own preset, for titles with a tag or label (for example anime).',
        ],
      },
    ],
  },
  {
    version: 'v1.9.88',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Edit one title card by hand: click an episode\'s card in a show\'s Title cards section, change it in the designer, and Send it to that episode. No need to save a preset.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.87',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'A boxset\'s own poster can now go to a collection (for example Wizarding World): it is listed first under Collection posters, with Link to pick the collection.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.86',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Title card presets: design an episode title card in Template Manager (the episode still, the show logo, and text such as the episode name and number).',
          'Make a season of title cards with a preset from a show\'s Title cards section. They go to every server that has the show.',
        ],
      },
      {
        title: 'Fixed',
        items: [
          'Thumb art and title card previews for shows used the show poster instead of the picked image when no Plex server was set up.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.85',
    date: '2026-12-14',
    sections: [
      {
        title: 'Changed',
        items: [
          'Settings → Media Servers is tidier: only the servers you use are shown, each on one line with Edit, and one Add a server row.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.84',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Changing the webhook secret now offers to update the Simposter webhooks already in Radarr and Sonarr, so they keep working.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.83',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Each library can choose what happens when a poster changes on the server (leave it, tell me, put ours back, or don\'t check) in Settings → Libraries. By default it follows the History setting.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.82',
    date: '2026-12-14',
    sections: [
      {
        title: 'Added',
        items: [
          'Add or remove Radarr/Sonarr webhooks from Settings → Media Servers: pick the library and preset, then Add webhook. Only Simposter webhooks are shown or removed.',
        ],
      },
      {
        title: 'Changed',
        items: ['The Radarr & Sonarr section in Settings → Media Servers is open by default.'],
      },
    ],
  },
  {
    version: 'v1.9.81',
    date: '2026-12-14',
    sections: [
      {
        title: 'Changed',
        items: [
          'Notifications say why: new episode, file upgraded, recently added, new in your library, and for MediUX Following what changed in the set (poster updated, season poster added...).',
        ],
      },
    ],
  },
  {
    version: 'v1.9.80',
    date: '2026-12-14',
    sections: [
      {
        title: 'New',
        items: [
          'Automatic sends per library (Settings, Libraries): choose whether webhooks and auto-generate send the poster, a backdrop and thumb art for new titles.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.79',
    date: '2026-12-14',
    sections: [
      {
        title: 'New',
        items: [
          'Thumb art designer: drag the logo and text boxes on the preview to move or resize them.',
          'Thumb art designer: open a poster preset to start from it. Poster presets are never changed there; Save as new makes a thumb art preset.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.78',
    date: '2026-12-14',
    sections: [
      {
        title: 'New',
        items: [
          'Thumb art designer: edit a thumb art preset with a live 16:9 preview. Open it with Design in Template Manager or Open designer in the Thumb Art editor.',
        ],
      },
    ],
  },
  {
    version: 'v1.9.77',
    date: '2026-12-14',
    sections: [
      {
        title: 'New',
        items: [
          'Thumb art presets: design thumb art on the 16:9 shape in Template Manager, then use them in the Thumb Art editor and Batch Edit.',
        ],
      },
      {
        title: 'Changed',
        items: ['No more "uniformlogo" and "kometa": presets are called Poster, Thumb art and Collection art.'],
      },
    ],
  },
  {
    version: 'v1.9.76',
    date: '2026-12-13',
    sections: [
      {
        title: 'New',
        items: ['Batch Edit shows a thumb art preview under the poster preview when Send thumb art is ticked.'],
      },
      {
        title: 'Fixed',
        items: ["Batch Edit's thumb art now fills in custom text such as {title}."],
      },
    ],
  },
  {
    version: 'v1.9.75',
    date: '2026-12-13',
    sections: [
      {
        title: 'Fixed',
        items: ['Custom text on thumb art wraps inside the picture instead of running off the sides.'],
      },
    ],
  },
  {
    version: 'v1.9.74',
    date: '2026-12-13',
    sections: [
      {
        title: 'Fixed',
        items: ['Thumb Art editor: Backdrop Position now moves the backdrop up and down.'],
      },
    ],
  },
  {
    version: 'v1.9.73',
    date: '2026-12-13',
    sections: [
      {
        title: 'Fixed',
        items: ['Thumb Art and Square Art previews no longer draw tall logos too big. They now match what Batch Edit sends.'],
      },
    ],
  },
  {
    version: 'v1.9.72',
    date: '2026-12-13',
    sections: [
      {
        title: 'Fixed',
        items: ["Batch Edit's thumb art now looks the same as the Thumb Art editor's (logo size and position)."],
      },
    ],
  },
  {
    version: 'v1.9.71',
    date: '2026-12-13',
    sections: [
      {
        title: 'New',
        items: [
          'Batch Edit can also send backdrops and thumb art (Jellyfin and Emby) for each title, with the Send backdrops and Send thumb art options.',
        ],
      },
      {
        title: 'Fixed',
        items: ['TV Batch Edit no longer says "movies" in a few places.'],
      },
    ],
  },
  {
    version: 'v1.9.70',
    date: '2026-12-13',
    sections: [
      {
        title: 'New',
        items: [
          'Optional tags in Radarr and Sonarr for the titles Simposter manages (simposter, simposter-overlay; simposter-series, -season, -titlecards, -overlays). Tick it on the instance in Settings, Media Servers.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.69',
    date: '2026-12-12',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Title cards changed outside Simposter are now listed in History, Changed Outside Simposter, with Put back and Keep.',
          'Clearer logs for Sonarr imports and title cards: which episodes, upgrades, and why a card did or didn\'t go out.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.68',
    date: '2026-12-12',
    sections: [
      {
        title: 'Changes',
        items: [
          'Discord notifications show the poster as a small picture beside the text.',
          'Title cards for new or replaced episodes get their own notification, like "Title card for Dig (2026) S01E09 sent", with a small card preview.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.67',
    date: '2026-12-12',
    sections: [
      {
        title: 'Changes',
        items: [
          'Clearer names: MediUX (auto pick), MediUX (auto pick) + overlays, and MediUX set you picked (sets you chose yourself).',
        ]
      }
    ]
  },
  {
    version: 'v1.9.66',
    date: '2026-12-11',
    sections: [
      {
        title: 'Fixes',
        items: [
          'A replaced episode\'s title card goes out a couple of minutes after the Sonarr import, instead of waiting for an earlier 15-minute retry.',
          'History title card lines say which episodes went and why, for example "S01E09 title card sent again (Sonarr replaced the file)".',
          'History merges a send to servers that name the show differently (Dig (2026) and DIG) into one row.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.65',
    date: '2026-12-11',
    sections: [
      {
        title: 'Fixes',
        items: [
          'When Sonarr replaces an episode\'s file (an upgrade or a re-import), its title card is sent again, since the server drops it.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.64',
    date: '2026-12-11',
    sections: [
      {
        title: 'New',
        items: [
          'History lists title card imports: how many, from which creator, and whether they were new, updated or replaced another creator\'s.',
          'The title window says when MediUX first is still sending a title\'s artwork.',
        ]
      },
      {
        title: 'Fixes',
        items: [
          'MediUX first stops sending when you pick a set by hand while it runs, instead of sending its posters and title cards too.',
          'Radarr events with no movie id no longer show as a failing webhook.',
          'A Sonarr webhook pasted with the Radarr address (or the reverse) is now pointed out in the log and in the poster setup guide.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.63',
    date: '2026-12-11',
    sections: [
      {
        title: 'Changes',
        items: [
          'Title card imports now queue: start another while one runs and it waits its turn instead of failing.',
          'Title cards you import by hand are kept on MediUX first shows: a higher-ranked creator no longer replaces them.',
        ]
      },
      {
        title: 'Fixes',
        items: [
          'Title window: when MediUX doesn\'t answer, it now says so with a Try again button, instead of saying the title has no sets.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.62',
    date: '2026-12-11',
    sections: [
      {
        title: 'Changes',
        items: [
          'Title window: Import + follow now brings in the set\'s title cards too, so a whole set is one click. Untick Title cards next to the button to leave them out.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.61',
    date: '2026-12-11',
    sections: [
      {
        title: 'New',
        items: [
          'Title window: tick a piece the set doesn\'t have yet (for example title cards or a logo) and it says Follow when added. When the creator adds it to the set, Simposter sends it and follows it.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.60',
    date: '2026-12-11',
    sections: [
      {
        title: 'Changes',
        items: [
          'Title window: the set button now says Import + follow, and each ticked piece is labelled the same, so it\'s clear the pieces follow the set.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.59',
    date: '2026-12-11',
    sections: [
      {
        title: 'New',
        items: [
          'Boxsets: link a boxset\'s collection to any of your collections, so its poster goes there even when the names differ.',
          'Plex scans no longer ask again for logos, backdrops and square art an item doesn\'t have, until the item changes.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.58',
    date: '2026-12-11',
    sections: [
      {
        title: 'New',
        items: [
          'Settings, Advanced: download or restore the full database, including the copies saved before each upgrade. Every restore saves the current database first, so you can undo it.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.57',
    date: '2026-12-11',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Settings no longer shows a second "Rescanning library" note at the top right; scan progress is in the Activity tray.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.56',
    date: '2026-12-11',
    sections: [
      {
        title: 'Changes',
        items: [
          'Library scans now show in the Activity tray at the bottom right, instead of a box at the top right.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.55',
    date: '2026-12-11',
    sections: [
      {
        title: 'Changes',
        items: [
          'Setup guides spot a Simposter webhook that is already in Radarr or Sonarr, and warn if its "On Import" is off.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.54',
    date: '2026-12-11',
    sections: [
      {
        title: 'Fixes',
        items: [
          'First library scans keep running on the server if you close the tab during setup.',
          'Title window: the Square art header is no longer cut off on Jellyfin and Emby.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.53',
    date: '2026-12-11',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Setup wizard: re-opening it and unticking a library no longer leaves a hidden library group with automatic posters on.',
          'The first scan shows Jellyfin and Emby library names, and editor errors read as plain sentences.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.52',
    date: '2026-12-10',
    sections: [
      {
        title: 'Fixes',
        items: [
          'A new season of a show that follows a MediUX set gets the set\'s season poster as soon as it arrives, instead of at the weekly check.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.51',
    date: '2026-12-10',
    sections: [
      {
        title: 'New',
        items: [
          'A Help page in the sidebar: quick tips for setting up posters, the guides again, and links to report a bug or request a feature on GitHub.',
          'Help has three worked examples: MediUX first with your design as the fallback, your design first with MediUX artwork, and a TV library with MediUX sets only.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.47',
    date: '2026-12-10',
    sections: [
      {
        title: 'New',
        items: [
          'Poster setup guide: a few yes/no questions set up automatic posters, Radarr/Sonarr webhooks, MediUX creators, MediUX or your design first, fallbacks and MediUX overlays. It opens after first setup, and any time from Settings, Libraries.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.45',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          '"If it changes on the server" in the Poster plan card is down to three choices: put our poster back, draw the overlays again, or leave it (with a Tell me box).',
        ]
      }
    ]
  },
  {
    version: 'v1.9.44',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          'Pick the overlay preset right in the Poster plan card; the overlays are drawn again with it straight away.',
          'Importing a MediUX set is one button, Use this set, with an Overlays box next to it.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.43',
    date: '2026-12-10',
    sections: [
      {
        title: 'New',
        items: [
          'Poster plan for every title in a library (Settings, Libraries, Edit): for example MediUX for all your shows, with the auto-generate preset when none of your ranked creators has one. Rules and plans set by hand still win.',
          'The Poster plan card says when a fallback is in use and what it is waiting for: a textless poster, a logo, or a better-ranked MediUX creator.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.42',
    date: '2026-12-10',
    sections: [
      {
        title: 'Fixes',
        items: [
          "A MediUX set you imported now shows as that set in the Poster plan card (it said Keep server poster), and picking another source there stops following it.",
          'The Mode filter has a "MediUX set you follow" option, and those titles no longer show under Simposter design.',
        ]
      },
      {
        title: 'Changes',
        items: [
          'MediUX imports send to all your servers at the same time, so they finish sooner.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.41',
    date: '2026-12-10',
    sections: [
      {
        title: 'New',
        items: [
          'Follow boxset: titles of a boxset you applied that arrive in your library later get it too, with the same pieces and overlays, instead of a template poster.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.40',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          'Simposter asks MediUX for less: repeated requests reuse the answer, unchanged answers are almost free, and a request to slow down is waited out.',
          'The nightly MediUX checks start at a random minute between 4:00 and 5:00 (Sundays 5:00 to 6:00), picked once per install, so not every Simposter asks at the same moment.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.39',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          'The light theme is readable on every page: titles, headings, cards, badges and the Batch Edit bar no longer use dark-theme colours.',
          'Small text is easier to read: faint grey labels have more contrast, and log badges are larger.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.38',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          'Each title can choose what happens if its poster changes on the server: put ours back, draw the overlays again, tell me, list it, or do nothing. Default keeps the Changed outside Simposter setting.',
          'A poster you send by hand to a MediUX title or a followed set now shows Paused in the Poster plan card, with Resume plan to go back to the plan.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.37',
    date: '2026-12-10',
    sections: [
      {
        title: 'Changes',
        items: [
          'Poster modes are now poster plans: choose where the poster comes from (Simposter design, MediUX, or keep the server\'s poster), whether overlays go on it, and see what happens if it changes on the server. The editor has a Poster plan card.',
          'New names: Full is Simposter design, Overlay only is Server poster + overlays, Leave alone is Keep server poster, MediUX first is MediUX.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.35',
    date: '2026-12-09',
    sections: [
      {
        title: 'Changes',
        items: [
          'MediUX first set from the editor no longer sends straight away: check the preview, then click Apply MediUX first now. Batch Edit and rules still start at once.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.34',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'MediUX first with overlays: overlays were missing when the library has no auto-generate preset. The editor now says whose overlays it draws, and Use (preset) overlays picks the editor\'s preset for the title.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.33',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'MediUX first: the editor preview now shows the poster MediUX first sends, from your highest-ranked creator, with a note saying who made it. Apply MediUX first now sends it straight away.',
          'Fixed the editor layout squeezing the preview when a title is set to MediUX first.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.32',
    date: '2026-12-09',
    sections: [
      {
        title: 'New',
        items: [
          'Activity tray: a pill at the bottom right shows anything running in the background (MediUX imports, title cards, Kometa YML imports, Batch Edit, Poster Import, Overlay Refresh, Media Mirror) on every page. Click it for progress and results.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Discord notifications: the poster shown large, the title and year as the heading, where it was sent, and a colour for each source.',
          'Discord summaries list titles one per line.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.31',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Discord and Apprise: MediUX first sends one summary of what each title got, from MediUX or from your template, under the MediUX following switch.',
          'Discord and Apprise: new episodes getting their title cards from a followed set are now announced too.',
          'The Changed outside Simposter notification covers title cards in its wording.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.30',
    date: '2026-12-09',
    sections: [
      {
        title: 'New',
        items: [
          'MediUX first: a poster mode for titles you want from MediUX. Each poster, season poster and title card comes from the highest creator in your MediUX ranking that has it; anything none of them has is made with the library\'s auto-generate preset. When a higher-ranked creator posts a piece later, it replaces what was sent. Set it per title or with a library group rule. MediUX first with overlays adds your preset\'s overlays to the MediUX posters.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.29',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Batch Edit (TV): with Send logos on, the show\'s logo goes to the show only, not to each season.',
        ]
      },
      {
        title: 'New',
        items: [
          'Title cards on Silo: Silo versions with episode images take title cards like Plex, Jellyfin and Emby.',
          'Title cards changed on a server are noticed after each TV scan. The Changed outside Simposter setting decides what happens: listed (the title window marks the episode Changed on the server), a notification, or the followed card put back.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'The title card check after a scan only runs when the scan included TV.',
          'Tautulli: when the webhook\'s JSON has no grandparent_rating_key or grandparent_tvdb_id, the log says title cards can\'t be checked for the new episode.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.28',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'TV editor: clicking a season no longer re-renders it with the previous season\'s poster. A season you haven\'t picked a poster for gets the same one its Rendered Posters thumbnail shows, and the thumbnails, Save to Disk and the season you open all follow the same poster filter and source ticks.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Editors: Add to Retry Queue is a button next to Save to Disk instead of hiding in the ... menu.',
          'Editors: no frame around the rendered poster; the Boxes and Guides buttons sit on the poster\'s own corner.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.27',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Template Manager: Default Batch Settings is now Image and logo defaults, split into Every render (language, logo source, white logo fallback) and Starting values (poster filter, logo filter, logo selection, which only fill in new presets and the editor). Each setting says what it does.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.26',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Saving Settings, or turning the scheduled library scan on or off, no longer resets the template fallback options (fallback filters, logo mode, language and logo source) to their defaults.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.25',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Followed title cards reach new episodes sooner: when a library scan, a Sonarr import or a Tautulli "added" notification brings a new episode, its card from the followed set is sent right away instead of at the next nightly check.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.24',
    date: '2026-12-09',
    sections: [
      {
        title: 'New',
        items: [
          'Episode title cards from MediUX: the TV title window has a Title cards section with each season\'s episodes. Pick a set with title cards to preview them over what you have now, tick the episodes you want, and import. Imported cards follow the set and update when the creator changes them. Plex, Jellyfin and Emby.',
          'Batch Edit (Import from MediUX) and the boxset window have a Title cards piece for TV libraries.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.23',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Batch Edit: a logo sent to Jellyfin, Emby or Silo now stops that title following a MediUX logo and counts for Changed Outside Simposter, the same as a logo sent to Plex.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.22',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Boxsets: the window lists the boxset\'s collection posters with the matching collection on your servers, and can send them (with an apply, or on their own).',
          'Boxsets: applying again starts on the overlay preset you used last time.',
          'Boxsets page: "Scan again every week" per library, off unless you switch it on.',
          'Title window (TV): After import shows the set\'s season posters too.',
          'Square art and thumb art start on the stock-poster preset.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.21',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Settings: changes made while the page was still checking the Plex connection (for example adding a preferred MediUX creator) now enable Save.',
          'Batch Edit preview with no preset picked no longer shows two logos: it uses a textless poster where there is one.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.20',
    date: '2026-12-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Batch Edit has two modes at the top: Create posters and Import from MediUX. The MediUX mode can use your creator order from Settings → Sources (falling back to the most popular set, or skipping), one creator, or the most popular set, and skips titles that already follow a set.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.19',
    date: '2026-12-09',
    sections: [
      {
        title: 'Fixes',
        items: [
          'Library names starting with a number now show in full in the sidebar ("4k movies" showed as "k movies").',
        ]
      }
    ]
  },
  {
    version: 'v1.9.18',
    date: '2026-12-08',
    sections: [
      {
        title: 'Fixes',
        items: [
          'MediUX imports and boxsets "with overlays" missed resolution badges such as 4K and "Extended Edition 4K" on titles not yet opened in the editor. Simposter now reads the full media info from Plex first.',
          'After sending a poster from the editor, the "Following <creator>\'s set" line now goes away straight away.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.17',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Title window: clicking a MediUX set previews what it would import (poster, backdrop, logo, square art, thumb art) next to what you have now.',
          'Boxset scans are much faster: several titles are checked at once, and a boxset that was found answers for its other titles.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.16',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'The Boxsets page lists every boxset your movies or shows are in. Press Scan library once; each card shows how many of its titles you have, and opens the boxset to apply it.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.15',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'The title window names the collection a movie belongs to, links it on MediUX and lists its boxsets with an Open boxset button. MediUX sets are now described as one creator\'s artwork for the title, and sets that belong to a boxset say so.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.14',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'MediUX imports "with overlays" let you pick the poster preset (simposter-main, stock-poster, ...). Kometa Creator presets like Plex-Requests are left out, and the choice is kept when the set updates.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.13',
    date: '2026-12-08',
    sections: [
      {
        title: 'Fixes',
        items: [
          'The poster editor is readable in the light theme, along with the logo, backdrop, square art and thumb art editors.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'The boxset window is bigger, with its titles as a poster gallery you can filter, and Apply in a bar at the bottom.',
          'Overlay only titles: the editor says which preset’s overlays Simposter draws when another app changes the poster, and why.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.12',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'The movie and TV show window is bigger and split in two: your current artwork at its real shapes on the left, MediUX sets as a poster gallery on the right.',
          'MediUX sets: followed sets and your preferred creators come first, and you can filter by name or by the pieces a set has. The import buttons stay at the bottom.',
        ]
      }
    ]
  },
  {
    version: 'v1.9.11',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'The list of settings pages stays pinned while you scroll (on phones, the tab bar at the top does).',
        ]
      }
    ]
  },
  {
    version: 'v1.9.10',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Settings pages are much shorter: help text is one line (hover for more), rarely used settings sit in folds that show their status, and Save stays at the bottom of the window.',
          'Renamed: "Scan and re-download all art" (Libraries), "Run setup wizard" and "Backup" (Advanced), "When sending" (Automation).',
        ]
      }
    ]
  },
  {
    version: 'v1.9.09',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          "MediUX imports \"with overlays\" now name the overlays they add: your library's auto-generate preset (Settings → Libraries). With no preset set, the option is off and tells you where to pick one.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.08',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Fonts: buttons and fields now use the same font as everything else, and text sizes follow one consistent scale.",
          "Editor buttons: Send is the one filled button; Save to Disk, Send Logo Only and the rest are plain outlines with drawn icons instead of emoji.",
          "Title window: click any artwork to edit it (an Edit label sits on each one), with status shown next to each name. It follows your theme now.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.07',
    date: '2026-12-08',
    sections: [
      {
        title: 'New Features',
        items: [
          "Boxsets: each library has a Boxsets page. Paste a MediUX boxset or collection link, open a boxset, and apply it: every title of it in your library gets that creator's artwork and keeps it up to date.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.06',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Logos, backdrops, square art and thumb art are now a Show switch at the top of each library, next to Posters, instead of a separate Artwork menu entry.",
          "Settings and Logs sit at the bottom of the sidebar, and the sidebar stays in view as you scroll.",
          "Settings → Sources now has everything about where artwork and data come from: API keys, MediUX, ratings and lists, and the Poster API switch.",
          "The library's Reload list and Re-download posters actions moved into a More menu.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.05',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Settings sections are now a list on the left, grouped into Setup, Posters and System, so none are hidden off the edge.",
          "The sidebar groups your libraries and the rest, and the tab rows on Artwork, Tools, History and Logs are now simple switches.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.04',
    date: '2026-12-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          "A quieter look: the app fills the window without floating panels, the sidebar has simple line icons, buttons are solid colours, and labels are no longer in spaced capitals. Your posters are rendered exactly as before.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.03',
    date: '2026-12-08',
    sections: [
      {
        title: 'New Features',
        items: [
          "Batch Edit can apply MediUX sets: select titles, open Apply MediUX sets instead, pick the pieces and a creator (or leave it empty for each title's most popular set), and they're sent and followed.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.02',
    date: '2026-12-08',
    sections: [
      {
        title: 'New Features',
        items: [
          "TV shows open the same artwork window as movies. Importing a MediUX set's poster also brings its season posters, and you can see and stop following each season.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.01',
    date: '2026-12-08',
    sections: [
      {
        title: 'New Features',
        items: [
          "Clicking a movie now opens one window with all its artwork: poster, logo, backdrop, square art and thumb art, each with what's on your server now and whether it follows a MediUX set. Edit opens the usual editor for that piece.",
          "Import a MediUX set from that window: tick the pieces you want, pick a creator's set, and import them as they are or with your overlays on the poster. They follow the set from then on.",
        ]
      }
    ]
  },
  {
    version: 'v1.9.0',
    date: '2026-12-08',
    sections: [
      {
        title: 'New Features',
        items: [
          "Follow a MediUX set. In the movie editor, pick a MediUX poster and press \"Use this set and follow it\": the creator's poster, logo and backdrop go to every server the movie is on, and when the creator updates them, Simposter sends the new version for you (checked every night, and fully once a week).",
          "If you change a followed poster, logo or backdrop yourself, only that piece stops following; the rest keep following. The editor shows \"Following <creator>'s set\" with a Stop button.",
          "If the creator removes a piece, you keep the last one; nothing blank is ever sent. If MediUX is down, the check waits for the next night.",
          "Settings → Notifications has a new \"MediUX following\" switch for Discord and Apprise: one message when followed art was updated.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.111',
    date: '2026-12-07',
    sections: [
      {
        title: 'New Features',
        items: [
          "SVG logos work now. TMDb and MediUX serve many logos as SVG files, which Simposter used to hide everywhere; they're now listed, picked automatically, drawn on posters and sent to your media servers (converted to PNG).",
          "MediUX logos are now offered wherever logos are picked (editors, Logos page). Square Art and Thumb Art also list ready-made MediUX square art and thumbs, sent exactly as made.",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "Opening a poster in the editor is faster: the artwork lists, labels, current poster and logo, and presets now load at the same time instead of one after another, and the TMDb, Fanart, TVDB and MediUX lookups run side by side (a movie's artwork list went from about 1.5 s to 0.4 s).",
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          "Settings → Advanced: API Priority Order now shows the order you saved. It always showed the default after a reload, and saving any other setting put the default back.",
          "When MediUX is having trouble, the poster list no longer waits on it (it could take over a minute to show any posters). Simposter skips MediUX for that title for a few minutes, or for everything if several titles fail in a row.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.110',
    date: '2026-12-07',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "MediUX works again. MediUX replaced its old API (every request was failing with HTTP 502), and Simposter now uses the new one. It needs no account or key: Settings → Ratings & Lists has a \"Use MediUX poster sets\" switch instead, already on if you had saved a key. Posters you picked from MediUX earlier keep working.",
          "MediUX posters that only exist in a film's collection sets (e.g. a Lord of the Rings trilogy set) are now found too. The Two Towers went from no MediUX posters to 18.",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "Template Manager's Fallback tab now spells out what the preset will do (e.g. \"No logo → switch to stock-poster\", and that the title stays in the retry queue), and warns about setups that can't work, like a fallback preset that was deleted or a Textless filter with MediUX first in your source order.",
          "History → Retry Queue explains what each item is waiting for and shows when the next automatic check runs.",
          "Jellyfin/Emby requests no longer ask for field names Jellyfin doesn't recognise (they're returned anyway), so a stricter future Jellyfin can't break scans.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.109',
    date: '2026-12-07',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "TV shows now follow the preset's logo fallback. When a show or season wants a logo and none exists, Simposter switches to the fallback preset (or skips, or carries on) as set, the same as movies. Before, shows were always made with no logo. A season set to No Logo never triggers it.",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "New \"How a poster and logo are picked\" section in the Collections & Poster guide, with a diagram of how presets, sources and fallbacks work together.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.108',
    date: '2026-12-04',
    sections: [
      {
        title: 'New Features',
        items: [
          "The setup wizard has a new last step: for each library group choose what happens to the titles already there (new titles only, make posters for everything, or draw only your overlays on the current posters). It runs in the background after Finish with the usual progress popup.",
          "TV libraries now have a Collections tab, like movie libraries: Plex collections, Jellyfin/Emby collections and Silo collections for shows, merged across linked servers by name. Media Mirror can mirror them, and a TV collection's poster creators use the artwork of the shows in it.",
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          "History now labels scheduled Overlay Refresh runs as Scheduled (they showed as Manual).",
          "The cache folder no longer creeps up unnoticed: Settings → Cleanup has new categories for orphaned resend copies, orphaned Put-back copies and orphaned History thumbnails, and trimming old History entries now takes their thumbnails with it.",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "The logo/backdrop copies kept for Put back (Changed Outside Simposter) are now stored smaller (backdrops at most 1920 px wide). Existing ones are shrunk once at startup.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.106',
    date: '2026-12-02',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Batch Edit results are kept on the server: they're still there after a reload, on another device or after a restart, and a run still going shows up when it finishes. The last 10 runs per library can be picked.",
          "Batch Results now say which servers didn't get a poster or logo and why (for example not linked to the library's group, or the upload failed), and list failing TV seasons under their show.",
          "Only one batch runs at a time; starting a second one while the first is running is refused instead of mixing up the progress.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.105',
    date: '2026-12-01',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Overlay only titles now get their overlays the first time another app changes their poster, even if Simposter never sent them anything before. Season posters aren't checked yet.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.104',
    date: '2026-12-01',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Setup wizard: the Silo form has a Profile PIN field (for when Silo's main profile has a PIN) and says which API key to create.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.103',
    date: '2026-12-01',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Updated libraries (FastAPI, Vue and others) to their latest versions.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.102',
    date: '2026-11-30',
    sections: [
      {
        title: 'New Features',
        items: [
          "Share overlays: each overlay in Overlays has a Share button (or tick several and use Share selected). You get a .yml file you can open in a text editor or paste into a post, or a .zip when the overlay needs your uploaded images or fonts.",
          "Import overlay (next to Import Kometa) takes a shared .yml or .zip, or pasted YAML. Nothing of yours is overwritten: an overlay you already have is reused, a different version is saved as a copy named \"(imported)\", unless you tick Replace my copy.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.101',
    date: '2026-11-29',
    sections: [
      {
        title: 'Improvements',
        items: [
          "A title waiting for both a better MediUX creator and something else (for example a missing logo) is never given a poster from a lower-ranked creator when it retries.",
          "The note in Settings → General about MediUX's place in API Priority Order now follows unsaved changes to the order.",
          "Retry logs no longer say \"still needs_retry\" when an upload was held back only because no better MediUX creator was available.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.100',
    date: '2026-11-29',
    sections: [
      {
        title: 'New Features',
        items: [
          "Preferred MediUX creators. In Settings → General, under your MediUX key, list up to 5 MediUX creators, best first. Their sets are tried first, and a title whose poster came from a lower-ranked creator keeps retrying until your highest-ranked creator available posts a set, then the poster is replaced (a whole show switches to the new set). Retries need \"Retry until template is met\" (Settings → Automation). Simposter only checks MediUX's cached sets between retries and only renders when a better creator has a set, and a poster is never replaced by a lower-ranked creator.",
          "Optional: also keep retrying titles whose poster isn't from any of your ranked creators (TMDb or an unranked creator), for a number of days you choose (90 by default).",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "Ranked creators only apply when MediUX comes before the source that supplied the poster in Settings → Advanced → API Priority Order; Settings says so when MediUX isn't first. Textless presets never wait for a MediUX creator, since MediUX posters count as having text.",
          "History → Retry Queue shows which creator a title is waiting to replace.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.99',
    date: '2026-11-26',
    sections: [
      {
        title: 'New Features',
        items: [
          "MediUX poster sets as a poster source. Add a MediUX API key in Settings → General (create one in your MediUX account, or use the shared key pinned in MediUX's Discord); the field stays empty until you add one. MediUX then appears in the editor's poster picker with the creator's name on each poster, and in Settings → Advanced → API Priority Order, where you choose where it comes. For TV, once a show's poster comes from a MediUX set, its seasons use that same set's season posters when it has them. MediUX posters count as posters with text, so textless presets skip them.",
        ]
      },
      {
        title: 'Improvements',
        items: [
          "API Priority Order now applies to every poster Simposter picks: Batch Edit, webhooks, auto-generate, the retry queue, the live preview and the Poster API, not only the editor's list. If you never changed it, it becomes TMDb, TVDB, Fanart.tv, MediUX, so your posters stay the same. If you did change it, your order is kept with MediUX added at the end, and automated posters now follow it.",
          "When TMDb (and for TV, TVDB) has no poster that matches a preset's text filter, Simposter now tries the next sources in your order (for example a textless Fanart.tv poster) before using the preset's fallback.",
          "Poster API posters render again after you add a MediUX key or change the source order. The \"Reuse cached poster\" setting is unchanged.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.98',
    date: '2026-11-25',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Fewer Auto-Generate notifications: when several titles are auto-generated close together (for example a scan that finds new posters from another app on overlay-only titles), you now get one summary listing them and the servers each reached, instead of one notification per title per server. A single title still gets its normal notification, with every server it reached in one message. Auto-generate notifications now arrive about a minute and a half after the last poster is sent.",
          "Scans now download Jellyfin, Emby and Silo collection posters, like Plex's, so the Collections page loads them straight away.",
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          "Silo collection posters now show on the Collections page. Silo only provides them at 300 pixels wide, so they look softer than Plex or Jellyfin posters.",
          "Collection posters changed on Plex, Jellyfin, Emby or Silo now update in Simposter after the next scan. Before, a collection kept the first poster it was shown with until you pressed Refresh Cache.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.97',
    date: '2026-11-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Collections: the server filter now lists every server a collection is on. Collections with the same name on several servers are shown as one card (the preferred server's copy), so a server whose collections all matched another's, like Silo's, never appeared in the filter. Picking a server now shows each of its collections as that server's own copy.",
        ]
      }
    ]
  },
  {
    version: 'v1.8.96',
    date: '2026-11-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Overlay Refresh now keeps every server in a library group up to date, not only the copy it was first sent to. A poster that reached Jellyfin, Emby or Silo another way (sent before v1.8.93, or copied by Media Mirror) used to keep its old overlay while the Plex copy was updated. On the next run, copies that already match are just tracked; copies that differ are sent the current poster once.',
        ]
      }
    ]
  },
  {
    version: 'v1.8.95',
    date: '2026-11-24',
    sections: [
      {
        title: 'New Features',
        items: [
          'Live files can be a link instead of a path, for both Poster Import and live Kometa overlay files: a GitHub file (page links work) or Kometa’s git: shorthand. An unchanged file isn’t downloaded again.',
          'History → Changed Outside Simposter has a List view: one row per title with its servers as tags. Tick several titles, or a whole heading, and put Simposter’s back or keep the server’s for all of them at once; open a row to act on one server.',
          'Ask before applying: a live file can hold its changes until you press Apply, so a file someone else edits can’t change your posters or overlays without you seeing it first.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.94',
    date: '2026-11-24',
    sections: [
      {
        title: 'New Features',
        items: [
          'Poster Import (Tools, in each library): paste or load a Kometa-style file with url_poster links, such as a Kometa metadata file or TPDbCollectionMaker’s output, and Simposter matches each title in the library group (by TMDb/TVDB id or title), downloads each linked image once and applies it. Choose per file, or per title: render with a preset over the imported poster, overlays only, or use it as-is and leave the title alone. Season posters and collection posters are included.',
          'Live poster files: point Poster Import at a file on the server and it’s read again on a schedule; titles that are new or whose link changed are imported.',
          'Sending an Overlay only poster to several servers (editor, webhooks, Poster Import) now sends to all of them at the same time instead of one after another.',
          'Remove overlays in the editor now removes them from every server in the library group that has the title with Simposter’s overlays, not only the one being previewed.',
          'An imported poster stays the title’s art: later renders (webhooks, Batch Edit, retries, Overlay Refresh, the Poster API) use it instead of TMDb’s posters, and Overlay only draws on it. The Imported posters tab lists them and can remove one.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.93',
    date: '2026-11-23',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'The scan popup’s percentage is now for the whole scan. It used to start again from 0% for each linked Jellyfin, Emby or Silo library, and stayed at 0% while movie labels were read.',
          'Scanning a library from Settings scanned its linked Jellyfin/Emby/Silo libraries twice, the second time after the popup said done.',
          'Starting a scan while one was running marked the running scan as failed.',
          'The popup could freeze at the start of a scan, before Plex had listed its libraries.',
          'A webhook for a movie that came back under a new id (for example a UMTK placeholder replaced by the real file) re-sent its old poster instead of rendering a new one, so a released movie could keep its "upcoming" overlay. With "Reuse cached poster" on, a preset that uses overlays now always renders fresh.',
          'When \"Reuse cached poster\" sends a cached poster to a re-added item, Simposter now checks what that poster was made with. A fallback preset, or a different preset than the one asked for, puts the item back in the retry queue (if retrying is on); a poster you sent by hand from the editor is kept as is. History now names the preset the reused poster was really made with, and the movie’s title instead of its id.',
          'Posters a webhook or scan sent to Jellyfin, Emby or Silo copies were not tracked by Overlay Refresh, so only the Plex copy got updated when an overlay changed. They are now tracked too.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'The scan popup updates every second and shows a percentage, with the library it is working on.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.92',
    date: '2026-11-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Silo: if your main Silo profile has a PIN, enter it in the new PIN field so Simposter can read your libraries. Test Connection now says which profile Simposter reads as.',
          'Silo: audio language for movies (language badges and rules now work on Silo copies). Your next Silo scan fetches it for every movie once, so it takes a little longer.',
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          'Silo TV shows had no folder, so {folder} in save paths and file-name overlay rules didn’t work for them.',
          'Silo collections without a poster showed broken tiles. They now show a plain tile until they have a poster.',
          'A scan could send a season poster to a server again right after a webhook had already sent it.',
          'Overlay only: every Sonarr episode import re-sent the same poster to every server, with one notification per server. An unchanged poster is no longer re-sent, and you get one notification per title.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'Silo setup explains which API key to create (admin account, no permissions ticked), and Test Connection says so when a key with permissions ticked can’t upload images.',
          'Settings shows a note when Silo libraries are in more than one library group: Silo keeps one poster per title for all its libraries.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.91',
    date: '2026-11-22',
    sections: [
      {
        title: 'New Features',
        items: [
          'Silo collections: the Collections page lists the collections you made in Silo, and you can send a poster to them.',
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          'TV editor: sending several seasons at once sent the series poster to seasons you hadn’t opened. Each season now gets the poster shown for it under Rendered Posters, to every server you pick, Silo included.',
          'A season sent to Plex from the editor now uses the preset’s season settings, the same as its preview, including No Logo (seasons got the series logo on top of their text).',
          'Collections from Silo never appeared (Simposter asked Silo for box sets in a way Silo doesn’t support).',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'Ready for Plex dropping TheTVDB on December 3: Sonarr webhooks, Batch Edit and webhook syncing also find a show by its TMDb id when Plex has no TVDB id for it.',
          'A show TMDb has no TVDB id for no longer gets TMDb’s own id used as a TVDB id.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.90',
    date: '2026-11-20',
    sections: [
      {
        title: 'New Features',
        items: [
          'Silo is now a supported media server: add it in Settings → Media Servers, link its libraries in library groups, and send posters, logos and backdrops to it.',
          'A title Silo has in two libraries (for example HD and 4K) shows in both, each with its own quality badges. Silo keeps one poster per title, so sending from either library updates it for both.',
          'Scans notice a logo or backdrop changed in Silo and download the new one.',
          'If you use Simposter’s overlays, turn off Silo’s own card overlays so badges don’t appear twice.',
          'New overlay rule "Media server": show or hide a layer depending on the server the poster is sent to, for example no badges on Silo. A poster going to several servers is drawn once per different result.',
        ],
      },
      {
        title: 'Known limits',
        items: [
          'Silo can’t take square art, thumb art, season logos or collection artwork from other apps, so those can’t be sent to Silo; the Send buttons for Silo collections are turned off.',
          'Silo lists at most 20 box sets per library, so Collections shows no more than that.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.88',
    date: '2026-11-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Sign in with Plex: in Settings → Media Servers (main Plex server and Add Another Plex Server) and the setup wizard, sign in through plex.tv instead of pasting a URL and token. Simposter lists your servers, checks which of each server’s addresses it can reach, and fills in the one you pick. The address and token fields are still there for entering them by hand.',
          'Settings → Advanced lists the settings that live on other pages (Changed outside Simposter, Media Mirror, Overlay Refresh, ratings and lists refresh, Live Kometa files, Poster API), with their current values and a link to each.',
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          'Compact preset exports (Share with "compact" on) could leave out values the preset really used, such as a 0.22 matte, the border width or the logo mode, so the preset looked different after importing. Compact exports now only leave out values that match what Simposter uses when a value is missing, and importing puts them back. Compact exports made by earlier versions can’t be repaired; export them again.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'The Kometa Creator’s textures, logo lists and logo images are now kept on disk, so they aren’t downloaded again after a restart, and still work if GitHub can’t be reached.',
          'Phones: the overlay editor and the Kometa import window now use the whole screen, fit its width, and keep Save/Cancel (or Check/Import) at the bottom.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.87',
    date: '2026-11-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Dependency updates: FastAPI 0.162.3, Apprise 2.2.0, pydantic-settings 2.16.2 and python-multipart 0.0.33.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.86',
    date: '2026-11-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Updating from main: the What’s New window now also has a page on overlays, ratings and the new connections (Ratings & Lists, Radarr/Sonarr, Maintainerr), next to the poster modes and Poster API pages.',
          'Documentation: a new User Guide with a tour of every page and how-to guides, a step-by-step setup wizard guide, Unraid install steps, and new screenshots throughout.',
          'The Overlays page is no longer marked experimental. Kometa import stays in beta.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.85',
    date: '2026-11-18',
    sections: [
      {
        title: 'New Features',
        items: [
          'Countdown text for overlays: put {countdown} in a text layer and pick a "Countdown to" date (every year, like Dec 25, or a fixed date). It shows the days left, 0 on the day, and an every-year date starts again afterwards. Pair it with a "Today is between" rule and a daily Overlay Refresh.',
          "Template Manager can preview a preset on a random show or a random season (with the preset's season settings), next to the random movie. Random season needs a TV library on a media server.",
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          'Season and show previews in the editors and Template Manager could switch to the fallback preset when TMDb had no matching poster. Previews now keep the preset you picked, as movie previews already did.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.84',
    date: '2026-11-18',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Merging branches: poster modes (Full / Overlay only / Leave alone) and Radarr/Sonarr tag rules are now on webui-overhaul-dev.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.83',
    date: '2026-11-18',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "A show that was new to your server could get only its season poster from a Sonarr webhook, no series poster, when a library scan ran at the same moment and saw the show first. A show the server added in the last 24 hours that hasn't had a series poster from Simposter yet is now treated as new.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.82',
    date: '2026-11-17',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Batch Edit could skip sending logos to Plex when the server's DNS had a hiccup (\"Temporary failure in name resolution\"). The logo the poster was just made with is now reused, and a failed download is retried.",
          "Jellyfin/Emby uploads that timed out during a busy batch now wait longer for Jellyfin and try once more instead of failing.",
          "Overlay Refresh asked TMDb for a collection (e.g. Harry Potter) as if it were a movie on every run, logging a 404 each time. Collection posters sent to Jellyfin/Emby are now tracked as collections.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.81',
    date: '2026-11-16',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Batch Edit, webhooks and Media Mirror skipped Jellyfin for movies that Jellyfin groups into a collection (Rocky, Moana 2, 101 Dalmatians...), sending only to Plex with \"no item with TMDb ... in its linked library\" in the log. Those movies are now found and sent.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.80',
    date: '2026-11-16',
    sections: [
      {
        title: 'New Features',
        items: [
          "Setup wizard: the default presets and starter overlays now show a picture of what they look like. Click one to see it larger.",
          "Setup wizard: a new Library groups step right after picking libraries. Libraries with the same name on different servers start out in one group (\"4k Movies\" and \"4k-Movies\" count as the same name); you can rename a group or move a library to another group or its own.",
          "Setup wizard: a new Group settings step after Radarr & Sonarr. Pick each group's Radarr or Sonarr and add poster mode rules (a Plex label or Radarr/Sonarr tag gives matching titles Overlay only or Leave alone), the same rules as Settings → Libraries.",
          "Setup wizard: the Automation step can turn on Overlay Refresh for every library group, with the time it runs and the Plex label for posters with overlays (default \"Simposter-Overlay\").",
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          "Running the setup wizard again: a saved Jellyfin or Emby connection now keeps its API key, so Test works without typing it again. Changing the address clears it, since a saved key is only used with the address it was saved for.",
          "Setup wizard: pressing Next on the server step now tests any server you ticked but didn't test yourself. Before, testing only one server dropped the others from the wizard (their libraries disappeared). A server that doesn't connect keeps you on that step with its error; leave its fields empty to skip it.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.79',
    date: '2026-11-16',
    sections: [
      {
        title: 'New Features',
        items: [
          "The setup wizard now finishes the job: pick your default preset and any starter overlays, connect Radarr and Sonarr (Simposter can create its webhook in them for you), and add Maintainerr, MDBList, WeTrakr, SIMKL or Floppy keys. When you click Finish, new movies and shows get their poster automatically with that preset.",
          "New starter overlay: Maintainerr - Leaving Soon. A red border and \"Leaving <day>\" text on titles Maintainerr is about to remove. Meant for Maintainerr users.",
          "Overlays added in the wizard go on the preset's movie and show posters, not season posters.",
          "Running the wizard again only changes what you change in it; your existing libraries, labels and automation settings are kept.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.78',
    date: '2026-11-16',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Overlay Refresh no longer forgets a poster when its movie or show briefly leaves the library (for example when a placeholder file is replaced by the real one and Plex or Jellyfin gives it a new id). It's set aside, and once a scan finds the title again it's tracked again and its poster is re-sent with overlays. Titles that don't come back within 60 days are dropped. Posters it already forgot before this update need one send with overlays (Batch Edit) to be tracked again.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.77',
    date: '2026-11-14',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "TV show editor: switching from the series to a season (or back) now loads that poster's own overlays from the preset. Before, the overlays ticked on the series stayed ticked on every season, even when the preset's season list is different (Template Manager → Season → Overlays). Overlays you tick by hand on a season or the series are still kept when you switch back.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.76',
    date: '2026-11-14',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Overlay only now draws the overlays on whatever poster is on the server, including a plain poster Simposter sent earlier. It only holds back when Simposter knows that poster already has its overlays (so they aren't added twice). Before, it waited for another app's poster whenever the poster was one Simposter had sent.",
          "Overlay only, poster editor: when the poster on the server already has Simposter's overlays, the preview still shows, with a \"Remove overlays\" button that puts the poster back without them.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.75',
    date: '2026-11-14',
    sections: [
      {
        title: 'Improvements',
        items: [
          "Shorter sidebar: each library now has Batch Edit, Collections, Artwork and Tools. Artwork holds Logos, Backdrops, Square Art and Thumb Art as tabs; Tools holds Overlay Refresh, Media Mirror, Local Assets and Backup / Restore. Old links and bookmarks still work.",
          "Settings → Libraries: each library group is shown as a one-line summary (its servers, auto-generate, labels and rules). Click Edit to change it.",
          "The labels to remove when sending to Plex are now set in each library group's Edit view, instead of one long list at the bottom of the page.",
          "Kometa compatibility now always removes the \"Overlay\" label for every Plex library, not only for libraries added after you turned it on.",
          "\"Send logos with posters by default\" moved to Settings → Automation.",
          "Settings → Media Servers is split into Media servers (Plex, Jellyfin, Emby) and an optional Radarr & Sonarr area below it, then the Poster API.",
          "Template Manager shows your presets first (movie & TV presets, then collection presets); Default Batch Settings is folded away below them.",
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          "Overlay only titles: when there's nothing to draw the overlays on yet (the poster on the server is still Simposter's own render), the editor's preview now says so. Before, it said \"Tick an overlay\" even with overlays ticked, and the real reason was a small note on the side.",
          "Renaming a media server or a library group in Settings no longer changes the top bar pill or the sidebar until you click Save.",
          "The labels to remove for a TV library were ignored by webhooks, auto-generate, scheduled scans and resends; only movie libraries' labels were removed. The TV show editor also pre-ticked the movie libraries' labels instead of the show's own.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.74',
    date: '2026-11-14',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Simposter no longer shows the setup wizard (or empty pages) to an install that's already set up. This happened when the server refused or couldn't answer the settings request, for example after refreshing a few times or with two tabs open. Settings are now retried, and if they still can't load you get a \"couldn't load its settings\" message with a Try again button.",
          "A brand-new install no longer shows What's New behind the setup wizard, and What's New doesn't pop up right after finishing the wizard.",
          "Batch Edit's \"Send logos\" now also sends logos to Jellyfin and Emby. Before, logos were only sent when Plex was ticked, so a Jellyfin-only batch never sent them.",
          "Typing an address that doesn't exist in Simposter now takes you to the home page instead of an empty page.",
        ],
      },
      {
        title: 'Improvements',
        items: [
          "Settings → Libraries: the help texts for linking a library, \"Merge items\" and \"Send logos to media servers by default\" now say what actually happens (changes take effect after Save Changes; logos go to every server the poster goes to).",
        ],
      },
    ],
  },
  {
    version: 'v1.8.73',
    date: '2026-11-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          "Security: a saved Plex token or Jellyfin/Emby API key is now only ever sent to the address it was saved with. Before, Test Connection with a different address (including a link opened on another website), changing a server's address in Settings, or restoring a backup with another address could send the saved key to that other address.",
        ],
      },
      {
        title: 'Improvements',
        items: [
          "If you change a server's address in Settings → Media Servers, the page now says to enter its key again. Using Simposter from another computer is not affected; only the server address matters.",
          "Adding a Radarr, Sonarr, Plex, Jellyfin or Emby server: a Test Connection that succeeds now adds it right away. Before, a server that was tested but not added with the Add button was left out when you clicked Save.",
          "TMDb audience ratings now follow Overlays → Scheduler's \"Re-check ratings every N days\", like MDBList ratings. Before, the TMDb score was read again on every Overlay Refresh, so new titles whose score moved a little were re-sent (and notified) again and again. Titles with no TMDb votes yet are checked daily.",
          "Settings → Libraries: a poster mode rule's \"titles matched\" count is up to date when the page opens. Before, it only changed when you saved the rules, so titles a later scan matched (for example after adding the tag in Sonarr) weren't counted.",
        ],
      },
    ],
  },
  {
    version: 'v1.8.72',
    date: '2026-11-12',
    sections: [
      {
        title: 'New Features',
        items: [
          'Radarr and Sonarr tags as poster mode rules: connect Radarr/Sonarr in Settings → Media Servers, pick one on a library group in Settings → Libraries, then add a rule such as "Radarr tag Aura means Overlay only". This works for Jellyfin and Emby libraries, which have no labels. Simposter only reads tags and never changes anything in Radarr or Sonarr.',
          'A title that goes back to Full because its label or tag was removed now shows an amber warning icon on its card, since Simposter may replace its poster. The editor shows why, with a Dismiss link, and the Poster mode filter has "Lost its rule".',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'If Radarr or Sonarr cannot be reached, the poster modes its tags set earlier are kept until it can be read again.',
          'A poster mode rule row now has a source (Plex label, Radarr tag or Sonarr tag) and suggests the tags that exist.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.71',
    date: '2026-11-12',
    sections: [
      {
        title: 'New Features',
        items: [
          'Poster modes: each title can now be Full (Simposter renders the whole poster, as before), Overlay only (Simposter keeps the poster another app such as Aura chose and only draws your overlays on it) or Leave alone (Simposter never touches the poster). Modes are set per library group, so every server in a group shares them.',
          'Set a mode in Batch Edit (select titles, then Set mode) or per title in the editor. Movies and TV Shows show an icon on titles that are not Full and have a new Poster mode filter.',
          'Rules set modes automatically: under each library group in Settings → Libraries, add a rule such as "Plex label Aura means Overlay only". Plex labels only in this version; Radarr/Sonarr tags and Jellyfin tags are planned.',
          'When the other app changes an Overlay only poster, the next scan notices, keeps the new poster as a clean copy and draws your overlays on it again. A poster Simposter sent itself is never used as the clean copy. See the new "Posters from another app" section in the overlay docs.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'The old per-library "webhook ignore labels" became Leave alone rules on the library group, once, on upgrade. Titles with those labels are now also skipped by Overlay Refresh, the retry queue, Batch Edit (unless you tick "Include Leave alone titles") and Media Mirror (posters), not just webhooks and auto-generate.',
          'Cleanup has a new "Clean base posters" category for clean copies of titles that left your library.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.61',
    date: '2026-11-10',
    sections: [
      {
        title: 'New Features',
        items: [
          'Maintainerr leaving dates: add your Maintainerr address in Settings → Ratings & Lists, then overlays can show when an item will be removed, e.g. "Leaving {leaving}" gives "Leaving tomorrow", "Leaving Wednesday" or "Leaving Nov 12". Also {leaving_date}, {leaving_day}, {leaving_days}, and "Show when" rules on the removal date, days until removal and Maintainerr collection.',
          'Overlay Refresh updates these posters as the date gets closer or when an item is kept; the page suggests refreshing daily when an overlay uses them.',
        ],
      },
      {
        title: 'Bug Fixes',
        items: [
          'Overlay preview: "A real movie or show" now lists your library groups instead of each server library separately.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.60',
    date: '2026-11-10',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Merging branches.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.57',
    date: '2026-11-10',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Settings: turning the Poster API on or off took effect at once, without Save. It now waits for Save like every other setting: the section turns yellow, and the sidebar entry only appears or disappears after saving.',
          'Settings → Libraries: the "Merge items" checkbox of a library group also saved on its own. It now waits for Save too.',
          'Poster API page: Generate and Clear changed the API key straight away. They now only change the field; the new key takes effect when you click Save, and the old one keeps working until then.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'The Poster API docs and the "what’s new" overview now explain why connecting a media server is still recommended even if you only use the Poster API: badges from your actual files, ratings from the server, posters you already have, and posters kept up to date.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.56',
    date: '2026-11-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Setup wizard: on slower servers the last step could say "Failed to import preset" even though the starter presets were imported. Importing presets now finishes right away and prepares their effects in the background, and the rest of Simposter no longer stops responding while it does.',
          'Template Manager and the Poster API editor: previews of a movie or show from TMDb now show rating, list and other TMDb-based overlay layers. They never had the TMDb id of the item before, so those layers were always left off.',
          'Ratings with no media server: when the audience or critic source is "Your media server" and there is no server (or it has no rating), Simposter now uses MDBList if you have a key (IMDb for audience, Rotten Tomatoes for critic). Before, the critic rating was never filled.',
          'The log now says which score is missing, e.g. "MDBList has no Rotten Tomatoes (critics) score for this item", instead of "ratings: none found".',
        ],
      },
    ],
  },
  {
    version: 'v1.8.55',
    date: '2026-11-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Faster API calls: every TMDb and TVDB request also asked Plex for its library list. It no longer does, so batch renders, scans, webhooks and new Poster API renders make one Plex request fewer per TMDb call (about 20% faster in a 100-poster test), and server-less installs no longer log a Plex warning for each one.',
          'Poster API: posters it already has are served about 10× faster (0.3 s → 0.025 s each, and no slowdown when many arrive at once). The request history and hit counts are now saved in the background instead of during each request.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.54',
    date: '2026-11-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Security: the Poster API key is no longer written to Simposter\u2019s log. Request lines with ?key= showed it in full. If you shared a log since turning the Poster API on, change the key.',
          'The short /poster address now honors group=, like /api/poster.',
          'Searching the Poster API page for a very long number no longer shows an error.',
        ],
      },
      {
        title: 'Improvements',
        items: [
          'Removed 11 old API addresses nothing in Simposter used any more (a duplicate TV poster lookup, old cache/retry/scheduler/MDBList helpers).',
          'The Poster API page, setup wizard and docs now show one address, /poster (with a line each for movies and TV shows), instead of three versions of the same link. It\u2019s the one a reverse proxy can pass on its own. Older /api/poster links keep working.',
        ],
      },
    ],
  },
  {
    version: 'v1.8.53',
    date: '2026-11-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Text with an image next to it (e.g. a Rotten Tomatoes rating and its tomato) is now centered against the image, as Kometa does; it used to sit at the top. The Overlay Manager has a new Align option to put them at the top or bottom edges instead, and the Side option no longer shows blank for Left.',
          'A layer that uses an MDBList list now shows a warning when there\u2019s no MDBList API key, since it can\u2019t show until one is added.',
          'The note about a service whose sign-in failed (e.g. WeTrakr) now says it only affects that service\u2019s lists in the list menu.',
          'Kometa imports that fail, save nothing, or skip layers are now written to the log with the reason (before, the reason only showed in the import window).'
        ]
      },
      {
        title: 'New Features',
        items: [
          'Kometa import: paste the overlay_files entries from your Kometa config.yml, such as "- default: ratings" with its template_variables (copied straight out of the file is fine, even when the first line lost its indent). Simposter downloads Kometa\u2019s built-in overlay file and builds the overlay with your settings.',
          'New overlay rules: content rating (from TMDb, per country, e.g. PG-13 or 12A), TV network, and streaming service (subscription services in a country, from TMDb). Kometa\u2019s built-in content rating, network and streaming overlays now import with working badges.',
          'Rating text formats from Kometa: {critic_rating%} shows the rating as a whole number out of 100 (7.6 \u2192 76), {critic_rating#} drops a trailing .0, and {critic_rating/} halves it. Imported Kometa rating overlays now show "76%" instead of "7.6%".'
        ]
      }
    ]
  },
  {
    version: 'v1.8.52',
    date: '2026-11-09',
    sections: [
      {
        title: 'New Features',
        items: [
          'Poster API request history: the Poster API page lists recent calls with what each one got back (a poster from your library, a pinned one, an earlier render, a new render, the stock TMDb poster, not found, or a wrong key), how long it took, and totals per result.',
          'Poster API library groups: pick which movie and TV library group the Poster API uses (for example "4K Movies" or "Movies"), or add &group=Name to a request URL, so one app can get the 4K version and another the regular one. The group decides which existing poster is served and where the 4K/HDR/audio badges come from.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'The Poster API rendered a new poster even when the title\u2019s poster was already in your library. It now serves the poster your media server has (or the last one Simposter sent) without rendering.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Posters the Poster API serves straight from your library no longer get a tile on the Poster API page (they are files your library already has); they show in the request history instead.',
          'The Poster API page only appears in the sidebar once the Poster API is turned on. The on/off switch moved to Settings \u2192 Media Servers.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.51',
    date: '2026-11-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Some changes in Settings could not be saved: changing the theme, poster density, timezone, default sort, duplicate grouping or any save location left the Save button on "No Changes", and a few other settings could lose their unsaved status after another change.',
          'Clicking "Skip setup" in the setup wizard overwrote existing settings with the wizard defaults (timezone, performance, image quality, automation, scan schedule) and could clear your Plex library list.',
          'Settings are no longer saved if they never loaded, which could otherwise write blank values (including API keys) over your real settings.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Every section in Settings now turns yellow when it has unsaved changes, and goes back to normal if you change a value back.',
          'Running the setup wizard again starts from your current settings, keeps your scan schedule library selection, and keeps each Plex library’s auto-generate and ignore-label settings. Plex libraries are only changed when Plex was connected in that run.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.50',
    date: '2026-11-08',
    sections: [
      {
        title: 'New Features',
        items: [
          'Poster API: other apps (like Ether) can ask Simposter for a poster by TMDb id. You get the poster you pinned, the one already on your media server, or a fresh render from your Uniform Logo preset, and if a render takes too long the request is sent to the stock TMDb poster while the render finishes. Turn it on in the new Poster API page, with an optional key, default presets, and a tile per cached poster (regenerate, clear, open in the editor).',
          'Run Simposter without a media server: the setup wizard has a "No media server" choice that skips the server and library steps and sets up the Poster API instead. The menu shrinks to Poster API, Template Manager, Overlays, Logs and Settings (Settings hides Libraries, Output and Automation), the quick start guide shows what you can do without a server, and previews and search use TMDb titles. Connect a server later and the full menu returns.',
          'Pin a poster from the editor: open any TMDb title in the editor from the Poster API page or global search and click Pin. The Poster API then always serves that poster for the title.',
          'TMDb ratings for overlays: "TMDb (user score)" is a new audience rating source that needs only your TMDb key. When your media server has no rating for a title (always the case with no media server), the audience rating now comes from TMDb, so rating overlays work out of the box.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Saving Settings could reset some settings sections to defaults when the page did not send them.',
          'The API rate limit did not apply to the /poster address, and the TMDb search limit was low enough that fast typing could return empty results.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Cleanup has a new "Poster API renders" category, and database export and import include pinned posters.',
          'Template Manager and Overlay Manager previews work with TMDb titles when you have no library.',
          'Poster API defaults to the simposter-main preset, and the Copy buttons copy each URL with your API key already filled in.',
          'The setup wizard shows a spinner while it imports the starter presets.',
          'Poster API page: tick posters (or Select page / Select all) to regenerate or clear many at once. Pinning a poster from the editor removes the old rendered copy for that title, since the pinned one is served instead.',
          'With no media server, Overlay Manager marks video, audio and edition badges as needing a media server (they read file details from a library scan).'
        ]
      }
    ]
  },
  {
    version: 'v1.8.39',
    date: '2026-11-08',
    sections: [
      {
        title: 'New Features',
        items: [
          'Template Manager → Fallback: a new "Use current overlays on fallback poster" option (on by default). When a preset falls back to another preset because the preferred poster or logo wasn’t found, turn it off to give the fallback poster only the fallback preset’s own overlays (none, if it has none).'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fallback posters always kept the original preset’s overlays when the fallback preset had none of its own, and silently swapped them for the fallback preset’s overlays when it did. Which overlays a fallback poster gets is now decided by the option above, for Batch Edit, webhooks, scheduled runs, retries and previews.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.38',
    date: '2026-11-06',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Overlay ratings now default to your media server: audience and critic rating come from the first media server (in Settings → Media Servers order) that has a rating for the item, so rating overlays work with no setup. Installs without an MDBList key are switched over automatically; if you use MDBList, your choice is kept.',
          'Settings: a new Ratings & Lists tab holds where overlay ratings come from, MDBList, WeTrakr, SIMKL and Floppy. General is back to appearance, library display and API keys.',
          'Settings → Libraries: each library group shows its Media Mirror and Overlay Refresh status (on/off, schedule, last run) with a link to that page.',
          'Default presets now come from the simposter-assets repository, so new or improved starter presets arrive without a Simposter update. Template Manager → Import Simposter defaults always gets the latest ones (your own presets aren’t touched; defaults with the same name are updated). If the repository can’t be reached, the presets built into Simposter are used.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Setup wizard: every library you pick is now scanned. Before, it started all the scans at once and only one ran (Simposter scans one library at a time), so most libraries stayed empty until you scanned them yourself.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.37',
    date: '2026-11-06',
    sections: [
      {
        title: 'New Features',
        items: [
          'Ratings without MDBList: overlays that use the audience or critic rating (like the Audience Rating starter overlay) can now use the rating your Plex, Jellyfin or Emby server already has. Pick the source in Settings → Ratings & Lists → “Audience rating comes from”. Ratings are read during library scans, so scan once after updating. Without an MDBList key, the media server’s rating is used automatically.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.36',
    date: '2026-11-05',
    sections: [
      {
        title: 'New Features',
        items: [
          'Logs: a Problems summary at the top groups the day’s warnings and errors by kind, with a count and a plain explanation of what it means and what to do. Click one to see its latest lines.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Logs: the top bar’s once-a-minute server status checks are no longer written to the log (about half of a debug-level log).',
          'Logs: previews in the Kometa collection creator no longer warn that the collection has no TMDb ID.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'TV posters made by Batch Edit, webhooks and auto-generate never used Fanart.tv logos (an internal error was logged as "Fanart series fetch failed").'
        ]
      }
    ]
  },
  {
    version: 'v1.8.35',
    date: '2026-11-05',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Retry queue: with "Reuse cached poster for (days)" turned on, a retry re-sent the poster from the last send (usually the fallback poster the item was queued for) and marked the item resolved, so queued items disappeared. Retries now always render fresh and stay in the queue until the poster meets the template.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.34',
    date: '2026-11-04',
    sections: [
      {
        title: 'New Features',
        items: [
          'Starter overlays: Overlays → Starter overlays adds ready-made overlays in one click. First up: jmxd’s MediaInfo badges and Audience Rating badge (thanks to jmxd, github.com/jmxd/Kometa). Their images are downloaded from his repository when you add them. New starter overlays appear here without updating Simposter, and Replace brings an added one up to date (your changes to it are lost).'
        ]
      }
    ]
  },
  {
    version: 'v1.8.33',
    date: '2026-11-03',
    sections: [
      {
        title: 'Improvements',
        items: [
          'History → Changed Outside Simposter is grouped by library group, then by type (posters, logos, backdrops), with counts. Each group can be collapsed.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Changed Outside Simposter flagged almost every logo after the cache got smaller. Logo checks now compare only what you can see (the hidden colour under transparent areas no longer counts), and the false marks are cleared on the next start.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.32',
    date: '2026-11-03',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Much smaller cache folder: cached posters, backdrops, square art and logos are only shown in the app, so they are now stored at display size (posters 1000px tall, about 100–300 KB) instead of full resolution, and saved renders kept for re-sending are stored as high-quality JPEG. Existing files are shrunk once in the background after updating; Backup still saves full-size images.',
          'Overlays: a Notes & credits field on each overlay, e.g. to thank the creator an overlay was imported from. Shown under the overlay in the list, with clickable links, and kept when the overlay is shared or re-imported.',
          'Overlays: the How overlays work guide is shorter (one line per step).',
          'Overlays: an overlay kept in sync with a live Kometa file now has a Live badge (grey when paused), and its editor says its layers are replaced when the file changes.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Overlays: renaming an overlay (or a layer) no longer asks to refresh posters; only changes that can alter a poster do.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.31',
    date: '2026-11-02',
    sections: [
      {
        title: 'New Features',
        items: [
          'Edit presets in Template Manager by typing values: open a preset and change any setting (Image, Logo, Text, Extras) without opening a poster. Series and season settings each have their own view; season values follow the series unless you set them.',
          'Overlay order on a preset: the Overlays tab lists a preset’s overlays in draw order (top is drawn on top). Add one, move it up or down, switch it between above and below the logo and text, or remove it. The editor’s Overlays list now shows the same order.',
          'Template Manager only shows the settings that apply: the logo hex color only for Custom hex, drop shadow and outline details only when they’re on, text settings only when custom text is on, border details only with a border. Settings are grouped under small headings, and fallback rules are a Fallback tab instead of a separate window.',
          'After a preset’s overlays change (in Template Manager or with Save Preset in the editor), Simposter asks whether to refresh the posters made with that preset. Posters whose overlays were set differently can be included with a separate checkbox.',
          'Date rules for overlays: show a layer only between two dates each year (e.g. Christmas, Halloween, St Patrick’s Day; quick picks included), or by date added, release date or days since release. Put several seasonal layers in one overlay, each with its own dates. A scheduled Overlay Refresh switches them on and off; the preview’s “Pretend today is” lets you check any season now.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'TVDB_API_KEY and FANART_API_KEY set on the container were ignored unless the key was also saved in Settings.',
          'Template Manager: on a phone the preset name was squeezed to nothing by its buttons, so a preset couldn’t be opened by tapping its name.',
          'Template Manager and Batch Edit: the preview panel now stays in view as you scroll down, so pressing ▶ on a preset further down the list shows the preview without scrolling back up.',
          'Template Manager: a preset’s fallback only asks for a fallback preset (it always uses the same template), and the ✎ button also opens the preset’s settings.',
          'With “Items that already have a poster” set to resend, a webhook or new-content scan could re-upload an old poster made before your preset’s current settings or overlays (or with a fallback preset). It now renders fresh with the preset when the preset uses overlays, was edited since, or the saved poster was made with a different or fallback preset.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.30',
    date: '2026-11-02',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Easier to use on a phone. In the poster editor the preview stays at the top of the screen while you scroll the controls (tap "Smaller" to shrink it), and the Send/Save buttons show their names again.',
          'Movies, TV Shows, Batch Edit and History keep their sort and filter options behind one button on a phone, so the posters start near the top. History rows show as small cards instead of a wide table.',
          'Template Manager, Local Assets, Collections, Overlays and Settings no longer run off the side of a phone screen, and use less padding there.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.29',
    date: '2026-10-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Update notifications: when a newer version is available on your branch, Simposter sends a Discord/Apprise notification with what it includes and how to update. Once per version, checked every 6 hours. Turn it off with "App updates" in Settings \u2192 Notifications.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'History shows a poster sent to several servers as one row ("Sent to Plex + Jellyfin") instead of one row per server. The Server filter still shows each server\u2019s sends on their own.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.28',
    date: '2026-10-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Overlay Refresh kept failing on a poster whose movie was removed from the library. It now looks for the movie again (Plex gives a replaced or re-added file a new id) and keeps tracking it there, or, if it\u2019s really gone, stops tracking it and reports it as "no longer in the library".',
          'When Jellyfin/Emby re-imports a movie after a webhook already sent its poster (for example after a Radarr upgrade), the next scan still sends the poster to the new copy, but History keeps the webhook as the source and no second "auto generated" notification is sent.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.27',
    date: '2026-10-30',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Library grids, Collections and Batch Edit load much faster: tiles now use a small copy of each poster (around 50 KB) instead of the full-size poster Simposter sent (several MB each). The copy is made the first time a page is shown and remade when the poster changes. The editors still show the full-size poster.',
          'Updated fastapi to 0.162.0, pydantic-settings to 2.16.1 and apprise to 2.1.0.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'History: a TV season sent to Jellyfin/Emby a second time showed as "Show - Season 1 - Season 1", and season rows had no library. Seasons now show the show\u2019s name once and its library, for Plex and Jellyfin/Emby.',
          'History: clicking a title opened the library page instead of the poster editor. It now opens the editor, including for posters sent to Jellyfin/Emby.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.26',
    date: '2026-10-30',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Overlay Refresh: tracked posters are one sorted list showing each poster\u2019s preset and the overlays it was sent with. Click a column heading to sort by title, preset, overlays or last sent, and filter by preset or overlay. Hover a title to see what\u2019s on the poster right now.',
          'Quieter logs: each poster render now logs one "Not drawn" summary instead of a line per skipped layer (the reasons are still there at DEBUG level), a scan logs one line listing the art that changed in Plex instead of one line per item, and scan progress and other step-by-step lines moved to DEBUG.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.25',
    date: '2026-10-30',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Overlay Refresh: tracked posters are grouped by what’s on the poster (or by the overlays they were sent with), with sorting by title or last sent and a Re-send button per group, instead of one long list.',
          'Overlay Refresh says what changed: "now shows Trending", "no longer shows bg_low", "Resolution: 1080 → 4k" or "Trending restyled (position, color)", with the reason (e.g. "now on list Trending") first.',
          'The Overlay Refresh notification lists each change once with the titles it affected, so every updated poster fits instead of five plus "and 11 more".',
          'The overlay render log says "not on any list it checks" instead of "List is unknown" when the lists were checked and the item isn’t on one.',
          'Updated fastapi to 0.143.0 and numpy to 2.5.4.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Editing a layer’s "Show when" rules, for example UMTK rewriting a live Kometa file’s TMDb ID lists every day, no longer re-renders posters that look the same. Only settings that change how a layer looks count.',
          'The automatic database backup on upgrade now works in Docker (it never ran there, because the image couldn’t tell which version it was) and is taken before the upgrade changes anything. Look for simposter_<old version>.db.bak in config/settings.',
          'Batch Edit with Plex and Jellyfin ticked now sends to Jellyfin for items shown under their Jellyfin copy (before, only Plex got them). When a ticked server is skipped, the log now says why.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.24',
    date: '2026-10-29',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'When a Radarr/Sonarr webhook arrives before Jellyfin/Emby has imported the file, Simposter now checks again over the next ~40 minutes and sends the poster as soon as the item shows up, with its own notification. If the next library scan finds it first, the scan sends it and notifies instead. Before, it waited for the scan and sent no notification.',
          'History records those later Jellyfin/Emby sends as the webhook (they showed as Auto), with the webhook’s template and preset.',
          'History’s library filter lists each library group once (a group’s Plex and Jellyfin libraries both showed as "Movies"), and picking it shows every server’s rows.',
          'Overlay Refresh lists a title on Plex and Jellyfin once, with both servers shown, instead of one row per server. Re-send and Remove overlays on that row apply to both copies, and check results are merged the same way.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.23',
    date: '2026-10-28',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Resending a saved poster with the arrow on a grid card now shows in History, one row per server ("Resent to Plex", "Resent to Jellyfin"), plus a row per season resent to Plex. It wasn’t recorded at all.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.22',
    date: '2026-10-28',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Poster editor: switching to a preset without overlays now unticks the overlays the previous preset had turned on (they stayed ticked). Switching between a show’s series and seasons still keeps the overlays you ticked.',
          'After sending from the poster editor, every server that got the poster shows it: the "current poster" for a Jellyfin/Emby show or season now updates (it kept the old one), and the grid thumbnails of the other servers’ copies refresh too, not just the one on screen.',
          'Search shows a title once per library group, even when it’s on several servers, and opening it lets you send to all of them (it showed one result per server, each sending only to its own server). Groups with "merge items" off still list each copy.',
          'History now shows a row for posters the editor sends to Jellyfin/Emby (only the Plex send was listed), and the Plex row has its library when the editor was opened on the Jellyfin copy.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.21',
    date: '2026-10-27',
    sections: [
      {
        title: 'New Features',
        items: [
          'Overlays → Scheduler has a "Refresh ratings & lists now" button (fetches them regardless of age) and a "Run now" button that runs Overlay Refresh for one library group.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Batch Edit and auto-generate fetch the ratings an overlay needs 100 at a time before rendering, instead of one MDBList request per poster. Ratings already stored are reused.',
          'Ratings are now re-checked every 45 days by default (was 7), which saves MDBList calls. If you never changed it, it moves to 45; a value you set is kept.',
          'Requests to MDBList, TMDb, Fanart.tv and TVDB now show up as Simposter on those services instead of "python-requests".',
          'Clearer logs: Jellyfin/Emby uploads name the title, server and size; a resend says which servers got the poster; a Jellyfin/Emby item re-imported under a new id is called out; linked-library scans are one line per library; and posters changed outside Simposter are summed up in one line per scan.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'With "Items that already have a poster" set to resend, a webhook now also re-sends the poster to the other servers in the library group (it only went to Plex).',
          'Scans no longer re-check the logo or backdrop of items that have none on every scan (a TV show without a logo was flagged as "changed" each time).'
        ]
      }
    ]
  },
  {
    version: 'v1.8.20',
    date: '2026-10-27',
    sections: [
      {
        title: 'New Features',
        items: [
          'TV shows and seasons now have a quality for overlays: a show uses its best episode (a show with any 4K episode counts as 4K, like Kometa), and each season its own best episode. Run a TV scan to fill it in.',
          'Share a preset as a file from Template Manager (the share button on a preset, or Share selected), with its overlays if you like. It downloads a .zip when overlay images or fonts need to go with it, otherwise a .json. Import it with Import / Export → Open file.',
          'More fonts: Simposter downloads 24 open-source font families (Oswald, Anton, Poppins, Raleway, Playfair Display, Cinzel, Bebas Neue and more) from its own font collection. Importing the Simposter defaults downloads them all; the rest of the time they download on first use.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Overlay Refresh now says what changed, for example "now on list Trending: added Trending frame" or "Audience rating 8.4 → 8.7: added High score", instead of only naming the layer.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.19',
    date: '2026-10-27',
    sections: [
      {
        title: 'New Features',
        items: [
          'After you change and save an overlay, Simposter lists the posters that were sent with it and offers to refresh them. Only posters whose overlay now looks different are re-sent.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.18',
    date: '2026-10-26',
    sections: [
      {
        title: 'New Features',
        items: [
          'Kometa import and live Kometa files have a new library type, "Movies and TV Shows": one overlay for both kinds of library, like a Kometa file both libraries point to. Layers that are the same for both are kept once; layers for only one kind (or that look different) only show on that kind.',
          'Overlays → Scheduler: set how often ratings (in days) and lists (in hours) are fetched again. These are the only overlay settings that use API calls. Ratings keep the value you had under MDBList; lists start at once a day. The section also lists every library\'s Overlay Refresh schedule with a link to it.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Overlay Refresh first fetches any list or rating that is due, so a run right after a list\'s refresh time already uses the new list.',
          'Overlay Refresh no longer tracks posters sent with a preset that has no overlays (they could never change). Existing ones are removed on startup.',
          'The Overlays page starts with a short "How overlays work" guide: make an overlay, turn it on in a preset, send posters, and keep them up to date with the Scheduler and Overlay Refresh. It can be hidden.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'TV editor: sending a poster for a Plex show that also has a Jellyfin/Emby copy now goes to every server you pick. It was only sent to Plex. A selected season a picked server doesn\'t have is skipped and named in a message, instead of being sent to another server.',
          'A season poster sent to Plex from the editor now shows in History as "Show - Season 2" with the show\'s year (it showed only "Season 2"), and {title} on the poster is the show\'s name, as in the preview.',
          'Without Plex: retries (scheduled and Retry now) now send Jellyfin/Emby items to their own server and the rest of their library group. They rendered a poster but sent it nowhere, and a network error could drop items from the queue. Overlays → "A real movie or show" now lists Jellyfin/Emby libraries too.',
          'Changing the Floppy server address now asks for the app token again, instead of keeping the saved token for the new address.',
          'Batch Edit: a brief network hiccup reaching TMDb (for example a DNS lookup that times out when several posters start at once) is now retried instead of failing those posters.',
          'A Batch Edit sent only to Jellyfin/Emby now says "Sent" in its notification, with the servers it reached (it said "Saved locally").',
          'Importing a Kometa file again (for example the TV copy of one you imported for movies) without uploading its images now uses the images already in Your images with the same file name, instead of reporting them missing and importing the layers without images. Live Kometa files do the same when an image isn\'t on disk.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.17',
    date: '2026-10-26',
    sections: [
      {
        title: 'New Features',
        items: [
          'Overlay rules can use lists from WeTrakr, SIMKL and Floppy, not just MDBList. Set them up in Settings → General: WeTrakr takes an app key (public lists) and an optional account connection (your private lists and tracking lists), SIMKL takes a client ID and an account connection (your Plan to Watch, Watching, Completed... lists, and custom lists with SIMKL PRO/VIP), and Floppy takes your server address and an app token.',
          'In Show when, "On a list" offers your own lists from every connected service in one dropdown, or you can paste any list link. Lists are cached and refreshed in the background, so a render never waits on a list service.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.16',
    date: '2026-10-25',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Plex items with more than one TMDb ID (Plex sometimes keeps an old one) now use the right ID, the one TMDb links to the item\'s IMDb ID. Before, the first one was used, which could fetch art for the wrong movie and show the item twice in a group with Jellyfin/Emby. Run a library scan to correct existing items.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.15',
    date: '2026-10-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Two new starter presets with a white border: budget-mm2k (the title as text) and budget-cl2k (the logo, with the season number on season posters). New installs get them during setup; existing installs can add them with Template Manager → Import Simposter defaults.',
          'Importing the Simposter defaults also downloads a set of free fonts (Arimo, Roboto, Inter, Montserrat, Lato, Comfortaa, Bebas Neue), so they show in the font lists and are ready to use. Fonts that imported presets use are downloaded too.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Presets that use Arial (including the Simposter starters) no longer fall back to a different-looking font on Docker, where Arial isn\'t installed: they use Arimo, a free font with the same shape and spacing.',
          'The Bebas font from Kometa\'s font collection loads again (it was renamed to Bebas Neue).'
        ]
      }
    ]
  },
  {
    version: 'v1.8.14',
    date: '2026-10-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Changed outside Simposter now covers logos and backdrops too, not just posters. Library scans notice a logo or backdrop changed on the server, and History lists it next to the one Simposter sent, with Put back and Keep server\'s.',
          'A "Changed" badge marks posters, logos and backdrops changed outside Simposter in the Movies, TV Shows, Logos and Backdrops grids. Click it to open the list in History.',
          'Media Mirror can copy Thumb Art between Jellyfin and Emby servers, and Backup / Restore covers Thumb Art for Jellyfin/Emby libraries.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Library scans re-download a logo or backdrop when it changed on the server, without needing Force Refresh.',
          'Overlay Manager: the preview draws text with the same font as the finished poster (uploaded fonts and Kometa fonts), instead of a stand-in from your browser.',
          'Backup / Restore only offers Square Art for Plex libraries.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Kometa overlays: text now uses the same fonts as Kometa (Roboto-Medium by default, and any other font Kometa ships) instead of falling back to a bold system font. Use "Check now" on a live file, or import again, to update an existing overlay.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.13',
    date: '2026-10-22',
    sections: [
      {
        title: 'New Features',
        items: [
          'Live Kometa files: a Browse button next to the file path lets you pick the .yml file from the Simposter server folders instead of typing the path.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Live Kometa files: the status now says which layers were skipped and why (for example, text with no position in the file).',
          'Overlay Manager: a Kometa "backdrop" layer shows as a Background box with its color and size settings, instead of empty text fields, and warns when it has no color.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.12',
    date: '2026-10-22',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Jellyfin/Emby scans are faster: items that haven\'t changed since the last scan are skipped.',
          'Settings → Output is simpler: pick a save layout from cards that show the exact file names it writes. Templates and variables only appear under Custom, where variables can be clicked in.',
          'Settings → Media Servers shows Silo as a coming server type (not usable yet).',
          'Settings → Media Servers marks Emby as "Testing required": it uses the same calls as Jellyfin but hasn\'t been tested on a real Emby server yet.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Jellyfin/Emby: sending to an item that the server re-imported (it gets a new id) no longer fails until the next scan. Simposter finds the item again and sends to it.',
          'Jellyfin/Emby: resolution and audio language badges set up in the Overlay Manager now match Jellyfin items too (they used different value names). Run a scan to update existing items.',
          'Overlay Manager preview shows studio and streaming badges for Jellyfin/Emby items.',
          'Jellyfin/Emby: a library scan with auto-generate on no longer makes a new poster for an item that a Radarr/Sonarr webhook already sent one to.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.11',
    date: '2026-10-22',
    sections: [
      {
        title: 'New Features',
        items: [
          'History → Changed Outside Simposter: Simposter now notices when a poster it sent was changed on the server (Kometa overlays, a manual edit, another tool). Choose what happens: only list it, list and notify, or put the Simposter poster back.',
          'Each changed poster is shown next to the one Simposter sent.',
          'Kometa import now supports blur, font styles of variable fonts, images next to text (addon images) and queues (layers that fill a list of positions, highest weight first). Blur is also a new layer type in the Overlay Manager.',
          'Overlay Refresh can remove overlays: re-send a poster (or a filtered set) without any overlays.',
          'Text layers can insert "Days since added" and "Show status".'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Saving Settings no longer reverts a Media Mirror setup made on the Media Mirror page in the meantime.'
        ]
      },
      {
        title: 'Security',
        items: [
          'Pillow updated to 13.0 (Python 3.11 and newer) and Vite to 8.3.5.',
          'Restoring a database backup only reuses a stored media server key when the server address is the same.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.10',
    date: '2026-10-21',
    sections: [
      {
        title: 'Security',
        items: [
          'API keys and tokens (Fanart, TVDB, MDBList, Jellyfin/Emby, the webhook secret) are now hidden in the log and in error messages, not only the Plex token and TMDb key.',
          'Image links (Kometa imports, URL badges, editor URLs, logo/backdrop sends) are checked again at every redirect, so a public link can no longer redirect to a device on your network.'
        ]
      },
      {
        title: 'Improvements',
        items: [
          'New overlay guide (docs/OVERLAYS.md), and the README, getting-started, media server, collections, architecture and workflow docs are updated for the overlay features.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.04',
    date: '2026-10-21',
    sections: [
      {
        title: 'New Features',
        items: [
          'Kometa import: "Paste YAML" lets you paste an overlay file instead of uploading it. You can still add the images, fonts or zip it uses alongside.',
          'Two new "Show when" fields: Days since added (from the date your last scan recorded) and Show status (continuing, ended, canceled or upcoming, from TMDb, for TV shows). Both have example values in the preview.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'TSSK overlay files now import correctly: their status filters (tvdb_status / tmdb_status) and "added" filters work instead of hiding the layer.',
          'Filters with several comma-separated values, such as "label.not: Coming Soon, RequestNeeded", are now treated as separate values, as Kometa does. Before, they were read as one value and never matched.',
          'Kometa overlays named "backdrop…" are imported as background boxes, as Kometa draws them, instead of looking for an image file.',
          'An empty or comment-only overlay file (for example one TSSK has not filled yet) imports as an overlay with no layers instead of failing.',
          'Overlays matched by a TMDb/TVDB ID list no longer show as a warning in the import report; the note about re-importing to update the list is shown as information.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.03',
    date: '2026-10-20',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Kometa imports now download images an overlay links to (url, git or Kometa defaults) into your image library, so they show in the editor\'s Image list and don\'t depend on the link. Image layers also show their link in the editor. Re-import files you imported before.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.02',
    date: '2026-10-20',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Fast-render overlay layers (matte, fade, vignette) are now built for every preset when Simposter starts, and again when a preset is saved or imported, so the first batch render is already fast.',
          'Clearer logs: each poster with overlays gets a short summary of the data used (including ratings, or why they weren\'t loaded), the layers drawn, and why each other layer was skipped. Internal details moved to the debug log level.',
          'Overlay Refresh lists which overlays each poster was sent with. Filter by an overlay, then re-send every poster that has it, or re-send a single poster.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'A season poster with its own matte, fade or vignette, or a Square Art render, could reuse the series poster\'s cached effects (or the other way round). Each now has its own.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.01',
    date: '2026-10-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Live Kometa files (Overlay Manager, Advanced): point Simposter at an overlay file another tool keeps rewriting, like UMTK\'s daily files. It re-reads the file on a schedule, re-imports it into the same overlay when it changed, and can re-render the posters whose overlay now looks different.',
          'Kometa files that list movies or shows by ID (tmdb_movie, tmdb_show, tvdb_show) now import, matching each item by its TMDb or TVDB ID. Re-import files you imported before to pick this up.',
          'TMDb ID and TVDB ID can be used in Show when.'
        ]
      }
    ]
  },
  {
    version: 'v1.8.0',
    date: '2026-10-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Overlays are much easier to build: layers are listed top-down (the top one is drawn on top), each layer has Look, Position and Show when tabs, and settings are grouped in labelled boxes.',
          'Show when: put a layer, or a whole overlay, only on posters that match, e.g. only 4K movies, only TrueHD Atmos, only files named "remux", or only movies rated 8 or higher.',
          'Badge sets: group layers that shouldn\'t appear together (like 4K, 1080p and 720p) so only the first match is drawn.',
          'Text layers can show values per movie, e.g. {audience_rating} or {mdb_imdb_rating}, picked from an Insert value list.',
          'MDBList ratings and lists for overlays (add your API key in Settings, General).',
          'Import Kometa overlay files, with a report of anything Simposter can\'t do yet.',
          'Overlay Refresh: re-render posters whose overlay would now look different, on a schedule per library group.',
          'Preview improvements: compare the overlay on several posters at once, a warning on layers that would show nothing, and a bigger editor.',
          'The version badge now tells you when your branch has an update, or when your branch was merged and you should switch to another one.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Text layers showed {values} as written instead of filling them in.',
          'The overlay preview limited image badges to half the poster width, so a larger Scale did nothing.',
          'The update check never worked.'
        ]
      }
    ]
  },
  {
    version: 'v1.7.12',
    date: '2026-10-16',
    sections: [
      {
        title: 'New Features',
        items: [
          'Preset export now includes the overlay configs a preset uses and their badge images, so the preset looks the same when imported on another Simposter. Export selected presets, all presets or a compact copy, then use Download file or Open file in Template Manager.',
          'Database backup now covers your settings, presets, overlay configs and badge images. Restore by choosing the backup file; API keys left out of the backup keep their current values.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Database backup export and import (Settings, Advanced) failed every time; both work again.',
          'Clearing every overlay in the editor and saving the preset now removes them; before, the preset kept its old overlays.'
        ]
      }
    ]
  },
  {
    version: 'v1.7.11',
    date: '2026-10-15',
    sections: [
      {
        title: 'New Features',
        items: [
          'Editor preview toolbar: show the logo and text boxes right on the preview, then drag a box to move it or drag its corner to resize it.',
          'Guides on the preview: center lines and a safe-area margin to help line things up.',
          'The preview status now says Not up to date when settings changed after the last render.',
          'The Current poster/logo column can be hidden, and Add to Retry Queue moved into a menu next to the Send button.'
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Opening Simposter at its base address no longer shows every movie library at once with Plex and Jellyfin copies as separate cards; it opens the first library, merged as expected.'
        ]
      }
    ]
  },
  {
    version: 'v1.7.10',
    date: '2026-10-14',
    sections: [
      {
        title: 'New Features',
        items: [
          'Refreshed manual editor: the left panel now has Image, Logo, Text and Extras tabs, with the preset bar pinned at the top and the Preview button at the bottom. Less-used settings (fades, drop shadow, boxes, font, outline) sit in small collapsible groups that show their current values when closed. Sliders take one line each, related dropdowns share a row, and the upload box is now a small Upload button next to "View all".',
          'Labels to remove are now pinned above the Preview button on every tab, so they\'re always in view before you send.',
          'Two bounding boxes: the logo and Custom Text each have their own box (yellow and blue outlines on the preview). Custom Text always sits in its box and shrinks to fit it. Existing presets are converted automatically and render the same as before.',
          'Backdrops as poster backgrounds: switch the Images dropdown to Backdrops, filter them by text/textless, and zoom or pan a backdrop in the editor. "View all" opens every poster or backdrop in a larger picker.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Saving a preset (or Save As) no longer resets its season poster settings to "No Logo".',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Imported Simposter starter presets have text shadow turned off, and simposter-main\'s season text uses Comfortaa-Medium with no extra letter spacing.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.08',
    date: '2026-10-13',
    sections: [
      {
        title: 'New Features',
        items: [
          'Thumb Art for Jellyfin and Emby: a new Thumb Art page (in a library\'s menu when its group has a Jellyfin or Emby library) for the 16:9 "Thumb" image those servers show in thumbnail views. Make one from a backdrop with your template/preset, adjust the backdrop position and logo size, then send it to the title\'s Jellyfin/Emby copies or save it to disk. Plex has no Thumb slot, so it\'s Jellyfin/Emby only.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Square Art shows a Plex icon in its header when the library is linked to Jellyfin or Emby, and Thumb Art shows the Jellyfin/Emby icon, so it\'s clear which server each one is for.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.07',
    date: '2026-10-09',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Library scans (scheduled and manual) now pick up posters changed outside Simposter, e.g. by Kometa overlays, on Plex, Jellyfin and Emby. Only changed posters are re-downloaded, so scans stay fast and you no longer need "Force Refresh All Art" for this.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.06',
    date: '2026-10-09',
    sections: [
      {
        title: 'New Features',
        items: [
          'Media Mirror now sends a Discord/Apprise summary when a run finishes: servers, and how many posters, logos, backdrops and collections were copied (e.g. "Posters: 3/40 copied"). Scheduled runs only notify when something changed or failed. Toggle it under Settings → Notifications.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'History showed Jellyfin season posters with only the show name. They now read "Show - Season N" with the year, matching the Plex rows.',
          'Posters delivered to Jellyfin after it imported a show now record the preset in History instead of "—".',
        ]
      }
    ]
  },
  {
    version: 'v1.7.05',
    date: '2026-10-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Notifications for a logo or backdrop picked from TMDb/Fanart had no thumbnail. The chosen image is now attached.',
          'Logo and backdrop notifications showed "Preset: N/A". The Preset field is now left out when no preset was used.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.04',
    date: '2026-10-08',
    sections: [
      {
        title: 'New Features',
        items: [
          'The Logo and Backdrop editors can send to every server an item is on. With more than one, Send opens a picker so you can choose which servers get it.',
          'Local Assets: resend a saved poster to any server in its library group, rename a file, and resize the thumbnails with a slider.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Notifications now read Library / Preset / Action / Servers, showing the preset name and every server the poster reached.',
          'If Radarr/Sonarr fires before Jellyfin or Emby has imported the file, the poster is now sent to that server after its next library scan.',
          'The "PNG exceeds Plex\'s upload size limit" warning no longer appears for Jellyfin/Emby-only uploads.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Every Sonarr webhook failed with "name \'plex_fallback\' is not defined".',
          'Local Assets could hide a poster saved from a library group (for example, one saved while viewing the Jellyfin copy).',
        ]
      }
    ]
  },
  {
    version: 'v1.7.03',
    date: '2026-10-07',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Sending a poster and logo to several servers now produces one notification instead of one per upload. It lists every server it went to, which assets were sent, the library and the template/preset, with the poster attached.',
          'The notification library filter now understands library groups: picking a library also covers the other libraries in its group, so Jellyfin/Emby sends are no longer filtered out.',
          'Kometa presets no longer appear in the auto-generate preset list of a library group, since they only apply to collections.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Logo notifications from the editor showed "Unknown Library".',
          'Docker: a fresh install could crash with "attempt to write a readonly database".',
          'Picking an auto-generate preset for a group with a Plex library left the dropdown blank.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.02',
    date: '2026-10-07',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Plex, Jellyfin and Emby are now treated the same throughout. The setup wizard connects all of your servers on one page, with the same steps for each.',
          'Library groups (Settings → Libraries) show the libraries of every server in the same style, with one "+ Link a library..." picker covering all your servers.',
          'Scheduled scans can be limited to chosen library groups, and each group is scanned on every server it includes. The setup wizard now offers a scan schedule even without Plex.',
          'The main Plex server has an Enabled checkbox like your other servers. Untick it to switch Plex off without losing its settings.',
          'The Media Servers page only labels a Plex server "Primary" when you have more than one.',
          'New Media Servers guide in the docs, and the other docs now cover Jellyfin and Emby.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Scan buttons on Jellyfin/Emby-only groups stayed clickable during another scan and then failed with "A scan is already in progress".',
          'Scheduled scans no longer scan each linked Jellyfin/Emby library twice.',
          'Libraries from a second Plex server now show up on their library group.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.01',
    date: '2026-10-07',
    sections: [
      {
        title: 'New Features',
        items: [
          'Collection matching: link collections with different names across servers (e.g. "MCU" on Plex and "Marvel Films" on Jellyfin), or split a wrong automatic match. Open it from the "Collection matching" button on the Collections page.',
          'Media server maintenance: Settings → Cleanup now has a section for each of your media servers. Jellyfin servers can run their built-in cleanup tasks (optimize database, clean cache/transcode/log folders, clean the activity log) with last-run results and live progress.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Plex maintenance (Empty Trash, Clean Bundles, Optimize Database) now works for every Plex server you have added, not just the main one.',
        ]
      }
    ]
  },
  {
    version: 'v1.7.0',
    date: '2026-10-07',
    sections: [
      {
        title: 'New Features',
        items: [
          'Jellyfin and Emby support: connect Plex, Jellyfin and/or Emby in any combination — Plex is no longer required.',
          'Library groups: link the same library across servers. Posters, logos and backdrops can be sent to every server in a group, and the same title on two servers shows as one card.',
          'Collections now work with Jellyfin too, including a "Show posters from" switch and sending to more than one server.',
          'Media Mirror: copy artwork from one server to the others in a group, by hand or on a schedule. Only changed images are re-copied.',
          'Webhooks can target a library group by name — the Webhook URL Generator now lists your groups, and posters go to every library in the chosen group.',
          'Automatic poster generation now works for Jellyfin/Emby libraries during scans, not just Plex.',
          'New poster/logo upload window: choose a local file or paste an image URL, with a live preview.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Library and group names are shown instead of internal IDs in History, Local Assets, notifications and backups.',
          'Removing a media server now cleans up all of its cached posters and scan data once you save.',
          'Removing Plex now sticks, even if PLEX_URL/PLEX_TOKEN are set as environment variables.',
          'Large library scans no longer stall after the movies step, and Save Changes registers on the first click.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Webhooks for a Jellyfin/Emby-only setup no longer try to reach a Plex server that is not configured.',
          'Local poster/logo uploads no longer fail with "blocked network range" on some networks.',
          'Kometa presets in Template Manager now preview as a collection instead of over a movie poster.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.2',
    date: '2026-09-30',
    sections: [
      {
        title: 'New Features',
        items: [
          'Beta version of Jellyfin/Emby support implemented — connect one or more media servers, link libraries into shared groups, browse merged content, and send posters/logos/backdrops across servers. Still in beta: please report any issues you run into.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.114',
    date: '2026-09-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Settings → Media Servers: add, enable, test, and remove Plex/Jellyfin/Emby connections through the UI. Early groundwork for upcoming Jellyfin/Emby support — nothing else in the app uses these servers yet.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.113',
    date: '2026-09-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Internal backend addition (no user-facing change yet): a Jellyfin/Emby implementation of the new media-server abstraction, plus temporary developer endpoints to test it against a real instance. Groundwork for upcoming Jellyfin/Emby support — nothing in the app uses this yet.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.112',
    date: '2026-09-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Internal backend addition (no user-facing change): a new abstraction layer for talking to a media server, with the first implementation wrapping existing Plex code. Nothing in the app uses it yet — groundwork for upcoming Jellyfin/Emby support.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.111',
    date: '2026-09-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Internal database groundwork (no user-facing change): every cache table now tracks which configured media server a row belongs to, preparing for upcoming Jellyfin/Emby support. Existing installs are unaffected — nothing changes until a second server is actually added.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.110',
    date: '2026-09-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Internal refactor (no user-facing change): consolidated 4 duplicated places that fetch Plex metadata for overlay badges into one shared function, plus removed a redundant metadata fetch in Save. Groundwork for upcoming Jellyfin support.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.109',
    date: '2026-09-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Added a new "big update" highlight reel (majorReleases.ts) covering everything since the last main-branch merge point (v1.6.87) — Square Art, Backdrops, the Cleanup tool, the expanded Backup/Restore, and Retry Queue improvements — shown automatically to anyone crossing that gap.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.108',
    date: '2026-09-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Backup / Restore now supports Logos, Backdrops, and Square Art, not just Posters — choose what to back up with a checklist, and restore each type independently.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.107',
    date: '2026-09-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Logos, Backdrops, and Square Art can now sort by Date Added and filter by label, matching what Movies/TV Shows already offer.',
          'Discord/Apprise notifications now say when a logo, backdrop, or square art was sent — not just posters.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.106',
    date: '2026-09-22',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the "Poster Shift Y" slider silently doing nothing for most posters — a recent change meant to help Square Art had accidentally removed its ability to shift the poster off-frame and reveal a black border at larger values, which is how it always worked. That behavior is restored for regular posters; Square Art keeps its own separate behavior unchanged.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.105',
    date: '2026-09-21',
    sections: [
      {
        title: 'New Features',
        items: [
          'The movie/TV/collection editor now shows quick links to TMDb, TVDB, Fanart.tv, and MediUX under the title, so you can jump straight to the source page for that item.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.104',
    date: '2026-09-21',
    sections: [
      {
        title: 'Improvements',
        items: [
          "An unreleased movie/show with no poster art on TMDb/Fanart.tv yet no longer shows up as a \"failed\" entry in History every retry cycle — it's not really a failure, just nothing to render with yet, so it now stays quietly pending until art becomes available.",
        ]
      }
    ]
  },
  {
    version: 'v1.6.103',
    date: '2026-09-20',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a Cleanup tool (Settings → Cleanup) — scans for orphaned poster/logo/backdrop/square art cache, stale overlay effect renders, unused uploaded images, unused overlay badge assets, and old History entries, and shows exactly how much disk space each would reclaim. Nothing is ever deleted directly — everything moves to a reversible trash first, which you empty yourself whenever you\'re ready.',
          'Added one-click buttons for Plex\'s own maintenance operations (Empty Trash, Clean Bundles, Optimize Database) right next to the cleanup tool, so you don\'t have to wait for Plex\'s own weekly schedule.',
          'Cleanup can now run automatically on a schedule (Settings → Cleanup → Scheduled Cleanup) — off by default for new installs, weekly by default if enabled, fully customizable (cron expression, which categories, history age), and never auto-empties the trash on its own. Existing installs upgrading to this version get it turned on automatically (new installs don\'t) — see this version\'s note below.',
          'Global search now asks what you want to edit — Poster, Logo, Backdrop, or Square Art — instead of always jumping straight to the poster editor. Works the same from any page.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'If you\'re upgrading from an earlier version with Plex already configured, Scheduled Cleanup is turned on for you automatically (weekly, all categories) — your cache has likely accumulated real orphaned files by now. Brand new installs start with it off, same as every other automation feature in Simposter. You can change or disable this anytime in Settings → Cleanup.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.102',
    date: '2026-09-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Logos, Backdrops, and Square Art now load and browse as fast as Movies/TV Shows — grid images are cached by the browser forever (same as posters) instead of being re-checked with the server on every single view, and Backdrops/Square Art get a small generated thumbnail for grid display instead of downloading the full-resolution original for every tile.',
          'Those thumbnails are now pre-generated during a library scan and right after a Send to Plex, so the very first time you open the grid there\'s no one-time delay generating them — same as how Movies/TV Shows never have a "first view" slowdown.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.101',
    date: '2026-09-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Each backdrop in the Backdrops grid now has its own "refresh from Plex" button, matching the one Movies/TV Shows posters already have — re-checks just that one item instead of only re-reading whatever was already cached.',
          'The "Refresh" button on Logos/Backdrops/Square Art now shows a busy state for the whole operation, even when instant-loading from cache — previously it gave no feedback while quietly re-fetching in the background, which could look stuck and invite repeated clicks.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed Square Art\'s grid never updating after a successful Send to Plex, in any session — the modal never actually notified the grid at all, so only the modal\'s own "Current Square Art" display ever reflected a send.',
          'Fixed Logos/Backdrops/Square Art showing a stale image again after navigating back within the same session, even right after a successful send — the instant-load cache added last version wasn\'t being updated when an item changed, only when the whole list was re-fetched.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.100',
    date: '2026-09-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Logos, Backdrops, and Square Art now paginate like Movies/TV Shows do, using the same "Poster Density" setting for page size — previously every item in the library loaded and rendered at once on these three pages, which is what was triggering the rate-limit errors below on larger libraries.',
          'Logos, Backdrops, and Square Art now load instantly on repeat visits, same as Movies/TV Shows — previously every visit paid a full network round-trip even though the underlying data was often already cached from viewing Movies/TV Shows moments earlier.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Rate limit exceeded" (429) errors when browsing Backdrops or Square Art on a larger library — those two endpoints had no dedicated rate limit and fell through to a low default meant for infrequently-called endpoints, unlike Movies/TV Shows/Logos which already had a higher limit.',
          'Fixed the "Current Backdrop"/"Current Logo" preview in their respective editor modals not updating right after a successful Send to Plex — it kept showing the old image until the modal was closed and reopened.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.99',
    date: '2026-09-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Square Art now shows "Current Square Art (in Plex)" when you open a title — so you can see what\'s actually active in Plex before generating a new one, with a refresh button to double-check against Plex live. Sending updates this immediately using the just-uploaded image, instead of racing a fresh Plex fetch that might not have processed the upload yet.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.98',
    date: '2026-09-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Square Art can now Send to Plex — it uses Plex\'s own dedicated "square art" slot (confirmed via python-plexapi), which is completely separate from the regular poster and background/art, so sending it never overwrites either.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the "Poster Position (Up/Down)" slider not actually revealing more of the source image — the poster was being cropped to the exact canvas size before the shift was applied, so shifting just clipped the poster\'s own edge and showed empty canvas instead of more content. This also affected the normal editor\'s "Poster Shift Y %" slider, just less visibly there.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.97',
    date: '2026-09-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Added a "Poster Position (Up/Down)" slider to Square Art — a square crop throws away much more of a poster\'s height than the normal canvas, so being able to recenter which part of the source image survives the crop matters more here. Reuses the same poster_shift_y option the normal editor already has.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.96',
    date: '2026-09-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Square Art now lets you pick the source poster and logo from TMDb/Fanart candidates, instead of silently reusing the item\'s current Plex poster. That reuse was a real bug, not just a missing feature — a Simposter-managed library\'s "current poster" is usually already a Simposter render (background + logo baked together), so squashing that into a square canvas and compositing another logo on top produced a broken double-composited result. Defaults to a textless candidate when one exists.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.95',
    date: '2026-09-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Moved "Add to Retry Queue" below Current Plex Logo (separated from Save/Send) and restricted its template picker to Uniform Logo — Kometa is collections-only and should never have been selectable there.',
          'Backdrop uploads to Plex now try both possible upload paths (/arts and /art) — the singular /art path that only the read side actually uses was consistently dropping the connection.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.94',
    date: '2026-09-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          '"Add to Retry Queue" now lets you pick which template/preset to retry with, instead of silently reusing whatever\'s currently selected in the editor — the whole point of the feature is switching to a different (e.g. textless+logo) template once one becomes usable.',
          'Fixed newly-scanned Backdrops never actually caching — the scan was looking for a background-art entry inside Plex\'s metadata Image[] array, which doesn\'t reliably include one; now fetches Plex\'s direct /art endpoint first (the same approach already used for posters), falling back to the old lookup.',
          'Fixed Square Art\'s preview failing with "Private/internal network URLs are not allowed for this host" whenever Simposter is reached via a LAN IP — the SSRF allowlist covered /api/movie/ and /api/tv-show/ but not the sibling /api/logo/ and /api/backdrop/ cache routes, which Square Art is the first feature to feed back into the render pipeline.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.93',
    date: '2026-09-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a new "🔳 Square Art" library section (movies and TV shows) — generate square (1:1) art from a title\'s current poster/logo using your existing template/preset, rendered against a square canvas instead of a new template. Save-to-disk only (no Plex upload — Plex has no square-art slot).',
        ]
      }
    ]
  },
  {
    version: 'v1.6.92',
    date: '2026-09-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a new "🎞️ Backdrops" library section (movies and TV shows) — mirrors the existing Logos tab. Browse, preview, and send Plex background art (fanart) per item, sourced from TMDb/Fanart/TVDB, with drag-and-drop upload support.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.91',
    date: '2026-09-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added "Add to Retry Queue" to the manual editor (movies and TV shows) — pick a non-textless poster now to get something live immediately, and queue the item so Simposter automatically re-renders and resends with your current template/preset once a genuinely textless poster becomes available on TMDb/Fanart.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.90',
    date: '2026-09-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'History → Retry Queue: an item whose retries were abandoned (max attempts reached, or the Plex item confirmed gone) is now removed from the queue entirely instead of lingering as an "ABANDONED" row. Previously, if that title was later re-added to Plex — which arrives under a brand-new internal ID — it would show up as a second, separate PENDING row, making the same movie/show appear twice in the list.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.89',
    date: '2026-09-04',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          '"Reuse Cached Poster For (days)" (added last release) now measures its grace period correctly — from when a title was last confirmed present in your library during a scan, not from when its poster was last (re)generated. A movie that hasn\'t needed a fresh render in months could previously "expire" out of reuse eligibility just from disuse, even though it never left the library.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.88',
    date: '2026-09-04',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added "Reuse Cached Poster For (days)" (Settings → Automation) — protects against a Radarr/Sonarr re-grab (or a tool like UMTK re-downloading a trailer) causing Plex to re-match a movie/show under a new internal ID, which previously looked identical to a genuinely new library addition and could silently overwrite a poster you already tuned. When enabled, a webhook or scheduled scan resends the recent poster instead of regenerating from scratch. Off by default.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.87',
    date: '2026-09-02',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Added proper PNG app icons (192px, 512px, and an Apple touch icon) alongside the SVG favicon, for browsers/devices that don\'t render SVG favicons and for "Add to Home Screen" on mobile.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.86',
    date: '2026-09-02',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed webhook-triggered TV season renders showing "FAILED" in History even when the season poster was already up to date and nothing needed to change — Simposter was crashing on its own logging after correctly determining there was nothing to do.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.85',
    date: '2026-09-01',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a movie or show removed from Plex retrying forever in the background, generating a new failed entry in History every retry cycle instead of being removed from the retry queue once it was confirmed gone.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.84',
    date: '2026-09-01',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the browser tab icon (and any other file dropped in the app\'s public assets folder) not showing up when running Simposter in Docker, even though it worked fine in a local dev environment — the built-in web server was serving the wrong content for it.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.83',
    date: '2026-08-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the browser tab icon showing up blank — an embedded stylesheet in the favicon (added for light/dark theme support) wasn\'t reliably handled by some browsers\' favicon renderer. Removed it in favor of a simpler, always-visible design.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.82',
    date: '2026-08-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the new logo mark looking off in light theme — dropped the dark background square from the sidebar/top bar icon, and the sparkle accent now tracks the current theme\'s text color instead of a fixed near-white that was invisible against a light background.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.81',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a real logo mark next to the Simposter wordmark in the top bar and the sidebar, instead of just text.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.80',
    date: '2026-08-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Test Connection" (Settings and the setup wizard) failing with a Plex URL that has a trailing slash — it built a double-slash path that Plex rejects. The URL is also cleaned up automatically when saved, so this can\'t linger even if it was already saved with a trailing slash.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.79',
    date: '2026-08-31',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Docs: Getting Started now covers pulling the pre-built Docker image from GHCR, not just building from source — the old docs incorrectly said no registry image existed.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.78',
    date: '2026-08-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          '"Label to Add After Sending" now actually applies the label. The previous fix only added better detection that it wasn\'t working — this release fixes the actual cause: Plex doesn\'t support the "append one label" API call this used, so it now fetches an item\'s existing labels and writes the full set back (existing + new) the way Plex\'s API actually expects.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.77',
    date: '2026-08-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'The new "Label to Add After Sending" feature could report success without the label actually landing on the Plex item — it now verifies the label actually stuck (re-checking the item) before considering it done, and tries every fallback method until one genuinely works.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Removed the redundant "Labels to Remove After Sending" field from Settings → Automation — Settings → Libraries\' per-library "Default Labels to Remove" is the one that actually matters and was already covering this.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.76',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added "Kometa Compatibility" (Settings → Libraries) — when enabled, any library you add from now on automatically gets "Overlay" checked in Default Labels to Remove, matching what the startup wizard\'s "Using Kometa?" step already does for libraries selected during onboarding.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Refreshed the "budget-daps" starter preset\'s look (repositioned/resized logo box, lower vignette).',
        ]
      }
    ]
  },
  {
    version: 'v1.6.75',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a new "textless-border" starter preset and refreshed "budget-daps" with an updated look — now 4 Uniform Logo presets + 2 Kometa presets ship as starter presets (onboarding and Template Manager\'s "Import Simposter defaults").',
        ]
      }
    ]
  },
  {
    version: 'v1.6.74',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Simposter can now actually tag Plex items with a label after sending a poster (Settings → Automation → "Label to Add After Sending"). Works across every send path — manual, batch, webhook, auto-generate, and resend.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the onboarding wizard\'s "Apply a label after sending a poster?" toggle silently doing nothing — it was wired to the (unrelated) label-removal setting instead of actually adding a label.',
          'Relabeled Settings → Automation\'s "Default Labels for Webhook Posters" to "Labels to Remove After Sending" and clarified its description — it strips labels, it never added them, despite the old name suggesting otherwise.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.73',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a "Run Startup Wizard" button to Settings → Advanced, so the first-time setup wizard can be re-run any time (e.g. if it was skipped) instead of only appearing on first launch.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.72',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added an "Import Simposter defaults" button to Template Manager\'s Import/Export section — pulls in the same 5 starter presets onboarding offers, any time, not just on first run.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.71',
    date: '2026-08-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'Onboarding now imports a full set of 5 starter presets (3 Uniform Logo looks + 2 Kometa collection presets) instead of just one.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          '"Copy Compact" (Template Manager) and the webhook URL copy button in Settings → Automation no longer fail with "navigator.clipboard is undefined" when the app is reached over plain HTTP.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.70',
    date: '2026-08-28',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Save As" in the TV editor always failing with "Cannot save season options as new preset" when creating a new preset while viewing a season poster.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.69',
    date: '2026-08-28',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the TV editor\'s "Save to Disk" sometimes saving a poster with a logo even when Logo Mode was set to "No Logo", and sometimes not applying a season\'s own text color or other custom settings.',
          'Fixed editing one show or season\'s settings occasionally bleeding into a different season\'s or the series\' saved poster.',
          'Fixed the "Rendered Posters" thumbnail strip not updating after a settings change until you clicked into that season.',
          'Fixed adding or removing a Plex library in Settings silently not saving — picking a library from the dropdown could look like it worked but never actually persisted.',
          'Fixed the "Flat" TV save layout creating a subfolder per show instead of truly flat files, and season posters sometimes saving with the season\'s own label (e.g. "Season 1") instead of the show\'s name.',
        ]
      },
      {
        title: 'New Features',
        items: [
          'Removing a library in Settings now works properly, with a confirmation and full cleanup of its cached posters/labels once you save.',
          'Adding a new library now automatically scans it as soon as you save, instead of leaving it empty until the next scheduled scan.',
          'Settings sections now only show "unsaved changes" for the specific section you actually changed.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.68',
    date: '2026-08-27',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed logo thumbnails sometimes showing up as a blank tile in the logo picker — a resized preview image occasionally failed to load even though the logo itself was fine; it now automatically falls back to the full-size image.',
          'Fixed logo tiles in the Logos tab sometimes showing up blank after a batch or webhook send — the cached logo was pointing at an external image link instead of a local copy, so it depended on that external source staying available.',
          'Fixed the "Current Logo" preview at the top of the logo editor popup showing a broken image icon instead of a clean "No logo cached yet" message when its logo failed to load.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.67',
    date: '2026-08-27',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "No Logo" mode being ignored when using Save to Disk for TV show posters — a logo could still get added even with Logo Mode set to "No Logo". Only affected the manual TV editor\'s Save to Disk button; Send to Plex was never affected.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.66',
    date: '2026-08-27',
    sections: [
      {
        title: 'Performance',
        items: [
          'Sending a poster to Plex (manual or batch) is noticeably faster — the PNG encode now tries a quick pass first and only falls back to the slower, maximum-effort one on the rare poster that actually needs it, with no change in image quality either way.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Backend logs now show the actual movie/show name and how long each step took, instead of just an internal ID — makes it much easier to see what\'s happening during a batch run or troubleshoot a slow send.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.65',
    date: '2026-08-27',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a Plex status indicator in the top bar so you know right away if your Plex server goes down, instead of finding out when something silently stops working.',
          'Settings and the setup wizard now note that a Fanart.tv API key is needed for Collection posters to auto-find a logo — TMDb has no artwork for Collections at all.',
        ]
      },
      {
        title: 'Performance',
        items: [
          "Sending a poster to Plex (manual or batch) now reuses an existing connection instead of opening a new one for every upload, and label removal no longer re-fetches metadata it just fetched moments earlier.",
        ]
      }
    ]
  },
  {
    version: 'v1.6.64',
    date: '2026-08-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the manual "Retry Now" button (History → Retry Queue) always re-sending a poster to Plex even when it still didn\'t meet the template (missing logo, fallback poster/logo used) — it now checks first and only sends when the render actually meets spec, matching how the automatic background retry already worked.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.63',
    date: '2026-08-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed posters getting stuck failing to load when quickly cycling through several library pages — the poster/logo endpoints had a rate limit too low for large "Poster Density" page sizes and were getting tripped by normal browsing.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.62',
    date: '2026-08-24',
    sections: [
      {
        title: 'Performance',
        items: [
          'Live preview and rendering could take several seconds to over 10 seconds in some cases — TMDb and Fanart.tv lookups were being re-fetched from scratch on every slider change instead of being reused. These are now cached briefly, which should make editing noticeably snappier.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.61',
    date: '2026-08-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the movie/collection editor preview sometimes showing a different movie\'s poster after switching items, or "jumping" back to an older slider value while dragging — a slower, stale render could land after a newer one and overwrite it.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.60',
    date: '2026-08-24',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a webhook bug that could reprocess the wrong movie or TV show when one TMDb/TVDb ID happened to be a numeric prefix of another (e.g. ID 58 vs ID 5825) — the item matching logic was doing a substring check instead of an exact match.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.59',
    date: '2026-08-23',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the Kometa Creator not showing a "Preset saved!" confirmation when saving a preset.',
          'Fixed the Kometa Creator not saving the selected logo with a preset — reloading or reselecting the preset now correctly restores the logo you had set.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.58',
    date: '2026-08-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'The {folder} save-path variable now works for TV shows, not just movies — resolves to the real on-disk show folder name instead of falling back to the title. Thank you romquenin for the contribution!',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed TV series poster filenames including a stray "(Series)" when using {title} in a save path. Thank you romquenin for the contribution!',
        ]
      }
    ]
  },
  {
    version: 'v1.6.57',
    date: '2026-08-21',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed items that were deleted or reorganized in Plex getting stuck in the retry queue forever, silently adding a new "failed" entry to History every retry cycle. These are now automatically detected and removed from the queue.',
          'Failed History entries now show the actual movie/show title when available, instead of just "(rating key 12345)".',
        ]
      }
    ]
  },
  {
    version: 'v1.6.56',
    date: '2026-08-21',
    sections: [
      {
        title: 'New Features',
        items: [
          'Kometa Creator now has full logo parity with the Simposter Creator: a "Current Plex Logo" preview, a "Send logo" toggle, and a standalone "Send Logo" button.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the "Choose your creator" popup on the Collections page sometimes appearing off-screen (requiring a scroll to find it) if you\'d scrolled down a long collections list before clicking one.',
          'Fixed API rate-limiting returning a generic server error instead of a proper "please slow down" response when a client sent too many requests too quickly.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.55',
    date: '2026-08-21',
    sections: [
      {
        title: 'New Features',
        items: [
          'Plex Collections now have two dedicated poster creators, alongside Movies and TV Shows: the Simposter Creator (the familiar manual editor, now genuinely collection-aware — pulls real posters from TMDb) and the new Kometa Creator, a from-scratch poster style with flat/textured backgrounds, gradient fades, a centered logo, text, and a border — modeled on the Kometa community\'s own poster conventions.',
          'Collection logos: if Fanart.tv has franchise-wide art for a collection (e.g. a shared "The Lord of the Rings" logo), it now loads automatically in both creators. If not, you can manually import a logo from any movie in the collection instead.',
          'Collections gained their own Save Location setting (Settings → Output), a "Refresh Cache" button, and a working per-card refresh button.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed collections occasionally showing duplicate or blank poster cards after a library scan.',
          'Fixed some collections resolving to the wrong TMDb collection (e.g. a documentary about a franchise instead of the actual trilogy).',
        ]
      }
    ]
  },
  {
    version: 'v1.6.54',
    date: '2026-08-20',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the onboarding wizard\'s TMDb and TVDB "Test" buttons failing with a generic error instead of actually validating the key — they were still using an old request format that pre-dated a security change to those endpoints. Testing keys from Settings was not affected.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.53',
    date: '2026-08-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a new {season number} template variable for Custom Text — just the season number (e.g. "3"), separate from {season} which always spells out "Season 3" in English. Great for other languages or a custom format.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Raised the logo drop shadow\'s Size/Blur slider max from 150px to 250px.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.52',
    date: '2026-08-19',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Moved the logo Drop Shadow controls from the Bounding Box section into the Logo section, since the shadow only ever applies to the logo.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.51',
    date: '2026-08-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the movie editor not saving overlay config selections into presets — enabling an overlay and saving a preset now actually sticks, so it loads (and applies during batch/webhook renders) next time.',
        ]
      },
      {
        title: 'New Features',
        items: [
          'Deleting an overlay config now tells you which presets use it by name before you confirm, instead of a generic warning — and actually removes it from those presets once deleted.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.50',
    date: '2026-08-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a "Full Cover" overlay image type that stretches an uploaded gradient/vignette image to fill the whole poster — no positioning needed. Thank you romquenin for the contribution!',
          'Overlay configs can now be placed below the logo and custom text instead of above, per config, in the Overlay & Border section. Thank you romquenin for the contribution!',
          'Added a logo drop shadow (color, opacity, angle, distance, size) in the Logo section of both editors. Thank you romquenin for the contribution!',
        ]
      }
    ]
  },
  {
    version: 'v1.6.49',
    date: '2026-08-18',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Manual editor decluttering pass: renamed the Logo "Preference" dropdown to "Logo Style" (it sat too close to a similarly-worded but unrelated Logo Mode option), the Preset section starts collapsed to reduce initial clutter, and the Poster section\'s controls are now grouped into Source / Upload & Selection alongside the existing sliders.',
          'TV editor: fixed a bug where clicking the season you were already viewing would silently remove it from the render batch — it now just does nothing, as expected. Also renamed the "None" season button to "Series Only" (it never actually cleared the selection), added clarifying tooltips around season navigation, and made the "Rendered Posters" strip read-only since its highlight could point at a different season than the one actually in focus.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.48',
    date: '2026-08-18',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Save As" letting you save a preset name with spaces, which then silently failed to preview or render afterward. Spaces/special characters are now converted automatically (e.g. "Top Overlay" → "Top-Overlay") with a heads-up when that happens.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.47',
    date: '2026-08-18',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added an independent Top Matte + Fade effect — mirrors the existing bottom matte/fade, but fully separate. Use one, both, or neither.',
          'The Poster section in the manual editor is now organized into labeled groups (Position, Top Fade, Bottom Fade, Effects) instead of one long list, making room for the new sliders without adding clutter.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.46',
    date: '2026-08-18',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the {folder} save-path variable never working when sending to Plex (only Save to Disk had it) — it silently fell back to the plain title with no year, or the Plex-localized title for non-English libraries, instead of the real on-disk folder name.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.45',
    date: '2026-08-17',
    sections: [
      {
        title: 'New Features',
        items: [
          'Local Assets now supports bulk delete, alongside the existing bulk resend — select multiple posters and delete them all at once.',
        ]
      },
      {
        title: 'Performance',
        items: [
          'Faster preview loading when opening a movie or TV show in the editor for the first time — the poster and logo now download at the same time instead of one after the other. No change to how posters look or render.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.44',
    date: '2026-08-13',
    sections: [
      {
        title: 'Security',
        items: [
          'Routine dependency security updates (backend and frontend). No user-facing changes.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.43',
    date: '2026-08-13',
    sections: [
      {
        title: 'New Features',
        items: [
          'Added a {folder} save-path variable (Settings → Output) that resolves to the real on-disk folder name Plex knows for a movie, independent of its display-language title — useful when your save-location template needs to match folder names created by Radarr/Sonarr/Kometa rather than Plex\'s metadata title. Falls back to {title} for TV shows/seasons or when it can\'t be resolved. (Thank you romquenin!)',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the filename sanitizer stripping valid punctuation (commas, apostrophes, ampersands, etc.) from saved poster filenames, causing them to drift from the real on-disk names Radarr/Sonarr/Kometa use (e.g. "Widow\'s Bay" became "Widows Bay").',
        ]
      }
    ]
  },
  {
    version: 'v1.6.42',
    date: '2026-08-13',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Changing the preset in the TV show editor now re-renders every other selected season/series in the background, not just the one you\'re currently viewing — switching to another poster now shows the new preset right away instead of stale settings from the old one.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.41',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Restrict Custom Text to this box" sometimes not applying a season\'s saved preset value — it was missing from the internal tracking that lets other season-specific settings correctly fall back to what\'s actually saved instead of getting stuck on whatever was last displayed.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.40',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed text overflowing past the bounding box when top or bottom aligned — a small measurement/draw mismatch that barely showed with center alignment became visible once flush top/bottom alignment (added in v1.6.39) had no slack left to absorb it.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.39',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the Bounding Box section\'s Horizontal/Vertical Align buttons having no effect on Custom Text — they only ever moved the logo. Text now honors them too, positioning itself within the box instead of always sitting dead-center.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.38',
    date: '2026-08-13',
    sections: [
      {
        title: 'Improvements',
        items: [
          '"Show bounding box" moved from the preview toolbar into the Bounding Box section, next to the other box-related controls.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.37',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the TV show editor\'s ‹ › season-navigation arrows not loading that season\'s settings (bounding box and everything else) — they moved focus but skipped the save/restore step every other way of switching seasons already did.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.36',
    date: '2026-08-13',
    sections: [
      {
        title: 'Improvements',
        items: [
          '"Bounding Box" is now its own section in the manual editor (between Custom Text and Overlay & Border) instead of being tucked inside Logo — it holds the box size/position controls plus the "Restrict Custom Text to this box" toggle, since the box is shared between Logo and Custom Text rather than belonging to either one.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.35',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Restrict to Logo Bounding Box" (Custom Text) leaving you with no way to adjust the box — the Position & Size sliders were hidden whenever Logo Mode was set to "No Logo," which is exactly the setup this feature is meant for. They now stay visible regardless of Logo Mode.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.34',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a bug where editing a season poster\'s settings (like the logo bounding box) could, under the right timing, get saved into the series poster\'s settings too instead of staying season-specific — a stale internal flag could momentarily point at the wrong poster type right after switching between series and season.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.33',
    date: '2026-08-13',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the TV show editor\'s "Rendered Posters" strip sometimes highlighting the wrong thumbnail after switching between already-rendered seasons — the big preview was always correct, just the highlight lagged behind.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.32',
    date: '2026-08-12',
    sections: [
      {
        title: 'Improvements',
        items: [
          'TV presets are much smaller now. Season poster settings were always saved as a full duplicate of every field, even though only a handful usually differ from the series settings — they are now stored as just the differences, roughly halving preset size. Existing presets are shrunk automatically the first time the app starts on this version, with no change to how they render.',
          '"Copy Compact" exports of TV presets are correspondingly smaller too.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.31',
    date: '2026-08-07',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a TV show editor bug where switching seasons while a preview was still rendering could cause that render to land on the wrong season once it finished, making it look like the preview was stuck or showing the wrong poster.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.30',
    date: '2026-08-07',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed "Simposter Asset" studio/streaming badges failing to load in the Overlay Manager preview (502 error, "Private/internal network URLs are not allowed" in the logs). Actual poster generation was never affected — this was preview-only.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.29',
    date: '2026-08-07',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the retry queue silently emptying itself when a retry attempt hit a transient failure (e.g. a brief network blip) — it was being misread as "fixed" instead of "still needs another try," so a single bad retry pass could wipe out the whole queue at once.',
          'Fixed "Unknown"-titled FAILED entries in History being impossible to identify — they now show the Plex rating key instead of just "Unknown" when a render fails before the title could be fetched.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.28',
    date: '2026-08-05',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'The previous logo-cropping fix only covered the standalone "Send Logo" button. Batch renders, webhooks, the retry queue, and auto-generate (i.e. the "Also send logos to Plex" option) were sending logos through a separate, still-unfixed code path — now fixed the same way.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.27',
    date: '2026-08-04',
    sections: [
      {
        title: 'New Features',
        items: [
          'Text overlays can now be restricted to a bounding box — turn on "Restrict to Logo Bounding Box" in the Custom Text section and the font size automatically shrinks to fit the same box your logo uses (Logo section → Max Width/Height/Position), instead of overflowing. Handy for season posters or any preset where text takes the place of a logo. The "Show bounding box" preview toggle moved from the Logo section to the preview toolbar, since it is now useful for both.',
        ]
      },
      {
        title: 'Documentation',
        items: [
          'Clarified in Settings → Output that Image Quality settings only affect Preview and Save to Disk — sending to Plex always uses the best quality that fits, regardless of what\'s configured there. (Resending an already-saved file is the one exception — it reuses that file\'s original quality.)',
        ]
      }
    ]
  },
  {
    version: 'v1.6.26',
    date: '2026-08-04',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the standalone "Send Logo to Plex" button sometimes producing a cropped-looking logo once uploaded, even though it looked correct everywhere in Simposter. The logo is now cleaned up through the same image pipeline as everything else before sending.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.25',
    date: '2026-08-04',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed the search bar sometimes bouncing you back to the library grid instead of opening the item you selected, when used while already editing something.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.24',
    date: '2026-07-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Found the real cause of the "500 Internal Server Error" some users hit sending to Plex: Plex rejects poster uploads over ~10MB, and a high-detail or heavy-grain poster saved as PNG can cross that line. Sending to Plex still uses PNG (full quality, no compression artifacts) whenever it fits, and now automatically falls back to a high-quality JPEG only for the rare poster that would otherwise be too large — so sends can no longer fail this way.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.23',
    date: '2026-07-31',
    sections: [
      {
        title: 'Security',
        items: [
          'Routine dependency security patching — updated several backend and frontend libraries to their latest secure versions. No user-facing behavior changes.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.22',
    date: '2026-07-31',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Sending to Plex now always uploads a lossless, uncompressed version of the poster, regardless of your Output format setting — no more guessing at the "right" quality level. This should fully resolve the lingering artifacts some users saw even after the last release\'s fix.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.21',
    date: '2026-07-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Sending to Plex could still show visible JPEG artifacts on some setups, even after last release\'s fix. If your Output format is set to PNG, sending to Plex now uploads PNG (lossless) instead of always converting to JPEG, matching what you\'d get manually re-uploading a saved file. Still-JPEG users get a quality bump on the Plex-bound copy specifically. (This one is a best-effort fix — let us know if it doesn\'t fully resolve it for you.)',
        ]
      }
    ]
  },
  {
    version: 'v1.6.20',
    date: '2026-07-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a Docker build failure ("Unable to connect to deb.debian.org", missing font packages) caused by the build hitting Debian\'s package servers twice instead of once — a transient network blip on the second pass could fail the whole build. Combined into one pass with automatic retries.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.19',
    date: '2026-07-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed visible artifacts (color bleeding/blockiness, especially around colored logos) that only showed up on the poster after sending to Plex, never in preview or a local save. Root cause: posters sent to Plex are always converted to JPEG, and the JPEG encoder was using a lower-quality default color setting that\'s more noticeable on that conversion than elsewhere. Fixed for all previews, saves, and sends going forward.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.18',
    date: '2026-07-31',
    sections: [
      {
        title: 'New Features',
        items: [
          'You can now upload your own logo in the editor, the same way you could already upload a custom poster — drag and drop or click to upload, in the Logo section for both movies and TV shows. (Thanks Spyro!)',
        ]
      }
    ]
  },
  {
    version: 'v1.6.17',
    date: '2026-07-31',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed uploading a custom poster or background failing with "Private/internal network URLs are not allowed for this host" — the security check protecting against malicious URLs didn\'t recognize the app\'s own upload endpoint as safe. Uploaded posters/backgrounds now preview, save, and send to Plex normally.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.16',
    date: '2026-07-31',
    sections: [
      {
        title: 'Documentation',
        items: [
          'README\'s setup instructions rewritten — Simposter has never been published to a container registry, so "docker pull"-style examples were misleading. Now leads with the actual supported flow (docker-compose build + run) and explains updating is just "pull the code, rebuild."',
          'Fixed the Mac/Linux build script (build-docker.sh) so it tags images the same way the Windows one does — previously it never set the Docker tag, so Mac/Linux-built images silently lost the "unmaintained tag" warning banner in the UI.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.15',
    date: '2026-07-27',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed library scan progress appearing stuck at "0/..." for movie libraries — it now updates live as posters, logos, and labels are fetched instead of only jumping to done at the very end.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.14',
    date: '2026-07-23',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Local Assets refreshing was slow — it was re-reading every saved poster file from disk on every refresh. Unchanged files are now served from a cache instead, so refreshing should be much faster, especially with a lot of saved posters.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.13',
    date: '2026-07-23',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Settings reorganized into clearer groups: a new "Output" tab combines Save Locations and Image Quality; a new "Automation" tab combines the Webhook URL Generator and Automatic Poster Generation settings, which used to be split across three different tabs. Nothing was removed — everything just moved to a more logical home.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.12',
    date: '2026-07-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Save Locations now has quick-select presets — Default, Flat (Kometa), Asset folders (Kometa), or Custom — so you can save posters in a layout Kometa (and other tools) can read directly, without hand-writing template strings.',
          'New "Save to asset folder on send" option (Settings → Save Locations): when on, sending a poster to Plex also saves it to your configured folder, so other tools can reuse the file.',
          'Resending a poster now shows a quick preview — saved poster vs. what\'s currently live in Plex — before it actually sends, instead of sending immediately.',
          'Local Assets can now select multiple saved posters and resend them to Plex all at once, with a summary of how many succeeded, were skipped, or failed. Only applies to posters saved from this release onward.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Simplified and fixed the save-location settings — consolidated four slightly different copies of the same logic, fixed TV batch saves not respecting your configured output folder correctly, fixed the batch "save in subfolder" option not working for TV shows, and fixed JPEG-format TV/season saves missing metadata that PNG saves already had.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.11',
    date: '2026-07-14',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed a crash where setting the new Webhook Secret (or any API key) to a value made only of digits (e.g. "123") would break Settings entirely, including scheduled library scans, until it was changed to something else. This resolves itself automatically on update — no need to re-enter anything.',
          'Corrected the Webhook Secret help text — Radarr and Sonarr don\'t support a custom header for webhooks, so the secret needs to be added to the webhook URL itself (?secret=your-secret) rather than as a header.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.10',
    date: '2026-07-14',
    sections: [
      {
        title: 'Security',
        items: [
          'API keys and your Plex token are no longer shown in plain text in Settings responses — they\'re masked, and saving only changes them if you actually edit the field. The "Test" buttons still work as before.',
          'Database export now leaves API keys/tokens out by default (there\'s a checkbox in Settings → Advanced to include them for a full migration backup).',
          'Closed a gap where image URLs (posters, logos, custom badges) could be pointed at internal/private network addresses, including cloud metadata endpoints — now blocked with a narrow exception for your own Plex server.',
          'Fixed a path-traversal bug in the local save feature that could, in theory, write a rendered poster outside the configured output folder.',
          'The webhook secret setting (Settings → Performance → Automatic Poster Generation) is now actually enforced when set — previously it had no effect.',
          'Turned on request rate-limiting to prevent accidental or malicious request floods on expensive endpoints (batch render, webhooks).',
          'Tightened an overly permissive CORS setting (no functional impact — the app doesn\'t use browser cookies for authentication).',
        ]
      }
    ]
  },
  {
    version: 'v1.6.09',
    date: '2026-07-08',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Retry queue no longer re-sends the same poster on every attempt — each retry now checks whether the new render actually meets the template spec (logo found, no fallback used) before uploading to Plex. Attempts that still don\'t meet spec are skipped and left pending for the next retry, instead of re-uploading an unchanged fallback poster. For TV shows, this is checked per season/series poster, so shows with a mix of ready and not-ready seasons only send the ones that are ready.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.08',
    date: '2026-07-06',
    sections: [
      {
        title: 'New Features',
        items: [
          'Resend cached poster to Plex — hover any movie or TV show card to reveal a send button (bottom-left). For TV shows, a prompt lets you choose to resend the show poster only or include all cached season posters. No re-render required.',
          '"Cached only" filter button in the Movies and TV Shows toolbars — instantly filters the grid to items that have a locally cached render, with a live count shown while active.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Resend now removes configured labels from Plex (e.g. Simposter, Overlay) and syncs the label cache — consistent with the full render pipeline.',
          'Resending a cached poster now refreshes the thumbnail in the grid immediately after upload.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.07',
    date: '2026-06-30',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Labels were not removed after a successful retry — items processed by the retry queue (e.g. "retried until template met") now have their configured labels removed from Plex just like auto-generate and webhooks do.',
          'Labels were not removed when a cached poster was resent (existingContentMode=resend) — resend paths in webhooks and scheduled scans now remove the configured labels after uploading, matching the behaviour of a full render.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.06',
    date: '2026-06-26',
    sections: [
      {
        title: 'New Features',
        items: [
          'Preset names are now shown in History and Retry Queue instead of the internal preset ID — renaming a preset is immediately reflected everywhere.',
          'Preset duplication — click the ⎘ button on any preset card to create a copy with all options preserved.',
          'History search box — filter the history table by title without leaving the page.',
          'Retry queue thumbnail — hover or click the View button on any retry queue item to preview the current Plex poster.',
          'Compact preset export — "Copy compact" button in Template Manager → Import/Export copies a minified version of your presets to the clipboard with default values stripped (typically 80–90% smaller). Ideal for sharing.',
          'Preset rename — click the pencil icon on any preset card to rename it inline. The internal ID never changes so all history records, webhook configs, and settings stay linked correctly.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Preset exports (both regular and compact) no longer include internal IDs — IDs are Simposter-managed and invisible to users. On import, a fresh ID is always generated so imported presets never conflict with or overwrite existing ones.',
          'Preset rename is instant — the new name appears immediately without waiting for the backend to respond.',
          'History and Retry Queue preset column resolves the current display name from the presets list, so renames are reflected in past records too.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.05',
    date: '2026-06-24',
    sections: [
      {
        title: 'New Features',
        items: [
          'Clickable titles in History and Retry Queue — click any movie or TV show title to navigate directly to its editor, bypassing the need to search or scroll through the library.',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed retry queue not receiving items when a logo fallback preset was used during auto-generate or scheduled scan.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.02',
    date: '2026-06-22',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed retry queue not receiving items when a logo fallback preset was used during auto-generate or scheduled scan. When no logo is found and the fallback preset switches to one with logo_mode "none", the original needs_retry check evaluated to false — items are now correctly enqueued whenever a logo or poster fallback fires.',
        ]
      }
    ]
  },
  {
    version: 'v1.6.01',
    date: '2026-06-19',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed timezone selection appearing blank in Settings after onboarding — the Settings timezone dropdown now includes all timezones available in the onboarding wizard, and any saved or browser-detected timezone not in the standard list is automatically added as an option.',
          'Fixed Kometa "Overlay" label not appearing in Default Labels to Remove after onboarding — labels are now saved with library IDs as keys, matching the format Settings expects.',
          'Fixed scheduled scan having no libraries selected after onboarding — all configured libraries are now included in the scheduler settings saved during setup.',
          'Retry poster generation (Retry Until Template Is Met) is now enabled by default on new installs.',
        ]
      }
    ]
  },
  {
    version: 'v1.6',
    date: '2026-06-19',
    sections: [
      {
        title: 'New Features',
        items: [
          'Onboarding wizard for new users — guided setup covering Plex connection, library selection, API keys (TMDb, TVDb, Fanart) with inline test buttons, automation preferences (Kometa, scan schedule, timezone, label tracking), performance defaults, and Apprise notifications.',
          'Library scan starts immediately after the libraries step so content is ready by the time setup finishes.',
          'Default preset (Uniformlogo) is automatically imported on completion — no manual step needed.',
          'Quick start guide appears after onboarding — a feature overview card grid covering Libraries, Batch Edit, Template Manager, Overlay Manager, Local Assets, and Backup & Restore.',
          'Fixed clearlogo fetch from Plex: the Image[].url from Plex\'s JSON API is a relative path and now correctly has the Plex base URL and auth token prepended before download.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.998',
    date: '2026-06-18',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed "Existing Content — Poster Behaviour" (Resend/Regenerate) setting not persisting after save. The backend Pydantic schema for AutomationSettings was missing the field, causing it to be silently stripped on every POST. The setting now saves and restores correctly.',
          'Fixed batch runs not adding items to the retry queue when a fallback preset was used. Batch results are now evaluated for retry eligibility the same way webhooks and auto-generate runs are.',
          'Resent posters are now tracked in History with a distinct "Resent to Plex" action badge (purple). Includes a hover thumbnail preview and appears in the Action filter dropdown. Previously resend events were logged to file only and invisible in the History page.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.997',
    date: '2026-06-17',
    sections: [
      {
        title: 'New Feature',
        items: [
          'New "Retry Until Template Is Met" automation setting. When auto-generate or a webhook fires and the ideal poster cannot be made (logo not found, or no textless poster available), Simposter now queues the item for automatic retry at a configurable interval. Once the ideal poster is generated it is saved, uploaded to Plex, and removed from the queue. Manually sending a poster for any title immediately removes it from the queue.',
          'New Retry Queue tab in History — shows all pending retries with reason (no logo / no textless poster), attempt count, last tried timestamp, and per-item Retry Now / Dismiss actions.',
          'Settings → Performance: toggle retry on/off, set retry interval (hours), and optionally cap the max retry attempts (0 = unlimited).',
          'Diagnostic logging added for auto-generate logo sends ([AUTO_GEN] sendLogosToPlex=) and batch logo upload path ([BATCH] Logo upload check:) to help troubleshoot missing logo uploads.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.996',
    date: '2026-06-11',
    sections: [
      {
        title: 'New Feature',
        items: [
          'New automation setting: "Existing Content — Poster Behaviour". Set to Resend to push the last generated poster back to Plex when a webhook or scan fires for a title that already has a Simposter poster, instead of regenerating from scratch. Useful for protecting manually tuned posters from being overwritten by Radarr/Sonarr events.',
          'Rendered posters are now cached locally to /config/cache/poster_renders/ whenever sent to Plex (manual, batch, webhook, or auto-scan). Deleting the cache directory gracefully falls back to regeneration.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.995',
    date: '2026-05-08',
    sections: [
      {
        title: 'ClearLogos Support',
        items: [
          'New Logos page — browse all clearlogos in your movie/TV library, see what\'s missing, and click any card to open the Logo Editor.',
          'Logo Editor — pick from TMDb/Fanart.tv logos or upload your own, then send it to Plex\'s clearLogo slot with one click.',
          'Send Logo button in both manual editors — push the selected logo to Plex independently of the poster.',
          'Send logos during batch runs and via the manual editor\'s Send to Plex action (optional checkbox).',
          '"Send logos to Plex by default" setting in Settings → Libraries — also applies to webhook triggers and automatic scan sends.',
          'Current Plex Logo display in both manual editors with a refresh button.',
          'Logos page now has sort, filter (all / has logo / missing), and search.',
        ]
      },
      {
        title: 'Bug Fix',
        items: [
          'Custom text overlay now correctly uses the selected font. Liberation Sans, Serif, and Mono fonts are bundled in Docker; the font picker shows all available fonts.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.99',
    date: '2026-04-28',
    sections: [
      {
        title: 'New Feature',
        items: [
          'Batch Results panel now appears after every batch run in both Movie and TV Show Batch Edit. Shows succeeded / failed / poster fallback / logo fallback counts, a collapsible list of failed items with human-readable error reasons, and a collapsible list of items that used a fallback preset.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.98',
    date: '2026-04-24',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed edition label being wiped from the movie card after sending a poster to Plex or refreshing poster metadata. Cache upserts now use COALESCE to preserve the existing edition value when the update does not supply one.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.97',
    date: '2026-04-24',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed {title} text overlay variable including the Plex edition tag (e.g. "Hokum (Coming Soon)" instead of "Hokum"). Movie titles are now stored without the edition appended; the edition is displayed separately in the movie grid card as before.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.96',
    date: '2026-04-23',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed poster and logo fallback presets not applying their overlay cache in the movie preview/save/send path. When a fallback preset fired, the original preset\'s overlay effects (matte/fade/vignette) were still used instead of the fallback preset\'s. The movie path in preview.py now updates req.preset_id when poster or logo fallback triggers, matching the existing behavior in batch rendering and the TV show path.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.95',
    date: '2026-04-22',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed fallback rules (Logo Fallback / Poster Fallback configured in Template Manager) being silently wiped whenever a preset was saved from the movie or TV editor. The EditorPane save now merges onto the existing preset options, so fallback configuration, overlay config links, and any other settings not exposed by the editor sliders are preserved.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.94',
    date: '2026-04-22',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Label removal is now immediately reflected in Simposter\'s label filter. Previously, after auto-generate or batch removed labels from Plex (e.g. "Overlay", "Simposter"), the local cache still showed the item under those labels until the next full library scan. The cache is now updated in-place right after each label is removed.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.93',
    date: '2026-04-22',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Auto-generate and webhook renders now read the global "White Logo Fallback" setting from the database (matching normal batch behaviour). Previously the setting was always read from the preset options, which defaulted to "continue" even when the global setting was "use_next" — so movies with logos that didn\'t match the white preference would silently render without a logo instead of falling back to the next available one.',
          'Added a log line whenever no logo is found during auto-generate or batch, showing which fallback action will be applied (e.g. "continue", "skip", or "template"). This makes it visible in the logs whether the Logo Fallback in Template Manager is configured or not.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Fade Height slider maximum increased from 40% to 100%.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.92',
    date: '2026-04-07',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Auto-generate no longer re-processes items that were already handled by a Radarr/Sonarr webhook within the cooldown window. Previously, items added via webhook could be picked up again by the next auto-scan.',
          'Fixed duplicate notifications from auto-generation: previously one notification was sent per poster plus a second batch-summary notification for the same items. Now only the per-poster notification fires.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.91',
    date: '2026-04-11',
    sections: [
      {
        title: 'New Feature',
        items: [
          'Sidebar can now be collapsed to an icon-only rail by clicking the chevron button in the header. Collapsed state is saved across page reloads. Collapsing gives the content area (poster grid, editor, etc.) the full extra space.',
        ]
      },
      {
        title: 'Bug Fix',
        items: [
          'Auto-generated poster notifications now include the poster preview image. Previously the notification was sent without an image because the poster bytes were not passed through the auto-generate code path.',
          'Fixed a preview crash where the TV show editor would construct a broken double-proxied URL (/api/plex-poster?path=/api/movie/...) when a show had no poster in the cache. The backend would then fail to decode the response as an image.',
          'Tightened the internal-API URL detection in the preview endpoint so a URL containing /api/movie/ in a query parameter is no longer mistaken for a direct internal path, preventing malformed URLs from bypassing validation.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.9',
    date: '2026-04-10',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Bounding box overlay now correctly aligns to the image when the preview panel is wider than the poster. Previously the box was offset because the image\'s position inside the container wasn\'t accounted for, causing users to compensate by setting X% to non-center values.',
          'Auto-generated posters now appear as "Auto" in History instead of "Manual". The source value "auto_generate" was falling through to the default manual case.',
          'Default "Labels to Remove" configured per-library in Settings are now respected during auto-generation and webhooks. Previously only the global auto-labels field was used, so per-library label removal had no effect on automatic sends.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Border thickness slider maximum increased from 30px to 60px.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.89',
    date: '2026-04-06',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed a phantom "Library 1" appearing on fresh installs with no Plex configured. The backend was hardcoding "1" as a fallback library ID when no libraries were set up, causing the Settings page to show an unremovable stub entry. New installs now start with an empty library list.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'History now records failed renders with a status of "Failed" and the error reason. Failed entries are filterable in the Action dropdown and display the error message in red in the Path column. Batch logs also now show the movie/show title instead of just the internal rating key when reporting errors.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.88',
    date: '2026-04-06',
    sections: [
      {
        title: 'New Feature',
        items: [
          'Manual editor: you can now upload your own poster image directly in the Poster section. Drag and drop an image onto the upload zone or click to browse. The uploaded image is used as the background and goes through all the same template effects, logo overlays, matte, fade, vignette etc. as any TMDb poster. Hover the uploaded thumbnail to swap it or clear it. Works in both the movie and TV show editors.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.87',
    date: '2026-04-06',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Logo bounding box is now a manual checkbox in the Logo section ("Show bounding box") instead of auto-toggling based on section open state. Previously it would inconsistently appear and disappear as the accordion opened/closed.',
          'Browser back button now correctly returns to the exact page, sort, and filter state when closing the poster editor. Previously, opening the editor replaced the history entry, making the back button go to the wrong page.',
          'TV show editor: selecting individual seasons no longer silently includes the series poster. The series was auto-selected on load and never cleared when the user picked specific seasons, causing unintended series poster sends.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Settings: "Items per page" slider maximum raised from 40 to 100.',
          'Batch edit (Movies & TV): Sort By and Order dropdowns merged into a single combined selector (e.g. "Date Added (Newest First)", "Title (A-Z)") to reduce toolbar clutter.',
          'Template Manager: preset summary chips now show labeled key/value pairs ("Logo · White", "Poster · Textless") instead of bare values for clarity.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.86',
    date: '2026-04-06',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'TV show editor: selecting specific seasons no longer automatically includes the series poster. Previously, the series was auto-selected on load and never dropped when the user picked individual seasons — so sending Season 1 + Season 2 would also send the series. Now, clicking a season when only the series is selected (the default) replaces it rather than appending to it.',
          'Template Manager: fixed missing clearSelectedPreviewMovie function that caused an error when clicking × to clear a pinned preview movie.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Template Manager redesigned: presets now display as full-width list items with labeled summary chips (Logo · White, Poster · Textless, etc.) instead of plain text. Each card expands to show a settings grid with Series/Season tabs. "Global Preset Preferences" renamed to "Default Batch Settings" and made collapsible. Import/Export section also collapsible.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.85',
    date: '2026-03-31',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Studio and streaming platform overlay badges now render correctly when sending to Plex or saving locally. Previously, tmdb_id was only injected during preview — the send and save paths were missing it, so studio/streaming badge lookups always returned empty.',
          'Mobile TV show editor now shows season selection correctly: pills display a checkmark and distinct highlight for selected seasons, plus All/None buttons to bulk-select.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Apprise notifications sent to Discord webhook URLs now render as rich embeds (with poster thumbnail, color coding, library/template/action fields) instead of plain text — identical to the native Discord integration. Other Apprise services (Slack, Telegram, Pushover, etc.) are unaffected.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.841',
    date: '2026-03-29',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Notification settings (Discord and Apprise) now save and persist correctly. Previously, all Apprise fields were silently stripped by the backend schema before reaching the database, and the notifications object was not included in the settings merge — causing settings to revert on page refresh.',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'TV batch preview now preloads selected shows concurrently (up to 3 in parallel) instead of staggering requests 300ms apart. With 10 shows selected, previews are ready significantly faster.',
          'Manual editor: settings panel reorganised into collapsible accordion sections (Preset, Poster, Logo, Custom Text, Overlay & Border). Template dropdown removed since only one template exists. Logo bounding box auto-shows when the Logo section is expanded and hides when collapsed or when No Logo is selected.',
          'TV show editor now includes horizontal/vertical alignment controls (previously missing). Mobile layout gains a scrollable season pill strip so seasons are accessible on narrow screens.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.83',
    date: '2026-03-27',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Cleaned up backend and frontend logging — removed ~150 debug console.log/print statements across the codebase. Backend template modules (uniformlogo, universal) now use the structured logger instead of raw print(). Frontend views and editor panes no longer emit verbose debug output to the browser console. Warnings and errors are preserved.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.82',
    date: '2026-03-22',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Season poster settings (poster filter, text overlay, logo mode, etc.) are no longer wiped when saving the series preset from the editor. Previously, saving the series preset would overwrite season_options with an empty object, causing webhooks and batch to render seasons with the wrong settings.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.81',
    date: '2026-03-20',
    sections: [
      {
        title: 'New Features',
        items: [
          'Logo alignment within the bounding box — choose horizontal (left / center / right) and vertical (top / center / bottom) alignment independently. Saved per-preset. Defaults to center/center so existing presets are unaffected.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.8',
    date: '2026-03-19',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Matte height, fade height, and vignette sliders now update the preview in real-time for all presets. Previously, presets with a saved overlay cache (e.g. a custom preset with effects enabled) would show a stale preview because the baked-in cache was used instead of the new slider values. (Thanks chadwpalm!)',
        ]
      }
    ]
  },
  {
    version: 'v1.5.72',
    date: '2026-03-18',
    sections: [
      {
        title: 'New Features',
        items: [
          'Apprise notifications — send poster generation events to 70+ services (Slack, Telegram, Pushover, Gotify, ntfy, email, and more) via Apprise URL schemes. Configurable per-library and per-event-type, with a test button. Discord and Apprise fire independently.',
        ]
      },
      {
        title: 'Bug Fix',
        items: [
          'Text shadow no longer defaults to enabled when turning on the custom text overlay.',
          'Webhook notifications are no longer sent for TV episodes that don\'t result in a new poster being created (e.g. Sonarr episode webhooks for shows that already have a season poster).',
        ]
      }
    ]
  },
  {
    version: 'v1.5.71',
    date: '2026-03-14',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed manual editor (Template Manager preview) applying fallback logic when it shouldn\'t — if no logo was found for the selected movie the preset would silently switch to the configured fallback template/preset (e.g. a "text" preset), making it appear the selected preset was broken. The editor now always renders the selected preset as-is regardless of fallback configuration.',
        ]
      }
    ]
  },
  {
    version: 'v1.5.7',
    date: '2026-03-13',
    sections: [
      {
        title: 'New Features',
        items: [
          'Simposter Asset badge mode — pulls logos directly from the simposter-assets GitHub repo (logos.json refreshed hourly)',
          'TMDb company ID matching — studio badges now resolve assets by stable numeric ID instead of name, eliminating mismatches from name variations (e.g. "CJ ENM" vs "CJ ENM Studios")',
          'Slug alias system — map any unexpected TMDb slug to the correct asset slug per-element for edge cases',
          'Unmaintained branch warning — logo turns amber/red with a pulsing warning badge when running a Docker tag that is not "latest" or "webui-overhaul-dev"',
          'Docker tag exposed in /api/version-info — baked into build-info.json at build time via --build-arg DOCKER_TAG, overridable at runtime via DOCKER_TAG env var',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Studio company ID now cached alongside studio name — asset lookup by TMDb ID works immediately on subsequent renders',
          'Stale studio cache entries (pre-dating company ID tracking) are automatically re-fetched from TMDb on next render',
          'Thread-safe asset cache with double-checked locking prevents race conditions during server startup prewarm',
        ]
      }
    ]
  },
  {
    version: 'v1.5.68',
    date: '2026-03-11',
    sections: [
      {
        title: 'Bug Fix',
        items: [
          'Fixed black background appearing on URL-mode badge images with anti-aliased edges (e.g. Apple TV+ logo) — caused by PIL using a linear alpha-blend that corrupted the canvas alpha channel before JPEG conversion',
        ]
      }
    ]
  },
  {
    version: 'v1.5.67',
    date: '2026-03-10',
    sections: [
      {
        title: 'URL Mode for Badge Images',
        items: [
          'New badge rendering mode: URL — paste any direct image URL and Simposter fetches and caches it automatically (7-day disk cache)',
          'Available for all badge types: video, audio, edition, streaming platform, and studio',
          'Streaming Platform badges in URL mode automatically use the official TMDb provider logo when no URL is set — zero configuration required',
          'URL images support the same scale and anchor position overrides as uploaded assets',
          'Canvas preview attempts to load the URL image directly; falls back to a "URL" indicator if CORS-blocked',
        ]
      }
    ]
  },
  {
    version: 'v1.5.66',
    date: '2026-03-10',
    sections: [
      {
        title: 'Studio Badge',
        items: [
          'New overlay element type: Studio Badge — auto-detects the production studio (movies) or TV network from TMDb and renders the appropriate badge',
          'Covers 29 studios and networks including A24, Netflix, Marvel Studios, Warner Bros., Universal, HBO, FX, AMC, and more',
          'Unlike the streaming platform badge, studio data is permanent (who made it, not where to watch it) and is not region-dependent',
          'Results are cached alongside streaming provider data — no extra API calls in most cases',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed streaming platform badge not rendering — metadata field was stored as null by Pydantic, causing the backend to look up field "None" instead of "streaming_platform"',
        ]
      }
    ]
  },
  {
    version: 'v1.5.65',
    date: '2026-03-09',
    sections: [
      {
        title: 'Streaming Platform Badge',
        items: [
          'New overlay element type: Streaming Platform Badge — auto-detects a title\'s streaming platform (Netflix, Disney+, Hulu, Max, etc.) via TMDb Watch Providers and renders the appropriate badge',
          'Configure text, image, or none per platform — same flexible per-value badge system used by video, audio, and edition badges',
          'Supports 12 streaming platforms: Netflix, Prime Video, Disney+, Max, Hulu, Apple TV+, Paramount+, Peacock, Tubi, Crunchyroll, Shudder, MUBI',
          'Region selector per overlay config (US, UK, CA, AU, DE, FR, ES, IT, JP, KR, BR, MX) — watch provider availability varies by region',
          'Provider data is cached in the database for 7 days, minimising TMDb API calls',
          'Platform is resolved lazily at render time — no extra work unless a streaming badge element is present in the overlay config',
        ]
      }
    ]
  },
  {
    version: 'v1.5.64',
    date: '2026-03-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed auto-generate on scan silently skipping new movies and TV shows — library ID type mismatch (int vs string) caused the settings lookup to always fail, so autoGenerateEnabled was never read',
          'Auto-generate now correctly triggers for any new content detected during a library scan when enabled in Settings → Plex Libraries',
        ]
      }
    ]
  },
  {
    version: 'v1.5.63',
    date: '2026-03-08',
    sections: [
      {
        title: 'Auto-Generate: Recently Added Detection',
        items: [
          'Added check_recently_added() — efficiently polls Plex for items added in the last 20 minutes instead of scanning the full library',
          'New content from any source (downloaders, import tools, manual adds) is detected and auto-processed without requiring a Radarr/Sonarr webhook',
          'New items are cached immediately so subsequent scans never double-process the same item',
          'Works with the existing "Auto-generate on scan" setting per library — enable it in Settings → Plex Libraries to activate',
        ]
      }
    ]
  },
  {
    version: 'v1.5.62',
    date: '2026-03-06',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed poster background thumbnail click not updating the preview in the manual movie editor — backend was ignoring the selected poster URL and auto-picking from TMDB instead',
          'Logo thumbnail clicks were already working correctly; this only affected poster selection',
          'Sending to Plex was unaffected — only the live preview was showing the wrong poster',
        ]
      }
    ]
  },
  {
    version: 'v1.5.61',
    date: '2026-03-05',
    sections: [
      {
        title: 'TV Show Batch Edit',
        items: [
          'Added "Include Series Poster" checkbox — independently control whether the series-level poster is generated during a batch run',
          'Series Poster and Include Seasons can now be toggled independently: generate series only, seasons only, or both',
          '"Include Series Poster" defaults to checked; "Include Seasons" defaults to unchecked (matching previous behavior)',
          'Preview correctly shows the first season when "Include Series Poster" is unchecked — no longer defaults to series poster',
        ]
      },
      {
        title: 'Code Cleanup',
        items: [
          'Removed dead template selector block (v-if="false") from both Batch Edit views',
          'Removed unused defineProps/defineEmits from TV Batch Edit',
          'Fixed log prefix in TV Batch Edit — was incorrectly logging as [BatchEdit]',
        ]
      }
    ]
  },
  {
    version: 'v1.5.53',
    date: '2026-03-04',
    sections: [
      {
        title: 'Code Cleanup',
        items: [
          'Removed duplicate _add_grain_fast function — was identical to _add_grain',
          'Extracted shared _apply_canvas_size_constraints helper — custom_image resize logic no longer duplicated',
          'Text label overlay now uses full font search (_load_font) — respects config/fonts, bundled fonts, and system fonts instead of falling back to default immediately',
          'Updated OverlayElement schema comment to clearly distinguish active types from legacy aliases',
        ]
      }
    ]
  },
  {
    version: 'v1.5.52',
    date: '2026-03-04',
    sections: [
      {
        title: 'Overlay System Improvements',
        items: [
          'Uploaded assets now saved using the asset name as the filename (e.g. "4K Badge" → 4k-badge.png) — easier to manage manually',
          'Added Rescan button to Assets Library — detects and registers image files dropped directly into config/assets/ folder',
          'Added per-value Scale and Anchor controls for image-mode badges — scale and position each badge image independently without affecting text values',
          'Anchor point control for image overlays — choose from 9 anchor positions (top-left, center, bottom-right, etc.) so images align consistently with text badges',
          'Removed Width/Height (0-1) and Max Width/Height (px) from badge types — Scale replaces these with a simpler multiplier-based approach',
          'Width, Height, Max Width, Max Height retained on Custom Image elements where precise sizing is still useful',
          'Badge element UI simplified — position, metadata field, and per-value rendering rows only',
        ]
      }
    ]
  },
  {
    version: 'v1.5.51',
    date: '2026-03-01',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed version API crash in Docker containers — subprocess exception handling corrected',
          'Fixed branch detection in containerized environments — reads build-time branch info from build-info.json',
        ]
      }
    ]
  },
  {
    version: 'v1.5.5',
    date: '2026-03-01',
    sections: [
      {
        title: 'UI Improvements',
        items: [
          'Added emoji icons to all page headings and navigation items (🎬 Movies, 📺 TV Shows, ✏️ Batch Edit, 🎨 Template Manager, 📐 Overlay Manager, and more)',
          'Removed duplicate SVG + emoji icons from sidebar — was rendering both icon types together',
          'Version badge now shows git branch — displays "v1.5.5-dev" for dev branches, "v1.5.5" for main',
          'Update available indicator — pulsing yellow badge when newer version exists on your branch',
        ]
      },
      {
        title: 'Overlay System Enhancements',
        items: [
          'Reorganized element types for clarity — Video Badge (resolution, codec), Audio Badge (codec, channels, language), Edition Badge (theatrical, extended, etc.)',
          'Metadata field dropdowns now restricted to relevant fields per badge type',
          'Case-insensitive label matching — show_if_label and hide_if_label now ignore case',
          'Legacy support — resolution_badge and codec_badge still work as aliases',
          'Consolidated rendering — backend uses unified _apply_metadata_badge function for all badge types',
          'Canvas preview uses color-coded badges — blue for video, purple for audio, amber for edition',
        ]
      }
    ]
  },
  {
    version: 'v1.5.4',
    date: '2026-02-27',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed fallback preset settings being reset to blank after v1.5.3 template consolidation — fallback template references now automatically migrate',
          'Fixed overlay badges not rendering — metadata injection, rating key passthrough, and value format mismatches resolved across all render paths',
        ]
      },
      {
        title: 'New Features',
        items: [
          'Overlay Config Manager — create reusable overlay templates with resolution badges, codec badges, custom images, text labels, and label badges (early testing)',
          'Overlay asset library — upload and manage badge images (4K, Atmos, etc.) to use in overlay configs',
          'Badge per-value mode selector — choose None, Text (with custom display text), or Image for each resolution/codec value',
          'Dynamic Plex media metadata — overlay badges use real resolution, codec, and channel info from your Plex library (cached for performance)',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Increased logo bounding box max height (thanks chadwpalm)',
          'Detailed overlay rendering logs for easier debugging',
        ]
      }
    ]
  },
  {
    version: 'v1.5.3',
    date: '2026-02-13',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Template consolidation — merged "Default" template into "Uniform Logo" for simplified template selection',
          'Automatic migration — existing presets and history automatically converted to Uniform Logo template on startup',
          'Logo positioning unified — all logo placement now uses consistent bounding box zones instead of scale/offset',
        ]
      }
    ]
  },
  {
    version: 'v1.5.23',
    date: '2026-02-23',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed Sonarr webhook not generating series poster for newly added TV shows — now creates both series and season posters for new shows',
        ]
      }
    ]
  },
  {
    version: 'v1.5.22',
    date: '2026-02-23',
    sections: [
      {
        title: 'New Features',
        items: [
          'Backup & Restore — save original Plex posters before making changes and restore them later with smart auto-matching',
          'Manual assignment for unmatched backup files — click any backup file to assign it to any Plex library item',
          'TV show season poster backup & restore support — optionally include season posters in backups',
          'Human-readable backup filenames — posters saved as "Title (Year).jpg" or "Show Name (Year) - Season 01.jpg"',
        ]
      }
    ]
  },
  {
    version: 'v1.5.21',
    date: '2026-02-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed image output format setting not being respected — posters now save in the correct format (JPG/PNG/WebP) as configured in Settings',
          'Fixed compression/quality slider not affecting output file size — JPEG quality, PNG compression, and WebP quality now apply correctly across all save paths',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Batch progress overlay now floats at top-right and persists across page navigation with real-time backend status',
        ]
      }
    ]
  },
  {
    version: 'v1.5.2',
    date: '2026-02-09',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed TV show batch edit using movie TMDB endpoints — TV show IDs were being looked up as movies, returning wrong (potentially NSFW) posters (sorry chadwpalm)',
          'Fixed TVDB ID extraction regex never matching — TV shows now correctly resolve TVDB IDs for supplementary images',
          'Fixed TV show season preview not updating when switching seasons in the editor',
        ]
      }
    ]
  },
  {
    version: 'v1.5.11',
    date: '2026-02-06',
    sections: [
      {
        title: 'New Features',
        items: [
          'Click version badge to view full changelog (last 10 releases)',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed scan progress overlay blocking UI on mobile — now displays at bottom of screen',
          'Fixed History view "View" button not working on mobile — now uses tap-to-preview',
        ]
      }
    ]
  },
  {
    version: 'v1.5.1',
    date: '2026-02-06',
    sections: [
      {
        title: 'Improvements',
        items: [
          'Mobile responsive UI overhaul — improved usability on phones and tablets',
          'Mobile responsive History view — horizontal scrolling table, stacked filters on small screens',
          'Mobile responsive Editor panes — stacked layout for movie and TV show poster editing',
          'Mobile responsive grid layouts — adaptive card sizing across all views',
        ]
      }
    ]
  },
  {
    version: 'v1.5.02',
    date: '2026-02-06',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed webhook/auto-generate fallback logic not reading preset settings correctly (poster_filter, logo_preference, etc.)',
        ]
      }
    ]
  },
  {
    version: 'v1.5.01',
    date: '2026-02-05',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed scheduled scans not scanning in new posters',
        ]
      }
    ]
  },
  {
    version: 'v1.5',
    date: '2026-02-04',
    sections: [
      {
        title: 'New Features',
        items: [
          'Discord notifications — webhook URL, per-source toggles, poster image attachments, batch progress updates',
          'Radarr, Sonarr, and Tautulli webhook integration for automatic poster generation',
          'Webhook ignore labels — skip poster generation for specific items via Plex labels',
          'Skip existing season posters on webhook — avoids regenerating already-sent season posters (configurable in Settings > Performance)',
          'Update announcement popup — see what changed after each update',
          'Settings page reorganized into tabbed layout (General, Libraries, Save Locations, Performance, Notifications, Advanced)',
          'Auto-generate posters on library scan with per-library template/preset configuration',
          'History view now shows fallback reasoning (poster and logo fallback indicators)',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed missing library name in history for Tautulli webhooks (movies and TV shows)',
          'Fixed private network URL validation blocking local Plex servers in template manager',
          'Fixed Tautulli webhook ignore labels not being checked for movies',
          'Fixed text overlay not being sent to Plex in some cases',
          'Fixed auto scan scheduler not running after app restart',
          'Fixed force poster refresh not updating cache properly',
          'Fixed Sonarr webhook season detection and duplicate handling',
          'Fixed TV batch edit season sending issues',
          'Fixed TMDB API key masking in settings',
          'Fixed history view pagination and filtering',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Webhook cooldown system prevents duplicate poster generation (5-minute window)',
          'Webhook retry logic with delay for newly added Plex items',
          'Batch fallback logic improved — poster and logo fallbacks now work correctly in all scenarios',
          'API key visibility masking in settings for security',
        ]
      }
    ]
  },
  {
    version: 'v1.4.9',
    date: '2026-01-07',
    sections: [
      {
        title: 'New Features',
        items: [
          'Separate save locations for Movies and TV Shows with variable support ({library}, {title}, {year}, {season})',
          'Browser back/forward navigation support with URL state management',
          'Conditional navigation — sidebar adapts when Plex is not yet configured',
        ]
      },
      {
        title: 'Bug Fixes',
        items: [
          'Fixed TV show save-to-disk not using correct media type and season paths',
          'Fixed library cache contamination — movies from one library no longer appear in another',
          'Fixed library parameter lost from URL when applying filters/sorting',
          'Fixed save location change detection not triggering unsaved indicator',
        ]
      }
    ]
  },
  {
    version: 'v1.4.8',
    date: '2026-01-06',
    sections: [
      {
        title: 'Bug Fixes',
        items: [
          'Fixed library switching cache contamination in multi-library setups',
          'Fixed settings labels not populating with loading state and refresh button',
          'Template manager fallback wording improved with visual fallback chain',
        ]
      }
    ]
  },
  {
    version: 'v1.4.7',
    date: '2026-01-06',
    sections: [
      {
        title: 'New Features',
        items: [
          'TV show seasons support with season-specific poster generation',
          'Scheduled library scans via cron (configurable in Settings)',
          'Smart SessionStorage caching with LRU eviction',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Database indexing — 5-10x faster queries with 6 new indexes',
          'Debounced editor saves — smoother slider adjustments',
          'Memory leak fixes for intervals and timers',
          'Enhanced rate limiting for scheduler endpoints',
        ]
      }
    ]
  },
  {
    version: 'v1.4.6',
    date: '2026-01-05',
    sections: [
      {
        title: 'New Features',
        items: [
          'Overlay caching for 3-5x faster batch rendering',
          'Logo selection optimization — concurrent analysis with thumbnails',
        ]
      },
      {
        title: 'Improvements',
        items: [
          'Batch edit fallback logic matches preview behavior',
          'Settings labels UI consolidated with type badges',
        ]
      }
    ]
  }
]
