import { Component, input } from '@angular/core';

import { Guide } from './assistant-api';

const DESTINATIONS: Readonly<Record<string, string>> = Object.freeze({
  inicio: '/', panel_global: '/admin/tenants', clinicas: '/admin/clinicas',
  solicitudes: '/admin/tenant-requests', planes: '/admin/planes',
  pacientes_panel: '/admin/pacientes', usuarios_panel: '/admin/usuarios', reportes: '/admin/reportes',
  documentos_panel: '/admin/documentos', agenda: '/admin/agenda',
  inicio_medico: '/admin/inicio-medico', lista_espera: '/admin/lista-espera',
  resultados_laboratorio: '/admin/resultados-laboratorio',
  mediciones_laboratorio: '/admin/resultados-laboratorio',
  evolucion_laboratorio: '/admin/resultados-laboratorio',
  consultas: '/admin/consultas', mis_documentos: '/mis-documentos',
  mis_citas: '/mis-citas', especialistas: '/especialistas', panel_admin: '/admin/dashboard',
  roles_panel: '/admin/roles', medicos_panel: '/admin/medicos',
  vinculaciones_panel: '/admin/medicos/vinculaciones', mis_vinculaciones: '/mis-vinculaciones-medico',
  perfil_medico: '/mi-perfil-medico', fila_panel: '/admin/cola', mi_fila: '/mi-cola',
  mi_lista_espera: '/mi-lista-espera', consulta_virtual_panel: '/admin/consulta-virtual',
  teleconsulta_medico: '/admin/teleconsulta', teleconsulta_paciente: '/mis-citas',
  fichas: '/admin/fichas', solicitar_ficha: '/fichas/nueva', hce_panel: '/admin/pacientes',
  ordenes_laboratorio: '/admin/ordenes-laboratorio', alta_laboratorio: '/admin/resultados-laboratorio/nuevo',
  revision_laboratorio: '/admin/resultados-laboratorio/revision',
  fuentes_laboratorio: '/admin/resultados-laboratorio/fuentes',
  sincronizaciones_laboratorio: '/admin/resultados-laboratorio/sincronizaciones',
  medicamentos: '/admin/medicamentos', recetas_medico: '/admin/recetas', mis_recetas: '/recetas',
  tratamientos_medico: '/admin/tratamientos', mis_tratamientos: '/tratamientos',
  asistencia_tratamiento: '/ia-asistente', bitacora: '/admin/bitacora',
  suscripcion: '/admin/suscripcion', consumo: '/admin/consumo', baja: '/admin/solicitar-baja',
  configuracion_entidad: '/admin/configuracion-entidad', respaldos: '/admin/backups',
  pagos: '/pagos', triaje: '/pacientes/triage', notificaciones: '/notificaciones',
});

export function assistantDestination(id: string): string | undefined {
  return Object.hasOwn(DESTINATIONS, id) ? DESTINATIONS[id] : undefined;
}

export function assistantScreen(url: string): string {
  const path = url.split(/[?#]/)[0];
  if (/^\/admin\/pacientes\/\d+\/hce$/.test(path)) return 'hce_panel';
  if (/^\/pacientes\/\d+\/hce$/.test(path)) return 'mi_hce';
  if (/^\/admin\/pacientes\/\d+\/evolucion-laboratorio$/.test(path)) return 'evolucion_laboratorio';
  if (path === '/admin/notificaciones') return 'notificaciones';
  if (path === '/teleconsulta' || /^\/citas\/\d+\/teleconsulta$/.test(path)) return 'teleconsulta_paciente';
  return Object.keys(DESTINATIONS)
    .sort((a, b) => DESTINATIONS[b].length - DESTINATIONS[a].length)
    .find((id) => path === DESTINATIONS[id] || (id !== 'inicio' && path.startsWith(DESTINATIONS[id] + '/'))) ?? 'inicio';
}

@Component({
  selector: 'app-help-guides',
  templateUrl: './help-guides.html',
})
export class HelpGuides {
  readonly guides = input.required<Guide[]>();
}
