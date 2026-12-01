"""sala senha e cursos

Adiciona a senha da sala e a lista de cursos aceitos. Salas já existentes recebem uma senha
aleatória (o professor a vê no painel) e a lista de cursos padrão.

Revision ID: 8fdffabf2a96
Revises: 2008390005ad
Create Date: 2026-11-23 19:45:31.084656

"""

import json
import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8fdffabf2a96"
down_revision: str | None = "2008390005ad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALFABETO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CURSOS_PADRAO = [
    "Análise e Desenvolvimento de Sistemas (ADS)",
    "Engenharia de Software",
    "Engenharia da Computação",
]


def upgrade() -> None:
    # 1) colunas anuláveis, 2) preenche as salas existentes, 3) torna obrigatórias.
    with op.batch_alter_table("salas") as batch:
        batch.add_column(sa.Column("senha", sa.String(length=6), nullable=True))
        batch.add_column(sa.Column("cursos", sa.JSON(), nullable=True))

    conn = op.get_bind()
    salas = sa.table("salas", sa.column("id", sa.Integer), sa.column("senha", sa.String), sa.column("cursos", sa.JSON))
    for (sala_id,) in conn.execute(sa.select(salas.c.id)).all():
        conn.execute(
            salas.update()
            .where(salas.c.id == sala_id)
            .values(
                senha="".join(secrets.choice(ALFABETO) for _ in range(6)), cursos=json.loads(json.dumps(CURSOS_PADRAO))
            )
        )

    with op.batch_alter_table("salas") as batch:
        batch.alter_column("senha", existing_type=sa.String(length=6), nullable=False)
        batch.alter_column("cursos", existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("salas") as batch:
        batch.drop_column("cursos")
        batch.drop_column("senha")
