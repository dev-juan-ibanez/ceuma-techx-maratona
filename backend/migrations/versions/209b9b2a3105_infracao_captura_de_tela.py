"""infracao captura de tela

Revision ID: 209b9b2a3105
Revises: 8f98d2859b5f
Create Date: 2026-11-24 10:54:40.232715

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "209b9b2a3105"
down_revision: str | None = "8f98d2859b5f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


ANTES = ("tab_hidden", "fullscreen_exit", "window_blur", "paste", "blocked_shortcut")
DEPOIS = (*ANTES, "screenshot")


def _trocar_check(valores) -> None:
    """Troca o CHECK "tipoinfracao" (Enum não nativo = VARCHAR + CHECK)."""
    condicao = "tipo IN ({})".format(", ".join(f"'{v}'" for v in valores))
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("infracoes") as b:
            b.drop_constraint("tipoinfracao", type_="check")
            b.create_check_constraint("tipoinfracao", condicao)
    else:
        op.drop_constraint("tipoinfracao", "infracoes", type_="check")
        op.create_check_constraint("tipoinfracao", "infracoes", condicao)


def upgrade() -> None:
    _trocar_check(DEPOIS)


def downgrade() -> None:
    op.execute(sa.text("UPDATE infracoes SET tipo = 'blocked_shortcut' WHERE tipo = 'screenshot'"))
    _trocar_check(ANTES)
