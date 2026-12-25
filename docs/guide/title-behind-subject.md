# Title behind the subject

The main subject of the art (a person, a car, a creature) is drawn in front of the logo or the custom text, so the title sits behind it. It's an add-on you install from Settings, because it needs a machine-learning model that would make the Docker image much bigger. Added in v2.1.0.

## Turn it on

**Settings → Advanced → Title behind the subject**, pick a model, then **Install**.

| Step | What happens | Needs |
| --- | --- | --- |
| 1 | ONNX Runtime 1.32.0 (about 80 MB) is installed with pip. If this Python or platform has no build of it, the newest version that fits (1.19 or newer) is installed instead | pypi.org |
| 2 | The model is downloaded and its SHA-256 checked | github.com |
| 3 | The model is loaded once to check it works | |

- **Where it goes:** `config/addons/cutout/`, so it stays through container updates. Nothing is added to the image.
- **Progress** shows while it installs. If a step fails, the card says which one and why, and nothing half-installed is kept.
- **Running from source** (no Docker): the add-on goes into the Python that runs Simposter. ONNX Runtime 1.24 and newer need Python 3.11 or newer, so Python 3.10 gets 1.23.2. Older Python has no build at all, and the card says so.
- **New image with another Python or CPU:** the card says to install again (the runtime is built for one Python).
- **Remove** deletes the runtime, the model and the cached masks. Presets with the toggle on then render as usual.

## Models

| Model | Download | Speed per poster | Edges | Licence |
| --- | --- | --- | --- | --- |
| **Best edges** (IS-Net general use, default) | 179 MB | about 1 to 3 s on a typical CPU | Clean, keeps hair and thin parts | Code Apache-2.0; trained on the DIS5K dataset, which has its own terms of use |
| **Fast** (U2-Net small) | 4.6 MB | under a second | Rougher, can miss thin parts | Apache-2.0 |

Both come from the rembg project's releases. Switching model downloads the new one and deletes the old one. With the runtime, about 260 MB (Best edges) or 85 MB (Fast) on disk.

## Use it in a preset

| Where | Toggle |
| --- | --- |
| **Logo tab → Behind the subject** | Put the logo behind the subject |
| **Text tab → Behind the subject** | Put the text behind the subject |

- **Order:** background art, then the logo and text, then the subject cut from the art on top, then the overlays above the logo.
- **No clear subject** (a flat graphic poster, a landscape): the poster renders as usual, and the log says why.
- **The logo or text stays readable:** each line of it is checked on its own. If the subject would hide more than **Hide at most** (40% by default; a slider on the Logo and Text tabs, and in Batch Edit) of any line, the whole logo or text is drawn in front as usual, and the log names the title and how much was covered. Set it to 100% to always keep it behind.
- **Gaps in the subject are filled:** the model is sometimes unsure about part of the subject, like a face framed by a beard and hat, and the title would show through it. A gap that is fully inside the subject and smaller than 2% of the art is made solid. Background that reaches the edge of the art, and bigger openings, stay open.
- **Found on the raw art:** the subject is found on the background image as it was downloaded, before the [look](poster-looks.md), grain, mattes, fades, vignette and overlays, then lined up with the poster's zoom and position. So none of those change what counts as the subject, and the cut-out is reused even with grain.
- **Masks are cached** in `config/cache/masks/` (the newest 400), so a re-render of the same art doesn't run the model again.
- Saved in the preset, so Batch Edit, webhooks and automation use it too. Works on posters, title cards, backdrops and thumb art.
