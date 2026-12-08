import 'package:flutter/material.dart';

import '../../data/services/lab_measurements_service.dart';
import '../../domain/entities/laboratory_result.dart';
import 'lab_evolution_screen.dart';
import 'lab_measurements_screen.dart';
import 'lab_report_upload_screen.dart';

class LabClinicalResultsScreen extends StatefulWidget {
  const LabClinicalResultsScreen({super.key});
  @override
  State<LabClinicalResultsScreen> createState() =>
      _LabClinicalResultsScreenState();
}

class _LabClinicalResultsScreenState extends State<LabClinicalResultsScreen> {
  final _api = LabMeasurementsService();
  final _search = TextEditingController();
  List<Map<String, dynamic>> _patients = [];
  int? _patient;
  String _name = '';
  String _error = '';
  int _page = 1;
  Future<List<LaboratoryResult>>? _results;

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _find() async {
    final text = _search.text.trim();
    if (text.length < 2) return;
    try {
      final found = await _api.patients(text);
      if (mounted && _search.text.trim() == text) {
        setState(() {
          _patients = found;
          _error = found.isEmpty ? 'Sin pacientes para esta búsqueda.' : '';
        });
      }
    } catch (error) {
      if (mounted) setState(() => _error = '$error');
    }
  }

  void _load(int page) => setState(() {
    _page = page;
    _results = _api.list(_patient!, page);
  });

  Future<void> _upload() async {
    final result = await Navigator.push<LaboratoryResult>(
      context,
      MaterialPageRoute(
        builder: (_) => LabReportUploadScreen(patient: _patient!),
      ),
    );
    if (!mounted || result == null) return;
    _load(1);
    await _detail(result);
  }

  Future<void> _detail(LaboratoryResult result) => Navigator.push<void>(
    context,
    MaterialPageRoute(builder: (_) => LabMeasurementsScreen(result: result)),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Resultados de laboratorio')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          controller: _search,
          onSubmitted: (_) => _find(),
          decoration: InputDecoration(
            labelText: 'Buscar paciente por nombre',
            suffixIcon: IconButton(
              icon: const Icon(Icons.search),
              onPressed: _find,
            ),
          ),
        ),
        if (_error.isNotEmpty) Text(_error),
        for (final item in _patients)
          ListTile(
            title: Text(
              '${item['nombre_completo'] ?? "${item['nombres']} ${item['apellido_paterno'] ?? ''} ${item['apellido_materno'] ?? ''}"}',
            ),
            onTap: () {
              _patient = item['id_paciente'] as int;
              _name = '${item['nombre_completo'] ?? item['nombres']}';
              _patients = [];
              _load(1);
            },
          ),
        if (_patient != null) ...[
          Text(_name, style: Theme.of(context).textTheme.titleLarge),
          Wrap(
            spacing: 8,
            children: [
              FilledButton(
                onPressed: _upload,
                child: const Text('Adjuntar informe'),
              ),
              OutlinedButton(
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute<void>(
                    builder: (_) => LabEvolutionScreen(patient: _patient!),
                  ),
                ),
                child: const Text('Ver evolución'),
              ),
            ],
          ),
          FutureBuilder<List<LaboratoryResult>>(
            future: _results,
            builder: (context, snapshot) {
              if (snapshot.hasError) return Text('${snapshot.error}');
              final results = snapshot.data;
              if (results == null ||
                  snapshot.connectionState == ConnectionState.waiting)
                return const LinearProgressIndicator();
              return Column(
                children: [
                  if (results.isEmpty)
                    const Text('Sin informes en esta página.'),
                  for (final result in results)
                    ListTile(
                      title: Text(result.nombreExamen ?? result.codigoExamen),
                      subtitle: Text(result.fechaRealizacion),
                      onTap: () => _detail(result),
                    ),
                  Wrap(
                    spacing: 8,
                    children: [
                      if (_page > 1)
                        TextButton(
                          onPressed: () => _load(_page - 1),
                          child: const Text('Anterior'),
                        ),
                      if (results.length == 10)
                        TextButton(
                          onPressed: () => _load(_page + 1),
                          child: const Text('Siguiente'),
                        ),
                    ],
                  ),
                ],
              );
            },
          ),
        ],
      ],
    ),
  );
}
