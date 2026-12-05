from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class BookingConversation(Base):
    __tablename__ = "asistente_reservas"
    __table_args__ = (Index("ix_asistente_reservas_usuario_sesion", "id_usuario", "sesion_jti"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    id_usuario: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuarios.id_usuario", ondelete="CASCADE"))
    id_clinica: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinicas.id_clinica", ondelete="CASCADE"))
    sesion_jti: Mapped[str] = mapped_column(String(64))
    vigente_hasta = mapped_column(DateTime(timezone=True), nullable=False)
    activa: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer)
    preferencias: Mapped[dict] = mapped_column(JSON)
    opciones: Mapped[list] = mapped_column(JSON)
    propuesta: Mapped[dict | None] = mapped_column(JSON)
    resultado: Mapped[dict | None] = mapped_column(JSON)
