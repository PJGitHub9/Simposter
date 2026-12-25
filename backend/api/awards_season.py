"""Awards season (v2.1.1): which awards Simposter knows and what Wikidata gave."""
from fastapi import APIRouter

from .. import awards_season

router = APIRouter()


@router.get("/awards-season")
def api_awards_season(refresh: bool = False):
    """Each award set (Oscars, Emmys...) with its Wikidata item, the years asked,
    and how many nominations the last fetch gave. refresh=true asks Wikidata
    again now (one query per award)."""
    if refresh:
        for aid in awards_season.award_sets(refresh=True):
            awards_season.table(aid, refresh=True)
    return awards_season.status()
