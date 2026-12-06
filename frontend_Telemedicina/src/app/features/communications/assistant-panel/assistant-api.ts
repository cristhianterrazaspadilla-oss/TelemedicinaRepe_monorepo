import { HttpClient, HttpContext } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { environment } from '../../../../environments/environment';
import { ASSISTANT_CLINIC } from '../../../core/http/assistant-clinic';

export type Preferences = {
  especialidad: string | null;
  fecha: string | null;
  franja: 'MANANA' | 'TARDE' | 'CUALQUIERA' | null;
  modalidad: 'PRESENCIAL' | 'TELECONSULTA' | 'CUALQUIERA' | null;
};

export interface Guide {
  id: string;
  titulo: string;
  requisitos: string[];
  pasos: string[];
  errores: string[];
  destino: string;
  version: string;
}

export interface Slot {
  id: string;
  fecha: string;
  hora_inicio: string;
  hora_fin: string;
  zona: string;
  medico: string;
  especialidad: string | null;
  servicio: string;
  modalidad: 'PRESENCIAL' | 'TELECONSULTA';
  precio: string;
  moneda: 'BOB';
  duracion_minutos: number;
}

export interface Proposal { id: string; vence: string; turno: Slot; }
export interface Receipt { id_cita: number; estado: 'PENDIENTE'; destino: 'mis_citas'; }

export interface Booking {
  id: string;
  revision: number;
  estado: 'RECOPILANDO' | 'OPCIONES' | 'PROPUESTA' | 'REGISTRADA';
  preferencias: Preferences;
  especialidades: string[];
  opciones: Slot[];
  propuesta: Proposal | null;
  resultado: Receipt | null;
  mensaje: string;
  interpretacion?: 'validada' | 'respaldo' | 'aclaracion' | null;
}

@Injectable({ providedIn: 'root' })
export class AssistantApi {
  private readonly http = inject(HttpClient);
  private get base() { return environment.apiUrl + '/api/v1/asistente'; }

  help(pantalla: string, mensaje: string) {
    return this.http.post<{ mensaje: string; guias: Guide[] }>(this.base + '/ayuda', { pantalla, mensaje });
  }

  start() {
    return this.http.post<Booking>(this.base + '/reservas', {});
  }

  read(id: string) {
    return this.http.get<Booking>(this.base + '/reservas/' + id);
  }

  close(id: string, clinicId: number) {
    return this.http.delete<void>(this.base + '/reservas/' + id, {
      context: new HttpContext().set(ASSISTANT_CLINIC, clinicId),
    });
  }

  message(booking: Booking, mensaje: string) {
    return this.action<Booking>(booking, 'mensaje', { revision: booking.revision, mensaje });
  }

  search(booking: Booking, preferencias: Preferences) {
    return this.action<Booking>(booking, 'buscar', { revision: booking.revision, preferencias });
  }

  propose(booking: Booking, opcion_id: string) {
    return this.action<Booking>(booking, 'propuesta', { revision: booking.revision, opcion_id });
  }

  confirm(booking: Booking, propuesta_id: string) {
    return this.action<Receipt>(booking, 'confirmar', { propuesta_id });
  }

  private action<T>(booking: Booking, action: string, body: object) {
    return this.http.post<T>(this.base + '/reservas/' + booking.id + '/' + action, body);
  }
}
