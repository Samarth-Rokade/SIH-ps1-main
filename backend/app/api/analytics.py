from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.services import analytics_service
from app.utils.response import success

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/ministries")
def ministries(db: Session = Depends(get_db)):
    return success([m.model_dump(mode="json") for m in analytics_service.get_ministries(db)])


@router.get("/sectors")
def sectors(db: Session = Depends(get_db)):
    return success([s.model_dump(mode="json") for s in analytics_service.get_sectors(db)])


@router.get("/states")
def states(db: Session = Depends(get_db)):
    return success([s.model_dump(mode="json") for s in analytics_service.get_states(db)])


@router.get("/reasons")
def reasons(
    kind: Literal["delay", "cost"] = Query(default="delay"),
    sector: str | None = Query(default=None),
    ministry: str | None = Query(default=None),
    state: str | None = Query(default=None),
    year: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Projects grouped by delay cause (kind=delay) or cost-overrun cause (kind=cost), with source provenance."""
    rows = analytics_service.get_reasons(db, kind, sector, ministry, year, state)
    return success([r.model_dump(mode="json") for r in rows])


@router.get("/cost")
def cost(
    sector: str | None = Query(default=None),
    ministry: str | None = Query(default=None),
    year: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return success(analytics_service.get_cost(db, sector, ministry, year).model_dump(mode="json"))
