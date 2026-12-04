"""Saved report presets: a named set of report filters a person can reopen in one click.

Presets are private to the person who saved them. They store the *choice* of filters, not data: a relative period such as "Last month"
is re-worked out each time it is opened, so "Last month" always means the month before today.
"""
from datetime import date, datetime
from typing import Any, Literal, Self

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.database.session import get_db
from app.models import ReportPreset, RequestStatus, Role, User
from app.routers.deps import current_user

router = APIRouter(prefix="/api/reports/presets", tags=["reports"])

MAX_PRESETS = 25
Period = Literal[
    "all", "today", "last_7_days", "last_30_days", "this_month", "last_month", "this_quarter", "this_year", "last_year", "custom",
]


class PresetFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Period = "all"
    date_from: date | None = None  # only used when period == "custom"
    date_to: date | None = None
    letter_type: str | None = Field(default=None, max_length=100)
    status: str | None = None
    consultancy_id: int | None = Field(default=None, ge=1)

    @field_validator("letter_type", mode="before")
    @classmethod
    def _blank_is_none(cls, v: Any) -> Any:
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, v: Any) -> Any:
        if v in (None, ""):
            return None
        if v not in {s.value for s in RequestStatus}:
            raise ValueError(f"Unknown status '{v}'.")
        return v

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.period != "custom":
            self.date_from = self.date_to = None  # a relative period carries no fixed dates
        elif not (self.date_from or self.date_to):
            raise ValueError("A custom period needs a 'from' or a 'to' date.")
        elif self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("'From' must not be after 'To'.")
        return self


class PresetIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    filters: PresetFilters

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Give the preset a name.")
        return v


class PresetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    filters: PresetFilters | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("Give the preset a name.")
        return v


def _out(p: ReportPreset) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "filters": p.filters, "created_at": _iso(p.created_at), "updated_at": _iso(p.updated_at)}


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _stored(user: User, filters: PresetFilters) -> dict[str, Any]:
    data = filters.model_dump(mode="json")
    if user.role != Role.ADMIN:
        data["consultancy_id"] = None  # only administrators can narrow by consultancy
    return data


def _get(db: Session, user: User, preset_id: int) -> ReportPreset:
    p = db.get(ReportPreset, preset_id)
    if p is None or p.user_id != user.id:
        raise AppError(404, "NOT_FOUND", "Preset not found.")  # also what another person's preset looks like
    return p


def _name_taken(db: Session, user: User, name: str, except_id: int | None = None) -> bool:
    stmt = select(ReportPreset.id).where(ReportPreset.user_id == user.id, func.lower(ReportPreset.name) == name.lower())
    if except_id is not None:
        stmt = stmt.where(ReportPreset.id != except_id)
    return db.scalar(stmt) is not None


@router.get("")
def list_presets(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    rows = db.scalars(select(ReportPreset).where(ReportPreset.user_id == user.id).order_by(func.lower(ReportPreset.name)))
    return [_out(p) for p in rows]


@router.post("", status_code=201)
def create_preset(body: PresetIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    if (db.scalar(select(func.count(ReportPreset.id)).where(ReportPreset.user_id == user.id)) or 0) >= MAX_PRESETS:
        raise AppError(409, "PRESET_LIMIT", f"You can keep up to {MAX_PRESETS} presets. Delete one you no longer use.")
    if _name_taken(db, user, body.name):
        raise AppError(409, "PRESET_EXISTS", f"You already have a preset called '{body.name}'.")
    preset = ReportPreset(user_id=user.id, name=body.name, filters=_stored(user, body.filters))
    db.add(preset)
    try:
        db.commit()
    except IntegrityError as exc:  # two saves at the same moment
        db.rollback()
        raise AppError(409, "PRESET_EXISTS", f"You already have a preset called '{body.name}'.") from exc
    db.refresh(preset)
    return _out(preset)


@router.patch("/{preset_id}")
def update_preset(preset_id: int, body: PresetPatch, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    preset = _get(db, user, preset_id)
    if body.name is not None:
        if _name_taken(db, user, body.name, except_id=preset.id):
            raise AppError(409, "PRESET_EXISTS", f"You already have a preset called '{body.name}'.")
        preset.name = body.name
    if body.filters is not None:
        preset.filters = _stored(user, body.filters)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "PRESET_EXISTS", "You already have a preset with that name.") from exc
    db.refresh(preset)
    return _out(preset)


@router.delete("/{preset_id}", status_code=204)
def delete_preset(preset_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    db.delete(_get(db, user, preset_id))
    db.commit()
