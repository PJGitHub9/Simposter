# Awards season

Shows a title's nominations in the weeks before an awards ceremony, then how many it won and didn't win. Added in v2.1.1.

Add **Awards season - Oscars**, **Awards season - Golden Globes** or **Awards season - Emmys** from **Overlays → Starter overlays**, one for each award you follow, then tick it in a preset.

| When | Shows (bottom left) |
| --- | --- |
| The 60 days before the ceremony | A gold icon and **Up for 13 Oscars** |
| After the ceremony | A gold icon with the number won (**6 Oscars**), and a silver one with the number not won (**7 nominated**) |

The won and not won pills sit on the bottom row and the "Up for" pills on the row above, so a title can be up for the Oscars while its Golden Globes results show. Each award has its own icon, so you can tell them apart at a glance: a clapperboard on black (Oscars), a globe on deep blue (Golden Globes) and a TV on purple (Emmys). Gold means won and silver means not won. The icons are Simposter's own drawings, not the awards' statuettes or logos. The Golden Globes pills say "Globes" to keep them short.

## Where the numbers come from

[Wikidata](https://www.wikidata.org), with no key needed. Every day, a job in the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository asks Wikidata and saves a small file per award, and Simposter downloads that file once a day in about a second (kept in `config/cache/awards/`, so a render asks nothing). If the file is missing or more than 45 days old, Simposter asks Wikidata itself.

Wikidata covers the Oscars well (One Battle After Another shows its 13 nominations and 6 wins at the 98th Academy Awards). For the Golden Globes and Emmys it often lists only the wins, so the daily job also reads each ceremony's Wikipedia page for every nominee (One Battle After Another: 9 Golden Globe nominations, 4 won), matching each show or film through Wikidata by its TMDb and IMDb IDs. The next ceremony shows up as soon as its nominations are out (the 84th Golden Globes, January 10, 2027, are already in). If Simposter has to ask Wikidata itself, it gets Wikidata's thinner Globes and Emmys data. It lists every nomination and win in the award's categories at the ceremonies of the last 10 years, including those given to a person for the title (an actor's nomination counts for the film). Titles are matched by their TMDb or IMDb ID.

Asking Wikidata itself can take up to a minute. The editor's preview never waits for it: the first time, the **Awards** line under a real movie's preview says the award is still loading, and the preview updates by itself once it's in (it asks again every few seconds). Renders and webhooks wait for the first answer only; after that, an answer older than a day is used while the new one loads in the background.

- A title's numbers are for its next ceremony if it has one, otherwise its latest.
- **Up for** counts every nomination at that ceremony, including the ones it won. A category counts once however many people share it (a film's producers for Best Picture), except acting and hosting categories, where each nominee is a nomination of their own (two actors from one film up for Best Supporting Actor are two). This matches how the awards count them. **Won** and **not won** are only known once the ceremony has passed.
- Wikidata is edited by volunteers. Big awards usually appear within hours of the announcement, but a nomination or result can take a while, and a result missing on the night means the nomination shows as not won until it's added.
- If Wikidata can't be reached, the last answer is used. With no answer yet, nothing is drawn, and the render log says why.

## Change when it shows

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

## Award sets

What Simposter asks Wikidata for each award (its Wikidata item and how many years back) comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository's `awards/` folder, read at most every 10 minutes, so an award can be fixed or added there without updating Simposter. The copies in `backend/awards/` are used when it can't be reached. To check them, open `http://<your Simposter address>/api/awards-season` in a browser (for example `http://192.168.1.10:8003/api/awards-season`). It lists each award, how many nomination entries Wikidata gave (one per person, so more than the nominations), and why the last ask failed, if it did. Add `?refresh=true` to the address to ask Wikidata again for all awards at once; that page can take a minute to load. Until simposter-assets has an `awards/` folder, the log says at debug level that it's using the built-in sets; that's expected.
