import 'dart:async';

import 'package:flutter/foundation.dart'
    show TargetPlatform, defaultTargetPlatform, kIsWeb;
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../analytics/reportes/data/services/report_voice_recorder_impl.dart';
import '../../../appointments/presentation/screens/mis_citas_screen.dart';
import '../../../auth/presentation/controllers/auth_controller.dart';
import '../../../medical_records/presentation/screens/lab_clinical_results_screen.dart';
import '../../../teleconsulta/presentation/screens/videollamada_movil_screen.dart';
import '../controllers/assistant_web_destinations.dart';
import '../controllers/conversational_assistant_controller.dart';

class ConversationalAssistantScreen extends StatefulWidget {
  const ConversationalAssistantScreen({super.key});

  @override
  State<ConversationalAssistantScreen> createState() =>
      _ConversationalAssistantScreenState();
}

class _ConversationalAssistantScreenState
    extends State<ConversationalAssistantScreen>
    with WidgetsBindingObserver {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _recorder = ReportVoiceRecorderImpl();
  Timer? _limit;
  bool _recording = false;
  bool _processing = false;
  bool _newMessages = false;
  bool _opening = false;
  String? _account;
  int _voiceEpoch = 0;
  String _localError = '';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final account = context.watch<AuthController>().assistantAccountKey;
    if (account == _account) return;
    _account = account;
    unawaited(_cancelVoice());
    _input.clear();
    _localError = '';
    if (account != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && account == _account)
          unawaited(
            context.read<ConversationalAssistantController>().init('inicio'),
          );
      });
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed)
      unawaited(_cancelVoice(update: true));
  }

  @override
  void dispose() {
    _voiceEpoch++;
    WidgetsBinding.instance.removeObserver(this);
    _limit?.cancel();
    unawaited(_recorder.dispose());
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _cancelVoice({bool update = false}) async {
    _voiceEpoch++;
    _limit?.cancel();
    if (_recording || _processing) {
      _recording = _processing = false;
      try {
        await _recorder.cancel();
      } catch (_) {}
    }
    if (update && mounted) setState(() {});
  }

  Future<void> _dictate(ConversationalAssistantController assistant) async {
    if (_processing || assistant.busy) return;
    if (!_recording) {
      final epoch = ++_voiceEpoch;
      setState(() {
        _processing = true;
        _localError = '';
      });
      try {
        await _recorder.start(
          onFailure: (_) {
            if (mounted && epoch == _voiceEpoch) {
              unawaited(_cancelVoice(update: true));
              setState(
                () => _localError =
                    'El dictado se interrumpió. Puedes escribir o reintentar.',
              );
            }
          },
        );
        if (!mounted || epoch != _voiceEpoch) {
          try {
            await _recorder.cancel();
          } catch (_) {}
          return;
        }
        setState(() => _recording = true);
        _limit = Timer(const Duration(seconds: 45), () {
          if (mounted && _recording) unawaited(_dictate(assistant));
        });
      } catch (error) {
        if (mounted && epoch == _voiceEpoch)
          setState(() => _localError = '$error');
      } finally {
        if (mounted && epoch == _voiceEpoch)
          setState(() => _processing = false);
      }
      return;
    }
    _limit?.cancel();
    final epoch = _voiceEpoch;
    setState(() {
      _recording = false;
      _processing = true;
    });
    try {
      final audio = await _recorder.stop();
      if (!mounted || epoch != _voiceEpoch) return;
      final text = await assistant.api.dictate(audio.bytes);
      if (mounted && epoch == _voiceEpoch) {
        final combined = [
          _input.text.trim(),
          text.trim(),
        ].where((part) => part.isNotEmpty).join(' ');
        _input.value = TextEditingValue(
          text: combined,
          selection: TextSelection.collapsed(offset: combined.length),
        );
      }
    } catch (error) {
      if (mounted && epoch == _voiceEpoch)
        setState(() => _localError = '$error');
    } finally {
      if (mounted && epoch == _voiceEpoch) setState(() => _processing = false);
    }
  }

  Future<void> _track(Future<void> Function() command) async {
    final follow = !_scroll.hasClients || _scroll.position.extentAfter < 80;
    await command();
    if (!mounted) return;
    if (follow) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _bottom());
    } else {
      setState(() => _newMessages = true);
    }
  }

  void _bottom() {
    if (!mounted || !_scroll.hasClients) return;
    if (_newMessages) setState(() => _newMessages = false);
    _scroll.jumpTo(_scroll.position.maxScrollExtent);
  }

  Future<void> _send(ConversationalAssistantController assistant) async {
    final text = _input.text.trim();
    if (text.isEmpty || _recording || _processing || assistant.busy) return;
    _input.clear();
    await _track(() => assistant.send(text));
  }

  static const _routes = {
    'inicio': '/home',
    'mis_documentos': '/mis-documentos',
    'especialistas': '/especialistas',
    'mi_lista_espera': '/lista-espera',
    'mi_fila': '/mi-cola',
    'fila_panel': '/cola',
    'reportes': '/analytics',
    'mis_recetas': '/recetas',
    'mis_tratamientos': '/tratamientos',
    'asistencia_tratamiento': '/ai-assistant',
    'solicitar_ficha': '/fichas/nueva',
    'fichas': '/fichas',
    'pagos': '/pagos',
    'triaje': '/triage',
    'notificaciones': '/notificaciones',
  };
  static const _labActions = {
    'resultados_laboratorio',
    'mediciones_laboratorio',
    'evolucion_laboratorio',
    'alta_laboratorio',
    'revision_laboratorio',
  };
  static const _videoActions = {'teleconsulta_medico', 'teleconsulta_paciente'};
  static const _web = String.fromEnvironment('TELEMEDICINA_WEB_URL');

  bool get _nativeLab => {
    'medico',
    'médico',
  }.contains(context.read<AuthController>().userRole?.toLowerCase());

  bool _webOnly(Map<String, dynamic> action) =>
      action['tipo'] == 'abrir' &&
      assistantWebRoutes.containsKey(action['id']) &&
      !(_nativeLab && _labActions.contains(action['id']));

  bool _canRender(Map<String, dynamic> action) {
    final id = action['id'];
    return action['tipo'] == 'orientar' ||
        action['tipo'] == 'reservar' ||
        id == 'mis_citas' ||
        _routes.containsKey(id) ||
        (_nativeLab && _labActions.contains(id)) ||
        (_videoActions.contains(id) && action['cita_id'] is int) ||
        _webOnly(action);
  }

  Future<void> _action(
    ConversationalAssistantController assistant,
    Map<String, dynamic> action,
  ) async {
    if (_opening || assistant.busy || _recording || _processing) return;
    final id = action['id'] as String;
    switch (action['tipo']) {
      case 'orientar':
        await _track(() => assistant.topic(id));
        return;
      case 'reservar':
        await _track(assistant.startBooking);
        return;
    }
    if (_videoActions.contains(id)) {
      final appointment = action['cita_id'];
      if (appointment is int && appointment > 0)
        await _video(assistant, appointment);
    } else if (id == 'mis_citas') {
      final filters = action['filtros'] as Map?;
      await Navigator.push(
        context,
        MaterialPageRoute<void>(
          builder: (_) => MisCitasScreen(
            filterDate: filters?['fecha'] as String?,
            filterFrom: filters?['desde'] as String?,
            filterStatus: filters?['estado'] as String?,
          ),
        ),
      );
    } else if (_nativeLab && _labActions.contains(id)) {
      await Navigator.push(
        context,
        MaterialPageRoute<void>(
          builder: (_) => const LabClinicalResultsScreen(),
        ),
      );
    } else if (_routes[id] case final String route) {
      await Navigator.pushNamed(context, route);
    } else if (action['tipo'] == 'abrir' &&
        assistantWebRoutes.containsKey(id)) {
      await _confirmWeb(id);
    }
  }

  Future<void> _video(
    ConversationalAssistantController assistant,
    int id,
  ) async {
    setState(() {
      _opening = true;
      _localError = '';
    });
    final account = _account;
    try {
      final video = await assistant.api.checkVideo(id);
      if (!mounted || account != _account) return;
      if (video['id_cita'] != id || video['acceso'] != 'DISPONIBLE') {
        setState(
          () => _localError =
              'La videoconsulta no está disponible ahora. Consulta su horario y estado.',
        );
        return;
      }
      final roleAction = assistantVideoAction(video['rol']);
      if (roleAction == 'teleconsulta_medico') {
        final yes = await showDialog<bool>(
          context: context,
          builder: (dialog) => AlertDialog(
            title: const Text('Abrir sala del médico'),
            content: const Text(
              'Se abrirá la cita exacta en el navegador. Si pide acceso, inicia sesión con la misma cuenta y clínica. Si hay otra cuenta activa en Angular, cámbiala allí.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialog, false),
                child: const Text('Cancelar'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(dialog, true),
                child: const Text('Abrir web'),
              ),
            ],
          ),
        );
        if (yes == true && mounted && account == _account)
          await _openWeb(roleAction!, appointment: id);
      } else if (roleAction == 'teleconsulta_paciente') {
        if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
          final choice = await showDialog<String>(
            context: context,
            builder: (dialog) => AlertDialog(
              title: const Text('Entrar a la videoconsulta'),
              content: const Text(
                'La transcripción de esta plataforma requiere la sala web. Puedes usar la sala móvil sin transcribir.',
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialog),
                  child: const Text('Cancelar'),
                ),
                TextButton(
                  onPressed: () => Navigator.pop(dialog, 'movil'),
                  child: const Text('Sala móvil'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(dialog, 'web'),
                  child: const Text('Abrir web'),
                ),
              ],
            ),
          );
          if (!mounted || account != _account || choice == null) return;
          if (choice == 'web') {
            await _openWeb(roleAction!, appointment: id);
            return;
          }
        }
        await Navigator.push(
          context,
          MaterialPageRoute<void>(
            builder: (_) => VideollamadaMovilScreen(
              idCita: id,
              codigoFicha: 'Cita $id',
              medicoNombre: '${video['medico']}',
              pacienteNombre: '${video['paciente']}',
              clinicaNombre: '${video['clinica']}',
              especialidad: '${video['especialidad'] ?? 'Teleconsulta'}',
            ),
          ),
        );
      }
    } catch (error) {
      if (mounted && account == _account)
        setState(() => _localError = '$error');
    } finally {
      if (mounted) setState(() => _opening = false);
    }
  }

  Future<void> _confirmWeb(String action) async {
    final account = _account;
    final approved = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Abrir la versión web'),
        content: const Text(
          'Angular comprobará el acceso con la sesión del navegador. Usa la misma cuenta y clínica.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Abrir web'),
          ),
        ],
      ),
    );
    if (approved == true && mounted && account == _account)
      await _openWeb(action);
  }

  Future<void> _openWeb(String action, {int? appointment}) async {
    final url = assistantWebDestination(_web, action, appointment: appointment);
    if (url == null) {
      setState(
        () => _localError = 'Configura la URL de Angular para este entorno.',
      );
      return;
    }
    try {
      final opened = await launchUrl(url, mode: LaunchMode.externalApplication);
      if (!opened && mounted)
        setState(() => _localError = 'El navegador no pudo abrir la pantalla.');
    } catch (_) {
      if (mounted)
        setState(() => _localError = 'El navegador no pudo abrir la pantalla.');
    }
  }

  List<Widget> _buttons(
    ConversationalAssistantController assistant,
    dynamic actions,
  ) => [
    for (final action in (actions as List? ?? []).cast<Map<String, dynamic>>())
      if (_canRender(action))
        ActionChip(
          label: Text(
            '${action['etiqueta']}${_webOnly(action) ? ' · Web' : ''}',
          ),
          onPressed: assistant.busy || _opening
              ? null
              : () => _action(assistant, action),
        ),
  ];

  Future<void> _preferences(ConversationalAssistantController assistant) async {
    final booking = assistant.booking;
    if (booking == null) return;
    final next = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _BookingPreferences(booking: booking),
    );
    if (!mounted || next == null) return;
    await _track(() => assistant.search(next));
  }

  @override
  Widget build(BuildContext context) {
    final assistant = context.watch<ConversationalAssistantController>();
    if (_account == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Asistente')),
        body: const Center(
          child: Text('Inicia sesión para usar el asistente.'),
        ),
      );
    }
    final booking = assistant.booking;
    final proposal = booking?['propuesta'] as Map?;
    final receipt = booking?['resultado'] as Map?;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Asistente'),
        actions: [
          IconButton(
            onPressed: assistant.busy ? null : () => _track(assistant.reset),
            tooltip: 'Iniciar otra conversación',
            icon: const Icon(Icons.restart_alt),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    TextButton(
                      onPressed: assistant.busy ? null : assistant.showHelp,
                      child: const Text('Ayuda'),
                    ),
                    if (assistant.canBook)
                      TextButton(
                        onPressed: assistant.busy
                            ? null
                            : () => _track(assistant.startBooking),
                        child: Text(
                          booking == null ? 'Reservar' : 'Retomar reserva',
                        ),
                      ),
                    ..._buttons(assistant, assistant.shortcuts),
                    if (assistant.moreShortcuts)
                      TextButton(
                        onPressed: assistant.busy
                            ? null
                            : () => _track(assistant.more),
                        child: const Text('Más opciones'),
                      ),
                  ],
                ),
              ),
            ),
            if (assistant.busy || _processing || _opening)
              const LinearProgressIndicator(),
            Expanded(
              child: ListView(
                controller: _scroll,
                padding: const EdgeInsets.all(12),
                children: [
                  for (final entry in assistant.history)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (entry['usuario'] == true)
                              const Text(
                                'Tú',
                                style: TextStyle(fontWeight: FontWeight.bold),
                              ),
                            Text('${entry['mensaje']}'),
                            for (final record
                                in (entry['registros'] as List? ?? []))
                              ListTile(
                                title: Text('${record['titulo']}'),
                                subtitle: Text(
                                  [
                                        record['fecha'],
                                        record['hora'],
                                        record['estado'],
                                        record['detalle'],
                                      ]
                                      .whereType<String>()
                                      .where((text) => text.isNotEmpty)
                                      .join(' · '),
                                ),
                              ),
                            for (final guide in (entry['guias'] as List? ?? []))
                              ExpansionTile(
                                title: Text('${guide['titulo']}'),
                                children: [
                                  if (guide['proposito'] != null)
                                    ListTile(
                                      title: Text('${guide['proposito']}'),
                                    ),
                                  for (final detail in [
                                    ...(guide['requisitos'] as List? ?? []),
                                    ...(guide['pasos'] as List? ?? []),
                                    ...(guide['errores'] as List? ?? []),
                                  ])
                                    ListTile(title: Text('$detail')),
                                ],
                              ),
                            Wrap(
                              spacing: 6,
                              children: [
                                ..._buttons(assistant, entry['acciones']),
                                if (entry['tiene_mas'] == true)
                                  TextButton(
                                    onPressed: assistant.busy
                                        ? null
                                        : () => _track(assistant.more),
                                    child: const Text('Más opciones'),
                                  ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ),
                  if (assistant.bookingMode &&
                      booking != null &&
                      receipt == null)
                    TextButton(
                      onPressed: assistant.busy
                          ? null
                          : () => _preferences(assistant),
                      child: const Text('Elegir preferencias'),
                    ),
                  if (assistant.bookingMode &&
                      proposal == null &&
                      receipt == null)
                    for (final slot in (booking?['opciones'] as List? ?? []))
                      Card(
                        child: ListTile(
                          title: Text(_slot(slot)),
                          subtitle: Text(
                            '${slot['duracion_minutos']} min · ${slot['precio']} ${slot['moneda']}',
                          ),
                          trailing: TextButton(
                            onPressed: assistant.busy
                                ? null
                                : () => _track(
                                    () =>
                                        assistant.propose(slot['id'] as String),
                                  ),
                            child: const Text('Seleccionar'),
                          ),
                        ),
                      ),
                  if (assistant.bookingMode && proposal != null)
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          children: [
                            Text(_slot(proposal['turno'] as Map)),
                            Text(
                              '${proposal['turno']['duracion_minutos']} min · ${proposal['turno']['precio']} ${proposal['turno']['moneda']}',
                            ),
                            FilledButton(
                              onPressed: assistant.busy
                                  ? null
                                  : () => _track(assistant.confirm),
                              child: const Text('Confirmar reserva'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  if (receipt != null)
                    TextButton(
                      onPressed: () =>
                          Navigator.pushNamed(context, '/mis-citas'),
                      child: const Text('Mis citas'),
                    ),
                ],
              ),
            ),
            if (_newMessages)
              TextButton(
                onPressed: _bottom,
                child: const Text('Ver nuevas respuestas'),
              ),
            if (_localError.isNotEmpty || assistant.error.isNotEmpty)
              Padding(
                padding: const EdgeInsets.all(8),
                child: Text(
                  _localError.isNotEmpty ? _localError : assistant.error,
                ),
              ),
            if (_recording)
              TextButton(
                onPressed: () => _cancelVoice(update: true),
                child: const Text('Cancelar dictado'),
              ),
            Padding(
              padding: const EdgeInsets.all(8),
              child: Row(
                children: [
                  IconButton(
                    onPressed: assistant.busy || _processing
                        ? null
                        : () => _dictate(assistant),
                    tooltip: _recording ? 'Terminar dictado' : 'Dictar',
                    icon: Icon(_recording ? Icons.stop : Icons.mic),
                  ),
                  Expanded(
                    child: TextField(
                      controller: _input,
                      maxLength: 1000,
                      minLines: 1,
                      maxLines: 3,
                      decoration: const InputDecoration(
                        hintText: 'Escribe tu mensaje',
                        counterText: '',
                      ),
                    ),
                  ),
                  IconButton(
                    onPressed: assistant.busy || _recording || _processing
                        ? null
                        : () => _send(assistant),
                    tooltip: 'Enviar',
                    icon: const Icon(Icons.send),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _slot(Map slot) =>
      '${slot['fecha']} · ${slot['hora_inicio']}–${slot['hora_fin']} · ${slot['medico']} · ${slot['servicio']} · ${slot['modalidad']}';
}

class _BookingPreferences extends StatefulWidget {
  const _BookingPreferences({required this.booking});
  final Map<String, dynamic> booking;

  @override
  State<_BookingPreferences> createState() => _BookingPreferencesState();
}

class _BookingPreferencesState extends State<_BookingPreferences> {
  late final Map<String, dynamic> _values = Map<String, dynamic>.from(
    widget.booking['preferencias'] as Map? ?? {},
  );

  Widget _choice(String key, String label, Map<String, String> choices) {
    final value = _values[key] as String?;
    return DropdownButtonFormField<String>(
      initialValue: choices.containsKey(value) ? value : null,
      isExpanded: true,
      decoration: InputDecoration(labelText: label),
      items: [
        for (final entry in choices.entries)
          DropdownMenuItem(
            value: entry.key,
            child: Text(entry.value, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: (value) => setState(() => _values[key] = value),
    );
  }

  Future<void> _pickDate() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final saved = DateTime.tryParse('${_values['fecha']}');
    final limit = today.add(const Duration(days: 90));
    final date = await showDatePicker(
      context: context,
      initialDate:
          saved == null || saved.isBefore(today) || saved.isAfter(limit)
          ? today
          : saved,
      firstDate: today,
      lastDate: limit,
    );
    if (date != null && mounted) {
      setState(
        () => _values['fecha'] = date.toIso8601String().substring(0, 10),
      );
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Preferencias de reserva'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          _choice('especialidad', 'Especialidad', {
            'CUALQUIERA': 'Cualquiera',
            for (final field
                in (widget.booking['especialidades'] as List? ?? [])
                    .whereType<String>())
              if (field != 'CUALQUIERA') field: field,
          }),
          TextButton.icon(
            onPressed: _pickDate,
            icon: const Icon(Icons.calendar_month),
            label: Text('Fecha · ${_values['fecha'] ?? 'Seleccionar'}'),
          ),
          _choice('franja', 'Franja', {
            'MANANA': 'Mañana',
            'TARDE': 'Tarde',
            'CUALQUIERA': 'Cualquiera',
          }),
          _choice('modalidad', 'Modalidad', {
            'PRESENCIAL': 'Presencial',
            'TELECONSULTA': 'Teleconsulta',
            'CUALQUIERA': 'Cualquiera',
          }),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, _values),
        child: const Text('Buscar turnos'),
      ),
    ],
  );
}
