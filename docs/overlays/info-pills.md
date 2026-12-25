# Ratings & info pills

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

## Where each value comes from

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

## Keys

| Key | Needed for | Where |
| --- | --- | --- |
| None | Runtime, aspect ratio, subtitles, post-credits, TMDb, and any rating your server has | |
| MDBList (free) | IMDb on Jellyfin/Emby, RT on servers without it, awards | Settings → Sources → MDBList |
| OMDb (free) | Awards, if you don't use MDBList | Settings → Sources → OMDb |

Without a key the pill just stays off, and the render log says why ("no MDBList or OMDb API key in Settings > Sources").

## Awards: MDBList or OMDb

With both keys set, MDBList is asked first and OMDb only when MDBList has nothing for the title. Both pass on IMDb's awards summary, worded differently, so the counts differ a little:

| | MDBList | OMDb |
| --- | --- | --- |
| What it says | The top award by name, plus a total: "Won: Best Picture (Oscars, 2020). Plus 11 more wins & 18 nominations." | Counts: "Won 3 Oscars. 160 wins & 335 nominations total." |
| Pill text | "Oscar winner", "Emmy nominee", "Golden Globe winner", or "12 award wins" | "3 Oscars", "Emmy winner", "Oscar nominee"... |
| Oscar and Emmy counts in rules | 1 when the top award is one, otherwise 0 | The real count |
| Total wins and nominations | ✓ | ✓ |
| Requests | None extra for a title MDBList already looked up alone; one for a title it only had from a batch lookup | One per title, kept like ratings |

So a rule such as **Oscar wins ≥ 2** only works with OMDb. "Won an Oscar" (Oscar wins ≥ 1) works with both when the Oscar is the top award.

## Using the values in your own overlays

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
