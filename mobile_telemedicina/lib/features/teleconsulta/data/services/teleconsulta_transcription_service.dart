import 'dart:typed_data';

import '../../../../core/config/api_config.dart';
import '../../../../core/network/api_client.dart';

class TeleconsultaTranscriptionService {
  TeleconsultaTranscriptionService(this.appointment);
  final int appointment;
  final _api = ApiClient();

  String get _path =>
      '${ApiConfig.baseUrl}/api/v1/citas/$appointment/teleconsulta/transcripcion';

  Future<Map<String, dynamic>> state(String client) async =>
      await _api.get('$_path?cliente=$client') as Map<String, dynamic>;

  Future<Map<String, dynamic>> consent(bool accepted, String client) async =>
      await _api.put(
            '$_path/consentimiento',
            body: {'acepta': accepted, 'cliente': client},
          )
          as Map<String, dynamic>;

  Future<void> upload(
    Uint8List audio,
    String client,
    String chunk,
    int epoch, {
    required int sequence,
    required int startMs,
    required int durationMs,
    required int uncertaintyMs,
  }) async {
    await _api.postAudio(
      '$_path/segmentos',
      audio,
      filename: 'fragmento.mp4',
      mimeType: 'audio/mp4',
      fields: {
        'cliente': client,
        'segmento': chunk,
        'epoca': '$epoch',
        'secuencia': '$sequence',
        'inicio_ms': '$startMs',
        'duracion_ms': '$durationMs',
        'incertidumbre_ms': '$uncertaintyMs',
      },
    );
  }

  Future<Map<String, dynamic>> draft() async =>
      await _api.post('$_path/borrador') as Map<String, dynamic>;

  Future<Map<String, dynamic>> edit(int revision, String text) async =>
      await _api.put(
            '$_path/resumen',
            body: {'revision': revision, 'texto': text},
          )
          as Map<String, dynamic>;

  Future<Map<String, dynamic>> confirm(int revision) async =>
      await _api.post('$_path/confirmar', body: {'revision': revision})
          as Map<String, dynamic>;
}
