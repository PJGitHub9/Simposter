# Files and folders

Everything Simposter keeps lives in the `/config` folder (the `./config` bind mount in Docker). Back it up and you've backed up Simposter.

```
config/
├── settings/
│   └── simposter.db     # SQLite: settings, presets, history, library cache
├── logs/
│   └── simposter.log    # Application logs
├── output/              # Saved posters, unless your save template points elsewhere
│   └── {Library}/
│       └── {Title} ({Year}).jpg
├── assets/              # Overlay images (uploaded or imported from Kometa files)
├── fonts/               # Your own fonts, and fonts added with Kometa imports
├── fonts_cache/         # Fonts Simposter downloaded
├── backups/             # Artwork backups (full copies are in backups/full-copies/)
├── addons/              # The title-behind-the-subject add-on, when installed
├── overlays/            # Effect layers (matte, fade, vignette), rebuilt when needed
└── cache/               # Downloaded artwork, thumbnails and rendered images
```

There are also small caches for badge and profile pictures (`url_badge_cache/`, `seerr_avatar_cache/`).

| Folder | If you delete it |
|---|---|
| `settings/` | Your settings, presets and history are gone |
| `output/`, `assets/`, `fonts/`, `backups/` | Your files are gone |
| `overlays/`, `fonts_cache/`, the badge and picture caches | Rebuilt or downloaded again |
| `cache/` | Mostly rebuilt, but it also holds images Simposter can't always get back (such as the clean copies it draws overlays on). Use [Settings → Cleanup](settings.md#cleanup) instead of deleting it by hand |

Old `presets.json` and `ui_settings.json` files move into the database on first run. The database is copied to `simposter_<version>.db.bak`, next to it, before an upgrade changes it. See [Backups and restore](../guide/backups.md).
