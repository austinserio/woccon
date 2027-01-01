"""Public settings the panel reads at startup. Nothing secret belongs here."""
import re

from fastapi import APIRouter

from panel_api.config import get_settings

router = APIRouter(prefix="/site-config", tags=["site-config"])

_GA_ID = re.compile(r"G-[A-Z0-9]{4,20}")


@router.get("")
def site_config() -> dict:
    ga_id = get_settings().ga_measurement_id.strip().upper()
    return {"ga_measurement_id": ga_id if _GA_ID.fullmatch(ga_id) else None}
