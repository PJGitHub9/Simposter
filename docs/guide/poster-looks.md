# Poster looks

A **Look** restyles the poster's background. It's saved in the preset, so every poster made with it gets it. Added in v2.1.0.

**Image tab → Look.** The look changes only the background image. Mattes, fades, the logo, text and overlays are drawn on top afterwards, so they stay clean.

| Look | What it does | Settings |
| --- | --- | --- |
| None | Leaves the background as it is | |
| Duotone | Turns the image into two colours: one for the shadows, one for the highlights | Shadows and Highlights colours, or **Colours from the poster** |
| Halftone | Redraws the image as a grid of dots, bigger where it's darker | **Ink on paper** (two colours) or **In the poster's colours**, dot size |

- **Strength** mixes the look with the original: 100% is the full look, 50% halfway.
- **Colours from the poster** picks the darkest common colour and the most colourful bright one, so each poster gets its own pair.
- **Halftone on dark art** spreads the art over the full range of light and dark first, so faces keep their shape.
- **Repeatable:** the same poster and settings always draw the same picture.
- **Speed:** each look adds well under a second per poster.
- **Grain** (Vignette & grain card) still works on top of any look.
- **[Title behind the subject](title-behind-subject.md)** finds the subject on the raw art, so a look doesn't affect it.

## Preset options

For editing presets by hand or in Template Manager.

| Option | Values |
| --- | --- |
| `look_type` | `none`, `duotone`, `halftone` |
| `look_strength` | 0 to 1 |
| `look_dark`, `look_light` | Hex colours (duotone shadows/highlights, halftone ink/paper) |
| `look_from_poster` | true or false (duotone) |
| `look_halftone_mode` | `mono` or `color` |
| `look_dot_size` | 6 to 80 px |
