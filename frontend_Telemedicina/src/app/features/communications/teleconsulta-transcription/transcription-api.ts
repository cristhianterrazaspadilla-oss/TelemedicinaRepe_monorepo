import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { environment } from '../../../../environments/environment';

export interface TranscriptState {
  habilitada: boolean;
  rol: 'DOCTOR' | 'PACIENTE';
  consentimiento_propio: boolean;
  consentimiento_ajeno: boolean;
  activa: boolean;
  captura_propia: boolean;
  transcurrido_ms: number;
  pendientes: number;
  faltantes: number;
  finalizada: boolean;
  parcial: boolean;
  epoca: number;
  revision: number;
  segmentos: {
    id: string; rol: 'DOCTOR' | 'PACIENTE'; texto: string; fecha: string;
    secuencia: number | null; inicio_ms: number | null; duracion_ms: number | null;
    incertidumbre_ms: number | null; solapamiento: boolean;
  }[];
  resumen: string | null;
  confirmado_en: string | null;
}

export interface CaptureWindow {
  secuencia: number;
  inicio_ms: number;
  duracion_ms: number;
  incertidumbre_ms: number;
}

@Injectable({ providedIn: 'root' })
export class TranscriptApi {
  private readonly http = inject(HttpClient);

  private url(id: number, suffix = '') {
    return environment.apiUrl + '/api/v1/citas/' + id + '/teleconsulta/transcripcion' + suffix;
  }

  state(id: number, cliente?: string) {
    return this.http.get<TranscriptState>(this.url(id), { params: cliente ? { cliente } : {} });
  }

  consent(id: number, acepta: boolean, cliente: string) {
    return this.http.put<TranscriptState>(this.url(id, '/consentimiento'), { acepta, cliente });
  }

  upload(id: number, blob: Blob, filename: string, cliente: string, epoca: number, segmento: string, capture: CaptureWindow) {
    const data = new FormData();
    data.append('audio', blob, filename);
    data.append('cliente', cliente);
    data.append('segmento', segmento);
    data.append('epoca', String(epoca));
    for (const [key, value] of Object.entries(capture)) data.append(key, String(value));
    return this.http.post<void>(this.url(id, '/segmentos'), data);
  }

  draft(id: number) { return this.http.post<TranscriptState>(this.url(id, '/borrador'), {}); }

  edit(id: number, texto: string, revision: number) {
    return this.http.put<TranscriptState>(this.url(id, '/resumen'), { texto, revision });
  }

  confirm(id: number, revision: number) {
    return this.http.post<TranscriptState>(this.url(id, '/confirmar'), { revision });
  }
}
