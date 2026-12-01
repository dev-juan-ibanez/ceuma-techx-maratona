"""envio final automatico

Revision ID: 1cf11663e395
Revises: 9bec25888d1c
Create Date: 2026-11-24 10:07:07.880756

"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1cf11663e395"
down_revision: str | None = "9bec25888d1c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


ORIGENS_ANTES = ("online", "offline", "pendrive")
ORIGENS_DEPOIS = (*ORIGENS_ANTES, "automatico")


def _trocar_check(valores) -> None:
    """Troca o CHECK da coluna origem (o Enum não nativo é VARCHAR + CHECK "origemenvio")."""
    condicao = "origem IN ({})".format(", ".join(f"'{v}'" for v in valores))
    if op.get_bind().dialect.name == "sqlite":  # SQLite não altera constraint: recria a tabela
        with op.batch_alter_table("submissoes") as b:
            b.drop_constraint("origemenvio", type_="check")
            b.create_check_constraint("origemenvio", condicao)
    else:
        op.drop_constraint("origemenvio", "submissoes", type_="check")
        op.create_check_constraint("origemenvio", "submissoes", condicao)


def upgrade() -> None:
    with op.batch_alter_table("salas") as b:
        b.add_column(sa.Column("envio_final_em", sa.DateTime(timezone=True), nullable=True))
    # Salas que JÁ terminaram antes deste recurso: não recebem envios automáticos retroativos.
    conn = op.get_bind()
    salas = sa.table(
        "salas",
        sa.column("id", sa.Integer),
        sa.column("inicio_em", sa.DateTime(timezone=True)),
        sa.column("duracao_minutos", sa.Integer),
        sa.column("encerrada_em", sa.DateTime(timezone=True)),
        sa.column("envio_final_em", sa.DateTime(timezone=True)),
    )
    agora = datetime.now(UTC)
    utc = lambda d: d if d is None or d.tzinfo else d.replace(tzinfo=UTC)  # noqa: E731
    for sid, inicio, dur, enc in conn.execute(
        sa.select(salas.c.id, salas.c.inicio_em, salas.c.duracao_minutos, salas.c.encerrada_em)
    ).all():
        fim = utc(inicio) + timedelta(minutes=dur)
        if enc is not None:
            fim = min(fim, utc(enc))
        if fim <= agora:
            conn.execute(salas.update().where(salas.c.id == sid).values(envio_final_em=agora))

    _trocar_check(ORIGENS_DEPOIS)


def downgrade() -> None:
    op.execute(sa.text("UPDATE submissoes SET origem = 'online' WHERE origem = 'automatico'"))
    _trocar_check(ORIGENS_ANTES)
    with op.batch_alter_table("salas") as b:
        b.drop_column("envio_final_em")
