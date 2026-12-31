from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import DateTime, MetaData, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

type Json = dict[str, object]


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar[dict[object, object]] = {
        str: Text,
        datetime: DateTime(timezone=True),
        UUID: PgUUID(as_uuid=True),
        dict[str, object]: JSONB,
    }


class WithId:
    # uuidv7 is ordered by time, so new rows go to the end of the index.
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.uuidv7())


class WithCreatedAt:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
