"""Awards season (v2.1.1): which awards Simposter knows and what Wikidata gave."""
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter

from .. import awards_season

router = APIRouter()


@router.get("/awards-season")
def api_awards_season(refresh: bool = False):
    """Each award set (Oscars, Emmys...) with its Wikidata item, the years asked,
    and how many nominations the last fetch gave. refresh=true asks Wikidata
    again now: one query per award, all at once (each can take up to a minute)."""
    if refresh:
        ids = list(awards_season.award_sets(refresh=True))
        if ids:
            with ThreadPoolExecutor(max_workers=len(ids)) as pool:
                list(pool.map(lambda aid: awards_season.table(aid, refresh=True, wait=True), ids))
    return awards_season.status()
