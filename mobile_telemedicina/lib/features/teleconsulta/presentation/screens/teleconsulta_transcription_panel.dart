import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/network/api_exceptions.dart';
import '../../../../core/network/operation_id.dart';
import '../../../auth/presentation/controllers/auth_controller.dart';
import '../../data/services/android_call_audio_capture.dart';
import '../../data/services/teleconsulta_transcription_service.dart';

class TeleconsultaTranscriptionPanel extends StatefulWidget {
  const TeleconsultaTranscriptionPanel({
    super.key,
    required this.appointment,
    this.microphone,
  });
  final int appointment;
  final bool Function()? microphone;

  @override
  State<TeleconsultaTranscriptionPanel> createState() =>
      _TeleconsultaTranscriptionPanelState();
}

class _TeleconsultaTranscriptionPanelState
    extends State<TeleconsultaTranscriptionPanel>
    with WidgetsBindingObserver {
  late final _api = TeleconsultaTranscriptionService(widget.appointment);
  final _capture = AndroidCallAudioCapture();
  final _text = TextEditingController();
  final _client = operationId();
  Timer? _poll;
  Timer? _cut;
  Map<String, dynamic>? _state;
  bool _busy = false;
  bool _polling = false;
  bool _recording = false;
  bool _changingRecorder = false;
  int _uploads = 0;
  int _sequence = 0;
  int _generation = 0;
  final _clock = Stopwatch()..start();
  int? _sampledAt;
  int _estimatedRoomMs = 0;
  int _uncertainty = 0;
  int _startedAt = 0;
  int _captureStart = 0;
  int _captureUncertainty = 0;
  bool _localConsent = false;
  bool _closed = false;
  bool _foreground = true;
  int _cycle = 0;
  String _error = '';
  String? _account;
  bool get _inside => widget.microphone != null;
  bool get _compatible =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _poll = Timer.periodic(const Duration(seconds: 2), (_) {
      if (_inside || (_state?['pendientes'] as int? ?? 0) > 0) {
        if (_recording && !_clockValid()) unawaited(_stop());
        unawaited(_refresh());
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) unawaited(_refresh());
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final account = context.watch<AuthController>().assistantAccountKey;
    if (_account == account) return;
    _generation++;
    if (_account != null) {
      _localConsent = false;
      _state = null;
      _text.clear();
      unawaited(_stop());
    }
    _account = account;
  }

  @override
  void didUpdateWidget(covariant TeleconsultaTranscriptionPanel oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.microphone?.call() == false && _recording) unawaited(_stop());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _foreground = state == AppLifecycleState.resumed;
    if (!_foreground) unawaited(_stop());
  }

  @override
  void dispose() {
    _closed = true;
    _localConsent = false;
    _poll?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    unawaited(_stop());
    _text.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    if (_polling || _busy || _account == null) return;
    _polling = true;
    final generation = _generation;
    final sentAt = _clock.elapsedMilliseconds;
    try {
      final state = await _api.state(_client);
      if (mounted && generation == _generation) _apply(state, sentAt);
    } on ApiException catch (error) {
      if (!mounted || generation != _generation) return;
      await _stop();
      if (mounted && error.statusCode != 404) {
        setState(
          () => _error =
              'No se pudo comprobar la transcripción. La llamada puede continuar.',
        );
      }
    } finally {
      _polling = false;
    }
  }

  void _apply(Map<String, dynamic> state, int sentAt) {
    final old = _state;
    if ((state['epoca'] as int) < (old?['epoca'] as int? ?? 0)) return;
    final receivedAt = _clock.elapsedMilliseconds;
    final halfRtt = ((receivedAt - sentAt) / 2).ceil();
    _sampledAt = halfRtt <= 3500 ? receivedAt : null;
    _estimatedRoomMs = (state['transcurrido_ms'] as int) + halfRtt;
    _uncertainty = halfRtt + 100;
    setState(() {
      _state = state;
      if (state['activa'] == true && state['captura_propia'] != true)
        _localConsent = false;
      if (old?['revision'] != state['revision'])
        _text.text = state['resumen'] as String? ?? '';
    });
    if (state['captura_propia'] != true ||
        !_clockValid() ||
        old != null && old['epoca'] != state['epoca']) {
      unawaited(_stop());
    } else {
      unawaited(_record());
    }
  }

  Future<void> _run(
    Future<Map<String, dynamic>> Function() action, {
    bool? consent,
  }) async {
    if (_busy || _account == null) return;
    if (consent == false) {
      _localConsent = false;
      unawaited(_stop());
    }
    if (!mounted) return;
    final account = _account;
    _generation++;
    final sentAt = _clock.elapsedMilliseconds;
    setState(() {
      _busy = true;
      _error = '';
    });
    try {
      final result = await action();
      if (!mounted || account != _account) return;
      if (consent != null) _localConsent = consent;
      _apply(result, sentAt);
    } catch (error) {
      if (mounted && account == _account) setState(() => _error = '$error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  bool _clockValid() =>
      _sampledAt != null && _clock.elapsedMilliseconds - _sampledAt! <= 8000;

  bool _allowed() =>
      !_closed &&
      _localConsent &&
      _foreground &&
      _compatible &&
      _account != null &&
      _state?['captura_propia'] == true &&
      _clockValid() &&
      widget.microphone?.call() == true;

  Future<void> _record() async {
    if (!_allowed() || _recording || _changingRecorder) return;
    _changingRecorder = true;
    final cycle = _cycle;
    try {
      await _capture.start();
      if (!_allowed() || cycle != _cycle) {
        await _capture.stop(keep: false);
        return;
      }
      _startedAt = _clock.elapsedMilliseconds;
      _captureStart = _estimatedRoomMs + _startedAt - _sampledAt!;
      _captureUncertainty = _uncertainty;
      _sequence++;
      setState(() => _recording = true);
      _cut = Timer(
        const Duration(seconds: 13),
        () => unawaited(_stop(send: true)),
      );
    } catch (_) {
      if (mounted) {
        setState(() {
          _localConsent = false;
          _error =
              'No se pudo capturar audio en este dispositivo. La llamada continúa.';
        });
      }
    } finally {
      _changingRecorder = false;
    }
  }

  Future<void> _stop({bool send = false}) async {
    final cycle = ++_cycle;
    _cut?.cancel();
    if (_changingRecorder || !_recording) return;
    _changingRecorder = true;
    _recording = false;
    if (mounted && !_closed) setState(() {});
    final epoch = _state?['epoca'] as int?;
    final generation = _generation;
    final duration = _clock.elapsedMilliseconds - _startedAt;
    final canSend = send && _uploads < 3 && duration > 0 && duration <= 20000;
    try {
      final audio = await _capture.stop(keep: canSend);
      if (canSend &&
          audio != null &&
          epoch != null &&
          _allowed() &&
          cycle == _cycle &&
          _state?['epoca'] == epoch) {
        _uploads++;
        unawaited(
          _api
              .upload(
                audio,
                _client,
                operationId(),
                epoch,
                sequence: _sequence,
                startMs: _captureStart,
                durationMs: duration,
                uncertaintyMs: _captureUncertainty,
              )
              .catchError((Object _) {
                if (mounted &&
                    !_closed &&
                    generation == _generation &&
                    _state?['epoca'] == epoch) {
                  setState(
                    () => _error =
                        'Un fragmento no se transcribió. La transcripción puede quedar incompleta.',
                  );
                }
              })
              .whenComplete(() => _uploads--),
        );
      } else if (send && mounted && !_closed && cycle == _cycle) {
        setState(
          () => _error =
              'Se omitió un fragmento. La transcripción puede quedar incompleta.',
        );
      }
    } catch (_) {
      if (mounted && !_closed)
        setState(() => _error = 'Se interrumpió un fragmento de audio.');
    } finally {
      _changingRecorder = false;
      if (send && _allowed() && cycle == _cycle) unawaited(_record());
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = _state;
    final inHistory = !_inside;
    final segments = state?['segmentos'] as List? ?? [];
    final summary = state?['resumen'] as String?;
    final published = state?['confirmado_en'] != null;
    final doctor = state?['rol'] == 'DOCTOR';
    final revision = state?['revision'] as int? ?? 0;
    final pending = state?['pendientes'] as int? ?? 0;
    final missing = state?['faltantes'] as int? ?? 0;
    if (!inHistory && (state == null || state['habilitada'] != true)) {
      return _error.isEmpty ? const SizedBox.shrink() : Text(_error);
    }
    if (!inHistory) {
      final consented = state?['consentimiento_propio'] == true;
      return Material(
        color: Theme.of(context).colorScheme.surface,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                _recording
                    ? 'Transcripción activa · micrófono local'
                    : state?['activa'] == true &&
                          state?['captura_propia'] != true
                    ? 'La captura de tu voz está asignada a otro dispositivo'
                    : consented
                    ? 'Captura en pausa'
                    : 'Transcripción opcional',
              ),
              if (!_compatible)
                const Text(
                  'La captura de audio de esta plataforma requiere la sala web. Puedes continuar la llamada sin transcribir.',
                ),
              if (_compatible)
                const Text(
                  'Requiere la aceptación de ambos. El audio se envía para transcribir y se conserva el texto.',
                ),
              Wrap(
                spacing: 8,
                children: [
                  if (_compatible && !_localConsent)
                    TextButton(
                      onPressed: _busy
                          ? null
                          : () => _run(
                              () => _api.consent(true, _client),
                              consent: true,
                            ),
                      child: Text(
                        consented
                            ? 'Reanudar en este dispositivo'
                            : 'Aceptar transcripción',
                      ),
                    ),
                  if (consented)
                    TextButton(
                      onPressed: _busy
                          ? null
                          : () => _run(
                              () => _api.consent(false, _client),
                              consent: false,
                            ),
                      child: const Text('Retirar consentimiento'),
                    ),
                ],
              ),
              if (_error.isNotEmpty) Text(_error),
            ],
          ),
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (_error.isNotEmpty) Text(_error),
        if (pending > 0)
          Text(
            'Procesando $pending fragmento(s) recibido(s) antes del cierre.',
          ),
        if (missing > 0)
          Text('$missing fragmento(s) descartado(s) o sin texto.'),
        if ((state == null ||
                state['finalizada'] != true ||
                segments.isEmpty) &&
            pending == 0)
          const Text('Aún no hay transcripción disponible para esta cita.'),
        if (segments.isNotEmpty) ...[
          const Text(
            'Transcripción parcial. Pueden faltar intervalos sin audio recibido o reconocido.',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          for (final segment in segments)
            ListTile(
              title: Text(segment['rol'] == 'DOCTOR' ? 'Médico' : 'Paciente'),
              subtitle: Text(
                [
                  if (segment['inicio_ms'] case final int start)
                    'Aprox. ${start / 1000} s',
                  if (segment['solapamiento'] == true) 'Posible solapamiento',
                  '${segment['texto']}',
                ].join(' · '),
              ),
            ),
        ],
        if (published) ...[
          const Text('Resumen confirmado'),
          Text(summary ?? ''),
        ],
        if (!published && state?['finalizada'] == true && segments.isNotEmpty)
          if (doctor) ...[
            if (summary == null)
              FilledButton(
                onPressed: _busy || pending > 0 ? null : () => _run(_api.draft),
                child: const Text('Generar borrador'),
              ),
            if (summary != null) ...[
              TextField(
                controller: _text,
                onChanged: (_) => setState(() {}),
                maxLength: 8000,
                maxLines: 6,
                decoration: const InputDecoration(
                  labelText: 'Borrador de resumen',
                ),
              ),
              TextButton(
                onPressed:
                    _busy ||
                        _text.text.trim().isEmpty ||
                        _text.text.trim() == summary
                    ? null
                    : () => _run(() => _api.edit(revision, _text.text.trim())),
                child: const Text('Guardar revisión'),
              ),
              FilledButton(
                onPressed: _busy || _text.text.trim() != summary
                    ? null
                    : () => _run(() => _api.confirm(revision)),
                child: const Text('Confirmar y publicar'),
              ),
            ],
          ] else
            const Text('El resumen sigue pendiente de confirmación médica.'),
        TextButton(
          onPressed: _busy ? null : _refresh,
          child: const Text('Actualizar'),
        ),
      ],
    );
  }
}

class TeleconsultaRecordsScreen extends StatelessWidget {
  const TeleconsultaRecordsScreen({super.key, required this.appointment});
  final int appointment;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Transcripción y resumen')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [TeleconsultaTranscriptionPanel(appointment: appointment)],
    ),
  );
}
