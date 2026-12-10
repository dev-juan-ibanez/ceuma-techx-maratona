"""nota do professor, zerado, motivo do encerramento e localização da sala

Revision ID: c4d2e8f1b6a3
Revises: b3c1d7e2a9f0
Create Date: 2026-12-10 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4d2e8f1b6a3"
down_revision: str | None = "b3c1d7e2a9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("alunos", schema=None) as batch_op:
        batch_op.add_column(sa.Column("motivo_encerramento", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("nota_professor", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("nota_professor_obs", sa.String(length=1000), nullable=True))
        batch_op.add_column(sa.Column("nota_professor_por", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("nota_professor_em", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("zerado", sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table("salas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("geo_lat", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("geo_lng", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("geo_raio_m", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("geo_descricao", sa.String(length=200), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("salas", schema=None) as batch_op:
        batch_op.drop_column("geo_descricao")
        batch_op.drop_column("geo_raio_m")
        batch_op.drop_column("geo_lng")
        batch_op.drop_column("geo_lat")
    with op.batch_alter_table("alunos", schema=None) as batch_op:
        batch_op.drop_column("zerado")
        batch_op.drop_column("nota_professor_em")
        batch_op.drop_column("nota_professor_por")
        batch_op.drop_column("nota_professor_obs")
        batch_op.drop_column("nota_professor")
        batch_op.drop_column("motivo_encerramento")
