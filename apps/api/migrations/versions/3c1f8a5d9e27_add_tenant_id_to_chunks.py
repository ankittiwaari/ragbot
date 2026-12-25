"""Add tenant_id to chunks

Revision ID: 3c1f8a5d9e27
Revises: 0846fa4febba
Create Date: 2026-12-25 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3c1f8a5d9e27"
down_revision: str | Sequence[str] | None = "0846fa4febba"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Existing chunks take their document's tenant before the column becomes required.
    op.add_column("chunks", sa.Column("tenant_id", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE chunks SET tenant_id = documents.tenant_id "
        "FROM documents WHERE documents.id = chunks.doc_id"
    )
    op.alter_column("chunks", "tenant_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_chunks_tenant_id_users"),
        "chunks",
        "users",
        ["tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_chunks_tenant_id"), "chunks", ["tenant_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_chunks_tenant_id"), table_name="chunks")
    op.drop_constraint(
        op.f("fk_chunks_tenant_id_users"), "chunks", type_="foreignkey"
    )
    op.drop_column("chunks", "tenant_id")
