import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../../data/services/lab_measurements_service.dart';
import '../../domain/entities/laboratory_result.dart';
import '../providers/lab_result_file_controller.dart';

class LabReportUploadScreen extends StatefulWidget {
  const LabReportUploadScreen({super.key, required this.patient});
  final int patient;

  @override
  State<LabReportUploadScreen> createState() => _LabReportUploadScreenState();
}

class _LabReportUploadScreenState extends State<LabReportUploadScreen> {
  final _api = LabMeasurementsService();
  late Future<List<Map<String, dynamic>>> _exams = _api.exams();
  String? _study;
  final _lab = TextEditingController();
  DateTime _date = DateTime.now();
  Uint8List? _bytes;
  String? _filename;
  String? _mime;
  String _error = '';
  bool _busy = false;

  @override
  void dispose() {
    _lab.dispose();
    super.dispose();
  }

  Future<void> _select({required bool camera}) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = '';
    });
    try {
      if (camera) {
        bool again;
        do {
          again = false;
          final photo = await ImagePicker().pickImage(
            source: ImageSource.camera,
            preferredCameraDevice: CameraDevice.rear,
            maxWidth: 2560,
            maxHeight: 2560,
            imageQuality: 94,
          );
          if (photo == null || !mounted) return;
          if (await photo.length() > 10 * 1024 * 1024) {
            throw const FormatException(
              'La fotografía supera 10 MB. Repite la captura.',
            );
          }
          final bytes = await photo.readAsBytes();
          if (!mounted) return;
          final extension = switch (detectLabResultMimeType(bytes)) {
            'image/jpeg' => 'jpg',
            'image/png' => 'png',
            _ => throw const FormatException(
              'La cámara debe entregar una imagen JPG o PNG.',
            ),
          };
          final option = await showDialog<String>(
            context: context,
            builder: (dialog) => AlertDialog(
              title: const Text('Revisar fotografía'),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Image.memory(bytes, fit: BoxFit.contain),
                    const Text(
                      'Comprueba que la página esté completa, orientada y legible.',
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialog, 'repetir'),
                  child: const Text('Repetir'),
                ),
                TextButton(
                  onPressed: () => Navigator.pop(dialog),
                  child: const Text('Cancelar'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(dialog, 'adjuntar'),
                  child: const Text('Adjuntar'),
                ),
              ],
            ),
          );
          if (!mounted) return;
          again = option == 'repetir';
          if (option == 'adjuntar') _attach(bytes, 'informe-camara.$extension');
        } while (again);
      } else {
        final file = (await FilePicker.pickFiles(
          withData: true,
          type: FileType.custom,
          allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png'],
        ))?.files.single;
        if (!mounted || file == null) return;
        final bytes = file.bytes;
        if (bytes == null)
          throw const FormatException('No se pudo leer el archivo.');
        _attach(bytes, file.name);
      }
    } on PlatformException {
      if (mounted)
        setState(
          () => _error = camera
              ? 'No se pudo abrir la cámara. Revisa sus permisos o selecciona un archivo.'
              : 'No se pudo abrir el selector de archivos.',
        );
    } catch (error) {
      if (mounted)
        setState(
          () => _error = error is FormatException
              ? error.message
              : 'No se pudo preparar el informe.',
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _attach(Uint8List bytes, String name) {
    final mime = switch (name.split('.').last.toLowerCase()) {
      'jpg' || 'jpeg' => 'image/jpeg',
      'png' => 'image/png',
      'pdf' => 'application/pdf',
      _ => null,
    };
    if (mime == null || bytes.isEmpty || bytes.length > 10 * 1024 * 1024) {
      throw const FormatException(
        'Selecciona un PDF, JPG o PNG válido de hasta 10 MB.',
      );
    }
    setState(() {
      _bytes = bytes;
      _filename = name;
      _mime = mime;
    });
  }

  Future<void> _submit() async {
    final bytes = _bytes;
    if (_busy || bytes == null || _study == null || _lab.text.trim().isEmpty)
      return;
    setState(() {
      _busy = true;
      _error = '';
    });
    try {
      final LaboratoryResult result = await _api
          .upload(bytes, _filename!, _mime!, {
            'id_paciente': '${widget.patient}',
            'codigo_examen': _study!,
            'laboratorio_origen': _lab.text.trim(),
            'fecha_realizacion': _date.toIso8601String().substring(0, 10),
          });
      if (mounted) Navigator.pop(context, result);
    } catch (error) {
      if (mounted) setState(() => _error = '$error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Adjuntar informe de laboratorio')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('Paciente ${widget.patient}'),
        FutureBuilder<List<Map<String, dynamic>>>(
          future: _exams,
          builder: (context, snapshot) {
            if (snapshot.hasError) {
              return TextButton(
                onPressed: () => setState(() => _exams = _api.exams()),
                child: const Text('No se cargó el catálogo. Reintentar'),
              );
            }
            final exams = snapshot.data;
            if (exams == null ||
                snapshot.connectionState == ConnectionState.waiting) {
              return const LinearProgressIndicator();
            }
            if (exams.isEmpty)
              return const Text(
                'La clínica no tiene estudios activos en el catálogo.',
              );
            return DropdownButtonFormField<String>(
              initialValue: exams.any((exam) => exam['codigo'] == _study)
                  ? _study
                  : null,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Estudio'),
              items: [
                for (final exam in exams)
                  DropdownMenuItem(
                    value: exam['codigo'] as String,
                    child: Text(
                      '${exam['nombre']}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
              ],
              onChanged: _busy
                  ? null
                  : (value) => setState(() => _study = value),
            );
          },
        ),
        TextField(
          controller: _lab,
          onChanged: (_) => setState(() {}),
          maxLength: 200,
          enabled: !_busy,
          decoration: const InputDecoration(labelText: 'Laboratorio de origen'),
        ),
        TextButton.icon(
          onPressed: _busy
              ? null
              : () async {
                  final date = await showDatePicker(
                    context: context,
                    initialDate: _date,
                    firstDate: DateTime(1900),
                    lastDate: DateTime.now(),
                  );
                  if (mounted && date != null) setState(() => _date = date);
                },
          icon: const Icon(Icons.calendar_month),
          label: Text(
            'Fecha de realización · ${_date.toIso8601String().substring(0, 10)}',
          ),
        ),
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton.icon(
              onPressed: _busy ? null : () => _select(camera: true),
              icon: const Icon(Icons.photo_camera),
              label: const Text('Abrir cámara'),
            ),
            OutlinedButton.icon(
              onPressed: _busy ? null : () => _select(camera: false),
              icon: const Icon(Icons.attach_file),
              label: const Text('Seleccionar archivo'),
            ),
          ],
        ),
        if (_filename != null) Text(_filename!),
        if (_error.isNotEmpty)
          Text(
            _error,
            style: TextStyle(color: Theme.of(context).colorScheme.error),
          ),
        if (_busy) const LinearProgressIndicator(),
        FilledButton(
          onPressed:
              _busy ||
                  _bytes == null ||
                  _study == null ||
                  _lab.text.trim().isEmpty
              ? null
              : _submit,
          child: const Text('Guardar informe'),
        ),
      ],
    ),
  );
}
