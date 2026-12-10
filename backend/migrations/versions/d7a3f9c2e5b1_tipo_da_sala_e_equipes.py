"""tipo da sala (individual, equipe, classe) e membros das equipes

Revision ID: d7a3f9c2e5b1
Revises: c4d2e8f1b6a3
Create Date: 2026-12-10 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7a3f9c2e5b1"
down_revision: str | None = "c4d2e8f1b6a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("salas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tipo", sa.String(length=20), server_default="individual", nullable=False))
        batch_op.add_column(sa.Column("equipe_min", sa.SmallInteger(), nullable=True))
        batch_op.add_column(sa.Column("equipe_max", sa.SmallInteger(), nullable=True))
    op.create_table(
        "membros_equipe",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("aluno_id", sa.Integer(), nullable=False),
        sa.Column("sala_id", sa.Integer(), nullable=False),
        sa.Column("ordem", sa.SmallInteger(), nullable=False),
        sa.Column("nome_completo", sa.String(length=150), nullable=False),
        sa.Column("ra", sa.String(length=30), nullable=False),
        sa.Column("curso", sa.String(length=120), nullable=False),
        sa.Column("periodo", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("periodo BETWEEN 1 AND 20", name="ck_membro_periodo"),
        sa.ForeignKeyConstraint(["aluno_id"], ["alunos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sala_id"], ["salas.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sala_id", "ra", name="uq_membro_sala_ra"),
    )
    op.create_index("ix_membros_equipe_aluno_id", "membros_equipe", ["aluno_id"])


def downgrade() -> None:
    op.drop_index("ix_membros_equipe_aluno_id", table_name="membros_equipe")
    op.drop_table("membros_equipe")
    with op.batch_alter_table("salas", schema=None) as batch_op:
        batch_op.drop_column("equipe_max")
        batch_op.drop_column("equipe_min")
        batch_op.drop_column("tipo")
