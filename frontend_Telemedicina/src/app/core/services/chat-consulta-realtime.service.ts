import { MicrophoneActivity } from './microphone-activity.service';
import { tap } from 'rxjs';
import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

export interface MensajeConsulta {
  id: string;
  remitente: string;
  hora: string;
  esDoctor: boolean;
  esSistema?: boolean;
  texto?: string;
  archivoNombre?: string;
  archivoTamano?: string;
  archivoTipo?: string;
  archivoUrl?: string;
}

@Injectable({
  providedIn: 'root'
})
export class ChatConsultaRealtimeService {
  private readonly microphone = inject(MicrophoneActivity);
  private readonly http = inject(HttpClient);

  // Lista reactiva de mensajes de la consulta
  readonly mensajes = signal<MensajeConsulta[]>([]);

  // Estado de presencia en tiempo real
  readonly doctorConectado = signal<boolean>(false);
  readonly pacienteConectado = signal<boolean>(false);
  readonly consultaFinalizada = signal<boolean>(false);
  readonly doctorNombre = signal<string>('Dr. Roberto Gómez Flores');
  readonly pacienteNombre = signal<string>('Mateo Valdez Quiroga');

  private heartbeatTimer?: any;
  private pollingBackendTimer?: any;
  private idCitaActual: number | string | null = null;
  private esInstanciaDoctor = false;
  private esInstanciaPaciente = false;

  iniciarSesion(idConsulta: string | number, nombrePaciente: string): void {
    this.microphone.enterCall();
    this.idCitaActual = idConsulta;
    this.consultaFinalizada.set(false);
    this.pacienteConectado.set(false);
    this.doctorConectado.set(false);
    this.limpiarHistorial();
    this.pacienteNombre.set(nombrePaciente);
    this.iniciarSincronizacionBackend();
  }

  iniciarSincronizacionBackend(): void {
    this.detenerSincronizacionBackend();
    this.sincronizarConBackend();

    this.pollingBackendTimer = setInterval(() => {
      this.sincronizarConBackend();
    }, 1200);
  }

  detenerSincronizacionBackend(): void {
    if (this.pollingBackendTimer) {
      clearInterval(this.pollingBackendTimer);
      this.pollingBackendTimer = undefined;
    }
  }

  sincronizarConBackend(): void {
    const id = this.idCitaActual;
    if (!id) return;

    // 1. Sincronizar presencia y estado de finalización con el backend
    this.http.get<any>(`${environment.apiUrl}/citas/${id}/presencia`).subscribe({
      next: (data) => {
        if (this.idCitaActual === id && data) {
          if (data.estado === 'FINALIZADA' && !this.esInstanciaDoctor) {
            this.consultaFinalizada.set(true);
            this.doctorConectado.set(false);
            return;
          }
          if (typeof data.doctor_conectado === 'boolean') {
            if (!this.esInstanciaDoctor) {
              this.doctorConectado.set(data.doctor_conectado);
            }
          }
          if (typeof data.paciente_conectado === 'boolean') {
            if (!this.esInstanciaPaciente) {
              this.pacienteConectado.set(data.paciente_conectado);
            }
          }
        }
      },
      error: () => {}
    });

    // 2. Sincronizar mensajes de chat
    this.http.get<MensajeConsulta[]>(`${environment.apiUrl}/citas/${id}/chat/realtime`).subscribe({
      next: (mensajesServidor) => {
        if (this.idCitaActual === id && Array.isArray(mensajesServidor) && mensajesServidor.length > 0) {
          this.mensajes.update((locales) => {
            const idsLocales = new Set(locales.map((m) => m.id));
            let hayNuevos = false;
            const listaActualizada = [...locales];

            for (const ms of mensajesServidor) {
              if (!idsLocales.has(ms.id)) {
                listaActualizada.push(ms);
                hayNuevos = true;
              }
            }

            if (hayNuevos) {
              return listaActualizada;
            }
            return locales;
          });
        }
      },
      error: () => {}
    });
  }

  // --- MÉTODOS DE PRESENCIA DEL DOCTOR ---

  iniciarPresenciaDoctor(nombreDoctor: string = 'Dr. Roberto Gómez Flores'): void {
    this.esInstanciaDoctor = true;
    this.consultaFinalizada.set(false);
    this.doctorNombre.set(nombreDoctor);
    this.doctorConectado.set(true);

    this.reportarPresenciaBackend('DOCTOR', true, nombreDoctor);
    this.sincronizarConBackend();

    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = setInterval(() => {
      this.reportarPresenciaBackend('DOCTOR', true, this.doctorNombre());
    }, 2000);
  }

  detenerPresenciaDoctor(): void {
    this.esInstanciaDoctor = false;
    this.doctorConectado.set(false);
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = undefined;
    }
    this.reportarPresenciaBackend('DOCTOR', false);
    this.detenerSincronizacionBackend();
    this.idCitaActual = null;
    this.microphone.leaveCall();
  }

  finalizarConsultaPorDoctor() {
    return this.http.post(environment.apiUrl + '/citas/' + this.idCitaActual + '/presencia', {
      rol: 'FINALIZAR', conectado: false,
    }).pipe(tap(() => {
      this.esInstanciaDoctor = false;
      this.doctorConectado.set(false);
      this.pacienteConectado.set(false);
      clearInterval(this.heartbeatTimer);
      this.detenerSincronizacionBackend();
      this.idCitaActual = null;
      this.microphone.leaveCall();
    }));
  }

  // --- MÉTODOS DE PRESENCIA DEL PACIENTE ---

  iniciarPresenciaPaciente(nombrePaciente: string = 'Mateo Valdez Quiroga'): void {
    this.esInstanciaPaciente = true;
    this.consultaFinalizada.set(false);
    this.pacienteNombre.set(nombrePaciente);
    this.pacienteConectado.set(true);

    this.reportarPresenciaBackend('PACIENTE', true, nombrePaciente);

    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = setInterval(() => {
      this.reportarPresenciaBackend('PACIENTE', true, this.pacienteNombre());
    }, 2000);

    this.sincronizarConBackend();
  }

  detenerPresenciaPaciente(): void {
    this.esInstanciaPaciente = false;
    this.pacienteConectado.set(false);
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = undefined;
    }
    this.reportarPresenciaBackend('PACIENTE', false);
    this.detenerSincronizacionBackend();
    this.idCitaActual = null;
    this.microphone.leaveCall();
  }

  private reportarPresenciaBackend(rol: 'DOCTOR' | 'PACIENTE', conectado: boolean, nombre?: string): void {
    const id = this.idCitaActual;
    if (!id) return;

    this.http.post<any>(`${environment.apiUrl}/citas/${id}/presencia`, {
      rol,
      conectado,
      nombre
    }).subscribe({
      next: (res) => {
        if (this.idCitaActual === id && res) {
          if (res.estado === 'FINALIZADA' && rol === 'PACIENTE') {
            this.consultaFinalizada.set(true);
            this.doctorConectado.set(false);
            return;
          }
          if (rol === 'DOCTOR' && typeof res.paciente_conectado === 'boolean') {
            this.pacienteConectado.set(res.paciente_conectado);
          } else if (rol === 'PACIENTE' && typeof res.doctor_conectado === 'boolean') {
            this.doctorConectado.set(res.doctor_conectado);
          }
        }
      },
      error: () => {}
    });
  }

  // --- MENSAJERÍA Y ARCHIVOS ADJUNTOS ---

  enviarMensaje(
    remitente: string,
    esDoctor: boolean,
    texto?: string,
    archivoNombre?: string,
    archivoTamano?: string,
    archivoTipo: string = 'PDF',
    archivoUrl?: string
  ): MensajeConsulta {
    const ahora = new Date();
    const hora = `${ahora.getHours().toString().padStart(2, '0')}:${ahora.getMinutes().toString().padStart(2, '0')}`;
    const id = `msg-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`;

    const nuevoMensaje: MensajeConsulta = {
      id,
      remitente,
      hora,
      esDoctor,
      texto: texto?.trim() || undefined,
      archivoNombre,
      archivoTamano,
      archivoTipo,
      archivoUrl
    };

    this.mensajes.update((lista) => {
      const nuevaLista = [...lista, nuevoMensaje];
      return nuevaLista;
    });

    const idCita = this.idCitaActual;
    if (idCita) {
      this.http.post<any>(`${environment.apiUrl}/citas/${idCita}/chat/realtime`, nuevoMensaje).subscribe({
        error: () => {}
      });
    }

    return nuevoMensaje;
  }

  esImagenAdjunta(msg: MensajeConsulta): boolean {
    if (!msg.archivoNombre && !msg.archivoTipo && !msg.archivoUrl) return false;
    const tipo = (msg.archivoTipo || '').toUpperCase();
    if (['PNG', 'JPG', 'JPEG', 'WEBP', 'GIF'].includes(tipo)) return true;
    if (msg.archivoUrl && msg.archivoUrl.startsWith('data:image/')) return true;
    return false;
  }

  private construirBlobDesdeMensaje(msg: MensajeConsulta): { url: string; revocable: boolean } {
    if (msg.archivoUrl) {
      if (msg.archivoUrl.startsWith('data:')) {
        try {
          const partes = msg.archivoUrl.split(',');
          const mimeMatch = partes[0].match(/:(.*?);/);
          const mime = mimeMatch ? mimeMatch[1] : 'application/octet-stream';
          const binStr = atob(partes[1]);
          const len = binStr.length;
          const bytes = new Uint8Array(len);
          for (let i = 0; i < len; i++) {
            bytes[i] = binStr.charCodeAt(i);
          }
          const blob = new Blob([bytes], { type: mime });
          return { url: URL.createObjectURL(blob), revocable: true };
        } catch {
          return { url: msg.archivoUrl, revocable: false };
        }
      }
      return { url: msg.archivoUrl, revocable: false };
    }

    // Fallback si un mensaje antiguo no tenía archivoUrl: generar un documento clínico legible
    const contenidoTexto = `DOCUMENTO CLÍNICO DE TELECONSULTA\nArchivo: ${msg.archivoNombre || 'documento.txt'}\nRemitente: ${msg.remitente}\nHora: ${msg.hora}\nDetalle: ${msg.texto || ''}\n`;
    const blob = new Blob([contenidoTexto], { type: 'text/plain;charset=utf-8' });
    return { url: URL.createObjectURL(blob), revocable: true };
  }

  verArchivo(msg: MensajeConsulta): void {
    if (typeof window === 'undefined') return;
    const { url } = this.construirBlobDesdeMensaje(msg);
    const nuevaVentana = window.open(url, '_blank');
    if (!nuevaVentana) {
      this.descargarArchivo(msg);
    }
  }

  descargarArchivo(msg: MensajeConsulta): void {
    if (typeof document === 'undefined') return;
    const { url, revocable } = this.construirBlobDesdeMensaje(msg);
    const a = document.createElement('a');
    a.href = url;
    a.download = msg.archivoNombre || 'documento-teleconsulta';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    if (revocable) {
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    }
  }

  limpiarHistorial(): void {
    this.mensajes.set([]);
  }
}
