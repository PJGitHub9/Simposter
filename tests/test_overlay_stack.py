"""v2.1.2: stacks, a clearer kind of queue. The first layer sits at a corner,
the others follow it in a direction with a gap between them, measured by their
real size; a layer that isn't drawn takes no room. Fixed Kometa spots still work."""
import _harness  # noqa: F401
from PIL import Image
from backend import overlay_engine as oe
from backend.templates import universal


STACK = {"horizontal_align": "left", "vertical_align": "top", "horizontal_offset": 25, "vertical_offset": 30,
         "direction": "down", "gap": 15}


def _pill(name, text, weight, cond=None, stack=STACK):
    return {"type": "text_label", "placement": "kometa", "name": name, "text": text, "font_size": 40,
            "font_color": "#FFFFFF", "back_color": "#2F6FEDF2", "back_padding": 20, "back_height": 80,
            "queue": "flags", "queue_stack": dict(stack), "weight": weight, "conditions": cond or []}


def test_layout_down_up_right_left():
    sizes = [(200, 80), None, (150, 80), (300, 60)]
    # 1000x1500: offsets are pixels. Down from the top left, 15 between.
    assert oe.stack_layout(STACK, sizes, 1000, 1500) == [(25, 30), None, (25, 125), (25, 220)]
    up = {**STACK, "vertical_align": "bottom", "direction": "up"}
    assert oe.stack_layout(up, sizes, 1000, 1500) == [(25, 1390), None, (25, 1295), (25, 1220)]
    right = {**STACK, "direction": "right"}
    assert oe.stack_layout(right, sizes, 1000, 1500) == [(25, 30), None, (240, 30), (405, 30)]
    left = {**STACK, "horizontal_align": "right", "direction": "left"}
    assert oe.stack_layout(left, sizes, 1000, 1500) == [(775, 30), None, (610, 30), (295, 30)]
    # The other axis lines up with the corner: right-aligned boxes of different widths.
    tr = {**STACK, "horizontal_align": "right"}
    xs = [p[0] for p in oe.stack_layout(tr, [(200, 80), (100, 80)], 1000, 1500)]
    assert xs == [775, 875], xs


def test_layout_scales_with_the_canvas():
    # A 1920x1080 title card: offsets scale per axis like any Kometa layer (x 1.92, y 0.72).
    out = oe.stack_layout(STACK, [(100, 58), (100, 58)], 1920, 1080)
    assert out == [(48, 22), (48, 22 + 58 + 11)], out


def test_queue_placements_skips_hidden_and_limits():
    a, b, c = _pill("A", "NEW", 30), _pill("B", "{missing}", 20), _pill("C", "FINALE", 10)
    ctx = oe.build_context({"media_type": "movie"}, elements=[a, b, c])
    placed = oe.queue_placements([c, a, b], ctx, 1000, 1500)
    assert placed[id(a)]["_xy"] == (25, 30), "highest weight first, at the corner"
    assert placed[id(b)] is None, "a missing value leaves no gap"
    assert placed[id(c)]["_xy"] == (25, 30 + 80 + 15), placed[id(c)]
    # Show at most one.
    one = {**STACK, "max": 1}
    a2, c2 = _pill("A", "NEW", 30, stack=one), _pill("C", "FINALE", 10, stack=one)
    placed = oe.queue_placements([a2, c2], ctx, 1000, 1500)
    assert placed[id(a2)]["_xy"] == (25, 30) and placed[id(c2)] is None
    # Without the item's values a stack can't be measured, so nothing is placed.
    assert set(oe.queue_placements([a, c]).values()) == {None}


def test_fixed_spots_still_work():
    spots = [{"horizontal_align": "left", "vertical_align": "top", "horizontal_offset": 10, "vertical_offset": v}
             for v in (10, 100)]
    a = {"type": "text_label", "text": "A", "queue": "q", "queue_positions": spots, "weight": 2}
    b = {"type": "text_label", "text": "B", "queue": "q", "queue_positions": spots, "weight": 1}
    c = {"type": "text_label", "text": "C", "queue": "q", "queue_positions": spots, "weight": 0}
    placed = oe.queue_placements([c, b, a], {}, 1000, 1500)
    assert placed[id(a)]["vertical_offset"] == 10 and placed[id(b)]["vertical_offset"] == 100 and placed[id(c)] is None


def test_render_draws_the_stack_where_it_was_measured():
    a, c = _pill("A", "NEW", 30), _pill("C", "FINALE", 10)
    canvas = Image.new("RGBA", (1000, 1500), (0, 0, 0, 255))
    ctx = oe.build_context({"media_type": "movie"}, elements=[a, c])
    placed = oe.queue_placements([a, c], ctx, 1000, 1500)
    for e in (a, c):
        canvas = oe.render_kometa_element(canvas, {**e, **placed[id(e)], "placement": "kometa"}, ctx)
    blue = lambda xy: canvas.getpixel(xy)[2] > 180 and canvas.getpixel(xy)[0] < 80
    assert blue((30, 70)), "first pill at the corner"
    assert blue((30, 160)), "second pill below it"
    assert canvas.getpixel((30, 117))[:3] == (0, 0, 0), "the gap between them"
    assert "_box" not in a and "_xy" not in a, "the saved layer isn't changed"
    assert universal is not None


def test_title_card_render_uses_the_stack():
    """The real render (apply_overlay_config) on a 1920x1080 card: a premiere
    flag with no NEW EPISODE takes the stack's first place."""
    from _harness import db
    new_ep = _pill("New episode", "NEW EPISODE", 20, cond=[{"field": "days_since_air", "op": "lte", "value": 7}])
    prem = _pill("Premiere", "SERIES PREMIERE", 10, cond=[{"field": "episode_flag", "op": "eq", "value": "Series premiere"}])
    prem["back_color"] = "#E0B84AF2"
    db.save_overlay_config("stack-test", "Stack test", [prem, new_ep], shape="card")
    meta = {"media_type": "tv", "poster_level": "episode", "episode_flag": "Series premiere", "days_since_air": 30}
    card = universal.apply_overlay_config(Image.new("RGB", (1920, 1080), (0, 0, 0)), None, "universal", meta, ["stack-test"])
    top = card.convert("RGB").getpixel((60, 40))
    assert top[0] > 180 and top[2] < 120, f"the yellow premiere flag is first: {top}"
    meta["days_since_air"] = 2
    card = universal.apply_overlay_config(Image.new("RGB", (1920, 1080), (0, 0, 0)), None, "universal", meta, ["stack-test"])
    top, second = card.convert("RGB").getpixel((60, 40)), card.convert("RGB").getpixel((60, 110))
    assert top[2] > 180 and second[0] > 180, f"NEW EPISODE first, then the flag: {top} {second}"


if __name__ == "__main__":
    tests = [test_layout_down_up_right_left, test_layout_scales_with_the_canvas, test_queue_placements_skips_hidden_and_limits,
             test_fixed_spots_still_work, test_render_draws_the_stack_where_it_was_measured,
             test_title_card_render_uses_the_stack]
    for t in tests:
        t()
    print(f"{len(tests)}/{len(tests)} passed")
