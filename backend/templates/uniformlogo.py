# backend/templates/uniformlogo.py

from PIL import Image
from ..config import settings, logger
from .universal import build_base_poster, _hex_to_rgb, _solid_color_logo, _render_text_overlay
from .canvas import scale_options_for_canvas


def render_uniform_logo(bg: Image.Image, logo: Image.Image, options: dict) -> Image.Image:
    """
    Template that fits any logo into a fixed bounding box.
    Allows override mode for manual scaling & Y offset.
    """
    # Rescale height-anchored absolute-px options (e.g. uniform_logo_max_h) for a
    # non-default canvas (options["canvas_mode"], see canvas.py) -- a no-op for the
    # default canvas, so this doesn't change behavior for a normal 2000x3000 render.
    options = scale_options_for_canvas(options)

    # Build base (zoom, matte, fade, grain, etc.)
    canvas = build_base_poster(bg, options)
    W, H = canvas.size

    # ---- Overlay configs, "below logo+text" bucket ----
    from .universal import apply_overlay_config
    from ..overlay_engine import overlay_metadata
    metadata = overlay_metadata(options)
    preset_id = options.get("preset_id")
    overlay_config_ids = options.get("overlay_config_ids") or []
    overlay_config_ids_below = [
        cid for cid in (options.get("overlay_config_ids_below") or []) if cid in overlay_config_ids
    ]
    no_overlays = bool(options.get("no_overlays"))  # v1.9.162: collection posters
    if overlay_config_ids_below and not no_overlays:
        canvas = apply_overlay_config(canvas, None, "uniformlogo", metadata, overlay_config_ids_below)

    # Handle logo rendering if logo is provided
    if logo is not None:
        # Normalize SVG to raster if needed
        if logo.format == "SVG" or (hasattr(logo, "mode") and logo.mode == "P") or logo.mode == "LA":
            logo = logo.convert("RGBA")
        else:
            logo = logo.convert("RGBA")

        logo_mode = str(options.get("logo_mode", "stock") or "stock")
        logo_hex = str(options.get("logo_hex", "#FFFFFF") or "#FFFFFF")

        # Optional recolor (match/hex) like universal template
        if logo_mode == "match":
            poster_avg = bg.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
            color = poster_avg[:3]
            logo = _solid_color_logo(logo, color)
        elif logo_mode == "hex":
            color = _hex_to_rgb(logo_hex)
            logo = _solid_color_logo(logo, color)

        # ------------------------------
        # Bounding box (max W/H in px)
        # ------------------------------
        max_w = options.get("uniform_logo_max_w", 600)
        max_h = options.get("uniform_logo_max_h", 240)

        offset_x_pct = options.get("uniform_logo_offset_x", 0.5)
        offset_y_pct = options.get("uniform_logo_offset_y", 0.78)

        # Compute center of bounding box
        cx = int(W * offset_x_pct)
        cy = int(H * offset_y_pct)

        # ------------------------------
        # Auto-scaling (fit logo into bounding box)
        # ------------------------------
        lw, lh = logo.size

        scale = max_w / lw
        if lh * scale > max_h:
            scale = max_h / lh

        # ------------------------------
        # Override mode?
        # ------------------------------
        if options.get("uniform_logo_override_enabled", False):
            scale = options.get("uniform_logo_override_scale", scale)
            offset_y_pct = options.get("uniform_logo_override_offset_y", offset_y_pct)
            cy = int(H * offset_y_pct)

        # Final logo size
        new_w = int(lw * scale)
        new_h = int(lh * scale)
        logo_res = logo.resize((new_w, new_h), Image.LANCZOS)

        # Align logo within bounding box
        h_align = options.get("uniform_logo_h_align", "center")
        v_align = options.get("uniform_logo_v_align", "center")

        box_left = cx - max_w // 2
        box_right = cx + max_w // 2
        box_top = cy - max_h // 2
        box_bottom = cy + max_h // 2

        if h_align == "left":
            x = box_left
        elif h_align == "right":
            x = box_right - new_w
        else:  # center
            x = cx - new_w // 2

        if v_align == "top":
            y = box_top
        elif v_align == "bottom":
            y = box_bottom - new_h
        else:  # center
            y = cy - new_h // 2

        if options.get("uniform_logo_shadow_enabled", False):
            from ..drop_shadow import add_drop_shadow
            shadowed, pad = add_drop_shadow(
                logo_res,
                opacity_pct=float(options.get("uniform_logo_shadow_opacity", 60)),
                angle_deg=float(options.get("uniform_logo_shadow_angle", -45)),
                distance_px=float(options.get("uniform_logo_shadow_distance", 8)),
                size_px=float(options.get("uniform_logo_shadow_size", 15)),
                shadow_color=_hex_to_rgb(str(options.get("uniform_logo_shadow_color", "#000000"))),
            )
            canvas.paste(shadowed, (x - pad, y - pad), shadowed)
        else:
            canvas.paste(logo_res, (x, y), logo_res)

    # ------------- TEXT OVERLAY (outside logo check) -------------
    text_overlay_enabled = bool(options.get("text_overlay_enabled", False))
    if text_overlay_enabled:
        custom_text = str(options.get("custom_text", ""))
        if custom_text:
            canvas = _render_text_overlay(canvas, custom_text, options)

    # Border?
    if options.get("border_enabled", False):
        px = options.get("border_px", 0)
        if px > 0:
            border_color = options.get("border_color", "#FFFFFF")
            from PIL import ImageOps
            canvas = ImageOps.expand(canvas, border=px, fill=border_color)

    # Apply overlay configurations, "above logo+text" bucket (unchanged position)
    overlay_config_ids_above = [cid for cid in overlay_config_ids if cid not in overlay_config_ids_below]
    if (preset_id or overlay_config_ids_above) and not no_overlays:
        canvas = apply_overlay_config(canvas, preset_id, "uniformlogo", metadata, overlay_config_ids_above)

    return canvas
