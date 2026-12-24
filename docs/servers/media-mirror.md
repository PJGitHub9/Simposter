# Media Mirror

**Media Mirror** copies artwork from one server to the others in a group, so they stay in sync. Open it from the group's **Tools** page in the sidebar (Media Mirror tab). The tab only appears once the group has more than one server.

![Media Mirror](../images/media-mirror.png)

- Choose the **source** server, the **target** servers, and which artwork to copy: posters, logos, backdrops and/or square art (square art is Plex-only).
- **Also mirror Collections** copies collection artwork too, with its own artwork choices.
- The mapping tables show which item on each target server matches each source item, with search and pages, and tabs for Movies/TV and Collections. Use the per-row **Send** button to copy a single item.
- **Run Now** for a one-off copy, or turn on the **schedule**. Each run sends a notification with how many of each artwork type were copied (a scheduled run that copied nothing stays quiet; toggle "Media Mirror" in Settings → Notifications). Only images that changed since the last run are copied again. Tick **Re-copy everything** to force a full copy, e.g. after artwork was changed directly on a target server.
