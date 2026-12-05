"""Trabajos de extracción y versiones de mediciones (CU39/CU40)."""

from alembic import op
import sqlalchemy as sa

revision = "cu39_lab_mediciones_034"
down_revision = "cu38_asistente_reservas_033"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "laboratorio_trabajos_extraccion",
        sa.Column("id_resultado", sa.BigInteger(), sa.ForeignKey("resultados_laboratorio.id_resultado"), primary_key=True),
        sa.Column("id_clinica", sa.BigInteger(), sa.ForeignKey("clinicas.id_clinica"), nullable=False),
        sa.Column("estado", sa.String(15), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
        sa.Column("plazo", sa.DateTime(timezone=True), nullable=False),
        sa.Column("identidad", sa.String(15), nullable=False),
        sa.Column("verificacion", sa.JSON()),
        sa.Column("filas", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(40)),
        sa.Column("operacion", sa.String(36)),
        sa.CheckConstraint("estado IN ('PROCESANDO','BORRADOR','FALLIDO','CONFIRMADO')", name="ck_lab_trabajo_estado"),
        sa.CheckConstraint("intentos BETWEEN 1 AND 3 AND revision >= 0", name="ck_lab_trabajo_revision"),
    )
    op.create_table(
        "laboratorio_mediciones",
        sa.Column("medicion_id", sa.String(36), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("id_resultado", sa.BigInteger(), sa.ForeignKey("laboratorio_trabajos_extraccion.id_resultado"), nullable=False),
        sa.Column("id_clinica", sa.BigInteger(), sa.ForeignKey("clinicas.id_clinica"), nullable=False),
        sa.Column("vigente", sa.Boolean(), nullable=False),
        sa.Column("datos", sa.JSON(), nullable=False),
        sa.Column("operacion", sa.String(36), nullable=False),
        sa.Column("autor", sa.BigInteger(), sa.ForeignKey("usuarios.id_usuario"), nullable=False),
        sa.Column("registrado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motivo", sa.String(500)),
        sa.CheckConstraint("version > 0", name="ck_lab_medicion_version"),
        sa.UniqueConstraint("medicion_id", "operacion", name="uq_lab_medicion_operacion"),
    )
    op.create_index("uq_lab_medicion_vigente", "laboratorio_mediciones", ["medicion_id"], unique=True,
                    postgresql_where=sa.text("vigente"))
    op.create_index("ix_lab_medicion_clinica_resultado", "laboratorio_mediciones", ["id_clinica", "id_resultado"])


def downgrade():
    op.drop_table("laboratorio_mediciones")
    op.drop_table("laboratorio_trabajos_extraccion")
