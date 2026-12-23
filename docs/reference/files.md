# Files and folders

Everything Simposter keeps lives in the `/config` folder (the `./config` bind mount in Docker). Back it up and you've backed up Simposter.

```
config/
├── settings/
│   └── simposter.db       # SQLite — settings, presets, history, cache
├── logs/
│   └── simposter.log      # Application logs
├── cache/
│   └── poster_renders/    # Cached rendered posters for resend mode
├── overlays/              # Pre-rendered effect layers (matte/fade/vignette), rebuilt automatically
├── assets/                # Overlay images (uploaded or imported from Kometa files)
├── fonts/                 # Your own fonts, and fonts added with Kometa imports
├── fonts_cache/           # Fonts Simposter downloaded (starter fonts, Kometa's fonts)
└── output/                # Saved poster files
    └── {Library}/
        └── {Title} ({Year}).jpg
```

Legacy `presets.json` and `ui_settings.json` migrate automatically to SQLite on first run. A database backup is created automatically on version upgrades.
