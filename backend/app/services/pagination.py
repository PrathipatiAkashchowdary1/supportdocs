from typing import Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


class PageParams:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)):
        self.page = page
        self.page_size = page_size


def paginate(
    db: Session, stmt: Select[Any], params: PageParams, schema: type[BaseModel], *, total: int | None = None
) -> dict[str, Any]:
    if total is None:
        total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.offset((params.page - 1) * params.page_size).limit(params.page_size)).unique().scalars().all()
    return {
        "items": [schema.model_validate(r).model_dump(mode="json") for r in rows],
        "page": params.page,
        "page_size": params.page_size,
        "total": total,
        "total_pages": max(1, -(-total // params.page_size)),
    }
