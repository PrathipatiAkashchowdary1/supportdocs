"""Text shown on the public website that an administrator can change: pricing, consultancy information and contact details.

The whole page content is one validated document (``SiteDoc``) stored under a single key. Anything missing or invalid in the
database falls back to the defaults below, so the public site never breaks because of a bad edit.
"""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.models import SiteContent

KEY = "site"


def _clean(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Plan(_Strict):
    name: str = Field(min_length=1, max_length=60)
    price: str = Field(default="", max_length=40)  # free text so it can say "₹1,999", "From ₹500" or "Contact us"
    period: str = Field(default="", max_length=40)  # e.g. "per letter", "per month"
    description: str = Field(default="", max_length=300)
    features: list[str] = Field(default_factory=list, max_length=12)
    highlighted: bool = False

    @field_validator("features", mode="before")
    @classmethod
    def _features(cls, v: Any) -> Any:
        if isinstance(v, list):
            items = [_clean(i) for i in v if isinstance(i, str)]
            if any(len(i) > 120 for i in items if i):
                raise ValueError("Each feature must be 120 characters or fewer.")
            return [i for i in items if i]
        return v


class Pricing(_Strict):
    heading: str = Field(default="", max_length=120)
    subheading: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=300)
    plans: list[Plan] = Field(default_factory=list, max_length=6)


class ConsultancyInfo(_Strict):
    heading: str = Field(default="", max_length=120)
    body: str = Field(default="", max_length=1500)
    points: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("points", mode="before")
    @classmethod
    def _points(cls, v: Any) -> Any:
        if isinstance(v, list):
            items = [_clean(i) for i in v if isinstance(i, str)]
            if any(len(i) > 160 for i in items if i):
                raise ValueError("Each point must be 160 characters or fewer.")
            return [i for i in items if i]
        return v


class ContactInfo(_Strict):
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=300)
    hours: str = Field(default="", max_length=120)


class SiteDoc(_Strict):
    pricing: Pricing
    consultancy: ConsultancyInfo
    contact: ContactInfo


DEFAULTS: dict[str, Any] = {
    "pricing": {
        "heading": "Simple, transparent pricing",
        "subheading": "Choose the plan that fits your organization. Ask us if you need something different.",
        "note": "Prices are shown before taxes. Contact us for a quote that fits your volume.",
        "plans": [
            {
                "name": "Starter", "price": "Contact us", "period": "", "highlighted": False,
                "description": "For small teams that issue a few letters each month.",
                "features": ["Standard letter templates", "Request tracking", "Email support"],
            },
            {
                "name": "Professional", "price": "Contact us", "period": "", "highlighted": True,
                "description": "For growing HR teams and consultancies.",
                "features": ["Everything in Starter", "Custom templates", "Employee import and export", "Reports"],
            },
            {
                "name": "Enterprise", "price": "Contact us", "period": "", "highlighted": False,
                "description": "For organizations with high volume or special requirements.",
                "features": ["Everything in Professional", "Priority support", "Onboarding help"],
            },
        ],
    },
    "consultancy": {
        "heading": "Consultancy services",
        "body": (
            "Our team supports consultancies and employers with employment documentation, record checks and "
            "verification support. Tell us what you need and we will recommend the right approach."
        ),
        "points": ["Employment and experience letters", "Record-based document preparation", "Clear review and approval steps"],
    },
    "contact": {"email": "info@supportdocs.in", "phone": "", "address": "", "hours": ""},
}


def defaults() -> dict[str, Any]:
    return SiteDoc.model_validate(DEFAULTS).model_dump()


def load(db: Session) -> dict[str, Any]:
    row = db.get(SiteContent, KEY)
    if row is None:
        return defaults()
    try:
        return SiteDoc.model_validate(row.value).model_dump()
    except ValidationError:  # a hand-edited or outdated row must never break the public site
        return defaults()


def save(db: Session, doc: SiteDoc, user_id: int | None) -> dict[str, Any]:
    value = doc.model_dump()
    row = db.get(SiteContent, KEY)
    if row is None:
        db.add(SiteContent(key=KEY, value=value, updated_by=user_id))
    else:
        row.value, row.updated_by = value, user_id
    return value
