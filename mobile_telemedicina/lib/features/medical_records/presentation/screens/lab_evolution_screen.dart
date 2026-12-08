import 'package:flutter/material.dart';

import '../../data/services/lab_measurements_service.dart';
import 'lab_measurements_screen.dart';
import 'lab_result_viewer_screen.dart';

class LabEvolutionScreen extends StatefulWidget {
  const LabEvolutionScreen({super.key, required this.patient});
  final int patient;

  @override
  State<LabEvolutionScreen> createState() => _LabEvolutionScreenState();
}

class _LabEvolutionScreenState extends State<LabEvolutionScreen> {
  final _api = LabMeasurementsService();
  late Future<Map<String, dynamic>> _data = _api.evolution(widget.patient);
  String? _parameter;
  bool _opening = false;

  Future<void> _source(int id) async {
    if (_opening) return;
    setState(() => _opening = true);
    try {
      final result = await _api.result(id);
      if (mounted)
        await Navigator.push(
          context,
          MaterialPageRoute<void>(
            builder: (_) => LabResultViewerScreen(result: result),
          ),
        );
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('$error')));
    } finally {
      if (mounted) setState(() => _opening = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Evolución de laboratorio')),
    body: FutureBuilder<Map<String, dynamic>>(
      future: _data,
      builder: (context, snapshot) {
        if (snapshot.hasError) return Center(child: Text('${snapshot.error}'));
        final data = snapshot.data;
        if (data == null ||
            snapshot.connectionState == ConnectionState.waiting) {
          return const Center(child: CircularProgressIndicator());
        }
        final parameters = data['parametros'] as Map;
        final entries = (data['mediciones'] as List)
            .cast<Map<String, dynamic>>();
        final series = (data['series'] as List).cast<Map<String, dynamic>>();
        return ListView(
          padding: const EdgeInsets.all(16),
          children: [
            DropdownButton<String>(
              value: _parameter ?? '',
              isExpanded: true,
              items: [
                const DropdownMenuItem(
                  value: '',
                  child: Text('Todos los parámetros'),
                ),
                for (final item in parameters.entries)
                  DropdownMenuItem(
                    value: item.key.toString(),
                    child: Text(item.value.toString()),
                  ),
              ],
              onChanged: (value) {
                final selected = value == '' ? null : value;
                setState(() {
                  _parameter = selected;
                  _data = _api.evolution(widget.patient, parameter: selected);
                });
              },
            ),
            for (final warning in data['avisos'] as List) Text('$warning'),
            if (entries.isEmpty)
              const Text('Aún no hay mediciones confirmadas para este filtro.'),
            for (final set in series)
              _Series(
                data: set,
                label: '${parameters[set['parametro']] ?? set['parametro']}',
              ),
            if (entries.isNotEmpty) ...[
              const Text(
                'Mediciones confirmadas',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(
                  columns: const [
                    DataColumn(label: Text('Medición')),
                    DataColumn(label: Text('Fecha')),
                    DataColumn(label: Text('Valor')),
                    DataColumn(label: Text('Versión')),
                    DataColumn(label: Text('Fuente')),
                  ],
                  rows: [
                    for (final entry in entries)
                      DataRow(
                        cells: [
                          DataCell(
                            Text(
                              '${(entry['fila'] as Map)['nombre_original']}',
                            ),
                          ),
                          DataCell(Text('${entry['fecha']}')),
                          DataCell(
                            Text(measurementValue(entry['fila'] as Map)),
                          ),
                          DataCell(Text('${entry['version']}')),
                          DataCell(
                            TextButton(
                              onPressed: _opening
                                  ? null
                                  : () => _source(entry['id_resultado'] as int),
                              child: const Text('Informe original'),
                            ),
                          ),
                        ],
                      ),
                  ],
                ),
              ),
            ],
          ],
        );
      },
    ),
  );
}

class _Series extends StatelessWidget {
  const _Series({required this.data, required this.label});
  final Map<String, dynamic> data;
  final String label;

  @override
  Widget build(BuildContext context) {
    final points = (data['puntos'] as List).cast<Map<String, dynamic>>();
    final color = Theme.of(context).colorScheme.primary;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$label · ${data['unidad']}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            if (data['muestra'] != null || data['metodo'] != null)
              Text(
                [
                  data['muestra'],
                  data['metodo'],
                ].whereType<String>().join(' · '),
              ),
            if (points.isNotEmpty)
              Semantics(
                label:
                    '$label. ${points.map((p) => "${p['fecha']}: ${p['valor']}").join(', ')}',
                child: SizedBox(
                  height: 120,
                  width: double.infinity,
                  child: CustomPaint(
                    painter: _SeriesPainter(
                      points,
                      color,
                      data['comparable'] == true,
                    ),
                  ),
                ),
              ),
            Wrap(
              spacing: 12,
              children: [
                for (final point in points)
                  Text('${point['fecha']}: ${point['valor']}'),
              ],
            ),
            if (data['diferencia'] != null)
              Text('Diferencia: ${data['diferencia']} ${data['unidad']}'),
          ],
        ),
      ),
    );
  }
}

class _SeriesPainter extends CustomPainter {
  _SeriesPainter(this.points, this.color, this.connect);
  final List<Map<String, dynamic>> points;
  final Color color;
  final bool connect;

  @override
  void paint(Canvas canvas, Size size) {
    final dates = points
        .map(
          (point) =>
              DateTime.tryParse('${point['fecha']}')?.millisecondsSinceEpoch,
        )
        .toList();
    final validDates = dates.whereType<int>().toList()..sort();
    final dateRange = validDates.isEmpty
        ? 0
        : validDates.last - validDates.first;
    final values = points
        .map((point) => double.tryParse('${point['valor']}'))
        .toList();
    final valid = values.whereType<double>().toList()..sort();
    if (valid.isEmpty) return;
    final low = valid.first;
    final high = valid.last;
    final stroke = Paint()
      ..color = color
      ..strokeWidth = 2;
    Offset? previous;
    for (var i = 0; i < values.length; i++) {
      final value = values[i];
      if (value == null) {
        previous = null;
        continue;
      }
      final date = dates[i];
      final x = date == null || dateRange == 0
          ? size.width / 2
          : 8 + (date - validDates.first) * (size.width - 16) / dateRange;
      final y = high == low
          ? size.height / 2
          : 8 + (high - value) * (size.height - 16) / (high - low);
      final next = Offset(x, y);
      if (connect && previous != null) canvas.drawLine(previous, next, stroke);
      canvas.drawCircle(next, 4, stroke);
      previous = next;
    }
  }

  @override
  bool shouldRepaint(covariant _SeriesPainter old) =>
      old.points != points || old.color != color || old.connect != connect;
}
