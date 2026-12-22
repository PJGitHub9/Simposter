# backend/templates/__init__.py
from .uniformlogo import render_uniform_logo
from .kometa import render_kometa

# Simple registry so we can grow later if needed
# Map template IDs → renderer functions
TEMPLATES = {
    "uniformlogo": render_uniform_logo,
    "kometa": render_kometa,
    # Thumb art presets: the uniformlogo renderer on the Thumb canvas (canvas.for_template).
    "thumbart": lambda bg, logo, options: render_uniform_logo(bg, logo, _thumb_opts(options)),
    # Title card presets (v1.9.86): the same, for episode title cards.
    "titlecard": lambda bg, logo, options: render_uniform_logo(bg, logo, _card_opts(options)),
    # Backdrop presets (v1.9.161): the same, for a title's backdrop, on the 16:9 canvas.
    "backdrop": lambda bg, logo, options: render_uniform_logo(bg, logo, _backdrop_opts(options)),
    # Collection presets (v1.9.161): Simposter-type collection posters, drawn like a
    # poster on the 2:3 canvas but kept apart from the poster presets.
    "collection": render_uniform_logo,
}


def _thumb_opts(options):
    from .canvas import for_template
    return for_template("thumbart", options)

def _backdrop_opts(options):
    from .canvas import for_template
    return for_template("backdrop", options)

def _card_opts(options):
    from .canvas import for_template
    return for_template("titlecard", options)

def get_renderer(template_id: str):
    if template_id not in TEMPLATES:
        raise ValueError(f"Unknown template '{template_id}'")
    return TEMPLATES[template_id]

def list_templates():
    """
    Currently not used heavily by your UI (since template <select> is hardcoded),
    but we keep it for future use.
    """
    return {
        "groups": [
            {
                "id": "basic",
                "label": "Posters",
                "templates": [
                    {"id": "uniformlogo", "name": "Poster"},
                ],
            },
            {
                "id": "collections",
                "label": "Collections",
                "templates": [
                    {"id": "collection", "name": "Collection (Simposter)"},
                    {"id": "kometa", "name": "Collection (Kometa)"},
                ],
            },
        ]
    }
