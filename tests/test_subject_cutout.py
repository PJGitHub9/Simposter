"""v2.1.0-beta.4: title behind the subject (backend/subject_cutout.py). The
add-on isn't in the image, so these tests never run the real model: they check
install errors, the checksum, remove(), the no-subject fallbacks and layering."""
import hashlib
import shutil
import subprocess
import time
from pathlib import Path

import _harness
from PIL import Image, ImageDraw
from backend import subject_cutout as sc
from backend.templates.uniformlogo import render_uniform_logo


def _clean():
    shutil.rmtree(sc.addon_dir(), ignore_errors=True)
    shutil.rmtree(sc.mask_cache_dir(), ignore_errors=True)
    sc._progress.update(state="idle", step="", percent=0, message="", error="")
    sc._session = None


def _wait():
    for _ in range(200):
        if sc.status()["progress"]["state"] != "installing":
            return sc.status()
        time.sleep(0.05)
    raise AssertionError("install never finished")


def _art():
    img = Image.new("RGB", (400, 600), (40, 70, 120))
    ImageDraw.Draw(img).rectangle([150, 150, 250, 600], fill=(200, 40, 40))
    return img


def _logo():
    logo = Image.new("RGBA", (360, 80), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle([0, 20, 360, 60], fill=(255, 220, 60, 255))
    return logo


def test_not_installed_renders_as_usual():
    _clean()
    st = sc.status()
    assert not st["installed"] and st["size_bytes"] == 0 and "isnet" in st["models"]
    mask, why = sc.subject_mask(_art())
    assert mask is None and "isn't installed" in why
    opts = {"uniform_logo_max_w": 360, "uniform_logo_max_h": 80, "uniform_logo_offset_y": 0.4}
    a = render_uniform_logo(_art(), _logo(), opts)
    b = render_uniform_logo(_art(), _logo(), {**opts, "subject_behind_logo": True, "subject_behind_text": True})
    assert a.tobytes() == b.tobytes()


def test_pip_failure_is_clear_and_leaves_nothing():
    _clean()
    real = subprocess.run
    subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "ERROR: No matching distribution found")
    try:
        sc.start_install("u2netp")
        st = _wait()
    finally:
        subprocess.run = real
    assert st["progress"]["state"] == "error"
    err = st["progress"]["error"]
    assert "has no build for Python" in err and "No matching distribution" in err, err
    assert "container" not in err or Path("/.dockerenv").exists()
    assert not st["installed"]
    assert not sc.runtime_dir().exists() and not sc.runtime_dir().with_name(sc.runtime_dir().name + ".partial").exists()


def _fake_runtime(cmd, **kw):
    target = Path(cmd[cmd.index("--target") + 1])
    (target / "onnxruntime").mkdir(parents=True, exist_ok=True)
    return subprocess.CompletedProcess(cmd, 0, "Successfully installed", "")


def _fake_model(tmp: Path, content: bytes, sha: str) -> dict:
    src = tmp / "fake.onnx"
    src.write_bytes(content)
    return {**sc.MODELS["u2netp"], "url": src.as_uri(), "size": len(content), "sha256": sha}


def test_checksum_mismatch_deletes_the_download():
    _clean()
    tmp = Path(_harness.TMP) / "cutout_src"
    tmp.mkdir(exist_ok=True)
    saved = dict(sc.MODELS["u2netp"])
    sc.MODELS["u2netp"] = _fake_model(tmp, b"not a model", "0" * 64)
    real = subprocess.run
    subprocess.run = _fake_runtime
    try:
        sc.start_install("u2netp")
        st = _wait()
    finally:
        subprocess.run = real
        sc.MODELS["u2netp"] = saved
    assert st["progress"]["state"] == "error" and "doesn't match" in st["progress"]["error"]
    assert not list((sc.addon_dir() / "models").glob("*"))


def test_install_then_remove():
    _clean()
    tmp = Path(_harness.TMP) / "cutout_src"
    tmp.mkdir(exist_ok=True)
    content = b"pretend onnx"
    saved = dict(sc.MODELS["u2netp"])
    sc.MODELS["u2netp"] = _fake_model(tmp, content, hashlib.sha256(content).hexdigest())
    real_run, real_load = subprocess.run, sc._load_session
    subprocess.run = _fake_runtime
    sc._load_session = lambda model: object()
    try:
        sc.start_install("u2netp")
        st = _wait()
        assert st["installed"] and st["model"] == "u2netp" and st["runtime_version"] == sc.RUNTIME_VERSION, st
        assert sc.model_path("u2netp").read_bytes() == content
        st = sc.remove()
        assert not st["installed"] and not sc.addon_dir().exists()
    finally:
        subprocess.run, sc._load_session = real_run, real_load
        sc.MODELS["u2netp"] = saved


def _pretend_installed(mask_value: int):
    _clean()
    (sc.runtime_dir() / "onnxruntime").mkdir(parents=True)
    sc.model_path("u2netp").parent.mkdir(parents=True)
    sc.model_path("u2netp").write_bytes(b"x")
    sc._write_state({"installed": True, "model": "u2netp", "runtime_version": sc.RUNTIME_VERSION})
    real = sc._run_model

    def fake(img, model):
        if mask_value >= 0:
            return Image.new("L", img.size, mask_value)
        m = Image.new("L", img.size, 0)  # the red column of _art() and friends
        w, h = img.size
        ImageDraw.Draw(m).rectangle([int(w * .375), int(h * .25), int(w * .625), h], fill=255)
        return m
    sc._run_model = fake
    return real


def test_no_subject_and_all_subject_fall_back():
    for value, words in ((0, "no clear subject"), (255, "whole art")):
        real = _pretend_installed(value)
        try:
            mask, why = sc.subject_mask(_art())
        finally:
            sc._run_model = real
        assert mask is None and words in why, why
    _clean()


def test_logo_goes_behind_the_subject_and_mask_is_cached():
    real = _pretend_installed(-1)
    calls = []
    inner = sc._run_model
    sc._run_model = lambda img, model: calls.append(1) or inner(img, model)
    try:
        opts = {"uniform_logo_max_w": 1600, "uniform_logo_max_h": 400, "uniform_logo_offset_y": 0.4}
        front = render_uniform_logo(_art(), _logo(), opts).convert("RGB")
        behind = render_uniform_logo(_art(), _logo(), {**opts, "subject_behind_logo": True}).convert("RGB")
        again = render_uniform_logo(_art(), _logo(), {**opts, "subject_behind_logo": True}).convert("RGB")
    finally:
        sc._run_model = real
    W, H = front.size
    y, mid, side = int(H * 0.4), W // 2, int(W * 0.25)
    assert front.getpixel((mid, y))[1] > 180                                     # logo over the subject
    assert behind.getpixel((mid, y))[0] > 150 and behind.getpixel((mid, y))[1] < 90  # subject over the logo
    assert front.getpixel((side, y))[1] > 180 and behind.getpixel((side, y)) == front.getpixel((side, y))
    assert again.tobytes() == behind.tobytes() and len(calls) == 1                   # mask from the cache
    _clean()


def test_subject_never_hides_the_whole_logo():
    """v2.1.0-beta.6: a logo the subject would cover almost entirely stays in front."""
    real = _pretend_installed(-1)
    try:
        opts = {"uniform_logo_max_w": 360, "uniform_logo_max_h": 80, "uniform_logo_offset_y": 0.4}
        front = render_uniform_logo(_art(), _logo(), opts).convert("RGB")
        behind = render_uniform_logo(_art(), _logo(), {**opts, "subject_behind_logo": True}).convert("RGB")
    finally:
        sc._run_model = real
    assert behind.tobytes() == front.tobytes()
    _clean()


def test_subject_is_found_on_the_raw_art():
    """v2.1.0-beta.7: the model sees the raw background art, never the canvas
    with its look, grain, matte, fade or overlays, and the mask is placed like
    the art (zoom and shift included), so the cache keeps working with grain."""
    real = _pretend_installed(-1)
    seen = []
    inner = sc._run_model
    sc._run_model = lambda img, model: seen.append(img.convert("RGB").tobytes()) or inner(img, model)
    try:
        opts = {"uniform_logo_max_w": 1600, "uniform_logo_max_h": 400, "uniform_logo_offset_y": 0.4,
                "subject_behind_logo": True, "look_type": "halftone", "grain_amount": 0.2,
                "fade_height_ratio": 0.4, "vignette_strength": 0.5, "poster_shift_y": 0.1}
        a = render_uniform_logo(_art(), _logo(), opts).convert("RGB")
        render_uniform_logo(_art(), _logo(), opts)
    finally:
        sc._run_model = real
    assert len(seen) == 1 and seen[0] == _art().tobytes()
    assert len(list(sc.mask_cache_dir().glob("*.png"))) == 1
    W, H = a.size
    y = int(H * 0.4)
    assert a.getpixel((W // 2, y))[2] < 120 or a.getpixel((W // 2, y))[1] < 150   # subject (moved by the shift) over the logo
    _clean()


def test_mask_cache_is_trimmed():
    _clean()
    sc.mask_cache_dir().mkdir(parents=True)
    saved = sc.MASK_CACHE_MAX
    sc.MASK_CACHE_MAX = 3
    try:
        for i in range(6):
            Image.new("L", (4, 4)).save(sc.mask_cache_dir() / f"{i}.png")
        sc._trim_mask_cache()
        assert len(list(sc.mask_cache_dir().glob("*.png"))) == 3
    finally:
        sc.MASK_CACHE_MAX = saved
    _clean()


def test_log_lines_name_the_title():
    assert sc.title_of({"movie_title": "Dune", "movie_year": 2024}) == "Dune (2024)"
    assert sc.title_of({}) == "this poster"


def test_no_build_of_the_tested_version_falls_back():
    """v2.1.0-beta.9: a source run on Python 3.10 (Windows) has no onnxruntime
    1.32.0, so pip is asked again for the newest version that fits."""
    _clean()
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if len(calls) == 1:
            return subprocess.CompletedProcess(cmd, 1, "", "ERROR: Could not find a version that satisfies the "
                                               "requirement onnxruntime==1.32.0 (from versions: 1.23.2)\n"
                                               "ERROR: No matching distribution found for onnxruntime==1.32.0")
        target = Path(cmd[cmd.index("--target") + 1])
        (target / "onnxruntime").mkdir(parents=True, exist_ok=True)
        (target / "onnxruntime-1.23.2.dist-info").mkdir()
        return subprocess.CompletedProcess(cmd, 0, "Successfully installed", "")

    real = subprocess.run
    subprocess.run = run
    try:
        sc._install_runtime()
    finally:
        subprocess.run = real
    assert len(calls) == 2 and "onnxruntime==1.32.0" in calls[0]
    assert "onnxruntime>=1.19,<2" in calls[1] and not any("==" in a for a in calls[1][calls[1].index("--target") + 2:])
    assert (sc.runtime_dir() / "onnxruntime").is_dir()
    assert sc.installed_runtime_version() == "1.23.2"
    _clean()


def test_other_pip_failures_say_check_the_network():
    _clean()
    real = subprocess.run
    subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "ERROR: Connection timed out")
    try:
        try:
            sc._install_runtime()
            raise AssertionError("should fail")
        except RuntimeError as e:
            assert "can reach pypi.org" in str(e) and "Connection timed out" in str(e), e
    finally:
        subprocess.run = real


def test_gaps_inside_the_subject_are_filled():
    """v2.1.0-beta.10: a gap the model leaves inside the subject (a face inside
    beard and hat) becomes solid; background joined to the edge, and gaps
    bigger than MAX_HOLE, stay open."""
    from PIL import ImageDraw
    m = Image.new("L", (400, 600), 0)
    d = ImageDraw.Draw(m)
    d.rectangle((100, 100, 300, 500), fill=255)      # the subject
    d.ellipse((170, 170, 230, 230), fill=90)          # an unsure face inside it
    d.rectangle((100, 300, 160, 340), fill=0)         # a notch open to the outside
    big = Image.new("L", (400, 600), 0)
    ImageDraw.Draw(big).rectangle((20, 20, 380, 580), fill=255)
    ImageDraw.Draw(big).rectangle((60, 60, 340, 540), fill=0)   # a big hole (a ring), not a gap
    f = sc.fill_holes(m)
    assert f.getpixel((200, 200)) == 255
    assert f.getpixel((130, 320)) == 0 and f.getpixel((50, 50)) == 0
    assert sc.fill_holes(big).getpixel((200, 300)) == 0


def test_a_line_hidden_too_much_keeps_the_title_in_front():
    """v2.1.0-beta.10: the check is per line. A two-line title whose second
    line would be half hidden stays in front at the default (40%), and goes
    behind when the preset allows 60%."""
    from PIL import ImageDraw
    under = Image.new("RGB", (400, 400), (10, 10, 10))
    titled = under.copy()
    d = ImageDraw.Draw(titled)
    d.rectangle((50, 40, 350, 80), fill=(250, 250, 250))     # line 1: VIOLENT
    d.rectangle((50, 140, 350, 200), fill=(200, 20, 20))     # line 2: Night
    mask = Image.new("L", (400, 400), 0)
    ImageDraw.Draw(mask).rectangle((200, 120, 400, 400), fill=255)   # covers half of line 2 only
    for opts, front in (({"subject_behind_logo": True}, True),
                        ({"subject_behind_logo": True, "subject_max_hidden": 60}, False)):
        lay = sc.Layering(opts, "test")
        lay.tried, lay.mask = True, mask
        lay.take(under, True)
        out = lay.put_back(titled.copy())
        assert (out.getpixel((300, 170)) == (200, 20, 20)) is front, (opts, out.getpixel((300, 170)))
    assert sc._lines([1, 1, 0, 0, 1]) == [(0, 5)] and sc._lines([1] * 3 + [0] * 8 + [1] * 2) == [(0, 3), (11, 13)]
    assert sc.max_hidden({}) == 0.4 and sc.max_hidden({"subject_max_hidden": "abc"}) == 0.4


if __name__ == "__main__":
    _harness.run([test_not_installed_renders_as_usual, test_pip_failure_is_clear_and_leaves_nothing, test_no_build_of_the_tested_version_falls_back,
                  test_other_pip_failures_say_check_the_network,
                  test_checksum_mismatch_deletes_the_download, test_install_then_remove,
                  test_no_subject_and_all_subject_fall_back, test_logo_goes_behind_the_subject_and_mask_is_cached,
                  test_subject_never_hides_the_whole_logo, test_subject_is_found_on_the_raw_art,
                  test_mask_cache_is_trimmed, test_log_lines_name_the_title, test_gaps_inside_the_subject_are_filled,
                  test_a_line_hidden_too_much_keeps_the_title_in_front])
