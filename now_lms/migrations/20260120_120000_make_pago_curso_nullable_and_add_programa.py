"""make pago curso nullable and add programa

Revision ID: 20260120_120000
Revises: 1780403775
Create Date: 2026-01-20 12:00:00

This migration makes the curso column in pago nullable, and adds a programa column
referencing the programa.id column. It also adds a cursos_snapshot column to certificacion_programa.
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260120_120000"
down_revision = "1780403775"
branch_labels = None
depends_on = None


def upgrade():
    """Apply the schema changes."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "pago" in existing_tables:
        columns = [col["name"] for col in inspector.get_columns("pago")]

        with op.batch_alter_table("pago") as batch_op:
            if "programa" not in columns:
                batch_op.add_column(
                    sa.Column(
                        "programa", sa.String(26), sa.ForeignKey("programa.id", name="fk_pago_programa_id"), nullable=True
                    ),
                )
            batch_op.alter_column("curso", existing_type=sa.String(20), nullable=True)

        # Explicitly check for index existence before creating it
        indexes = [idx["name"] for idx in inspector.get_indexes("pago")]
        if "ix_pago_programa" not in indexes:
            op.create_index("ix_pago_programa", "pago", ["programa"])

    if "certificacion_programa" in existing_tables:
        columns = [col["name"] for col in inspector.get_columns("certificacion_programa")]
        if "cursos_snapshot" not in columns:
            with op.batch_alter_table("certificacion_programa") as batch_op:
                batch_op.add_column(sa.Column("cursos_snapshot", sa.Text(), nullable=True))


def _drop_program_keys(inspector):
    """MySQL requires dropping program foreign keys before their indexes."""
    for fk in inspector.get_foreign_keys("pago"):
        columns = [*(fk.get("constrained_columns") or []), *(fk.get("referred_columns") or [])]
        references = {str(value).lower() for value in [fk.get("referred_table"), *columns]}
        if "programa" in references and fk.get("name"):
            op.drop_constraint(fk["name"], "pago", type_="foreignkey")


def downgrade():
    """Revert the schema changes."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # If there are active program payments, we prevent downgrade to avoid losing data integrity
    if "pago" in existing_tables:
        res = conn.execute(sa.text("SELECT COUNT(*) FROM pago WHERE programa IS NOT NULL")).scalar()
        if res and res > 0:
            raise RuntimeError("Cannot downgrade: there are active program payments in the database.")

    if "pago" in existing_tables:
        columns = [col["name"] for col in inspector.get_columns("pago")]

        _drop_program_keys(inspector)

        # 2. Now drop the index safely
        indexes = [idx["name"] for idx in inspector.get_indexes("pago")]
        if "ix_pago_programa" in indexes:
            op.drop_index("ix_pago_programa", table_name="pago")

        with op.batch_alter_table("pago") as batch_op:
            if "programa" in columns:
                batch_op.drop_column("programa")
            batch_op.alter_column("curso", existing_type=sa.String(20), nullable=False)

    if "certificacion_programa" in existing_tables:
        columns = [col["name"] for col in inspector.get_columns("certificacion_programa")]
        if "cursos_snapshot" in columns:
            with op.batch_alter_table("certificacion_programa") as batch_op:
                batch_op.drop_column("cursos_snapshot")
