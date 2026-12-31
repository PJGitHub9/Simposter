"""Submit to simposter-assets (v2.1.1-beta.18): a picture of the overlay and
the package to upload on GitHub. See backend/overlay_submit.py."""
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from .. import overlay_submit as sub
from ..config import logger

router = APIRouter()


@router.get("/overlay-configs/{config_id}/submission/preview")
async def api_submission_preview(config_id: str, rating_key: str = ""):
    """The overlay on the sample picture, or on one of your titles (rating_key, v2.1.5)."""
    try:
        data = await run_in_threadpool(sub.preview_jpeg, config_id, rating_key or None)
    except KeyError:
        raise HTTPException(404, "Overlay or title not found")
    except LookupError as e:
        raise HTTPException(404, f"No picture of that title to draw on ({e})")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/overlay-configs/submission/info")
def api_submission_info():
    return {"upload_url": sub.UPLOAD_URL, "guide_url": sub.GUIDE_URL, "groups": list(sub.GROUPS),
            "max_description": sub.MAX_DESCRIPTION, "max_notes": sub.MAX_NOTES}


@router.post("/overlay-configs/{config_id}/submission")
async def api_submission(config_id: str, req: dict = Body(...)):
    try:
        name, body, starter = await run_in_threadpool(sub.build_package, config_id, req or {})
    except KeyError:
        raise HTTPException(404, "Overlay not found")
    except ValueError as e:
        raise HTTPException(400, str(e))
    logger.info("[SUBMIT] Packaged '%s' for simposter-assets (%d bytes)", starter.get("name"), len(body))
    return Response(body, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})
