from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .models import User


def serialize_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def row_dict(obj: Any, exclude: set[str] | None = None) -> dict:
    if isinstance(obj, User):
        exclude = set(exclude or set()) | {"password_hash", "password_salt"}
    exclude = exclude or set()
    mapper = obj.__mapper__
    return {
        column.key: serialize_value(getattr(obj, column.key))
        for column in mapper.column_attrs
        if column.key not in exclude
    }
