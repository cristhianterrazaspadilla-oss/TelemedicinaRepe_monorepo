import { HttpClient, HttpContext } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { SKIP_AUTH_LOGOUT } from '../interceptors/auth.interceptor';
import { environment } from '../../../environments/environment';

export interface AccesoTeleconsulta {
  id_cita: number;
  rol: 'MEDICO' | 'PACIENTE';
  fecha: string | null;
  hora_inicio: string | null;
  hora_fin: string | null;
  estado: string | null;
  acceso: 'DISPONIBLE' | 'ANTES_DEL_HORARIO' | 'FUERA_DE_HORARIO' | 'PENDIENTE' | 'NO_DISPONIBLE' | 'FINALIZADA';
  medico: string;
  paciente: string;
  especialidad: string | null;
  clinica: string;
  id_paciente: number;
}

export const ESTADO_ACCESO: Record<AccesoTeleconsulta['acceso'], string> = {
  DISPONIBLE: 'Puedes acceder a la sala.',
  ANTES_DEL_HORARIO: 'La sala se habilita al comenzar el horario.',
  FUERA_DE_HORARIO: 'La cita está fuera del horario de acceso.',
  PENDIENTE: 'La cita sigue pendiente de confirmación.',
  NO_DISPONIBLE: 'La sala no está disponible.',
  FINALIZADA: 'La sala ya finalizó.',
};

@Injectable({ providedIn: 'root' })
export class TeleconsultaAccesoService {
  private readonly http = inject(HttpClient);
  consultar(id: number, mostrarErrorEnPantalla = false) {
    return this.http.get<AccesoTeleconsulta>(this.url(id) + '/teleconsulta/acceso', {
      context: new HttpContext().set(SKIP_AUTH_LOGOUT, mostrarErrorEnPantalla),
    });
  }

  entrar(id: number, rol: 'DOCTOR' | 'PACIENTE') {
    return this.http.post(this.url(id) + '/presencia', { rol, conectado: true }, {
      context: new HttpContext().set(SKIP_AUTH_LOGOUT, rol === 'PACIENTE'),
    });
  }

  private url(id: number): string {
    return environment.apiUrl + '/citas/' + id;
  }
}
