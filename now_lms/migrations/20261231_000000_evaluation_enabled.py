# SPDX-License-Identifier: Apache-2.0
"""Keep manual evaluation availability independent of the submission deadline."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_000000"
down_revision = "20260730_000000"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("evaluation") and not any(c["name"] == "enabled" for c in inspector.get_columns("evaluation")):
        op.add_column("evaluation", sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade():
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("evaluation") and any(c["name"] == "enabled" for c in inspector.get_columns("evaluation")):
        op.drop_column("evaluation", "enabled")
