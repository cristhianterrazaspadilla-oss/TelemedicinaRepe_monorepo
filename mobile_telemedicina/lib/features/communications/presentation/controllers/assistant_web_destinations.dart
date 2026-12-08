// Angular performs its own route guards and backend authorization after opening.
const assistantWebRoutes = <String, String>{
  'panel_global': '/admin/tenants',
  'clinicas': '/admin/clinicas',
  'solicitudes': '/admin/tenant-requests',
  'planes': '/admin/planes',
  'pacientes_panel': '/admin/pacientes',
  'usuarios_panel': '/admin/usuarios',
  'documentos_panel': '/admin/documentos',
  'agenda': '/admin/agenda',
  'inicio_medico': '/admin/inicio-medico',
  'lista_espera': '/admin/lista-espera',
  'consultas': '/admin/consultas',
  'panel_admin': '/admin/dashboard',
  'roles_panel': '/admin/roles',
  'medicos_panel': '/admin/medicos',
  'vinculaciones_panel': '/admin/medicos/vinculaciones',
  'mis_vinculaciones': '/mis-vinculaciones-medico',
  'perfil_medico': '/mi-perfil-medico',
  'consulta_virtual_panel': '/admin/consulta-virtual',
  'hce_panel': '/admin/pacientes',
  'resultados_laboratorio': '/admin/resultados-laboratorio',
  'mediciones_laboratorio': '/admin/resultados-laboratorio',
  'evolucion_laboratorio': '/admin/resultados-laboratorio',
  'alta_laboratorio': '/admin/resultados-laboratorio/nuevo',
  'revision_laboratorio': '/admin/resultados-laboratorio/revision',
  'ordenes_laboratorio': '/admin/ordenes-laboratorio',
  'fuentes_laboratorio': '/admin/resultados-laboratorio/fuentes',
  'sincronizaciones_laboratorio':
      '/admin/resultados-laboratorio/sincronizaciones',
  'medicamentos': '/admin/medicamentos',
  'recetas_medico': '/admin/recetas',
  'tratamientos_medico': '/admin/tratamientos',
  'bitacora': '/admin/bitacora',
  'suscripcion': '/admin/suscripcion',
  'consumo': '/admin/consumo',
  'baja': '/admin/solicitar-baja',
  'configuracion_entidad': '/admin/configuracion-entidad',
  'respaldos': '/admin/backups',
};

Uri? assistantWebDestination(
  String configuredOrigin,
  String action, {
  int? appointment,
}) {
  final root = Uri.tryParse(configuredOrigin);
  if (root == null ||
      root.host.isEmpty ||
      root.userInfo.isNotEmpty ||
      root.hasQuery ||
      root.hasFragment ||
      (root.path.isNotEmpty && root.path != '/')) {
    return null;
  }
  final local =
      root.scheme == 'http' && {'localhost', '127.0.0.1'}.contains(root.host);
  if (root.scheme != 'https' && !local) return null;
  final path = switch (action) {
    'teleconsulta_medico' when appointment != null && appointment > 0 =>
      '/admin/teleconsulta/$appointment',
    'teleconsulta_paciente' when appointment != null && appointment > 0 =>
      '/citas/$appointment/teleconsulta',
    _ => assistantWebRoutes[action],
  };
  return path == null ? null : root.replace(path: path);
}

String? assistantVideoAction(Object? appointmentRole) =>
    switch (appointmentRole) {
      'MEDICO' => 'teleconsulta_medico',
      'PACIENTE' => 'teleconsulta_paciente',
      _ => null,
    };
