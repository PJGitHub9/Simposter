# Common setups

Four setups people ask for most, each as the boxes to fill in. Every one uses the [plan box](poster-plans.md#the-plan-box) in a library's **Artwork** section (Settings → Library groups → **Edit**), a [rule](poster-plans.md#rules), or a title's **Poster plan** card.

## MediUX with overlays, else a Simposter design {#mediux-with-overlays}

Your ranked creators' posters with your overlays; titles none of them has get your own design until one does.

1. In **Settings → Artwork sources → MediUX**, turn MediUX on and rank up to 5 creators.
2. In the library's **Artwork** section, Poster box: **From** MediUX, **Overlays** your overlay design, **If missing** Simposter design with your design.
3. Save.

- A title none of your creators has gets your design, and moves to MediUX when one of them posts it.
- A title from your #3 creator moves to #1 or #2 when they post it.

## Aura-labelled titles {#aura-labelled-titles}

Aura picks the poster for some titles and adds a label per image type (for example `Aura-poster`). Add a rule in the group's step 4, **Tag rules**, for that label:

- **Don't touch**: Simposter leaves those posters alone.
- **Server's poster** with **Overlays** your design: Simposter keeps Aura's poster and draws your overlays on it, and draws them again when Aura changes the poster.

Jellyfin and Emby have no labels, so there use the Radarr or Sonarr tag Aura adds. A title you set by hand still beats the rule.

## MediUX with no overlays {#mediux-no-overlays}

Poster box: **From** MediUX, **Overlays** None, and **If missing** as you like. Importing a set without overlays does the same for one title. These titles are never flagged as missing overlays, because no overlays is what you chose.

## One show on another plan {#one-show-on-another-plan}

Open the show and use its **Poster plan** card (or the row's **Plan** button in the library's **List** view). Pick **From**, **Overlays** and **If missing**, then press **Change and send**. **Back to library default** returns it to the rules and the library default.

For several shows at once, press **Select** on the library, tick them, pick the plan under **Set plan** and press **Preview and send**. For every show with one label or tag, add a rule instead.
