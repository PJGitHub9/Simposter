"""Settings > General and security > Title behind the subject (v2.1.0-beta.4): install,
check and remove the opt-in cut-out add-on (backend/subject_cutout.py)."""
from fastapi import APIRouter, HTTPException

from .. import subject_cutout as sc

router = APIRouter()


@router.get("/subject-cutout")
def api_cutout_status():
    """Installed or not, the model, folder size, and any install under way."""
    return sc.status()


@router.post("/subject-cutout/install")
def api_cutout_install(payload: dict | None = None):
    """Install the runtime and download the model in the background; poll
    GET /subject-cutout for progress. Installing another model swaps it."""
    model = str((payload or {}).get("model") or sc.DEFAULT_MODEL)
    try:
        return sc.start_install(model)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@router.post("/subject-cutout/remove")
def api_cutout_remove():
    """Turn it off: delete the runtime, the model and cached masks."""
    try:
        return sc.remove()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
