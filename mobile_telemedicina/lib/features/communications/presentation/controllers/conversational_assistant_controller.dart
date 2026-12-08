import 'package:flutter/foundation.dart';

import '../../../../core/network/api_exceptions.dart';
import '../../data/services/conversational_assistant_service.dart';

class ConversationalAssistantController extends ChangeNotifier {
  ConversationalAssistantController({ConversationalAssistantService? service})
    : api = service ?? ConversationalAssistantService();

  final ConversationalAssistantService api;
  final history = <Map<String, dynamic>>[];
  Map<String, dynamic>? booking;
  List<Map<String, dynamic>> shortcuts = [];
  bool moreShortcuts = false;
  String? context;
  String? _account;
  String screen = 'inicio';
  int _epoch = 0;
  int _page = 0;
  bool busy = false;
  bool bookingMode = false;
  bool canBook = false;
  String error = '';

  void bind(String? account) {
    if (account == _account) return;
    _account = account;
    _clear();
    notifyListeners();
  }

  void _clear() {
    _epoch++;
    history.clear();
    booking = null;
    shortcuts = [];
    moreShortcuts = false;
    bookingMode = canBook = busy = false;
    context = null;
    _page = 0;
    error = '';
  }

  Future<void> reset() async {
    if (busy) return;
    final epoch = _epoch;
    final key = booking?['id'] as String?;
    if (key != null && booking?['resultado'] == null) {
      await _run(() => api.close(key));
    }
    if (_epoch != epoch) return;
    _clear();
    await init(screen);
  }

  void _add(Map<String, dynamic> data) {
    history.add(data);
    if (history.length > 30) history.removeAt(0);
  }

  Future<void> _run(Future<void> Function() action) async {
    if (busy || _account == null) return;
    final epoch = _epoch;
    busy = true;
    error = '';
    notifyListeners();
    try {
      await action();
    } on ApiException catch (failure) {
      if (epoch == _epoch) error = failure.message;
    } catch (_) {
      if (epoch == _epoch)
        error = 'No se pudo completar la acción. Vuelve a intentarlo.';
    } finally {
      if (epoch == _epoch) {
        busy = false;
        notifyListeners();
      }
    }
  }

  Future<void> init(String location) async {
    screen = location;
    await _run(() async {
      final epoch = _epoch;
      final result = await api.help(screen, context: context);
      if (epoch != _epoch) return;
      final rapid = result['accesos_rapidos'] as Map?;
      shortcuts = (rapid?['acciones'] as List? ?? [])
          .cast<Map<String, dynamic>>();
      moreShortcuts = rapid?['tiene_mas'] == true;
      canBook = result['puede_reservar'] == true;
      if (history.isEmpty) _add({'mensaje': result['mensaje']});
    });
  }

  void showHelp() {
    bookingMode = false;
    notifyListeners();
  }

  bool _expired(ApiException failure) =>
      failure.statusCode == 404 ||
      failure.statusCode == 410 ||
      failure.statusCode == 409 &&
          failure.message.startsWith('La conversación terminó.');

  Future<void> startBooking({bool force = false}) async {
    if (!canBook) return;
    await _run(() async {
      final epoch = _epoch;
      final id = force ? null : booking?['id'] as String?;
      try {
        final result = id == null ? await api.start() : await api.read(id);
        if (epoch != _epoch) return;
        booking = result;
        bookingMode = true;
        _add({'mensaje': result['mensaje']});
      } on ApiException catch (failure) {
        if (epoch != _epoch) return;
        if (id == null || !_expired(failure)) rethrow;
        booking = null;
        bookingMode = false;
        _add({
          'mensaje':
              'La conversación de reserva venció. Pulsa Reservar para iniciar otra.',
        });
      }
    });
  }

  Future<void> send(String text) async {
    if (text.trim().isEmpty || busy || _account == null) return;
    final clean = text.trim();
    _add({'usuario': true, 'mensaje': clean});
    if (bookingMode && booking != null && booking?['resultado'] == null) {
      switch (_bookingIntent(clean)) {
        case _BookingIntent.booking:
          await _change((active) => api.message(active, clean));
          return;
        case _BookingIntent.ambiguous:
          _add({
            'mensaje': '¿Quieres seguir con la reserva o consultar Ayuda?',
          });
          notifyListeners();
          return;
        case _BookingIntent.help:
          showHelp();
        case _BookingIntent.greeting:
          break;
      }
    }
    await _help(text: clean);
  }

  _BookingIntent _bookingIntent(String text) {
    final normalized = text
        .toLowerCase()
        .replaceAllMapped(
          RegExp('[áéíóúü]'),
          (match) => const {
            'á': 'a',
            'é': 'e',
            'í': 'i',
            'ó': 'o',
            'ú': 'u',
            'ü': 'u',
          }[match[0]]!,
        )
        .replaceAll(RegExp(r'[¿?¡!.,;:]+'), ' ')
        .trim();
    final phrase = normalized.replaceFirst(
      RegExp(
        r'^(?:(?:hola(?: asistente)?|buen dia|buenos dias|buenas tardes|buenas noches|buenas|que tal|como estas)(?:\s+|$))+',
      ),
      '',
    );
    if (normalized.isNotEmpty && phrase.isEmpty) return _BookingIntent.greeting;
    final preference = RegExp(
      r'\b(que sea|prefiero|mejor|cambia(?:r)?|modifica(?:r)?)\b',
    ).hasMatch(phrase);
    final explicitHelp =
        RegExp(
          r'^(?:ayuda|(?:volver|vuelve|volvamos) a (?:la )?ayuda|(?:quiero|necesito) ayuda|que puedes hacer)$',
        ).hasMatch(phrase) ||
        RegExp(
          r'\b(?:como empiezo aqui|para que sirve esta pantalla|que puedo hacer aqui)\b',
        ).hasMatch(phrase);
    if (explicitHelp ||
        !preference &&
            RegExp(
              r'\b(?:videoconsultas?|videollamadas?|teleconsultas?|consultas? virtual(?:es)?)\b',
            ).hasMatch(phrase) &&
            RegExp(
              r'\b(tengo|hay|cual|cuando|como|entrar|entro|abrir|abre|acceder|proxima)\b',
            ).hasMatch(phrase)) {
      return _BookingIntent.help;
    }
    final anotherFeature = RegExp(
      r'\b(mis(?: \w+){0,3} citas|documentos|buscar especialistas|lista de espera|resultados (?:de|del) laboratorio)\b',
    ).hasMatch(phrase);
    final asksRecords =
        RegExp(
          r'^(que|cuales|cuantas|tengo|dame|muestrame)\b',
        ).hasMatch(phrase) &&
        RegExp(r'\b(documentos|citas)\b').hasMatch(phrase);
    if (!anotherFeature && !asksRecords) return _BookingIntent.booking;
    final asksAccess = RegExp(
      r'^(?:(?:y\s+)?(?:como|donde)\s+(?:puedo\s+)?|(?:quiero|necesito)\s+)?(?:consultar|consulto|consulta|ver|veo|abrir|abro|abre|entrar|entro|encontrar|encuentro|acceder|accedo|buscar|busco)\b',
    ).hasMatch(phrase);
    if ((asksAccess || asksRecords) && !preference) return _BookingIntent.help;
    if (preference && !asksAccess) return _BookingIntent.booking;
    return _BookingIntent.ambiguous;
  }

  Future<void> topic(String topic) => _help(topic: topic);

  Future<void> more() => _help(page: _page + 1);

  Future<void> _help({String? text, String? topic, int? page}) async {
    final epoch = _epoch;
    bool resume = false;
    await _run(() async {
      final result = await api.help(
        screen,
        text: text,
        context: context,
        topic: topic,
        page: page,
      );
      if (epoch != _epoch) return;
      canBook = result['puede_reservar'] == true;
      context = result['contexto'] as String?;
      _page = page ?? 0;
      _add(result);
      resume = result['intencion'] == 'reservar' && canBook;
    });
    if (resume && epoch == _epoch) await startBooking();
  }

  Future<void> _change(
    Future<Map<String, dynamic>> Function(Map<String, dynamic>) action,
  ) async {
    final current = booking;
    if (current == null) return;
    await _run(() async {
      final epoch = _epoch;
      try {
        final result = await action(current);
        if (epoch != _epoch) return;
        booking = result;
        _add({'mensaje': result['mensaje']});
      } on ApiException catch (failure) {
        if (epoch != _epoch) return;
        if (_expired(failure)) {
          booking = null;
          bookingMode = false;
        } else if (failure.statusCode == 409) {
          final result = await api.read(current['id'] as String);
          if (epoch == _epoch) booking = result;
        }
        rethrow;
      }
    });
  }

  Future<void> search(Map<String, dynamic> preferences) =>
      _change((active) => api.search(active, preferences));

  Future<void> propose(String id) =>
      _change((active) => api.propose(active, id));

  Future<void> confirm() async {
    final current = booking;
    final proposal = current?['propuesta'] as Map?;
    if (proposal == null || current == null || current['resultado'] != null)
      return;
    await _run(() async {
      final epoch = _epoch;
      try {
        final result = await api.confirm(current, proposal['id'] as String);
        if (epoch != _epoch) return;
        booking = {
          ...current,
          'propuesta': null,
          'opciones': [],
          'resultado': result,
        };
        _add({
          'mensaje':
              'Cita ${result['id_cita']} · ${result['estado']}. Puedes verla en Mis citas.',
        });
      } on ApiException catch (failure) {
        if (epoch != _epoch) return;
        if (failure.statusCode == 409) {
          final result = await api.read(current['id'] as String);
          if (epoch == _epoch) booking = result;
        }
        rethrow;
      }
    });
  }
}

enum _BookingIntent { booking, help, ambiguous, greeting }
