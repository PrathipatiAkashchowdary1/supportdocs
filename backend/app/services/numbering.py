from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import NumberSequence


def next_number(db: Session, prefix: str, today: date | None = None) -> str:
    """Allocate PREFIX-YYYY-NNNNNN. Row-locked so concurrent generations never collide."""
    year = (today or date.today()).year
    name = f"{prefix}-{year}"
    row = db.execute(select(NumberSequence).where(NumberSequence.name == name).with_for_update()).scalar_one_or_none()
    if row is None:
        try:
            with db.begin_nested():
                db.add(NumberSequence(name=name, value=0))
        except IntegrityError:
            pass
        row = db.execute(select(NumberSequence).where(NumberSequence.name == name).with_for_update()).scalar_one()
    row.value += 1
    db.flush()
    return f"{name}-{row.value:06d}"
