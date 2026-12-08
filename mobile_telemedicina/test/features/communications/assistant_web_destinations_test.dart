import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_telemedicina/features/communications/presentation/controllers/assistant_web_destinations.dart';

void main() {
  const origin = 'https://192.168.0.9:4200';

  test('reconoce el rol MEDICO del contrato de acceso CU15', () {
    final doctor = assistantVideoAction('MEDICO');
    expect(
      assistantWebDestination(origin, doctor!, appointment: 12)?.path,
      '/admin/teleconsulta/12',
    );
    expect(assistantVideoAction('PACIENTE'), 'teleconsulta_paciente');
    expect(assistantVideoAction('RECEPCION'), isNull);
  });

  test('el navegador recibe un destino exacto sin credenciales', () {
    final doctor = assistantWebDestination(
      origin,
      'teleconsulta_medico',
      appointment: 41,
    );
    final patient = assistantWebDestination(
      origin,
      'teleconsulta_paciente',
      appointment: 41,
    );
    expect(doctor.toString(), '$origin/admin/teleconsulta/41');
    expect(patient.toString(), '$origin/citas/41/teleconsulta');
    expect(doctor!.hasQuery, isFalse);
    expect(doctor.userInfo, isEmpty);
    expect(
      assistantWebDestination(origin, 'teleconsulta_medico', appointment: 0),
      isNull,
    );
  });

  test('la versión web solo abre destinos registrados y orígenes válidos', () {
    expect(
      assistantWebDestination(origin, 'usuarios_panel')?.path,
      '/admin/usuarios',
    );
    expect(assistantWebDestination(origin, 'https://ejemplo.com'), isNull);
    expect(
      assistantWebDestination('http://192.168.0.9', 'usuarios_panel'),
      isNull,
    );
    expect(
      assistantWebDestination('https://usuario@ejemplo.com', 'usuarios_panel'),
      isNull,
    );
    expect(
      assistantWebDestination('$origin?token=x', 'usuarios_panel'),
      isNull,
    );
    expect(
      assistantWebDestination('http://127.0.0.1:4217', 'usuarios_panel')?.path,
      '/admin/usuarios',
    );
  });
}
