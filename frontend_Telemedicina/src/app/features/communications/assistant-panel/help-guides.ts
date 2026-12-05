import { Component, input, output } from '@angular/core';

import { Guide } from './assistant-api';

const DESTINATIONS: Readonly<Record<string, string>> = Object.freeze({
  inicio: '/', panel_global: '/admin/tenants', clinicas: '/admin/clinicas',
  solicitudes: '/admin/tenant-requests', reportes: '/admin/reportes',
  documentos_panel: '/admin/documentos', agenda: '/admin/agenda',
  inicio_medico: '/admin/inicio-medico', lista_espera: '/admin/lista-espera',
  resultados_laboratorio: '/admin/resultados-laboratorio',
  mediciones_laboratorio: '/admin/resultados-laboratorio',
  evolucion_laboratorio: '/admin/resultados-laboratorio',
  consultas: '/admin/consultas', mis_documentos: '/mis-documentos',
  mis_citas: '/mis-citas', especialistas: '/especialistas', panel_admin: '/admin/dashboard',
});

export function assistantDestination(id: string): string | undefined {
  return Object.hasOwn(DESTINATIONS, id) ? DESTINATIONS[id] : undefined;
}

export function assistantScreen(url: string): string {
  const path = url.split(/[?#]/)[0];
  return Object.keys(DESTINATIONS).find((id) =>
    path === DESTINATIONS[id] || (id !== 'inicio' && path.startsWith(DESTINATIONS[id] + '/')),
  ) ?? 'inicio';
}

@Component({
  selector: 'app-help-guides',
  templateUrl: './help-guides.html',
})
export class HelpGuides {
  readonly guides = input.required<Guide[]>();
  readonly navigate = output<string>();
  protected readonly destination = assistantDestination;
}
