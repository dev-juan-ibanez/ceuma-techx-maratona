import enum
from datetime import UTC, datetime

from sqlalchemy import DateTime, Enum, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def enum_col(enum_cls: type[enum.Enum]) -> Enum:
    """Enum portável (VARCHAR + CHECK) entre SQLite e PostgreSQL, gravando o `.value`."""
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
    )


def agora_utc() -> datetime:
    return datetime.now(UTC)


def como_utc(dt: datetime) -> datetime:
    """SQLite devolve datetimes "naive"; tudo é gravado em UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
