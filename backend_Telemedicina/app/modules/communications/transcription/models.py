from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text

from app.core.database import Base


class TeleconsultaTranscripcion(Base):
    __tablename__ = "teleconsulta_transcripciones"

    id_teleconsulta = Column(BigInteger, ForeignKey("sesiones_teleconsulta.id_teleconsulta", ondelete="CASCADE"),
                              primary_key=True, autoincrement=False)
    id_clinica = Column(BigInteger, ForeignKey("clinicas.id_clinica", ondelete="CASCADE"), nullable=False, index=True)
    acepta_medico = Column(Boolean, nullable=False, default=False)
    acepta_paciente = Column(Boolean, nullable=False, default=False)
    cliente_medico = Column(String(36))
    cliente_paciente = Column(String(36))
    epoca = Column(Integer, nullable=False, default=0)
    revision = Column(Integer, nullable=False, default=0)
    segmentos = Column(JSON, nullable=False, default=list)
    resumen = Column(Text)
    confirmado_en = Column(DateTime(timezone=True))
    confirmado_por = Column(BigInteger, ForeignKey("usuarios.id_usuario"))
