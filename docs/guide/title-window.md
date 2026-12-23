# The title window

Clicking a movie or TV show opens a large window in two parts. On the left, **On your server** shows every piece of its artwork at its real shape: **Poster, Backdrop, Logo, Square art, Thumb art**. On the right are its **MediUX sets**.

![The title window](../images/title-window.png)

## On your server

Each piece shows what's on the server now and a tag:

- **Following <creator>**: it follows a MediUX set and updates itself (see [Following MediUX sets](mediux.md#following-mediux-sets)).
- **Your own**: you made or picked it, or it never followed a set.
- **Removed by the creator**: the creator took it out of the set; you keep the last one.
- A piece no server in the group can take says why, for example "Square art is Plex only".

Click a piece's picture (it carries an **Edit** label) to open its usual editor: the poster editor full screen (**Back** returns to the window), the others as their usual pop-ups. Sending from an editor stops that piece following.

## Collection and boxsets

**Collection** (movies in a collection, under the pieces) names the collection with a link to it on MediUX, for example *Part of Iron Man Collection on MediUX*, and lists its **boxsets**: a creator's artwork for every title in the series. **Open boxset** opens it on the Boxsets page, where you see every title in it and apply it to all of them at once.

## MediUX sets

**MediUX sets for this movie** are one creator's artwork for this title only. A set that comes from a boxset is tagged **In** *boxset name*; importing it here changes this title only, and the bar at the bottom links the boxset if you want the whole series. Each set shows as its poster, with its backdrop and logo inset in the corner and the pieces it has listed below. Sets you follow come first (marked **Following**), then your preferred creators in rank order (**Preferred #1** and so on, from Settings → Sources), then the rest, most popular first. Filter by creator or set name, or with the **Has** chips (for example only sets with a backdrop). Clicking a set switches the left side to **After import**: each piece shows what that set would put on your server, with what's there now in the corner. Pieces that will be imported and followed are outlined and say **Import + follow**; an unticked piece says **Not ticked, stays** and a piece the set doesn't have says **Not in set, stays**. Tick one of those to wait for it: it says **Follow when added**, and when the creator adds that piece to the set, Simposter sends it and follows it (On your server shows **Waiting for** *creator* until then). For a show whose set has no title cards yet, tick **Get them when** *creator* **adds them** to wait for those. Click a piece there to tick or untick it, and use **On your server** to switch back. For a show, the set's season posters are listed under the pieces; they come with the poster. Tick the pieces you want, pick a set, then use the bar at the bottom: tick **Overlays** to draw a poster preset's overlays on the set's poster and pick the preset next to it (for example simposter-main or stock-poster), then **Import + follow**. For a show, when the set has title cards, **Title cards** next to the button (ticked by default) imports them in the same click: the ones ticked under Title cards, with progress shown there. Overlays starts ticked when the title already follows a set with overlays. The list starts on the library's **design preset** (Settings → Libraries) and shows only poster presets: Collection (Kometa) presets such as Plex-Requests make collection posters, so they aren't listed. A preset with no overlays is shown but can't be picked. The overlays are drawn again with the same preset whenever the set's poster updates; the other pieces go as they are. Batch Edit's MediUX apply and the boxset window have the same picker. The imported pieces follow the set from then on: when the creator updates one, Simposter sends it again, and changing one by hand stops that piece following. Pieces you didn't tick aren't touched or followed. **Stop following ticked** (next to the On your server heading) stops the ticked pieces.

## TV shows and season posters

For a TV show, clicking the poster closes the window and opens the TV editor as before. Importing a set's poster also brings its season posters; the window lists each season's tag under **Season posters**, with **Stop** for one season and **Follow again** for a season you stopped (it sends that season's poster from the set and follows it again; the rest of the show is left alone). A season the set has but your server doesn't yet gets its poster as soon as the season arrives (after a library scan, or a Sonarr or Tautulli message), the same way new episodes get their title cards. **Stop following ticked** on the poster stops the series and every season. A piece you stopped following, or changed by hand, has a **Follow** *creator* **again** link under it that does the same for that piece.

## Title cards

TV shows have a **Title cards** section under the pieces, one season at a time, where you can import a MediUX set's cards, make your own with a title card preset, or edit one episode's card by hand. It's all explained in [Title cards](title-cards.md).

## Opening the editor directly

If you open a movie or show with `?edit=<id>` in the address, or from search or History, the poster editor opens directly as before.
