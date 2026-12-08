import 'dart:typed_data';

import '../../../../core/config/api_config.dart';
import '../../../../core/network/api_client.dart';
import '../../domain/entities/laboratory_result.dart';
import '../models/laboratory_result_model.dart';

class LabMeasurementsService {
  final _api = ApiClient();

  String get _base => '${ApiConfig.baseUrl}/api/v1';
  String get _results => '$_base/resultados-laboratorio';
  String _measurement(int id) => '$_results/$id/mediciones';

  Future<List<Map<String, dynamic>>> exams() async {
    final data = await _api.get('$_base/ordenes-laboratorio/examenes') as List;
    return data.cast<Map<String, dynamic>>();
  }

  Future<List<Map<String, dynamic>>> patients(String name) async {
    final query = Uri(
      queryParameters: {'q': name, 'page_size': '10', 'estado': 'ACTIVO'},
    ).query;
    final data =
        await _api.get('$_base/pacientes?$query') as Map<String, dynamic>;
    return (data['items'] as List).cast<Map<String, dynamic>>();
  }

  Future<List<LaboratoryResult>> list(int patient, int page) async {
    final data = await _api.get('$_results?id_paciente=$patient&page=$page');
    return LaboratoryResultPageModel.fromJson(
      data as Map<String, dynamic>,
    ).items.map((item) => item.toEntity()).toList();
  }

  Future<LaboratoryResult> result(int id) async =>
      LaboratoryResultModel.fromJson(
        await _api.get('$_results/$id') as Map<String, dynamic>,
      ).toEntity();

  Future<LaboratoryResult> upload(
    Uint8List bytes,
    String name,
    String mime,
    Map<String, String> fields,
  ) async {
    final data = await _api.postFile(
      _results,
      bytes,
      field: 'archivo',
      filename: name,
      mimeType: mime,
      fields: fields,
    );
    return LaboratoryResultModel.fromJson(
      data as Map<String, dynamic>,
    ).toEntity();
  }

  Future<Map<String, dynamic>?> job(int id) async =>
      await _api.get(_measurement(id)) as Map<String, dynamic>?;

  Future<Map<String, dynamic>> extract(int id, bool retry) async =>
      await _api.post(
            '${_measurement(id)}/extraer',
            body: {'reintentar': retry},
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> save(
    int id,
    int revision,
    List<Map<String, dynamic>> rows,
  ) async =>
      await _api.put(
            '${_measurement(id)}/borrador',
            body: {'revision': revision, 'filas': rows},
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> identify(
    int id,
    int revision,
    String reason,
  ) async =>
      await _api.post(
            '${_measurement(id)}/identidad',
            body: {'revision': revision, 'motivo': reason},
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> confirm(
    int id,
    int revision,
    String operation,
  ) async =>
      await _api.post(
            '${_measurement(id)}/confirmar',
            body: {'revision': revision, 'operacion': operation},
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> rectify(
    int id,
    String measurement,
    int version,
    String operation,
    String reason,
    Map<String, dynamic> row,
  ) async =>
      await _api.post(
            '${_measurement(id)}/$measurement/rectificar',
            body: {
              'version': version,
              'operacion': operation,
              'motivo': reason,
              'fila': row,
            },
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> evolution(
    int patient, {
    String? parameter,
  }) async {
    final query = parameter == null
        ? ''
        : '?${Uri(queryParameters: {'parametro': parameter}).query}';
    return await _api.get(
          '$_base/pacientes/$patient/evolucion-laboratorio$query',
        )
        as Map<String, dynamic>;
  }
}
