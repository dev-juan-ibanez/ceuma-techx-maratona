"""acerto parcial: quanto vale cada envio (0 a 1)

Revision ID: e8b4c1d6f2a7
Revises: d7a3f9c2e5b1
Create Date: 2026-12-17 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e8b4c1d6f2a7"
down_revision: str | None = "d7a3f9c2e5b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("submissoes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("aproveitamento", sa.Float(), server_default="0", nullable=False))
    # Envios antigos: Accepted vale 1; os demais continuam valendo 0 (eram julgados até o 1º erro).
    op.execute("UPDATE submissoes SET aproveitamento = 1 WHERE status = 'accepted'")


def downgrade() -> None:
    with op.batch_alter_table("submissoes", schema=None) as batch_op:
        batch_op.drop_column("aproveitamento")
