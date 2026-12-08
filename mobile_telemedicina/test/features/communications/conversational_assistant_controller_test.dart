import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_telemedicina/core/network/api_exceptions.dart';
import 'package:mobile_telemedicina/features/communications/data/services/conversational_assistant_service.dart';
import 'package:mobile_telemedicina/features/communications/presentation/controllers/conversational_assistant_controller.dart';

class _AssistantApi extends ConversationalAssistantService {
  final messages = <String>[];
  final questions = <String>[];
  int confirmed = 0;
  bool expired = false;
  Completer<Map<String, dynamic>>? delayed;
  final record = <String, dynamic>{
    'id': 'conversacion',
    'revision': 2,
    'propuesta': {'id': 'vigente'},
    'mensaje': 'Propuesta ficticia',
  };

  @override
  Future<Map<String, dynamic>> help(
    String screen, {
    String? text,
    String? topic,
    int? page,
    String? context,
  }) async {
    if (text != null) questions.add(text);
    if (delayed case final pending?) return pending.future;
    return {'mensaje': 'Ayuda', 'puede_reservar': true, 'contexto': 'firmado'};
  }

  @override
  Future<Map<String, dynamic>> start() async => record;

  @override
  Future<Map<String, dynamic>> read(String id) async {
    if (expired)
      throw ConflictException(
        'La conversación terminó. Inicia otra para reservar.',
      );
    return record;
  }

  @override
  Future<Map<String, dynamic>> message(
    Map<String, dynamic> active,
    String text,
  ) async {
    messages.add(text);
    return record;
  }

  @override
  Future<Map<String, dynamic>> confirm(
    Map<String, dynamic> active,
    String id,
  ) async {
    confirmed++;
    return {'id_cita': 31, 'estado': 'PENDIENTE'};
  }
}

void main() {
  test(
    'un saludo conserva la reserva y un mensaje nunca llama a confirmar',
    () async {
      final api = _AssistantApi();
      final state = ConversationalAssistantController(service: api)
        ..bind('paciente:clinica:1');
      addTearDown(state.dispose);
      await state.init('inicio');
      await state.startBooking();
      await state.send('Hola');
      expect(state.bookingMode, isTrue);
      expect(api.questions, ['Hola']);
      await state.send('Que sea presencial');
      await state.send('Confirmar reserva');
      expect(api.messages, ['Que sea presencial', 'Confirmar reserva']);
      expect(api.confirmed, 0);
      await state.send('¿Cómo consulto mis documentos?');
      expect(state.bookingMode, isFalse);
      expect(state.booking?['id'], 'conversacion');
      expect(api.questions.last, '¿Cómo consulto mis documentos?');
      await state.startBooking();
      await state.confirm();
      expect(api.confirmed, 1);
      expect(state.booking?['resultado']['id_cita'], 31);
    },
  );

  test(
    'retirar el borrador vencido y descartar respuestas de otra clínica',
    () async {
      final api = _AssistantApi();
      final state = ConversationalAssistantController(service: api)
        ..bind('paciente:clinica:1');
      addTearDown(state.dispose);
      await state.init('inicio');
      await state.startBooking();
      api.expired = true;
      await state.startBooking();
      expect(state.booking, isNull);
      expect(state.history.last['mensaje'], contains('venció'));
      api.delayed = Completer<Map<String, dynamic>>();
      final request = state.send('¿Tengo citas?');
      state.bind('paciente:otra-clinica:2');
      api.delayed!.complete({
        'mensaje': 'respuesta que llegó tarde',
        'contexto': 'anterior',
      });
      await request;
      expect(state.history, isEmpty);
      expect(state.context, isNull);
      expect(state.busy, isFalse);
    },
  );
}
