# Silo

[Silo](https://github.com/Silo-Server/silo-server) works like Jellyfin in Simposter: link its libraries into library groups, browse, edit, send, Batch Edit, webhooks, Media Mirror, Overlay Refresh and drift detection all apply. Simposter uses Silo's own API, not its Jellyfin-compatible one.

![Settings → Media Servers with a Silo server](../images/silo.png)

- **One poster per title.** Silo keeps a single entry per title, so a movie with a 1080p file in one Silo library and a 4K file in another is one title with one poster, backdrop and logo.
    - Simposter shows it in both libraries (each with its own quality badges), but sending from either one changes Silo's poster for both.
    - If the two library groups use different presets, the last send wins.
    - Settings shows a note when Silo libraries are in more than one library group.
- **One Silo server** can be added.
- **API key.** Create it on an admin account, leave every permission unticked (in Silo that means full access) and don't tie it to a profile. A non-admin key, or one with permissions ticked, can't upload images; Test Connection says so.
- **Profile PIN.** Simposter reads your libraries as Silo's main profile, and Test Connection names it. If that profile has a PIN, enter it in the PIN field. Silo locks a profile for 5 minutes after 5 wrong PINs, so Simposter tries a rejected PIN only once.
- Silo can't take square art, thumb art, season logos or TMDb box-set artwork from other apps, and has no labels.
- **Send thumb art as the backdrop** (on the Silo server in Settings → Media Servers, off by default). Silo shows a title's backdrop wherever a thumb is asked for, so with this on:
    - thumb art you send (from the **Thumb Art** tab, Batch Edit or automatic sends) goes to Silo as its backdrop;
    - that backdrop also shows behind the title in Silo, with the thumb art's logo and text on it;
    - on the **Thumb Art** tab, Silo is listed as **Silo (as backdrop)**.

    Collections you made in Silo take a poster and a backdrop.
- Titles Silo hasn't matched yet still show, but only merge with Plex/Jellyfin copies once Silo matches them.
- **Silo's own overlays.** Silo can draw its own badges on cards. If you use Simposter's overlays, turn Silo's card overlays off so the badges don't appear twice.
- Collections you made in Silo without a poster show a plain tile until they have one.
- Silo is pre-release software, so its API may still change.
