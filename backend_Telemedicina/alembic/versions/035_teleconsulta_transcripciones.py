from alembic import op
import sqlalchemy as sa

revision = "cu41_transcripcion_035"
down_revision = "cu39_lab_mediciones_034"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "teleconsulta_transcripciones",
        sa.Column("id_teleconsulta", sa.BigInteger, sa.ForeignKey("sesiones_teleconsulta.id_teleconsulta", ondelete="CASCADE"),
                  primary_key=True, autoincrement=False),
        sa.Column("id_clinica", sa.BigInteger, sa.ForeignKey("clinicas.id_clinica", ondelete="CASCADE"), nullable=False),
        sa.Column("acepta_medico", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("acepta_paciente", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("cliente_medico", sa.String(36)),
        sa.Column("cliente_paciente", sa.String(36)),
        sa.Column("epoca", sa.Integer, nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
        sa.Column("segmentos", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("resumen", sa.Text),
        sa.Column("confirmado_en", sa.DateTime(timezone=True)),
        sa.Column("confirmado_por", sa.BigInteger, sa.ForeignKey("usuarios.id_usuario")),
    )
    op.create_index("ix_teleconsulta_transcripciones_id_clinica", "teleconsulta_transcripciones", ["id_clinica"])


def downgrade():
    op.drop_table("teleconsulta_transcripciones")
