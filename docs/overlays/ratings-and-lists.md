# Ratings, lists, pills and awards

Overlay rules and text can use ratings from your media server, TMDb or MDBList, and membership of lists on MDBList, WeTrakr, SIMKL and Floppy, plus Maintainerr's leaving dates and Seerr requesters.

## Ratings

`audience_rating` and `critic_rating` (0–10) work without any extra service. Pick where they come from in **Settings → Overlay data → Audience rating comes from / Critic rating comes from**:

![Settings → Artwork sources](../images/settings-sources.png)

- **Your media server** (the default): the first enabled server in Settings → Connections, in the order they're listed, that has a rating for the item. With only Plex or only Jellyfin, that's simply your server. If no server has an audience rating for the item, TMDb's user score is used.
- **Plex**: the audience and critic rating Plex shows for the item. Which site those come from (Rotten Tomatoes, IMDb, TMDb) is set per library in Plex (Edit library → Advanced → Ratings source). This is what Kometa's `audience_rating` uses.
- **Jellyfin / Emby**: the community rating (0–10) and critic rating (0–100, shown as 0–10).
- **TMDb**: TMDb's user score (0–10), using the TMDb key you already have. Audience rating only; TMDb has no critic score.
- **An MDBList source** (IMDb, Rotten Tomatoes, ...): needs an MDBList key (below). Without a key, the media server's rating is used instead, then TMDb.

**No media server** ([Poster API](../poster-api.md) / server-less installs): the audience rating comes from TMDb, so rating overlays work with no extra key. A critic rating needs an MDBList source and key. Video, audio and edition badges need a media server (they come from the file details a library scan reads), so they never draw; studio and streaming badges come from TMDb and do.

Media server ratings are read during library scans, so scan the library once after updating. A rating found on one server applies to the same movie or show on your other servers (matched by TMDb ID). The render log says where each rating came from ("Audience rating 8.6 (from Plex)").

## MDBList ratings and lists

[MDBList](https://mdblist.com) provides ratings from many sources and user-made lists. Add a free API key in **Settings → Overlay data → MDBList** (get one at mdblist.com/preferences, API section; the free tier has a daily request limit). Then:

- **Audience rating comes from** / **Critic rating comes from**: besides Plex and Jellyfin/Emby ([Ratings](#ratings)), an MDBList source (IMDb, Rotten Tomatoes critics or audience, Trakt, Metacritic, Letterboxd, MyAnimeList, or the MDBList score). All are scaled to 0–10. (TMDb is its own source and doesn't need MDBList; `{mdb_tmdb_rating}` is still available as text.)

Simposter only contacts MDBList when an overlay actually uses a rating or list, and remembers the results; how often they are fetched again is set in [Scheduler](other-artwork.md#scheduler). If MDBList is unreachable, the render still happens; layers that needed the missing value are left off.

For a list rule, choose **On a list** and paste the list's URL (`https://mdblist.com/lists/user/list-name`).

### Lists from WeTrakr, SIMKL and Floppy

"On a list" also works with these services. Set them up in **Settings → Overlay data**:

- **WeTrakr**: the **Client ID** of an app you create at wetrakr.com → Settings → API (not the client secret; the redirect URL isn't used). Public lists work with just the Client ID. To use your own private lists and your tracking lists (Watchlist, Watching, Watched, On hold, Dropped), click **Connect account**: Simposter shows a code to enter at wetrakr.com/activate.
- **SIMKL**: a client ID from an app registered at simkl.com/settings/developer as **TV, devices & command line**, then **Connect account** (approve the code on simkl.com). Every SIMKL list needs the connection. Plan to Watch, Watching, Completed, On Hold and Dropped work on a free account; custom lists need SIMKL PRO or VIP.
- **Floppy**: your server's address (e.g. `http://192.168.1.10:8000`) and an app token from Floppy's Settings → Integrations → App tokens, with the `lists:read` scope.

In the rule, the dropdown lists your own lists from every connected service, grouped by service.

- **Someone else's public list**: choose **Paste a list link…** and paste its link.
- **Matching**: lists are matched by TMDb ID.
- **Freshness**: re-fetched as often as [Scheduler](other-artwork.md#scheduler) says; until then the stored copy is used, so a render never waits on a list service.
- **Service down**: layers that need its list stay off, and the overlay log says why.

### Maintainerr leaving dates

[Maintainerr](https://github.com/Maintainerr/Maintainerr) removes items after they've been in one of its collections for a set number of days. Simposter can show that date on the poster.

1. Add Maintainerr's address (e.g. `http://192.168.1.10:6246`) in **Settings → Overlay data → Maintainerr** and click **Test**. It needs Maintainerr 3.20 or newer; the API key is optional, only for a proxy that asks for one.
2. Turn off Maintainerr's own overlays for these items, or the two will keep replacing each other's posters.

Text values (Insert value → Maintainerr):

| Value | Example |
|-------|---------|
| `{leaving}` | `today`, `tomorrow`, a weekday within the next 6 days (`Wednesday`), else `Nov 12` |
| `{leaving_date}` | `Nov 12` |
| `{leaving_day}` | `Wednesday` |
| `{leaving_days}` | `6` |

Write the sentence yourself: `Leaving {leaving}`. Show when fields: **Removal date** (date rules), **Days until removal** (`is at most 7`, or `is set` = in any Maintainerr collection) and **Maintainerr collection** (its name).

Example: a red box layer with "Show when: Days until removal is set", and a text layer `Leaving {leaving}`. Items not in a Maintainerr collection get neither.

### Seerr requesters

[Seerr](https://github.com/seerr-team/seerr) (also Overseerr and Jellyseerr) knows who requested each movie or show. Simposter can put that name on the poster. Add Seerr's address (e.g. `http://192.168.1.10:5055`) and its API key (Seerr: **Settings → General and security → API Key**) in **Settings → Overlay data → Seerr** and click **Test**.

Text values (Insert value → Seerr):

| Value | Example |
|-------|---------|
| `{requested_by}` | `Mom`: the display name of whoever requested it first |
| `{requested_by_all}` | `Mom, Aunt Mary`: everyone who requested it |
| `{requested_date}` | `2026-11-02`: the date of the first request |
| `{request_count}` | `2`: how many people requested it |
| `{days_since_request}` | `3`: days since the first request |
| `{approved_by}` | `Admin`: who approved the request (missing while it's pending) |
| `{seerr_status}` | `Available`, `Partially available`, `Processing`, `Pending` or `Deleted` |
| `{requested_seasons}` | `S1–S3, S5`: shows, every season anyone requested |
| `{requested_season_count}` | `4`: how many seasons were requested |

Show when fields (group Seerr):

- **Requested by** matches anyone who requested the title, e.g. `Requested by is Mom` to give one person's requests their own colour.
- **Number of requesters**, **Days since requested** (e.g. `is at most 7` for a "New request" badge) and **Approved by**.
- **Seerr status**, e.g. `is Partially available` for a "Missing seasons" badge on shows.
- **Requested in 4K** (yes / no).
- **Number of requested seasons**, and **This season requested** (yes / no, season posters only).

**Series or season poster**: the **Poster** field (group Item) is *Series poster*, *Season poster* or *Movie poster*. Add `Poster is Season poster` to a layer to keep it off the series poster, or `Poster is Series poster` for the other way round. (A design can also give its season posters different overlays altogether.)

On a **season poster**, the Seerr values use only the requests that asked for that season:

| Value | On a season poster |
|---|---|
| `{requested_by}` | Whoever requested that season |
| `{seerr_status}` | That season's own status (e.g. *Processing* while it downloads, even when the show is *Partially available*) |
| `{requested_seasons}` | The whole show's requested seasons, on every poster |

A season nobody requested has no Seerr values, so `Requested by` layers aren't drawn on it; use **This season requested is No** to mark those seasons.

**Requester avatar**: show the requester's profile picture.

- **Image layer**: set its **Source** to *Seerr: avatar of whoever requested it*.
- **Next to text**: a Kometa-placed **Text** layer can put it beside the text the same way (*Image next to the text* → Source), e.g. a round avatar beside `Requested by {requested_by}`.
- **Round** cuts it to a circle; at scale 1 it's 150 px square.
- Avatars come from Seerr (local users) or from where Seerr links them (Plex, Gravatar). Each Overlay Refresh run downloads them again, so a changed picture is drawn on the next refresh (v2.1.15, v2.2.0-beta.19); between runs they're kept for up to a week.
- In the preview, example values show a placeholder with the initial; pick a real movie to see the real avatar.

- Declined requests are ignored; pending, approved and available ones count.
- Titles are matched by TMDb ID (and TVDB ID for shows), so every server in a library group gets the same name. A title your server knows by no TMDb ID (for example a Jellyfin movie with only an IMDb ID) is matched by its item ID on the server, which Jellyseerr and Overseerr keep, or by its IMDb ID (v2.1.16); Simposter then keeps Seerr's TMDb ID for it, so no TMDb key is needed. A season poster uses the requests for that season (see above).
- Requests are fetched at most once an hour (Overlay Refresh fetches them first). A title requested after its poster was made gets the name the next time the poster is made, so give the library group an [Overlay Refresh](other-artwork.md#overlay-refresh).

Example: a text layer `Requested by {requested_by}`. Titles nobody requested (added by hand) get no layer.

**Which date is shown**

- **Every active Maintainerr collection counts**, whatever its action, including ones that only unmonitor, change the quality profile or do nothing (a "do nothing" collection with no day count makes its items due today). To show only real removals, add a **Maintainerr collection** rule naming the collections that delete.
- **In several collections**: the earliest date, as Maintainerr does.
- **Plex and Jellyfin copies** of a title get the same date.
- **Seasons**: a season in a season collection gets its own date; any other season gets its show's.
- **Postponing** an item in Maintainerr moves its date, and the next refresh updates the poster.

!!! tip "Refresh daily"
    Because `{leaving}` changes from day to day, give the library group a daily [Overlay Refresh](other-artwork.md#overlay-refresh) (e.g. `5 0 * * *`); the page shows a hint when it doesn't run daily. Simposter fetches Maintainerr's collections at most once an hour while rendering, and always just before an Overlay Refresh run.

## Ratings & info pills

A ready-made overlay: rating pills in the top-left corner and info pills in the top-right, clear of the logo. Add it from **Overlays → Starter overlays → Ratings & info pills** (v2.1.0 and newer).

- **A pill only shows when its value is known.** The others move up, so there are no gaps.
- **Icons are Simposter's own drawings**, not the services' logos.
- **Don't want a pill?** Delete its layer. Want only some? Delete the rest.

| Pill | Shows | Colour or icon |
| --- | --- | --- |
| IMDb | `IMDb 7.9` | Green outline at 7.5 or more, amber from 6, red below 6 |
| TMDb | `TMDb 79%` | Same as IMDb |
| Rotten Tomatoes critics | `92%` | Tomato when fresh, green splat when rotten |
| Rotten Tomatoes audience | `85%` | Full popcorn when upright, spilled popcorn when not |
| Awards | `3 Oscars`, `Oscar nominee`, `Emmy winner` | Trophy |
| Runtime | `2h 35m` | Clock |
| Aspect ratio | `2.39:1`, `16:9` | Frame |
| Subtitles | `EN · ES · FR +2` | Speech bubble |
| Post-credits scene | `After credits`, `During credits` | Film strip |

### Where each value comes from

Simposter uses the first source that has the value. Media server values are read from the item once and kept for a week, so a render normally asks nothing.

| Value | Plex | Jellyfin / Emby | Silo | Then |
| --- | --- | --- | --- | --- |
| IMDb | ✓ when the library's ratings source is IMDb | ✗ | ✓ | MDBList (key) |
| TMDb | ✓ when the ratings source is TMDb | ✗ | ✓ | TMDb (no extra key) |
| RT critics | ✓ when the ratings source is Rotten Tomatoes | ✓ (CriticRating) | ✓ | MDBList (key) |
| RT audience | ✓ when the ratings source is Rotten Tomatoes | ✗ | ✓ | MDBList (key) |
| Fresh / rotten | Plex's own mark | 60% or more is fresh | 60% or more is fresh | 60% or more |
| Runtime | ✓ | ✓ | ✓ | TMDb |
| Aspect ratio | ✓ | ✓ | ✓ | ✗ |
| Subtitles | ✓ | ✓ | ✓ | ✗ |
| Post-credits | ✗ | ✗ | ✗ | TMDb keywords (movies) |
| Awards | ✗ | ✗ | ✗ | MDBList (key), else OMDb (key) |

- **Plex's ratings source** is set per library in Plex: Edit library → Advanced → Ratings source. Rotten Tomatoes gives critics and audience; IMDb gives IMDb.
- **Jellyfin and Emby** have no IMDb or RT audience score of their own (their community rating has no fixed source), so those pills need the MDBList key.
- **Silo** shows the Rotten Tomatoes scores Silo has stored. Silo has no fresh/rotten mark, so 60% or more counts as fresh.
- **Shows**: runtime is the episode length. A show has no file of its own, so aspect ratio and subtitles only work on movies and title cards.
- **Title cards** use the episode's runtime, aspect ratio and subtitles.

### Keys

| Key | Needed for | Where |
| --- | --- | --- |
| None | Runtime, aspect ratio, subtitles, post-credits, TMDb, and any rating your server has | |
| MDBList (free) | IMDb on Jellyfin/Emby, RT on servers without it, awards | Settings → Overlay data → MDBList |
| OMDb (free) | Awards, if you don't use MDBList | Settings → Overlay data → OMDb |

Without a key the pill just stays off, and the render log says why ("no MDBList or OMDb API key in Settings > Overlay data").

### Awards: MDBList or OMDb

With both keys set, MDBList is asked first and OMDb only when MDBList has nothing for the title. Both pass on IMDb's awards summary, worded differently, so the counts differ a little:

| | MDBList | OMDb |
| --- | --- | --- |
| What it says | The top award by name, plus a total: "Won: Best Picture (Oscars, 2020). Plus 11 more wins & 18 nominations." | Counts: "Won 3 Oscars. 160 wins & 335 nominations total." |
| Pill text | "Oscar winner", "Emmy nominee", "Golden Globe winner", or "12 award wins" | "3 Oscars", "Emmy winner", "Oscar nominee"... |
| Oscar and Emmy counts in rules | 1 when the top award is one, otherwise 0 | The real count |
| Total wins and nominations | ✓ | ✓ |
| Requests | None extra for a title MDBList already looked up alone; one for a title it only had from a batch lookup | One per title, kept like ratings |

So a rule such as **Oscar wins ≥ 2** only works with OMDb. "Won an Oscar" (Oscar wins ≥ 1) works with both when the Oscar is the top award.

### Using the values in your own overlays

Every value is also a rule field and a text value in the overlay editor.

| Rule field | Text value | Example |
| --- | --- | --- |
| `imdb_rating` | `{imdb_rating}` | 7.9 |
| `tmdb_rating` | `{tmdb_rating}`, `{tmdb_rating%}` | 7.9, 79 |
| `rt_critic`, `rt_critic_state` | `{rt_critic}` | 92, fresh |
| `rt_audience`, `rt_audience_state` | `{rt_audience}` | 85, upright |
| `runtime` | `{runtime}`, `{runtime_text}` | 155, 2h 35m |
| `aspect_ratio` | `{aspect_ratio_text}` | 2.39, 2.39:1 |
| `subtitle_language`, `subtitle_count` | `{subtitles}` | en, EN · ES · FR |
| `post_credits` | `{post_credits_text}` | after, After credits |
| `oscar_wins`, `oscar_nominations`, `emmy_wins`, `award_wins` | `{awards_text}`, `{oscar_wins}` | 3, 3 Oscars |

In the editor's preview, **Rotten Tomatoes critics %** and **RT audience %** test boxes flip fresh/rotten and upright/spilled; the other values use example numbers. Pick a real title to see its own values.

## Awards season

Shows a title's nominations in the weeks before an awards ceremony, then how many it won and didn't win. Added in v2.1.1.

Add **Awards season - Oscars**, **Awards season - Golden Globes** or **Awards season - Emmys** from **Overlays → Starter overlays**, one for each award you follow, then tick it in a design.

| When | Shows (bottom left) |
| --- | --- |
| The 60 days before the ceremony | A gold icon and **Up for 13 Oscars** |
| After the ceremony | A gold icon with the number won (**6 Oscars**), and a silver one with the number not won (**7 nominated**) |

The won and not won pills sit on the bottom row and the "Up for" pills on the row above, so a title can be up for the Oscars while its Golden Globes results show. Each award has its own icon, so you can tell them apart at a glance: a clapperboard on black (Oscars), a globe on deep blue (Golden Globes) and a TV on purple (Emmys). Gold means won and silver means not won. The icons are Simposter's own drawings, not the awards' statuettes or logos. The Golden Globes pills say "Globes" to keep them short.

### Where the numbers come from

[Wikidata](https://www.wikidata.org), with no key needed. Every day, a job in the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository asks Wikidata and saves a small file per award, and Simposter downloads that file once a day in about a second (kept in `config/cache/awards/`, so a render asks nothing). If the file is missing or more than 45 days old, Simposter asks Wikidata itself.

Wikidata covers the Oscars well (One Battle After Another shows its 13 nominations and 6 wins at the 98th Academy Awards). For the Golden Globes and Emmys it often lists only the wins, so the daily job also reads each ceremony's Wikipedia page for every nominee (One Battle After Another: 9 Golden Globe nominations, 4 won), matching each show or film through Wikidata by its TMDb and IMDb IDs. The next ceremony shows up as soon as its nominations are out (the 84th Golden Globes, January 10, 2027, are already in). If Simposter has to ask Wikidata itself, it gets Wikidata's thinner Globes and Emmys data. It lists every nomination and win in the award's categories at the ceremonies of the last 10 years, including those given to a person for the title (an actor's nomination counts for the film). Titles are matched by their TMDb or IMDb ID.

Asking Wikidata itself can take up to a minute. The editor's preview never waits for it: the first time, the **Awards** line under a real movie's preview says the award is still loading, and the preview updates by itself once it's in (it asks again every few seconds). Renders and webhooks wait for the first answer only; after that, an answer older than a day is used while the new one loads in the background.

- A title's numbers are for its next ceremony if it has one, otherwise its latest.
- **Up for** counts every nomination at that ceremony, including the ones it won. A category counts once however many people share it (a film's producers for Best Picture), except acting and hosting categories, where each nominee is a nomination of their own (two actors from one film up for Best Supporting Actor are two). This matches how the awards count them. **Won** and **not won** are only known once the ceremony has passed.
- Wikidata is edited by volunteers. Big awards usually appear within hours of the announcement, but a nomination or result can take a while, and a result missing on the night means the nomination shows as not won until it's added.
- If Wikidata can't be reached, the last answer is used. With no answer yet, nothing is drawn, and the render log says why.

### Change when it shows

Each layer is an ordinary text layer with rules, so you can change them in the Overlay Manager:

- **Up for:** the rule `Oscars: days to the ceremony is at most 60`. Change 60 to start earlier or later.
- **Won / not won:** they show forever by default. Add `Oscars: days since the ceremony is at most 365` to show them for a year.

The fields (group **Awards season**) are, for each of `oscars`, `golden_globes` and `emmys`:

| Field | What it is |
| --- | --- |
| `{oscars_up_for}` | Nominations at the title's next (else latest) ceremony |
| `{oscars_won}` / `{oscars_lost}` | Won / not won, after the ceremony |
| `{oscars_days_to_ceremony}` | Days until the ceremony (0 on the day) |
| `oscars_days_since_ceremony` | Days since it |
| `{oscars_ceremony}` / `{oscars_ceremony_date}` | Its name and date, e.g. 98th Academy Awards, 2026-03-15 |

The preview's **Example values** have an **Awards ceremony** test value: 20 days away, or passed 40 days ago.

### Award sets

What Simposter asks Wikidata for each award (its Wikidata item and how many years back) comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository's `awards/` folder, read at most every 10 minutes, so an award can be fixed or added there without updating Simposter. The copies in `backend/awards/` are used when it can't be reached. To check them, open `http://<your Simposter address>/api/awards-season` in a browser (for example `http://192.168.1.10:8003/api/awards-season`). It lists each award, how many nomination entries Wikidata gave (one per person, so more than the nominations), and why the last ask failed, if it did. Add `?refresh=true` to the address to ask Wikidata again for all awards at once; that page can take a minute to load. Until simposter-assets has an `awards/` folder, the log says at debug level that it's using the built-in sets; that's expected.
