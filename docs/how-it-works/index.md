# How Simposter decides

Every poster Simposter sends goes down the same road: **something starts it**, **the title's poster plan decides who makes it**, then the poster is **made, sent and remembered**. These pages draw that road from the code, one part at a time.

```mermaid
flowchart LR
  T["1. A trigger<br/>webhook, scan, Batch Edit,<br/>retry, refresh, you"] --> G{"2. Poster plan<br/>for this title"}
  G -- Keep server poster --> L[Nothing sent]
  G -- Keep the server's poster, add overlays --> O[Overlays drawn on<br/>the clean copy]
  G -- MediUX --> M[MediUX sends its pieces<br/>on its own schedule]
  G -- Simposter design --> P["3. Make the poster<br/>preset, art, fallbacks"]
  P --> S["4. Send to every server<br/>in the library group"]
  S --> A["5. Afterwards<br/>labels, extras, History,<br/>retry queue"]
  click T "triggers.html" "Triggers"
  click G "poster-plan.html" "The poster plan gate"
  click O "../overlays/other-artwork.html#how-server-poster--overlays-works" "How Keep the server's poster, add overlays works"
  click M "mediux.html" "MediUX paths"
  click P "simposter-design.html" "Making a Simposter design"
  click S "simposter-design.html#sending-and-afterwards" "Sending and afterwards"
  click A "retries-and-upgrades.html" "Retries, upgrades and changes"
  click L "skipped.html" "What's never touched"
```

Each box is a link to its page. **⤢ Enlarge** opens the diagram full screen.

| Page | Answers |
|---|---|
| [Triggers](triggers.md) | What starts a poster, and what each trigger checks first |
| [The poster plan gate](poster-plan.md) | Which plan a title has, and what each plan does |
| [Making a Simposter design](simposter-design.md) | Which preset, which art, what happens when art is missing |
| [MediUX paths](mediux.md) | Auto pick, followed sets and boxsets |
| [Retries, upgrades and changes](retries-and-upgrades.md) | The retry queue, upgraded files, posters changed on the server |
| [What's never touched](skipped.md) | Collections, hand-made posters and other things left alone |

!!! tip "Read the logs alongside"
    Each step logs a tag you can search for on the Logs page: `[RADARR_WEBHOOK]`, `[SONARR_WEBHOOK]`, `[AUTO_GEN]`, `[BATCH]`, `[MODE]`, `[RETRY]`, `[RESEND]`.
