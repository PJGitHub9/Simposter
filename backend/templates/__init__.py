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
}


def _thumb_opts(options):
    from .canvas import for_template
    return for_template("thumbart", options)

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
                    {"id": "kometa", "name": "Collection (Kometa)"},
                ],
            },
        ]
    }
