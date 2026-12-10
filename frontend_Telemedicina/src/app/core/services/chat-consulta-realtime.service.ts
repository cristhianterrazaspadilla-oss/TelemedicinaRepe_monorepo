import { MicrophoneActivity } from './microphone-activity.service';
import { Subscription, tap, timeout } from 'rxjs';
import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { PLAZO_SONDEO_TELECONSULTA_MS, sondearTeleconsulta } from './teleconsulta-sondeo';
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

interface PresenciaConsulta {
  estado?: string;
  doctor_conectado?: boolean;
  paciente_conectado?: boolean;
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

  private latido?: Subscription;
  private sondeos?: Subscription;
  private idCitaActual: number | string | null = null;
  private esInstanciaDoctor = false;
  private esInstanciaPaciente = false;

  iniciarSesion(idConsulta: string | number, nombrePaciente: string): void {
    if (this.idCitaActual !== null && String(this.idCitaActual) === String(idConsulta)) return;
    this.detenerSincronizacionBackend();
    this.detenerLatido();
    this.esInstanciaDoctor = false;
    this.esInstanciaPaciente = false;
    this.microphone.enterCall();
    this.idCitaActual = idConsulta;
    this.consultaFinalizada.set(false);
    this.pacienteConectado.set(false);
    this.doctorConectado.set(false);
    this.limpiarHistorial();
    this.pacienteNombre.set(nombrePaciente);
    this.iniciarSincronizacionBackend();
  }

  private iniciarSincronizacionBackend(): void {
    const id = this.idCitaActual;
    if (!id || this.sondeos) return;

    this.sondeos = new Subscription();
    this.sondeos.add(sondearTeleconsulta(
      () => this.http.get<PresenciaConsulta>(`${environment.apiUrl}/citas/${id}/presencia`),
      1200,
      data => this.actualizarPresenciaRemota(data),
    ).subscribe());
    this.sondeos.add(sondearTeleconsulta(
      () => this.http.get<MensajeConsulta[]>(`${environment.apiUrl}/citas/${id}/chat/realtime`),
      1200,
      mensajes => {
        if (!Array.isArray(mensajes) || !mensajes.length) return;
        this.mensajes.update(locales => {
          const ids = new Set(locales.map(mensaje => mensaje.id));
          const nuevos = mensajes.filter(mensaje => {
            if (ids.has(mensaje.id)) return false;
            ids.add(mensaje.id);
            return true;
          });
          return nuevos.length ? [...locales, ...nuevos] : locales;
        });
      },
    ).subscribe());
  }

  private detenerSincronizacionBackend(): void {
    this.sondeos?.unsubscribe();
    this.sondeos = undefined;
  }

  iniciarPresenciaDoctor(nombreDoctor: string = 'Dr. Roberto Gómez Flores'): void {
    this.esInstanciaDoctor = true;
    this.consultaFinalizada.set(false);
    this.doctorNombre.set(nombreDoctor);
    this.doctorConectado.set(true);
    this.iniciarLatido('DOCTOR', nombreDoctor);
  }

  detenerPresenciaDoctor(): void {
    this.salirDeSala('DOCTOR');
  }

  finalizarConsultaPorDoctor() {
    const sondeos = this.sondeos;
    return this.http.post(environment.apiUrl + '/citas/' + this.idCitaActual + '/presencia', {
      rol: 'FINALIZAR', conectado: false,
    }).pipe(tap(() => {
      if (this.sondeos === sondeos) this.limpiarSesion();
    }));
  }

  iniciarPresenciaPaciente(nombrePaciente: string = 'Mateo Valdez Quiroga'): void {
    this.esInstanciaPaciente = true;
    this.consultaFinalizada.set(false);
    this.pacienteNombre.set(nombrePaciente);
    this.pacienteConectado.set(true);
    this.iniciarLatido('PACIENTE', nombrePaciente);
  }

  detenerPresenciaPaciente(): void {
    this.salirDeSala('PACIENTE');
  }

  private iniciarLatido(rol: 'DOCTOR' | 'PACIENTE', nombre: string): void {
    const id = this.idCitaActual;
    if (!id || this.latido) return;
    this.latido = sondearTeleconsulta(
      () => this.http.post<PresenciaConsulta>(`${environment.apiUrl}/citas/${id}/presencia`, {
        rol, conectado: true, nombre,
      }),
      2000,
      data => this.actualizarPresenciaRemota(data),
    ).subscribe();
  }

  private detenerLatido(): void {
    this.latido?.unsubscribe();
    this.latido = undefined;
  }

  private salirDeSala(rol: 'DOCTOR' | 'PACIENTE'): void {
    const id = this.idCitaActual;
    if (!id) return;
    this.limpiarSesion();
    this.http.post(`${environment.apiUrl}/citas/${id}/presencia`, { rol, conectado: false })
      .pipe(timeout({ first: PLAZO_SONDEO_TELECONSULTA_MS }))
      .subscribe({ error: () => {} });
  }

  private limpiarSesion(): void {
    this.detenerLatido();
    this.detenerSincronizacionBackend();
    this.esInstanciaDoctor = false;
    this.esInstanciaPaciente = false;
    this.doctorConectado.set(false);
    this.pacienteConectado.set(false);
    this.idCitaActual = null;
    this.microphone.leaveCall();
  }

  private actualizarPresenciaRemota(data: PresenciaConsulta): void {
    if (!data) return;
    if (data.estado === 'FINALIZADA' && !this.esInstanciaDoctor) {
      this.consultaFinalizada.set(true);
      this.doctorConectado.set(false);
      return;
    }
    if (!this.esInstanciaDoctor && typeof data.doctor_conectado === 'boolean') {
      this.doctorConectado.set(data.doctor_conectado);
    }
    if (!this.esInstanciaPaciente && typeof data.paciente_conectado === 'boolean') {
      this.pacienteConectado.set(data.paciente_conectado);
    }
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
