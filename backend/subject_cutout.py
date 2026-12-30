"""Title behind the subject (v2.1.0-beta.4): an opt-in add-on that finds the
main subject of a poster (a person, a car) and puts it back in front of the
logo and text, so the title sits behind it.

The Docker image doesn't carry it. When the user turns it on in Settings >
Advanced, install() puts the ONNX runtime (pip, into the config folder) and
one model file (downloaded, checked against its SHA-256) under
CONFIG_DIR/addons/cutout, so it survives container updates. remove() deletes
that folder again.

Models (both from the rembg project's releases, run on the CPU):
  isnet  isnet-general-use.onnx  ~179 MB  1024 px input, best edges (default)
  u2netp u2netp.onnx             ~4.6 MB  320 px input, fast, rougher edges

Masks are cached in CONFIG_DIR/cache/masks, keyed by the poster art, so a
re-render of the same art doesn't run the model again.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from PIL import Image, ImageFilter

from .config import logger, settings

RUNTIME_PACKAGES = ["onnxruntime==1.32.0", "flatbuffers==26.12.11", "protobuf==7.37.1", "packaging==26.4"]
RUNTIME_VERSION = "1.32.0"
# v2.1.0-beta.9: when the tested versions have no build for this Python or
# platform (onnxruntime 1.24 and newer need Python 3.11+; a source run on
# Python 3.10 tops out at 1.23.2), pip picks the newest build that fits from
# this range instead. 1.19 is the oldest that works with numpy 2.
RUNTIME_FALLBACK = ["onnxruntime>=1.19,<2", "flatbuffers", "protobuf", "packaging"]
_NO_BUILD = ("No matching distribution", "Could not find a version")

_RELEASES = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
MODELS: Dict[str, Dict[str, Any]] = {
    "isnet": {
        "file": "isnet-general-use.onnx", "url": _RELEASES + "isnet-general-use.onnx",
        "size": 178_648_008, "sha256": "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
        "input": 1024, "mean": (0.5, 0.5, 0.5), "std": (1.0, 1.0, 1.0),
        "label": "Best edges (IS-Net, 179 MB, about 1 to 3 s a poster)",
    },
    "u2netp": {
        "file": "u2netp.onnx", "url": _RELEASES + "u2netp.onnx",
        "size": 4_574_861, "sha256": "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8",
        "input": 320, "mean": (0.485, 0.456, 0.406), "std": (0.229, 0.224, 0.225),
        "label": "Fast (U2-Net small, 4.6 MB, under a second, rougher edges)",
    },
}
DEFAULT_MODEL = "isnet"

# A mask covering less than this share of the poster is "no subject found";
# more than MAX is "everything is the subject" (a flat graphic poster).
MIN_COVER = 0.01
MAX_COVER = 0.85

_lock = threading.Lock()
_progress: Dict[str, Any] = {"state": "idle", "step": "", "percent": 0, "message": "", "error": ""}
_session = None
_session_model: Optional[str] = None


# --------------------------------------------------------------------------
# Where things live
# --------------------------------------------------------------------------

def addon_dir() -> Path:
    return Path(settings.CONFIG_DIR) / "addons" / "cutout"


def _python_tag() -> str:
    """The runtime is built for one Python and CPU; a new image with another
    Python needs a reinstall, so the folder is named for them."""
    return f"py{sys.version_info.major}{sys.version_info.minor}-{platform.machine().lower() or 'cpu'}"


def runtime_dir() -> Path:
    return addon_dir() / "python" / _python_tag()


def model_path(model: str) -> Path:
    return addon_dir() / "models" / MODELS[model]["file"]


def mask_cache_dir() -> Path:
    return Path(settings.CONFIG_DIR) / "cache" / "masks"


def _state_file() -> Path:
    return addon_dir() / "state.json"


def _read_state() -> Dict[str, Any]:
    try:
        return json.loads(_state_file().read_text())
    except Exception:
        return {}


def _write_state(data: Dict[str, Any]) -> None:
    addon_dir().mkdir(parents=True, exist_ok=True)
    tmp = _state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, _state_file())


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------

def status() -> Dict[str, Any]:
    """What Settings shows: installed or not, which model, and any install
    under way (state idle | installing | error)."""
    st = _read_state()
    model = st.get("model") if st.get("model") in MODELS else None
    runtime_ok = (runtime_dir() / "onnxruntime").is_dir()
    model_ok = bool(model) and model_path(model).is_file()
    installed = bool(st.get("installed")) and runtime_ok and model_ok
    note = ""
    if st.get("installed") and not installed:
        note = ("The add-on was installed for another Python or CPU (a new Simposter image), or its files are "
                "missing. Install it again to use it.")
    with _lock:
        prog = dict(_progress)
    return {
        "installed": installed,
        "model": model,
        "runtime_version": st.get("runtime_version") if installed else None,
        "installed_at": st.get("installed_at") if installed else None,
        "size_bytes": _folder_size(addon_dir()) if addon_dir().exists() else 0,
        "note": note,
        "progress": prog,
        "models": {k: {"label": v["label"], "size": v["size"]} for k, v in MODELS.items()},
    }


def is_ready() -> bool:
    return status()["installed"]


def _folder_size(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def _set_progress(**kw) -> None:
    with _lock:
        _progress.update(kw)


# --------------------------------------------------------------------------
# Install / remove
# --------------------------------------------------------------------------

def start_install(model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    """Start the install in the background; Settings polls status()."""
    if model not in MODELS:
        raise ValueError(f"Unknown model '{model}'")
    with _lock:
        if _progress.get("state") == "installing":
            raise RuntimeError("An install is already running")
        _progress.update(state="installing", step="Starting", percent=0, message="", error="")
    threading.Thread(target=_install, args=(model,), name="cutout-install", daemon=True).start()
    return status()


def _install(model: str) -> None:
    global _session, _session_model
    try:
        _install_runtime()
        _download_model(model)
        _set_progress(step="Checking it works", percent=97)
        _session, _session_model = None, None
        _load_session(model)
        old = _read_state().get("model")
        if old and old != model and old in MODELS:
            model_path(old).unlink(missing_ok=True)  # one model at a time
        _write_state({"installed": True, "model": model, "runtime_version": installed_runtime_version(),
                      "python": _python_tag(), "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        _set_progress(state="idle", step="Installed", percent=100,
                      message=f"Installed: {MODELS[model]['file']} with ONNX Runtime {installed_runtime_version()}.")
        logger.info("[CUTOUT] Installed %s with onnxruntime %s in %s", MODELS[model]["file"],
                    installed_runtime_version(), addon_dir())
    except Exception as e:  # noqa: BLE001 - shown to the user as is
        logger.warning("[CUTOUT] Install failed: %s", e)
        _set_progress(state="error", error=str(e) or e.__class__.__name__, message="")


def installed_runtime_version() -> str:
    """The onnxruntime version in the runtime folder (from its dist-info)."""
    for d in sorted(runtime_dir().glob("onnxruntime-*.dist-info")):
        return d.name[len("onnxruntime-"):-len(".dist-info")]
    return RUNTIME_VERSION


def _where() -> str:
    """Where Simposter runs, for error messages: Docker or this computer."""
    return "the container" if Path("/.dockerenv").exists() else "this computer"


def _pip(tmp: Path, packages: list) -> "subprocess.CompletedProcess":
    cmd = [sys.executable, "-m", "pip", "install", "--no-deps", "--no-input", "--disable-pip-version-check",
           "--no-cache-dir", "--only-binary=:all:", "--target", str(tmp), *packages]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"Installing ONNX Runtime took more than 15 minutes and was stopped. Check that "
                           f"{_where()} can reach pypi.org, then try again.")
    except FileNotFoundError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"pip isn't available for the Python that runs Simposter ({sys.executable}), "
                           "so ONNX Runtime can't be installed.")


def _install_runtime() -> None:
    target = runtime_dir()
    if (target / "onnxruntime").is_dir():
        _set_progress(step="ONNX Runtime already installed", percent=40)
        return
    _set_progress(step="Installing ONNX Runtime (about 80 MB)", percent=5)
    tmp = target.with_name(target.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    proc = _pip(tmp, RUNTIME_PACKAGES)
    out = proc.stderr or proc.stdout or ""
    if proc.returncode != 0 and any(t in out for t in _NO_BUILD):
        # No build of the tested version for this Python/platform: the newest that fits.
        logger.info("[CUTOUT] onnxruntime %s has no build for Python %s on %s; trying the newest that fits",
                    RUNTIME_VERSION, platform.python_version(), platform.machine())
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        proc = _pip(tmp, RUNTIME_FALLBACK)
        out = proc.stderr or proc.stdout or ""
    if proc.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        tail = "\n".join(out.strip().splitlines()[-4:])
        if any(t in out for t in _NO_BUILD):
            raise RuntimeError(
                f"ONNX Runtime has no build for Python {platform.python_version()} on {platform.machine() or 'this CPU'} "
                f"({platform.system()}). Run Simposter with Python 3.11 or newer (the Docker image uses 3.12). "
                f"pip said: {tail}")
        raise RuntimeError(f"Installing ONNX Runtime failed (pip exit code {proc.returncode}). Check that "
                           f"{_where()} can reach pypi.org. pip said: {tail}")
    shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, target)
    _set_progress(step="ONNX Runtime installed", percent=40)


def _download_model(model: str) -> None:
    info = MODELS[model]
    dest = model_path(model)
    if dest.is_file() and dest.stat().st_size == info["size"] and _sha256(dest) == info["sha256"]:
        _set_progress(step="Model already downloaded", percent=95)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".partial")
    h = hashlib.sha256()
    done = 0
    mb = info["size"] / 1e6
    _set_progress(step=f"Downloading the model (0 of {mb:.0f} MB)", percent=40)
    try:
        req = urllib.request.Request(info["url"], headers={"User-Agent": "Simposter"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as out:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                done += len(chunk)
                _set_progress(step=f"Downloading the model ({done / 1e6:.0f} of {mb:.0f} MB)",
                              percent=40 + int(55 * min(1.0, done / info["size"])))
    except Exception as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Downloading the model failed: {e}. Check that {_where()} can reach github.com, "
                           f"then try again.") from e
    if done != info["size"] or h.hexdigest() != info["sha256"]:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"The downloaded model doesn't match the expected file ({done} bytes, checksum "
                           f"{h.hexdigest()[:12]}…), so it was deleted. Try again later.")
    os.replace(part, dest)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def remove() -> Dict[str, Any]:
    """Turn the add-on off: delete the runtime, the model and the mask cache."""
    global _session, _session_model
    with _lock:
        if _progress.get("state") == "installing":
            raise RuntimeError("An install is running; wait for it to finish first")
    _session, _session_model = None, None
    rd = str(addon_dir() / "python")
    sys.path[:] = [p for p in sys.path if not p.startswith(rd)]
    shutil.rmtree(addon_dir(), ignore_errors=True)
    shutil.rmtree(mask_cache_dir(), ignore_errors=True)
    _set_progress(state="idle", step="", percent=0, message="Removed.", error="")
    logger.info("[CUTOUT] Add-on removed from %s", addon_dir())
    return status()


# --------------------------------------------------------------------------
# Running the model
# --------------------------------------------------------------------------

def _load_session(model: str):
    """The ONNX session for `model`, loaded once. The runtime is imported from
    the config folder (appended to sys.path, so it never shadows the image's
    own packages)."""
    global _session, _session_model
    if _session is not None and _session_model == model:
        return _session
    rd = str(runtime_dir())
    if rd not in sys.path:
        sys.path.append(rd)
    import onnxruntime as ort  # noqa: WPS433 - installed at run time
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
    opts.log_severity_level = 3
    _session = ort.InferenceSession(str(model_path(model)), opts, providers=["CPUExecutionProvider"])
    _session_model = model
    return _session


def _run_model(img: Image.Image, model: str) -> Image.Image:
    """The model's soft mask (L, white = subject) for img, at img's size."""
    import numpy as np
    info = MODELS[model]
    size = info["input"]
    sess = _load_session(model)
    x = np.asarray(img.convert("RGB").resize((size, size), Image.BILINEAR), np.float32) / 255.0
    x = x / max(float(x.max()), 1e-6)
    x = (x - np.array(info["mean"], np.float32)) / np.array(info["std"], np.float32)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    m = out[0, 0] if out.ndim == 4 else out[0]
    lo, hi = float(m.min()), float(m.max())
    m = (m - lo) / (hi - lo + 1e-6)
    mask = Image.fromarray((m * 255).clip(0, 255).astype("uint8"), "L")
    return mask.resize(img.size, Image.BILINEAR)


MASK_CACHE_MAX = 400  # newest masks kept (each about 0.1 to 0.4 MB)


def _trim_mask_cache() -> None:
    files = sorted(mask_cache_dir().glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[MASK_CACHE_MAX:]:
        old.unlink(missing_ok=True)


def _cache_key(img: Image.Image, model: str) -> str:
    thumb = img.convert("RGB").resize((96, 144), Image.BILINEAR)
    h = hashlib.sha1(thumb.tobytes())
    h.update(f"{img.size}{model}".encode())
    return h.hexdigest()


def subject_mask(img: Image.Image) -> Tuple[Optional[Image.Image], str]:
    """(mask, "") for the poster art img, or (None, why) when there is no
    usable subject or the add-on isn't installed. Never raises."""
    st = status()
    if not st["installed"]:
        return None, st["note"] or "the subject cut-out add-on isn't installed (Settings > General and security)"
    model = st["model"]
    key = _cache_key(img, model)
    cached = mask_cache_dir() / f"{key}.png"
    mask = None
    if cached.is_file():
        try:
            mask = Image.open(cached).convert("L")
            if mask.size != img.size:
                mask = mask.resize(img.size, Image.BILINEAR)
        except Exception:
            mask = None
    if mask is None:
        try:
            t = time.time()
            mask = _run_model(img, model)
            logger.info("[CUTOUT] Found the subject with %s in %.1fs", model, time.time() - t)
        except Exception as e:  # noqa: BLE001
            return None, f"the cut-out model failed: {e}"
        try:
            mask_cache_dir().mkdir(parents=True, exist_ok=True)
            mask.save(cached)
            _trim_mask_cache()
        except Exception:
            pass
    hist = mask.histogram()
    cover = sum(hist[128:]) / max(1, img.size[0] * img.size[1])
    if cover < MIN_COVER:
        return None, f"no clear subject in this art (it covers {cover:.1%} of the poster)"
    if cover > MAX_COVER:
        return None, f"the whole art looks like the subject ({cover:.0%} of the poster)"
    # Firm up the soft edge a little: model output fades over many pixels.
    firm = mask.point(lambda v: 0 if v < 64 else 255 if v > 192 else int((v - 64) * 2))
    # v2.1.0-beta.10: gaps the model left inside the subject (a face it was
    # unsure of, surrounded by beard and hat) become solid, so the title can't
    # show through them.
    try:
        from PIL import ImageChops
        firm = ImageChops.lighter(firm, fill_holes(mask))
    except Exception as e:  # noqa: BLE001 - the plain mask still works
        logger.debug("[CUTOUT] Couldn't fill gaps in the mask: %s", e)
    return firm.filter(ImageFilter.GaussianBlur(1.2)), ""


# Gaps inside the subject up to this share of the art are filled (v2.1.0-beta.10).
MAX_HOLE = 0.02


def fill_holes(mask: Image.Image, max_hole: float = MAX_HOLE, work_w: int = 256) -> Image.Image:
    """White where mask has a gap fully inside the subject (not reachable from
    the art's edge through background) that is smaller than max_hole of the
    art; black elsewhere. Found on a small copy, then scaled back up."""
    import numpy as np
    from PIL import ImageDraw
    w, h = mask.size
    sw = min(work_w, w)
    sh = max(1, round(h * sw / w))
    small = mask.resize((sw, sh), Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    pad = Image.new("L", (sw + 2, sh + 2), 0)
    pad.paste(small, (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128)            # background joined to the edge
    a = np.array(pad)[1:-1, 1:-1]
    fill = np.zeros(a.shape, np.uint8)
    # .copy(): an image made with fromarray shares numpy's memory and is
    # read-only, so floodfill on it would change nothing.
    work = Image.fromarray(np.where(a == 0, 0, 255).astype(np.uint8)).copy()
    limit = max_hole * sw * sh
    for y, x in zip(*np.nonzero(a == 0)):             # each enclosed gap once
        if work.getpixel((int(x), int(y))) != 0:
            continue
        ImageDraw.floodfill(work, (int(x), int(y)), 100)
        arr = np.array(work)
        gap = arr == 100
        if gap.sum() <= limit:
            fill[gap] = 255
        work = Image.fromarray(np.where(gap, 255, arr).astype(np.uint8)).copy()
    return Image.fromarray(fill).resize((w, h), Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)


def wanted(options: Dict[str, Any]) -> Tuple[bool, bool]:
    """(logo behind the subject, text behind the subject) from render options."""
    return bool(options.get("subject_behind_logo")), bool(options.get("subject_behind_text"))


def title_of(options: Dict[str, Any]) -> str:
    """The title a render is for, for log lines."""
    title = str(options.get("movie_title") or options.get("title") or "").strip()
    year = str(options.get("movie_year") or "").strip()
    return f"{title} ({year})" if title and year else (title or "this poster")


# v2.1.0-beta.10: when the subject would hide more than this share of any
# line of the logo or text, the whole logo or text is drawn in front instead
# (preset option subject_max_hidden, in percent). beta.6 to 9 judged the
# whole logo at once with 65%, so a two-line logo could lose most of a line.
MAX_HIDDEN_DEFAULT = 40
LINE_GAP = 6  # empty rows (px) that separate two lines


def max_hidden(options: Dict[str, Any]) -> float:
    try:
        v = float(options.get("subject_max_hidden", MAX_HIDDEN_DEFAULT))
    except (TypeError, ValueError):
        v = MAX_HIDDEN_DEFAULT
    return min(100.0, max(0.0, v)) / 100.0


def _lines(rows) -> list:
    """(start, end) row bands that hold drawn pixels, split at LINE_GAP empty rows."""
    bands, start, empty = [], None, 0
    for y, has in enumerate(rows):
        if has:
            if start is None:
                start = y
            empty = 0
        elif start is not None:
            empty += 1
            if empty >= LINE_GAP:
                bands.append((start, y - empty + 1))
                start, empty = None, 0
    if start is not None:
        bands.append((start, len(rows) - empty))
    return bands


class Layering:
    """Puts the subject back in front of whatever is drawn between take() and
    put_back(). One per render; the mask is found on the first take().

    v2.1.0-beta.7: with raw (the background art as downloaded) and place (puts
    an image of raw's size on the canvas the way the art is placed), the
    subject is found on the raw art, before any look, grain, matte, fade,
    vignette or overlay, and its mask is then placed like the art. Without
    them it is found on the canvas itself."""

    def __init__(self, options: Dict[str, Any], what: str = "this poster",
                 raw: Optional[Image.Image] = None,
                 place: Optional[Callable[[Image.Image], Image.Image]] = None):
        self.logo, self.text = wanted(options)
        self.max_hidden = max_hidden(options)
        self.what = what
        self.raw = raw
        self.place = place
        self.mask: Optional[Image.Image] = None
        self.tried = False
        self._under: Optional[Image.Image] = None
        self._part = ""

    def active(self) -> bool:
        return self.logo or self.text

    def take(self, canvas: Image.Image, on: bool, part: str = "logo") -> None:
        """Remember the canvas before the logo or text goes on."""
        self._under = None
        if not on:
            return
        if not self.tried:
            self.tried = True
            if self.raw is not None and self.place is not None:
                mask, why = subject_mask(self.raw.convert("RGB"))
                if mask is not None:
                    try:
                        mask = self.place(mask).convert("L")
                        if mask.size != canvas.size:
                            mask = None
                            why = "the art couldn't be lined up with the poster"
                    except Exception as e:  # noqa: BLE001
                        mask, why = None, f"the art couldn't be lined up with the poster: {e}"
                self.mask = mask
            else:
                self.mask, why = subject_mask(canvas)
            if self.mask is None:
                logger.info("[CUTOUT] Drawing the title in front as usual for %s: %s", self.what, why)
        if self.mask is not None:
            self._under = canvas.copy()
            self._part = part

    def put_back(self, canvas: Image.Image) -> Image.Image:
        if self._under is None or self.mask is None or self._under.size != canvas.size:
            return canvas
        under = self._under if self._under.mode == canvas.mode else self._under.convert(canvas.mode)
        self._under = None
        # What the logo or text drew, and how much of each of its lines the
        # subject would cover.
        import numpy as np
        from PIL import ImageChops
        drawn = np.asarray(ImageChops.difference(under.convert("RGB"), canvas.convert("RGB")).convert("L")) > 24
        if drawn.any():
            hard = np.asarray(self.mask) > 127
            for top, bottom in _lines(drawn.any(axis=1)):
                ink = drawn[top:bottom]
                n = int(ink.sum())
                share = float((ink & hard[top:bottom]).sum()) / n if n else 0.0
                if n and share > self.max_hidden:
                    logger.info("[CUTOUT] Keeping the %s in front for %s: the subject would cover %.0f%% of one of "
                                "its lines (more than %.0f%%)", self._part, self.what, 100 * share,
                                100 * self.max_hidden)
                    return canvas
        return Image.composite(under, canvas, self.mask)
