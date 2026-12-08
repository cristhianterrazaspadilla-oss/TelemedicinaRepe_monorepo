import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';

import '../../../../core/network/operation_id.dart';
import '../../data/services/lab_measurements_service.dart';
import '../../domain/entities/laboratory_result.dart';
import 'lab_result_viewer_screen.dart';

class LabMeasurementsScreen extends StatefulWidget {
  const LabMeasurementsScreen({super.key, required this.result});
  final LaboratoryResult result;

  @override
  State<LabMeasurementsScreen> createState() => _LabMeasurementsScreenState();
}

class _LabMeasurementsScreenState extends State<LabMeasurementsScreen> {
  final _api = LabMeasurementsService();
  Map<String, dynamic>? _job;
  List<Map<String, dynamic>> _rows = [];
  int? _confirmRevision;
  String? _confirmOperation;
  bool _busy = true;
  String? _rectificationOperation;
  String? _rectificationBody;
  String _error = '';
  Timer? _poll;
  int get _id => widget.result.idResultado;
  int get _revision => _job?['revision'] as int? ?? 0;

  @override
  void initState() {
    super.initState();
    _run(() => _api.job(_id));
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _run(Future<Map<String, dynamic>?> Function() action) async {
    _poll?.cancel();
    setState(() {
      _busy = true;
      _error = '';
    });
    try {
      final job = await action();
      if (!mounted) return;
      setState(() {
        _job = job;
        _rows = [
          for (final row in (job?['filas'] as List? ?? []))
            Map<String, dynamic>.from(row as Map)..remove('unidad_normalizada'),
        ];
      });
    } catch (error) {
      if (mounted) setState(() => _error = '$error');
    } finally {
      if (mounted) {
        setState(() => _busy = false);
        if (_job?['estado'] == 'PROCESANDO') {
          _poll = Timer(
            const Duration(seconds: 3),
            () => _run(() => _api.job(_id)),
          );
        }
      }
    }
  }

  Future<void> _verify() async {
    final value = await _reason('Verificar identidad con el informe original');
    if (!mounted || value == null) return;
    if (value.length < 10) {
      setState(() => _error = 'Escribe un motivo de al menos 10 caracteres.');
      return;
    }
    await _run(() => _api.identify(_id, _revision, value));
  }

  Future<void> _confirm() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Confirmar mediciones'),
        content: const Text(
          'Los valores revisados pasarán a la evolución del paciente.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Confirmar'),
          ),
        ],
      ),
    );
    if (!mounted || yes != true) return;
    if (_confirmRevision != _revision) {
      _confirmRevision = _revision;
      _confirmOperation = operationId();
    }
    await _run(() => _api.confirm(_id, _revision, _confirmOperation!));
  }

  Future<void> _edit(int index) async {
    final edited = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _MeasurementEditor(row: _rows[index]),
    );
    if (!mounted || edited == null) return;
    setState(() => _rows[index] = edited);
  }

  Future<void> _rectify(Map<String, dynamic> version) async {
    final row = Map<String, dynamic>.from(version['fila'] as Map)
      ..remove('unidad_normalizada');
    final edited = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _MeasurementEditor(row: row),
    );
    if (!mounted || edited == null) return;
    final reason = await _reason('Motivo de rectificación');
    if (!mounted || reason == null) return;
    if (reason.length < 10) {
      setState(() => _error = 'Escribe un motivo de al menos 10 caracteres.');
      return;
    }
    final id = version['medicion_id'] as String;
    final number = version['version'] as int;
    final key = jsonEncode([id, number, reason, edited]);
    if (key != _rectificationBody) {
      _rectificationBody = key;
      _rectificationOperation = operationId();
    }
    await _run(
      () => _api.rectify(
        _id,
        id,
        number,
        _rectificationOperation!,
        reason,
        edited,
      ),
    );
  }

  Future<String?> _reason(String title) async {
    var reason = '';
    return showDialog<String>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: Text(title),
        content: TextField(
          onChanged: (text) => reason = text.trim(),
          maxLength: 500,
          minLines: 2,
          maxLines: 4,
          decoration: const InputDecoration(
            labelText: 'Motivo (mínimo 10 caracteres)',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog),
            child: const Text('Cancelar'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialog, reason),
            child: const Text('Continuar'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final status = _job?['estado'];
    final canReview = _job?['puede_revisar'] == true;
    final draft = status == 'BORRADOR' && canReview;
    final identity = _job?['identidad'];
    final unchanged =
        jsonEncode(_rows) ==
        jsonEncode([
          for (final row in (_job?['filas'] as List? ?? []))
            Map<String, dynamic>.from(row as Map)..remove('unidad_normalizada'),
        ]);
    return Scaffold(
      appBar: AppBar(title: const Text('Mediciones del informe')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          OutlinedButton(
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute<void>(
                builder: (_) => LabResultViewerScreen(result: widget.result),
              ),
            ),
            child: const Text('Abrir informe original'),
          ),
          if (_busy || status == 'PROCESANDO') const LinearProgressIndicator(),
          if (_error.isNotEmpty) Text(_error),
          if (status != null) Text('Estado: $status · Identidad: $identity'),
          if (_job?['error'] case final String message) Text(message),
          if (status == null || status == 'FALLIDO')
            FilledButton(
              onPressed: _busy
                  ? null
                  : () => _run(() => _api.extract(_id, status == 'FALLIDO')),
              child: Text(
                status == 'FALLIDO'
                    ? 'Reintentar extracción'
                    : 'Extraer mediciones',
              ),
            ),
          if (status == 'CONFIRMADO')
            for (final item in (_job?['mediciones'] as List? ?? []))
              ListTile(
                title: Text('${item['fila']['nombre_original']}'),
                subtitle: Text(
                  '${measurementValue(item['fila'] as Map)} · versión ${item['version']}'
                  ' · ${item['vigente'] == true ? 'Vigente' : 'Anterior'}',
                ),
                trailing: canReview && item['vigente'] == true
                    ? TextButton(
                        onPressed: _busy
                            ? null
                            : () => _rectify(
                                Map<String, dynamic>.from(item as Map),
                              ),
                        child: const Text('Rectificar'),
                      )
                    : null,
              ),
          for (var index = 0; index < _rows.length; index++)
            ListTile(
              title: Text('${_rows[index]['nombre_original']}'),
              subtitle: Text(measurementValue(_rows[index])),
              trailing: draft
                  ? IconButton(
                      onPressed: _busy
                          ? null
                          : () => setState(() => _rows.removeAt(index)),
                      tooltip: 'Descartar fila',
                      icon: const Icon(Icons.remove_circle_outline),
                    )
                  : _rows[index]['revisada'] == true
                  ? const Icon(Icons.check)
                  : null,
              onTap: draft && !_busy ? () => _edit(index) : null,
            ),
          if (draft) ...[
            OutlinedButton(
              onPressed: _busy || unchanged
                  ? null
                  : () => _run(() => _api.save(_id, _revision, _rows)),
              child: const Text('Guardar borrador'),
            ),
            if (identity != 'COINCIDE' && identity != 'VERIFICADA')
              OutlinedButton(
                onPressed: _busy || !unchanged ? null : _verify,
                child: const Text('Verificar identidad'),
              ),
            FilledButton(
              onPressed:
                  _busy ||
                      !unchanged ||
                      _rows.isEmpty ||
                      _rows.any((row) => row['revisada'] != true) ||
                      (identity != 'COINCIDE' && identity != 'VERIFICADA')
                  ? null
                  : _confirm,
              child: const Text('Confirmar mediciones guardadas'),
            ),
          ],
          if (status != 'PROCESANDO')
            TextButton(
              onPressed: _busy ? null : () => _run(() => _api.job(_id)),
              child: const Text('Actualizar'),
            ),
        ],
      ),
    );
  }
}

String measurementValue(Map row) {
  final type = row['tipo'];
  final value = switch (type) {
    'NUMERICO' => '${row['operador'] ?? ''}${row['valor_numerico'] ?? ''}',
    'INTERVALO' =>
      '${row['intervalo_min'] ?? ''}–${row['intervalo_max'] ?? ''}',
    _ => row['valor_original']?.toString() ?? '',
  };
  return '$value ${row['unidad_original'] ?? ''}'.trim();
}

class _MeasurementEditor extends StatefulWidget {
  const _MeasurementEditor({required this.row});
  final Map<String, dynamic> row;

  @override
  State<_MeasurementEditor> createState() => _MeasurementEditorState();
}

class _MeasurementEditorState extends State<_MeasurementEditor> {
  late final Map<String, dynamic> row = Map<String, dynamic>.of(widget.row);
  late String type = row['tipo'] as String;
  late String operator = row['operador'] as String? ?? '';
  late String parameter = row['parametro'] as String? ?? '';
  late final Map<String, TextEditingController> fields = {
    for (final key in labels.keys)
      key: TextEditingController(text: row[key]?.toString() ?? ''),
  };
  static const labels = {
    'nombre_original': 'Nombre en el informe',
    'valor_original': 'Valor impreso',
    'valor_numerico': 'Valor numérico',
    'intervalo_min': 'Intervalo mínimo',
    'intervalo_max': 'Intervalo máximo',
    'unidad_original': 'Unidad original',
    'referencia_original': 'Referencia impresa',
    'referencia_min': 'Referencia mínima',
    'referencia_max': 'Referencia máxima',
    'fecha_examen': 'Fecha AAAA-MM-DD',
    'muestra': 'Muestra',
    'metodo': 'Método',
  };

  @override
  void dispose() {
    for (final field in fields.values) {
      field.dispose();
    }
    super.dispose();
  }

  void _save() {
    row['tipo'] = type;
    row['operador'] = type == 'NUMERICO' && operator.isNotEmpty
        ? operator
        : null;
    row['parametro'] = parameter.isEmpty ? null : parameter;
    row['revisada'] = true;
    for (final entry in fields.entries) {
      final text = entry.value.text.trim();
      row[entry.key] = text.isEmpty ? null : text;
    }
    if (type != 'NUMERICO') row['valor_numerico'] = null;
    if (type != 'INTERVALO') {
      row['intervalo_min'] = null;
      row['intervalo_max'] = null;
    }
    Navigator.pop(context, row);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Revisar medición'),
    content: SizedBox(
      width: 460,
      child: ListView(
        shrinkWrap: true,
        children: [
          DropdownButtonFormField<String>(
            initialValue: type,
            decoration: const InputDecoration(labelText: 'Tipo'),
            items: [
              for (final item in ['NUMERICO', 'CUALITATIVO', 'INTERVALO'])
                DropdownMenuItem(value: item, child: Text(item)),
            ],
            onChanged: (value) => setState(() => type = value!),
          ),
          DropdownButtonFormField<String>(
            initialValue: parameter,
            decoration: const InputDecoration(labelText: 'Parámetro'),
            items: [
              for (final item in [
                '',
                'GLUCOSA',
                'HEMOGLOBINA',
                'CREATININA',
                'LEUCOCITOS',
                'PLAQUETAS',
                'NITRITOS',
              ])
                DropdownMenuItem(
                  value: item,
                  child: Text(item.isEmpty ? 'Sin clasificar' : item),
                ),
            ],
            onChanged: (value) => setState(() => parameter = value!),
          ),
          if (type == 'NUMERICO')
            DropdownButtonFormField<String>(
              initialValue: operator,
              decoration: const InputDecoration(labelText: 'Operador'),
              items: [
                for (final item in ['', '<', '>', '≤', '≥'])
                  DropdownMenuItem(
                    value: item,
                    child: Text(item.isEmpty ? 'Sin operador' : item),
                  ),
              ],
              onChanged: (value) => setState(() => operator = value!),
            ),
          for (final entry in fields.entries)
            if ((entry.key != 'valor_numerico' || type == 'NUMERICO') &&
                (!entry.key.startsWith('intervalo_') || type == 'INTERVALO'))
              TextField(
                controller: entry.value,
                decoration: InputDecoration(labelText: labels[entry.key]),
              ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(onPressed: _save, child: const Text('Marcar revisada')),
    ],
  );
}
