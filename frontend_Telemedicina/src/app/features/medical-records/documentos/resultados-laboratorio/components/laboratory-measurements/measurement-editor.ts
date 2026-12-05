import { Component, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Measurement, PARAMETERS } from '../../models/laboratory-measurements.models';

const FIELDS = [
  ['unidad_original', 'Unidad del informe', 'text'], ['referencia_original', 'Referencia del informe', 'text'],
  ['referencia_min', 'Referencia mínima', 'decimal'], ['referencia_max', 'Referencia máxima', 'decimal'],
  ['fecha_examen', 'Fecha de examen', 'date'], ['muestra', 'Muestra', 'text'], ['metodo', 'Método', 'text'],
  ['fragmento', 'Fragmento del informe', 'text'],
] as const;

@Component({
  selector: 'app-measurement-editor',
  imports: [FormsModule],
  templateUrl: './measurement-editor.html',
})
export class MeasurementEditor {
  readonly row = input.required<Measurement>();
  readonly readonly = input(false);
  readonly changed = output<Measurement>();
  protected readonly fields = FIELDS;
  protected readonly parameters = Object.entries(PARAMETERS);

  protected update<K extends keyof Measurement>(key: K, value: Measurement[K]): void {
    const row = { ...this.row(), [key]: value === '' ? null : value };
    if (key !== 'revisada') row.revisada = false;
    if (key === 'tipo') {
      row.valor_numerico = row.operador = row.intervalo_min = row.intervalo_max = null;
    }
    this.changed.emit(row);
  }
}
