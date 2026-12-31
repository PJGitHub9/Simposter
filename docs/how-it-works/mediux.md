# MediUX paths

MediUX artwork reaches a title three ways. All three send pieces on their own schedule, which is why the [gate](poster-plan.md) treats their titles as "don't render".

| Path | Who picks the set | Updated when |
|---|---|---|
| **MediUX (auto pick)** poster plan | Your creator ranking, piece by piece | A higher-ranked creator posts a piece |
| **A set you imported and follow** | You, in the title window or Batch Edit | That creator changes the set |
| **A followed boxset** | You, on the Boxsets page | The creator changes it, or a new title of the boxset arrives |

## MediUX (auto pick)

```mermaid
flowchart TD
  T["Trigger: nightly check, library scan,<br/>Sonarr/Tautulli new item, or a webhook nudge"] --> P[For each piece:<br/>poster, each season, each title card]
  P --> R{A ranked creator<br/>has this piece?}
  R -- yes --> B[Take it from the<br/>highest-ranked one]
  R -- "no: poster or season" --> D[Make it with the<br/>library's design preset]
  R -- "no: title card" --> K[Keep the server's card]
  B --> O{+ overlays?}
  O -- yes --> OV[Draw the preset's overlays on it]
  O -- no --> SEND[Send]
  OV --> SEND
  D --> SEND
  SEND --> U[Later: a higher-ranked<br/>creator posts it] --> P
```

- **Nobody ranked yet**: each title takes its most popular set.
- **Your changes win**: a poster or season you send by hand is kept (the title shows as paused).
- **MediUX unreachable**: nothing falls back to your preset; it tries again later.
- **Set in the editor**: it's sent at once. **Apply MediUX now** sends the title's MediUX posters again without waiting for the next check.

## Followed sets

```mermaid
flowchart LR
  N["Nightly 4-5 AM:<br/>sets MediUX says changed"] --> C{A piece you still<br/>follow changed?}
  S["Sunday 5-6 AM:<br/>every set you follow"] --> C
  C -- yes --> SEND[New version sent<br/>with your overlays]
  C -- no --> X[Nothing]
  E["New episode or season<br/>(scan, Sonarr, Tautulli)"] --> EP{The set has it?}
  EP -- yes --> SEND
  EP -- "no, and a fill was picked" --> FILL[Fill from a preset,<br/>replaced when the creator adds it]
```

- **A piece you change by hand** stops following; the rest of the set keeps following.
- **Switch followed sets to a higher-ranked creator** (Settings → Sources) moves a followed title to a better creator's set, up to 100 titles a night.
- **Asking MediUX politely**: the nightly checks read MediUX's list of sets changed each day and ask about only the titles it names (titles waiting for a first set, MediUX first titles, the switch to a higher-ranked creator). Sunday's full check reads every title you follow, one a second.

## Boxsets

```mermaid
flowchart TD
  A[Apply a boxset] --> T[Each title you have gets<br/>its set and follows it]
  A --> F{Follow boxset ticked?}
  F -- yes --> NW[A boxset title added later] --> G[The gate keeps it from a template<br/>render: the boxset sends its poster]
```

More detail on every option: [MediUX](../guide/mediux.md).
