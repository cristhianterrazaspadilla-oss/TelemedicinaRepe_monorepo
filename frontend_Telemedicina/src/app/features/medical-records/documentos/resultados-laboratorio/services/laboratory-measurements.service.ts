import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { environment } from '../../../../../../environments/environment';
import { Evolution, Job, Measurement, Row } from '../models/laboratory-measurements.models';

export function laboratoryError(error: unknown): string {
  const detail: unknown = error instanceof HttpErrorResponse ? error.error?.detail : null;
  return typeof detail === 'string' ? detail : 'No se pudo completar la operación. Revisa los datos y vuelve a intentar.';
}

function rowBody(row: Measurement): Row {
  const { unidad_normalizada, ...body } = row;
  return body;
}

@Injectable({ providedIn: 'root' })
export class LaboratoryMeasurementsService {
  private readonly http = inject(HttpClient);
  private get base() { return environment.apiUrl + '/api/v1'; }

  private path(id: number) { return this.base + '/resultados-laboratorio/' + id + '/mediciones'; }

  read(id: number) {
    return this.http.get<Job | null>(this.path(id));
  }

  start(id: number, reintentar: boolean) {
    return this.http.post<Job>(this.path(id) + '/extraer', { reintentar });
  }

  save(id: number, revision: number, rows: Measurement[]) {
    return this.http.put<Job>(this.path(id) + '/borrador', { revision, filas: rows.map(rowBody) });
  }

  verify(id: number, revision: number, motivo: string) {
    return this.http.post<Job>(this.path(id) + '/identidad', { revision, motivo });
  }

  confirm(id: number, revision: number, operacion: string) {
    return this.http.post<Job>(this.path(id) + '/confirmar', { revision, operacion });
  }

  rectify(id: number, fila: Measurement, version: number, motivo: string, operacion: string) {
    return this.http.post<Job>(this.path(id) + '/' + fila.id + '/rectificar', {
      version, motivo, operacion, fila: rowBody(fila),
    });
  }

  evolution(patient: number, filters: Record<string, string>) {
    const params = new HttpParams({ fromObject: Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) });
    return this.http.get<Evolution>(this.base + '/pacientes/' + patient + '/evolucion-laboratorio', { params });
  }
}
