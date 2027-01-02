# Troubleshooting

Start with the app's **Logs** page: **Problems** at the top groups the day's repeated warnings and errors and explains what to do about common ones. Then look for your symptom below.

## Poster doctor

Answer a question or two and the doctor points you at the likely cause and the fix. The same answers are in the sections below.

<div class="sp-chooser" data-tree="doctor"><noscript>The poster doctor needs JavaScript; the sections below have the same answers.</noscript></div>

??? note "All the answers at once"
    <!-- chooser-table: doctor -->

## Setup and connections

??? question "Simposter can't reach my media server"
    Use the address Simposter can reach from inside its container. In Docker that's often the server's LAN IP, not `localhost`, or the container name when both are on the same Docker network (for example `http://plex:32400`). **Test connection** in **Settings → Connections** says whether it got through. See [Media servers](../servers/index.md#connecting-servers).

??? question "Silo says the API key can't upload images"
    Create the key on an admin account, leave every permission unticked (in Silo that means full access) and don't tie it to a profile. See [Silo](../servers/index.md#silo).

??? question "The container can't write to `/config`"
    Set `PUID` and `PGID` (and optionally `UMASK`) under `environment:` to the user and group that own the folder on your host. On Unraid that's usually `99` and `100`. See [Install](../getting-started/install.md#docker-compose-recommended).

??? question "A browser on another site can't call Simposter's API"
    Simposter refuses changes a browser sends from any other site. Add that site's address to `ALLOWED_ORIGINS`. See [Environment variables](environment.md).

## Automatic posters

??? question "Radarr or Sonarr imported a title but no poster arrived"
    Work through [Debugging a webhook that isn't firing](../automation/webhooks.md#debugging-a-webhook-that-isnt-firing). The usual causes:

    - Radarr or Sonarr can't reach the address in the webhook. In Docker it's usually the container name, for example `http://simposter:8003`.
    - The library has no **design**, so its webhook has nothing to draw with. **Settings → Library groups** marks such a library.
    - The title's poster plan is **Don't touch** (set by hand, or by a label or tag rule).
    - A webhook secret is set but not sent, or doesn't match. That's rejected with a 401 in the log.

??? question "A title got two posters, or was drawn with the wrong design"
    An older webhook (from before v1.9.140, or with a design in its address) and a new per-library webhook may both be in Radarr or Sonarr. Remove the older one in **Settings → Connections**. A matching **Simposter design** rule's design always wins over the library's. See [Webhooks](../automation/webhooks.md#one-webhook-for-each-library).

??? question "New titles found by a scan don't get posters"
    Turn on **Auto-send** for the poster and **Check for new titles when a library scan runs** (step 2) on its group in **Settings → Library groups**. A library's very first scan only records what is already there. See [Poster plans and automatic posters](../guide/poster-plans.md#the-boxes).

??? question "A poster went out with the fallback look"
    The design couldn't be met yet: no textless poster, or no logo anywhere. The title is listed in [Waiting for art](../guide/history.md#retry-queue) and gets the intended look once the artwork appears. [How a poster and logo are picked](../guide/presets.md#how-a-poster-and-logo-are-picked) has the full flow.

## Artwork

??? question "My collection posters have no logo"
    Collection logos only come from Fanart.tv. Add a Fanart.tv key in **Settings → Artwork sources**. For collections Fanart.tv has nothing for, use **Import Logo From Movie** in the collection designer. See [Fanart.tv and collections](../guide/artwork.md#fanarttv-and-collections).

??? question "Kometa keeps replacing my posters"
    Turn on **Kometa compatibility** in **Settings → Files and Kometa** (or **Using Kometa?** in the wizard) so Simposter removes Kometa's "Overlay" label when it sends. Changes made by other apps are listed under [Changed on server](../guide/history.md#changed-outside-simposter).

??? question "Text renders in a different font than I picked"
    Arial and Helvetica aren't in the Docker image, so Simposter uses Arimo, which has the same shape. To use a font you own, put its `.ttf` or `.otf` file in `config/fonts`. See [Fonts](environment.md#fonts).

??? question "Overlay badges show twice on Silo"
    Silo can draw its own badges. Turn Silo's card overlays off when you use Simposter's. See [Silo](../servers/index.md#silo).

## Speed

??? question "Batch runs are slow"
    Raise **Posters rendered at once** in **Settings → General** (up to 10; switch on **Show advanced**) and keep the **overlay cache** on. Going from 2 to about 8 workers has cut total batch time by more than half on real libraries. See [Settings → Performance](settings.md#general).

## Still stuck?

[Open an issue on GitHub](https://github.com/PJGitHub9/Simposter/issues). **Help** in the menu has a link to the bug form with your version filled in. Logs help a lot: **Debug package** on the **Logs** page puts them in one zip, without your keys.
