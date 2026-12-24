# Poster looks and 3D logo

A **Look** restyles the poster's background, and a **3D logo** gives the logo a solid side. Both are saved in the preset, so every poster made with it gets them. Added in v2.1.0.

## Look

**Image tab → Look.** The look changes only the background image. Mattes, fades, the logo, text and overlays are drawn on top afterwards, so they stay clean.

| Look | What it does | Settings |
| --- | --- | --- |
| None | Leaves the background as it is | |
| Duotone | Turns the image into two colours: one for the shadows, one for the highlights | Shadows and Highlights colours, or **Colours from the poster** |
| Halftone | Redraws the image as a grid of dots, bigger where it's darker | **Ink on paper** (two colours) or **In the poster's colours**, dot size |
| Retro film | Faded blacks, warm highlights, a light leak from one edge, and dust | Light leak, Dust |

- **Strength** mixes the look with the original: 100% is the full look, 50% halfway.
- **Colours from the poster** picks the darkest common colour and the most colourful bright one, so each poster gets its own pair.
- **Repeatable:** the same poster and settings always draw the same picture. The retro light leak and dust follow the poster, so posters don't all match.
- **Speed:** each look adds well under a second per poster.
- **Grain** (Vignette & grain card) still works on top of any look.

## 3D logo

**Logo tab → 3D logo**, next to Drop shadow. It stacks copies of the logo's shape behind it to make a solid side.

| Setting | What it does | Default |
| --- | --- | --- |
| Depth | How far the side reaches, in px on a 2000 px wide poster | 14 |
| Light angle | Where the light comes from; the side falls away from it, like the drop shadow | -45° |
| Side in a darker shade of the logo | Uses the logo's own colour, darker; untick to pick a colour | On |
| Light edge on the front | A thin highlight on the side facing the light | On |

- Works with the **drop shadow**: the shadow is cast by the logo and its side together.
- Like the drop shadow, it's for templates with a logo box (Uniform logo and the templates built on it, including title cards).

## Preset options

For editing presets by hand or in Template Manager.

| Option | Values |
| --- | --- |
| `look_type` | `none`, `duotone`, `halftone`, `retro` |
| `look_strength` | 0 to 1 |
| `look_dark`, `look_light` | Hex colours (duotone shadows/highlights, halftone ink/paper) |
| `look_from_poster` | true or false (duotone) |
| `look_halftone_mode` | `mono` or `color` |
| `look_dot_size` | 6 to 80 px |
| `look_leak`, `look_dust` | 0 to 1 (retro) |
| `uniform_logo_extrude_enabled` | true or false |
| `uniform_logo_extrude_depth` | 1 to 80 px |
| `uniform_logo_extrude_angle` | Degrees |
| `uniform_logo_extrude_color` | Hex, or empty for a darker shade of the logo |
| `uniform_logo_extrude_bevel` | true or false |
