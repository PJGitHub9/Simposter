# Why Simposter?

Simposter makes posters, title cards and other artwork for your media server from presets you design once, with a live editor for the titles you want to tune by hand and automation for everything else. It works with Plex, Jellyfin, Emby and Silo, in any mix.

## How it compares

A few related projects solve overlapping problems. There's no affiliation with any of them; this is just to help you pick what fits.

| Project | Best for | What it does | Next to Simposter |
|---|---|---|---|
| **[Kometa](https://kometa.wiki/)** | Your whole Plex metadata and collection setup | Manages metadata and collections, with posters from its own defaults repo | Pairs well. Simposter only makes artwork, and its Kometa-type collection posters follow Kometa's own poster conventions |
| **[Posterizarr](https://github.com/fscorrupt/Posterizarr)** | Whole libraries on autopilot | Automation-first, with a web UI for single titles too: Manual mode makes or replaces one item's artwork (search, upload or URL, with a logo browser), the Asset Replacer picks a new image from its providers, and Dynamic Overlays (Kometa-style YAML, live preview studio) are drawn without touching the clean files. Plex, Jellyfin and Emby (Silo experimental); Tautulli, Sonarr and Radarr triggers | Simposter centres on a visual editor: design presets, then fine-tune any title's poster by hand, with automation alongside |
| **[PosterTools](https://postertools.org/square-lab/)** | People who don't self-host | Hosted poster and title card maker | No server to run |
| **[TitleCardMaker](https://github.com/CollinHeist/TitleCardMaker)** | TV episode title cards | Title cards only | A different kind of artwork than posters |
| **[UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa)** | "Coming soon" overlays | Narrower, complementary | Its Kometa overlay files can be imported into Simposter and kept in sync |

**Poster styles that inspired Simposter:** [darkmatte](https://www.reddit.com/r/PlexPosters/) and [ikonok](https://www.reddit.com/r/PlexPosters/) — both from r/PlexPosters.

## Credits

Built with [FastAPI](https://fastapi.tiangolo.com/), [Vue 3](https://vuejs.org/), [Pillow](https://python-pillow.org/), [TMDb API](https://www.themoviedb.org/documentation/api), [TVDB API](https://thetvdb.com/api-information), and [Fanart.tv API](https://fanart.tv/get-an-api-key/).

Developed with the assistance of [Claude](https://claude.ai/). All features are designed, directed, and tested by a human. (Still learning! :D)

## License

Simposter is released under the [MIT License](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/LICENSE).
