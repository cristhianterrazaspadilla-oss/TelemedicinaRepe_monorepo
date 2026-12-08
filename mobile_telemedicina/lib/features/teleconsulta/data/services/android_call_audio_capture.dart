import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:path_provider/path_provider.dart';

class AndroidCallAudioCapture {
  MediaRecorder? _recorder;
  Directory? _temporary;
  File? _file;

  Future<void> start() async {
    final cache = await getTemporaryDirectory();
    final temporary = await cache.createTemp('teleconsulta-audio-');
    final file = File(
      '${temporary.path}${Platform.pathSeparator}fragmento.mp4',
    );
    final recorder = MediaRecorder();
    try {
      await recorder.start(file.path, audioChannel: RecorderAudioChannel.INPUT);
    } catch (_) {
      await temporary.delete(recursive: true);
      rethrow;
    }
    _recorder = recorder;
    _file = file;
    _temporary = temporary;
  }

  Future<Uint8List?> stop({required bool keep}) async {
    final recorder = _recorder;
    final temporary = _temporary;
    final file = _file;
    _recorder = null;
    _temporary = null;
    _file = null;
    try {
      if (recorder == null || file == null) return null;
      await recorder.stop().timeout(const Duration(seconds: 4));
      if (!keep) return null;
      // El callback del plugin puede llegar antes de que Android cierre MediaMuxer.
      await Future<void>.delayed(const Duration(milliseconds: 300));
      if (!await file.exists()) return null;
      final length = await file.length();
      if (length == 0 || length > 5 * 1024 * 1024) return null;
      return await file.readAsBytes();
    } finally {
      if (temporary != null && await temporary.exists()) {
        await temporary.delete(recursive: true);
      }
    }
  }
}
