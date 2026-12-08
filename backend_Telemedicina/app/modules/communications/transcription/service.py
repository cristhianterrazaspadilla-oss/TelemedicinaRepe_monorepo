from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.appointments.models import Cita
from app.modules.auth.models import Usuario
from app.modules.communications.models import SesionTeleconsulta
from app.modules.communications.service import participante_conectado
from app.modules.communications.teleconsulta_access import ahora_local, estado_acceso

from .models import TeleconsultaTranscripcion
from .schemas import Captura, EstadoTranscripcion
from .summary import generar
from .timeline import ordenar, resultado, transcurrido_ms

MAX_CHARS = 60_000
MAX_SEGMENTS = 600


@dataclass
class Transcripcion:
    db: Session
    cita: Cita
    rol: str
    user: Usuario

    def room(self, *, lock=False):
        stmt = select(SesionTeleconsulta).where(
            SesionTeleconsulta.id_cita == self.cita.id_cita,
            SesionTeleconsulta.id_clinica == self.cita.id_clinica,
            SesionTeleconsulta.id_medico == self.cita.id_medico,
            SesionTeleconsulta.id_paciente == self.cita.id_paciente,
        ).order_by(SesionTeleconsulta.id_teleconsulta.desc()).limit(1)
        if lock:
            stmt = stmt.with_for_update()
        room = self.db.scalar(stmt.execution_options(populate_existing=True))
        if room is None:
            raise HTTPException(404, "La sala aún no existe")
        return room

    def row(self, room):
        return self.db.scalar(select(TeleconsultaTranscripcion).where(
            TeleconsultaTranscripcion.id_teleconsulta == room.id_teleconsulta,
            TeleconsultaTranscripcion.id_clinica == self.cita.id_clinica,
        ).execution_options(populate_existing=True))

    def habilitada(self):
        return settings.TELECONSULTA_TRANSCRIPTION_ENABLED and bool(
            settings.GROQ_API_KEY.get_secret_value().strip()
        )

    def finalizada(self, room):
        return room.estado == "FINALIZADA" or room.fecha_fin is not None

    def puede_capturar(self, room, row):
        return (
            self.habilitada() and row is not None and not self.finalizada(room)
            and row.acepta_paciente and row.acepta_medico
            and estado_acceso(self.db, self.cita, ahora_local()) == "DISPONIBLE"
            and all(participante_conectado(self.cita.id_cita, rol) for rol in ("DOCTOR", "PACIENTE"))
        )

    def _cliente(self, row):
        return row.cliente_medico if self.rol == "DOCTOR" else row.cliente_paciente

    def estado(self, cliente=None):
        room = self.room()
        row = self.row(room)
        doctor = self.rol == "DOCTOR"
        closed = self.finalizada(room)
        now = ahora_local()
        elapsed = transcurrido_ms(room.fecha_inicio, now)
        if row is None:
            return EstadoTranscripcion(habilitada=self.habilitada(), rol=self.rol,
                                       finalizada=closed, transcurrido_ms=elapsed)
        summary = row.resumen if closed and (doctor or row.confirmado_en) else None
        estados = [resultado(segmento, now) for segmento in row.segmentos]
        activa = (self.puede_capturar(room, row) and len(row.segmentos) < MAX_SEGMENTS
                  and sum(len(s.get("texto", "")) for s in row.segmentos) < MAX_CHARS)
        return EstadoTranscripcion(
            habilitada=self.habilitada(), rol=self.rol, finalizada=closed,
            consentimiento_propio=row.acepta_medico if doctor else row.acepta_paciente,
            consentimiento_ajeno=row.acepta_paciente if doctor else row.acepta_medico,
            activa=activa, epoca=row.epoca,
            captura_propia=activa and cliente is not None and self._cliente(row) == str(cliente),
            transcurrido_ms=elapsed, pendientes=estados.count("PENDIENTE"),
            faltantes=estados.count("FALTANTE") + estados.count("DESCARTADO"),
            segmentos=ordenar(row.segmentos, room.fecha_inicio, now) if closed else [],
            revision=row.revision if doctor or row.confirmado_en else 0,
            resumen=summary, confirmado_en=row.confirmado_en, confirmado_por=row.confirmado_por,
        )

    def consentimiento(self, acepta, cliente):
        room = self.room(lock=True)
        if self.finalizada(room) or (acepta and (not self.habilitada() or
                estado_acceso(self.db, self.cita, ahora_local()) != "DISPONIBLE"
                or not participante_conectado(self.cita.id_cita, self.rol))):
            raise HTTPException(409, "El consentimiento no puede activarse para esta sala")
        row = self.row(room)
        if row is None:
            row = TeleconsultaTranscripcion(id_teleconsulta=room.id_teleconsulta, id_clinica=self.cita.id_clinica,
                                            acepta_medico=False, acepta_paciente=False, epoca=0)
            self.db.add(row)
        who = "medico" if self.rol == "DOCTOR" else "paciente"
        lease = str(cliente) if acepta else None
        if getattr(row, f"acepta_{who}") != acepta or getattr(row, f"cliente_{who}") != lease:
            row.epoca += 1
            setattr(row, f"acepta_{who}", acepta)
            setattr(row, f"cliente_{who}", lease)
            row.segmentos = [
                dict(segmento, estado="DESCARTADO") if segmento.get("estado") == "PENDIENTE" else segmento
                for segmento in (row.segmentos or [])
            ]
        self.db.commit()
        return self.estado(cliente)

    def admitir_segmento(self, epoca, cliente, key, captura: Captura):
        room = self.room(lock=True)
        row = self.row(room)
        now = ahora_local()
        if row is not None:
            for segmento in row.segmentos:
                if segmento["rol"] != self.rol:
                    continue
                if segmento["id"] == key:
                    if segmento.get("cliente") is not None and (
                        segmento["cliente"] != str(cliente) or segmento["epoca"] != epoca
                        or any(segmento.get(k) != v for k, v in captura.model_dump().items())
                    ):
                        raise HTTPException(409, "El identificador corresponde a otro fragmento")
                    estado = resultado(segmento, now)
                    if estado in ("LISTO", "PENDIENTE"):
                        return estado
                    raise HTTPException(409, "El fragmento anterior ya no se puede recuperar")
                if segmento.get("cliente") == str(cliente) and segmento.get("secuencia") == captura.secuencia:
                    raise HTTPException(409, "La secuencia ya corresponde a otro fragmento")
        if not self.puede_capturar(room, row) or row.epoca != epoca or self._cliente(row) != str(cliente):
            raise HTTPException(409, "El consentimiento o la captura ya no están vigentes")
        elapsed = transcurrido_ms(room.fecha_inicio, now)
        fin = captura.inicio_ms + captura.duracion_ms
        if fin > elapsed + captura.incertidumbre_ms + 500 or elapsed - fin > 60_000:
            raise HTTPException(422, "El intervalo de captura no corresponde al reloj de la sala")
        if len(row.segmentos) >= MAX_SEGMENTS or sum(len(s.get("texto", "")) for s in row.segmentos) >= MAX_CHARS:
            raise HTTPException(409, "Se alcanzó el límite de transcripción")
        fragmento = {
            "id": key, "rol": self.rol, "autor": self.user.id_usuario, "estado": "PENDIENTE",
            "cliente": str(cliente), "epoca": epoca, "fecha": now.isoformat(), **captura.model_dump(),
        }
        row.segmentos = [*row.segmentos, fragmento]
        self.db.commit()
        return "ADMITIDO"

    def resolver_segmento(self, epoca, cliente, key, texto=None):
        room = self.room(lock=True)
        row = self.row(room)
        if row is None or row.epoca != epoca or self._cliente(row) != str(cliente):
            return False
        segmento = next((s for s in row.segmentos if s["id"] == key and s["rol"] == self.rol), None)
        if segmento is None or resultado(segmento, ahora_local()) != "PENDIENTE":
            return False
        cabe = texto is not None and len(texto) + sum(len(s.get("texto", "")) for s in row.segmentos) <= MAX_CHARS
        nuevo = dict(segmento, estado="LISTO", texto=texto) if cabe else dict(segmento, estado="FALTANTE")
        row.segmentos = [nuevo if s is segmento else s for s in row.segmentos]
        self.db.commit()
        return cabe

    def borrador(self):
        row = self._revision()
        if row.resumen is not None:
            return self.estado()
        if not settings.TELECONSULTA_TRANSCRIPTION_ENABLED:
            raise HTTPException(503, "La generación de resumen está desactivada")
        segmentos = ordenar(row.segmentos, self.room().fecha_inicio, ahora_local())
        self.db.rollback()
        texto = generar(segmentos)
        row = self._revision(lock=True)
        if row.resumen is None:
            row.resumen = texto
            row.revision += 1
            self.db.commit()
        return self.estado()

    def editar(self, revision, texto):
        row = self._revision(lock=True)
        if row.resumen is None or row.confirmado_en or row.revision != revision:
            raise HTTPException(409, "El borrador cambió o ya fue confirmado")
        if row.resumen != texto:
            row.resumen = texto
            row.revision += 1
        self.db.commit()
        return self.estado()

    def confirmar(self, revision):
        row = self._revision(lock=True)
        if row.resumen is None or row.revision != revision:
            raise HTTPException(409, "El borrador cambió o no existe")
        if row.confirmado_en is None:
            row.confirmado_en = ahora_local()
            row.confirmado_por = self.user.id_usuario
            self.db.commit()
        return self.estado()

    def _revision(self, *, lock=False):
        if self.rol != "DOCTOR":
            raise HTTPException(403, "Solo el médico asignado puede revisar y confirmar")
        room = self.room(lock=lock)
        row = self.row(room)
        if not self.finalizada(room) or row is None:
            raise HTTPException(409, "Se necesita una transcripción de una sala finalizada")
        estados = {resultado(segmento, ahora_local()) for segmento in row.segmentos}
        if "PENDIENTE" in estados:
            raise HTTPException(409, "Aún se están procesando fragmentos de la llamada")
        if "LISTO" not in estados:
            raise HTTPException(409, "No hay fragmentos disponibles para resumir")
        return row
