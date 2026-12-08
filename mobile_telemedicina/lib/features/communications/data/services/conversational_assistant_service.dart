import 'dart:typed_data';

import '../../../../core/config/api_config.dart';
import '../../../../core/network/api_client.dart';

class ConversationalAssistantService {
  final ApiClient _api;

  ConversationalAssistantService({ApiClient? api}) : _api = api ?? ApiClient();

  String get _base => '${ApiConfig.baseUrl}/api/v1/asistente';

  Future<Map<String, dynamic>> help(
    String screen, {
    String? text,
    String? topic,
    int? page,
    String? context,
  }) async =>
      (await _api.post(
            '$_base/ayuda',
            body: {
              'pantalla': screen,
              'contexto': context,
              if (text != null) 'mensaje': text,
              if (topic != null) 'tema': topic,
              if (page != null) 'pagina': page,
            },
          ))
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> start() async =>
      (await _api.post('$_base/reservas', body: {})) as Map<String, dynamic>;

  Future<Map<String, dynamic>> read(String id) async =>
      (await _api.get('$_base/reservas/$id')) as Map<String, dynamic>;

  Future<void> close(String id) async {
    await _api.delete('$_base/reservas/$id');
  }

  Future<Map<String, dynamic>> message(
    Map<String, dynamic> booking,
    String text,
  ) => _booking(booking, 'mensaje', {
    'revision': booking['revision'],
    'mensaje': text,
  });

  Future<Map<String, dynamic>> search(
    Map<String, dynamic> booking,
    Map<String, dynamic> preferences,
  ) => _booking(booking, 'buscar', {
    'revision': booking['revision'],
    'preferencias': preferences,
  });

  Future<Map<String, dynamic>> propose(
    Map<String, dynamic> booking,
    String id,
  ) => _booking(booking, 'propuesta', {
    'revision': booking['revision'],
    'opcion_id': id,
  });

  Future<Map<String, dynamic>> confirm(
    Map<String, dynamic> booking,
    String id,
  ) => _booking(booking, 'confirmar', {'propuesta_id': id});

  Future<Map<String, dynamic>> _booking(
    Map<String, dynamic> booking,
    String action,
    Map<String, dynamic> body,
  ) async =>
      (await _api.post('$_base/reservas/${booking['id']}/$action', body: body))
          as Map<String, dynamic>;

  Future<String> dictate(Uint8List bytes) async {
    final response =
        await _api.postAudio(
              '$_base/transcribir',
              bytes,
              filename: 'dictado.wav',
              mimeType: 'audio/wav',
            )
            as Map;
    return response['texto'] as String;
  }

  Future<Map<String, dynamic>> checkVideo(int id) async =>
      await _api.get(
            '${ApiConfig.baseUrl}/api/v1/citas/$id/teleconsulta/acceso',
          )
          as Map<String, dynamic>;
}
