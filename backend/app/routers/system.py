from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import User
from app.routers.deps import require_admin
from app.services import health

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health")
def system_health(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> dict:
    """Live checks (database, schema, storage, PDF converter, files, backlogs, sign-in signals) with an overall status."""
    return health.overview(db)


@router.get("/trends")
def system_trends(
    days: int = Query(14, ge=7, le=60),
    tz_offset: int = Query(0, ge=-840, le=840),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    """Daily counts for the last ``days`` days: requests, documents generated, PDF failures, failed sign-ins."""
    return health.trends(db, days, tz_offset)
