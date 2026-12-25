# Awards season

Shows a title's nominations in the weeks before an awards ceremony, then how many it won and didn't win. Added in v2.1.1.

Add **Awards season - Oscars**, **Awards season - Golden Globes** or **Awards season - Emmys** from **Overlays → Starter overlays**, one for each award you follow, then tick it in a preset.

| When | Shows (bottom left) |
| --- | --- |
| The 60 days before the ceremony | A gold wreath and **Up for 13** |
| After the ceremony | A gold wreath with the number won, and a silver one with the number not won |

The won and not won pills sit on the bottom row and the "Up for" pills on the row above, so a title can be up for the Oscars while its Golden Globes results show. The icons are Simposter's own: a wreath around a film reel (Oscars), a globe (Golden Globes) or a TV (Emmys). They're not the awards' statuettes or logos.

## Where the numbers come from

[Wikidata](https://www.wikidata.org), with no key needed. For each award, Simposter asks once and keeps the answer for 12 hours (in `config/cache/awards/`), so a render asks nothing. It lists every nomination and win in the award's categories at the ceremonies of the last 10 years, including those given to a person for the title (an actor's nomination counts for the film). Titles are matched by their TMDb or IMDb ID.

- A title's numbers are for its next ceremony if it has one, otherwise its latest.
- **Up for** counts every nomination at that ceremony, including the ones it won. **Won** and **not won** are only known once the ceremony has passed.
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

What Simposter asks Wikidata for each award (its Wikidata item and how many years back) comes from the [simposter-assets](https://github.com/PJGitHub9/simposter-assets) repository's `awards/` folder, read at most every 10 minutes, so an award can be fixed or added there without updating Simposter. The copies in `backend/awards/` are used when it can't be reached. `GET /api/awards-season` lists the awards and how many nominations the last answer had; `?refresh=true` asks Wikidata again.
