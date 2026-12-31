"""v2.3.0-beta.15: originals move out of config/cache, finished posters can live
in a mapped folder, and previews can show Silo's rounded corners."""
import os
import shutil
from pathlib import Path
from unittest import mock

import _harness
from backend import config, kept_files as kf
from backend.config import settings

ROOT = Path(settings.CONFIG_DIR)
SHARE = Path(_harness.TMP) / "share"
SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
JPG = b"\xff\xd8\xff" + b"p" * 500


def fresh(mapped=True):
    """No finished posters anywhere, and a share that is mapped or not."""
    for sub in kf.FINISHED:
        shutil.rmtree(ROOT / "cache" / sub, ignore_errors=True)
    shutil.rmtree(SHARE, ignore_errors=True)
    config._WRITTEN.clear()
    if mapped:
        SHARE.mkdir()
        os.environ["POSTERS_DIR"] = str(SHARE)
    else:
        os.environ.pop("POSTERS_DIR", None)
    kf.posters_folder(fresh=True)


def raw():
    return mock.patch.object(config, "_shrunk_render", side_effect=lambda b: b)


def test_without_a_folder_nothing_changes():
    fresh(mapped=False)
    with raw(), mock.patch.object(kf, "OLD_DIR", "/nonexistent-posters"):
        kf.posters_folder(fresh=True)
        config.save_render_cache("1", JPG)
        config.save_render_cache_by_tmdb("movie", 7, JPG, info={"a": 1})
        assert (ROOT / "cache/poster_renders/1.jpg").read_bytes() == JPG
        assert config.load_render_cache("1") == JPG
        assert config.load_render_cache_info_by_tmdb("movie", 7) == {"a": 1}
        assert kf.move_finished() == 0 and kf.waiting() == 0


def test_posters_go_to_the_mapped_folder():
    fresh()
    with raw():
        config.save_render_cache("1", JPG)
        config.save_render_cache_by_tmdb("movie", 7, JPG, info={"a": 1})
    a, b = SHARE / "poster_renders/1.jpg", SHARE / "poster_renders_by_tmdb/movie_7.jpg"
    assert a.read_bytes() == JPG and a.stat().st_ino == b.stat().st_ino   # one file, two names
    assert not (ROOT / "cache/poster_renders/1.jpg").exists()
    assert config.load_render_cache("1") == JPG
    assert config.load_render_cache_info_by_tmdb("movie", 7) == {"a": 1}
    from backend.api.plexsend import api_render_cache_cached_keys
    assert api_render_cache_cached_keys()["cached_keys"] == ["1"]
    # A new poster without details never keeps the old one's.
    with raw():
        config.save_render_cache_by_tmdb("movie", 7, JPG + b"2")
    assert config.load_render_cache_info_by_tmdb("movie", 7) is None


def test_existing_posters_move_once_a_folder_is_mapped():
    fresh(mapped=False)
    with raw(), mock.patch.object(kf, "OLD_DIR", "/nonexistent-posters"):
        kf.posters_folder(fresh=True)
        config.save_render_cache("1", JPG)
        config.save_render_cache_by_tmdb("tv-show", 9, JPG, 2, info={"b": 2})
    SHARE.mkdir()
    os.environ["POSTERS_DIR"] = str(SHARE)
    kf.posters_folder(fresh=True)
    assert config.load_render_cache("1") == JPG   # readable before the move too
    assert kf.waiting() == 2
    assert kf.move_finished() == 3 and kf.waiting() == 0
    a, b = SHARE / "poster_renders/1.jpg", SHARE / "poster_renders_by_tmdb/tv-show_9_s2.jpg"
    assert a.read_bytes() == JPG and a.stat().st_ino == b.stat().st_ino
    assert config.load_render_cache_info_by_tmdb("tv-show", 9, 2) == {"b": 2}
    assert not list(SHARE.rglob("*.tmp")) and not list((ROOT / "cache/poster_renders").iterdir())


def test_a_share_that_is_gone_never_stops_or_undoes_a_send():
    fresh()
    new = JPG + b"new"
    with raw():
        config.save_render_cache("1", JPG)
        real = config._write_render_file
        def broken(p, data):
            if str(p).startswith(str(SHARE)):
                raise OSError(5, "Input/output error")
            return real(p, data)
        with mock.patch.object(config, "_write_render_file", side_effect=broken):
            config.save_render_cache("1", new)
    assert not kf.posters_folder()["ok"] and "error" in kf.posters_folder()["error"]
    assert config.load_render_cache("1") == new          # the newer one is read
    assert (SHARE / "poster_renders/1.jpg").read_bytes() == JPG
    assert kf.move_finished() == 1                       # back: the newer one replaces the old
    assert (SHARE / "poster_renders/1.jpg").read_bytes() == new and config.load_render_cache("1") == new


def test_a_bad_copy_keeps_the_original():
    fresh()
    d = ROOT / "cache/poster_renders"
    d.mkdir(parents=True, exist_ok=True)
    (d / "1.jpg").write_bytes(JPG)
    with mock.patch.object(kf.shutil, "copyfile", side_effect=lambda a, b: Path(b).write_bytes(b"half")):
        assert kf.move_finished() == 0
    assert (d / "1.jpg").read_bytes() == JPG and not (SHARE / "poster_renders/1.jpg").exists()


def test_a_missing_folder_says_so():
    fresh()
    shutil.rmtree(SHARE)
    out = kf.posters_folder(fresh=True)
    assert out["path"] == str(SHARE) and not out["ok"] and out["error"]
    with raw():
        config.save_render_cache("1", JPG)
    assert not SHARE.exists() and config.load_render_cache("1") == JPG


def test_an_offline_share_never_draws_over_a_saved_poster():
    """'Items that already have a poster: resend', share offline: the poster on
    the server may be tuned by hand, so nothing is sent."""
    from backend import resend_policy as rp
    fresh()
    with mock.patch.object(rp, "resend_check", return_value=(True, "")):
        assert rp.saved_out_of_reach("1", "uniformlogo", "a") == ""        # the share works
        shutil.rmtree(SHARE)
        assert "offline" in rp.saved_out_of_reach("1", "uniformlogo", "a")
    with mock.patch.object(rp, "resend_check", return_value=(False, "uses overlays")):
        assert rp.saved_out_of_reach("1", "uniformlogo", "a") == ""        # it's drawn fresh anyway

    from backend.api import webhooks, batch
    ui = {"automation": {"existingContentMode": "resend"}}
    drawn = []
    with mock.patch.object(rp, "resend_check", return_value=(True, "")), \
            mock.patch.object(webhooks.db, "get_ui_settings", return_value=ui), \
            mock.patch.object(webhooks, "load_presets", return_value={"uniformlogo": {"presets": [{"id": "a", "options": {}}]}}), \
            mock.patch.object(batch, "_process_single_movie", side_effect=lambda *a, **k: drawn.append(1) or {"status": "ok"}):
        run = lambda: webhooks._process_webhook_poster_generation("1", "uniformlogo", "a", True, [], "1", mode_checked=True)
        run()
        assert not drawn
        SHARE.mkdir()          # the share is back and has no saved poster: drawn as always
        run()
        assert drawn


def _mounted(*points):
    f = Path(_harness.TMP) / "mountinfo"
    f.write_text("".join(f"36 35 0:31 / {str(p).replace(' ', chr(92) + '040')} rw - ext4 /dev/x rw\n" for p in points), encoding="utf-8")
    return mock.patch.object(kf, "MOUNTS", str(f))


def test_a_share_mapped_to_config_posters_is_used():
    fresh(mapped=False)
    here = ROOT / "posters"
    here.mkdir(exist_ok=True)
    try:
        with _mounted("/config"), raw():
            assert kf.posters_folder(fresh=True)["path"] is None   # a plain folder: a share would hide what's in it
            config.save_render_cache("1", JPG)
            assert (ROOT / "cache/poster_renders/1.jpg").exists()
        with _mounted(here, kf.OLD_DIR):
            assert kf.posters_folder(fresh=True) == {"path": str(here), "ok": True, "error": ""}
            assert kf.move_finished() == 1 and (here / "poster_renders/1.jpg").read_bytes() == JPG
            from backend.api import system
            rows = [f["folder"] for f in system.api_system_storage(refresh=True)["folders"]]
            assert "posters:poster_renders" in rows and "posters" not in rows   # once, and not in the total
    finally:
        shutil.rmtree(here)
        kf.posters_folder(fresh=True)


def test_the_beta15_folder_still_works_only_when_mapped():
    fresh(mapped=False)
    old = Path(_harness.TMP) / "old posters"
    old.mkdir(exist_ok=True)
    with mock.patch.object(kf, "OLD_DIR", str(old)):
        with _mounted("/config"):
            assert kf._mapped() is None
        with _mounted("/config", old):
            assert kf._mapped() == old


def test_container_start_leaves_the_share_alone():
    sh = (Path(__file__).resolve().parent.parent / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert "find /config /app -path /config/posters -prune -o" in sh


def _forget():
    kf._placed.clear()
    for old, new in kf.ORIGINALS.items():
        p = ROOT / "cache" / old
        p.unlink() if p.is_symlink() else shutil.rmtree(p, ignore_errors=True)
        shutil.rmtree(ROOT / "originals" / new, ignore_errors=True)


def test_originals_move_and_the_old_place_still_works():
    _forget()
    for old in kf.ORIGINALS:
        (ROOT / "cache" / old / "_shared").mkdir(parents=True)
        (ROOT / "cache" / old / "a.jpg").write_bytes(JPG)
        os.link(ROOT / "cache" / old / "a.jpg", ROOT / "cache" / old / "_shared" / "x.jpg")
    from backend import overlay_only, title_card_overlays, thumb_overlays, poster_drift, custom_posters
    for d, new in ((overlay_only._clean_dir(), "posters"), (title_card_overlays._clean_dir(), "title_cards"),
                   (thumb_overlays._clean_dir(), "thumb_art"), (poster_drift._sent_dir(), "sent_art"),
                   (custom_posters._image_dir(), "imported_posters")):
        assert d == ROOT / "originals" / new
        assert (d / "a.jpg").read_bytes() == JPG and (d / "a.jpg").stat().st_nlink == 2
    for old in kf.ORIGINALS:   # an older Simposter, or a restore from the trash
        assert (ROOT / "cache" / old).is_symlink() and (ROOT / "cache" / old / "a.jpg").read_bytes() == JPG
    # Deleting the whole cache folder keeps the originals.
    shutil.rmtree(ROOT / "cache")
    (ROOT / "cache").mkdir()
    assert (overlay_only._clean_dir() / "a.jpg").exists()


def test_originals_stay_where_they_are_when_they_cannot_move():
    _forget()
    d = ROOT / "cache" / "clean_base"
    d.mkdir(parents=True)
    (d / "a.jpg").write_bytes(JPG)
    with mock.patch.object(kf.os, "rename", side_effect=OSError(18, "Invalid cross-device link")):
        assert kf.originals_dir("clean_base") == d
    assert (d / "a.jpg").read_bytes() == JPG


def test_an_older_version_in_between_loses_nothing():
    _forget()
    new = ROOT / "originals" / "posters"
    new.mkdir(parents=True)
    old = ROOT / "cache" / "clean_base"
    old.mkdir(parents=True)
    for d, names in ((new, "ab"), (old, "bc")):
        for n in names:
            (d / f"{n}.jpg").write_bytes(d.name.encode())
    os.utime(new / "b.jpg", (1, 1))
    got = {f.name: f.read_bytes() for f in kf.originals_dir("clean_base").iterdir()}
    assert got == {"a.jpg": b"posters", "b.jpg": b"clean_base", "c.jpg": b"clean_base"}, got


def test_storage_tells_the_kinds_apart():
    fresh()
    with raw():
        config.save_render_cache("1", JPG)
    _forget()
    (kf.originals_dir("clean_base") / "a.jpg").write_bytes(JPG)
    from backend.api import system
    out = system.api_system_storage(refresh=True)
    rows = {f["folder"]: f for f in out["folders"]}
    assert rows["posters:poster_renders"]["bytes"] == len(JPG) and rows["originals/posters"]["files"] == 1
    assert "cache/clean_base" not in rows
    assert out["total_bytes"] == sum(f["bytes"] for f in out["folders"] if not f.get("elsewhere"))
    page = (SRC / "views/system/SystemStorageView.vue").read_text(encoding="utf-8")
    assert "|| ['keep', f.folder]" in page   # an unknown folder is never called safe to delete
    for name in kf.ORIGINALS.values():
        assert f"'originals/{name}': ['keep'" in page, name


def test_silo_corners_are_only_in_the_preview():
    css = (SRC / "assets/main.css").read_text(encoding="utf-8")
    assert "border-radius: 8.65% / 5.77%" in css and "border-radius: 13.33% / 8.89%" in css
    assert 'v-if="hasSilo"' in (SRC / "components/ui/SiloCorners.vue").read_text(encoding="utf-8")
    for f in ("components/editor/EditorPane", "components/editor/TvShowEditorPane", "views/BatchEditView", "views/TvBatchEditView",
              "views/TemplateManagerView", "components/title/TitlePoster", "views/OverlayConfigManagerView"):
        s = (SRC / f"{f}.vue").read_text(encoding="utf-8")
        assert "<SiloCorners />" in s and "silo-cut" in s, f


if __name__ == "__main__":
    _harness.run([v for k, v in list(globals().items()) if k.startswith("test_")])
