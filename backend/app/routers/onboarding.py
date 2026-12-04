from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import User
from app.routers.deps import current_user
from app.services import onboarding

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


class OnboardingUpdate(BaseModel):
    tour_done: bool | None = None
    checklist_dismissed: bool | None = None


@router.get("")
def get_onboarding(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """The signed-in person's welcome-tour / checklist state, and their getting-started checklist (computed from real data)."""
    return onboarding.state(db, user)


@router.put("")
def update_onboarding(body: OnboardingUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Mark the tour seen / the checklist dismissed (or reset either, to replay the tour or bring the checklist back)."""
    if body.tour_done is not None:
        user.tour_completed_at = datetime.now(UTC) if body.tour_done else None
    if body.checklist_dismissed is not None:
        user.checklist_dismissed_at = datetime.now(UTC) if body.checklist_dismissed else None
    db.commit()
    return onboarding.state(db, user)
