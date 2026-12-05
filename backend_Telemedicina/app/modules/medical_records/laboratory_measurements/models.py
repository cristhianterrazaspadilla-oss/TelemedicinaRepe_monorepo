from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ExtractionJob(Base):
    __tablename__ = "laboratorio_trabajos_extraccion"
    __table_args__ = (
        CheckConstraint("estado IN ('PROCESANDO','BORRADOR','FALLIDO','CONFIRMADO')", name="ck_lab_trabajo_estado"),
        CheckConstraint("intentos BETWEEN 1 AND 3 AND revision >= 0", name="ck_lab_trabajo_revision"),
    )

    id_resultado: Mapped[int] = mapped_column(BigInteger, ForeignKey("resultados_laboratorio.id_resultado"), primary_key=True)
    id_clinica: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinicas.id_clinica"))
    estado: Mapped[str] = mapped_column(String(15))
    revision: Mapped[int] = mapped_column(Integer)
    intentos: Mapped[int] = mapped_column(Integer)
    plazo = mapped_column(DateTime(timezone=True), nullable=False)
    identidad: Mapped[str] = mapped_column(String(15))
    verificacion: Mapped[dict | None] = mapped_column(JSON)
    filas: Mapped[list] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(String(40))
    operacion: Mapped[str | None] = mapped_column(String(36))


class MeasurementVersion(Base):
    __tablename__ = "laboratorio_mediciones"
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_lab_medicion_version"),
        UniqueConstraint("medicion_id", "operacion", name="uq_lab_medicion_operacion"),
        Index("uq_lab_medicion_vigente", "medicion_id", unique=True,
              postgresql_where=text("vigente"), sqlite_where=text("vigente")),
        Index("ix_lab_medicion_clinica_resultado", "id_clinica", "id_resultado"),
    )

    medicion_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_resultado: Mapped[int] = mapped_column(BigInteger, ForeignKey("laboratorio_trabajos_extraccion.id_resultado"))
    id_clinica: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinicas.id_clinica"))
    vigente: Mapped[bool] = mapped_column(Boolean)
    datos: Mapped[dict] = mapped_column(JSON)
    operacion: Mapped[str] = mapped_column(String(36))
    autor: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuarios.id_usuario"))
    registrado_en = mapped_column(DateTime(timezone=True), nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(500))
