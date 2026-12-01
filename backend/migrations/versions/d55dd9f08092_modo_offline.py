"""modo offline (envios sem internet / pendrive)

Revision ID: d55dd9f08092
Revises: 684e1b39e571
"""

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d55dd9f08092"
down_revision: str | None = "684e1b39e571"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORIGENS = ("online", "offline", "pendrive")


def upgrade() -> None:
    with op.batch_alter_table("alunos") as b:
        b.add_column(sa.Column("chave_offline", sa.String(64), nullable=True))
    conn = op.get_bind()
    alunos = sa.table("alunos", sa.column("id", sa.Integer), sa.column("chave_offline", sa.String))
    for (aluno_id,) in conn.execute(sa.select(alunos.c.id)).all():
        conn.execute(alunos.update().where(alunos.c.id == aluno_id).values(chave_offline=secrets.token_hex(32)))
    with op.batch_alter_table("alunos") as b:
        b.alter_column("chave_offline", existing_type=sa.String(64), nullable=False)

    with op.batch_alter_table("submissoes") as b:
        b.add_column(
            sa.Column(
                "origem",
                sa.Enum(*ORIGENS, name="origemenvio", native_enum=False, create_constraint=True, length=32),
                nullable=False,
                server_default="online",
            )
        )
        b.add_column(sa.Column("id_cliente", sa.String(36), nullable=True))
        b.add_column(sa.Column("criado_no_cliente_em", sa.DateTime(timezone=True), nullable=True))
        b.create_unique_constraint("uq_submissao_id_cliente", ["id_cliente"])

    with op.batch_alter_table("infracoes") as b:
        b.add_column(sa.Column("id_cliente", sa.String(36), nullable=True))
        b.create_unique_constraint("uq_infracao_id_cliente", ["id_cliente"])


def downgrade() -> None:
    with op.batch_alter_table("infracoes") as b:
        b.drop_constraint("uq_infracao_id_cliente", type_="unique")
        b.drop_column("id_cliente")
    with op.batch_alter_table("submissoes") as b:
        b.drop_constraint("uq_submissao_id_cliente", type_="unique")
        b.drop_constraint("origemenvio", type_="check")
        b.drop_column("criado_no_cliente_em")
        b.drop_column("id_cliente")
        b.drop_column("origem")
    with op.batch_alter_table("alunos") as b:
        b.drop_column("chave_offline")
