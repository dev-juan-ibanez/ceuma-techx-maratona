"""questão privada e motivo do bloqueio

Revision ID: b3c1d7e2a9f0
Revises: f6afb12cbcc9
Create Date: 2026-12-01 12:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3c1d7e2a9f0"
down_revision: str | None = "f6afb12cbcc9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("questoes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("privada", sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table("alunos", schema=None) as batch_op:
        batch_op.add_column(sa.Column("motivo_bloqueio", sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("alunos", schema=None) as batch_op:
        batch_op.drop_column("motivo_bloqueio")
    with op.batch_alter_table("questoes", schema=None) as batch_op:
        batch_op.drop_column("privada")
