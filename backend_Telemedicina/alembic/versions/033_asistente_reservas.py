"""Estado, propuesta y recibo de reserva conversacional CU38."""

from alembic import op
import sqlalchemy as sa

revision = "cu38_asistente_reservas_033"
down_revision = "merge_heads_cu20_cu29_032"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "asistente_reservas",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("id_usuario", sa.BigInteger, sa.ForeignKey("usuarios.id_usuario", ondelete="CASCADE"), nullable=False),
        sa.Column("id_clinica", sa.BigInteger, sa.ForeignKey("clinicas.id_clinica", ondelete="CASCADE"), nullable=False),
        sa.Column("sesion_jti", sa.String(64), nullable=False),
        sa.Column("vigente_hasta", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activa", sa.Boolean, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("preferencias", sa.JSON, nullable=False),
        sa.Column("opciones", sa.JSON, nullable=False),
        sa.Column("propuesta", sa.JSON, nullable=True),
        sa.Column("resultado", sa.JSON, nullable=True),
    )
    op.create_index("ix_asistente_reservas_usuario_sesion", "asistente_reservas", ["id_usuario", "sesion_jti"])


def downgrade():
    op.drop_index("ix_asistente_reservas_usuario_sesion", table_name="asistente_reservas")
    op.drop_table("asistente_reservas")
