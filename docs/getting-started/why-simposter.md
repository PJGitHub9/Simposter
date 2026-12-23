# Why Simposter?

Simposter makes posters, title cards and other artwork for your media server from presets you design once, with a live editor for the titles you want to tune by hand and automation for everything else. It works with Plex, Jellyfin, Emby and Silo, in any mix.

## How it compares

A few related projects solve overlapping problems — no affiliation with any of them, just worth knowing which fits:

- **[Kometa](https://kometa.wiki/)** manages your whole Plex metadata/collection setup, including posters pulled from its own defaults repo. Simposter is poster-generation-only, with a live in-app editor and per-item control — the two pair well together (Simposter's Kometa-type collection posters are directly modeled on Kometa's own poster conventions).
- **[Posterizarr](https://github.com/fscorrupt/Posterizarr)** is best for mass library operations — a similar automation-first poster tool, but it misses out on manual per-item customization. Simposter leans more toward interactive editing (live preview, manual per-item tuning) alongside its automation, rather than automation-only.
- **[PosterTools](https://postertools.org/square-lab/)** is best for non-selfhosters — a hosted poster/title-card creation tool, no server to run yourself.
- **[TitleCardMaker](https://github.com/CollinHeist/TitleCardMaker)** focuses specifically on TV episode title cards, a different artifact than posters.
- **[UMTK](https://github.com/netplexflix/Upcoming-Movies-TV-Shows-for-Kometa)** generates "coming soon" overlays, a narrower and complementary use case. Its Kometa overlay files can be imported into Simposter and kept in sync.

**Poster styles that inspired Simposter:** [darkmatte](https://www.reddit.com/r/PlexPosters/) and [ikonok](https://www.reddit.com/r/PlexPosters/) — both from r/PlexPosters.

## Credits

Built with [FastAPI](https://fastapi.tiangolo.com/), [Vue 3](https://vuejs.org/), [Pillow](https://python-pillow.org/), [TMDb API](https://www.themoviedb.org/documentation/api), [TVDB API](https://thetvdb.com/api-information), and [Fanart.tv API](https://fanart.tv/get-an-api-key/).

Developed with the assistance of [Claude](https://claude.ai/). All features are designed, directed, and tested by a human. (Still learning! :D)

## License

Simposter is released under the [MIT License](https://github.com/PJGitHub9/Simposter/blob/webui-overhaul-dev/LICENSE).
