import { DatePipe } from '@angular/common';
import { Component, computed, effect, ElementRef, inject, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { Chart, LineController, LineElement, LinearScale, PointElement, Legend, Tooltip } from 'chart.js';
import { catchError, map, of } from 'rxjs';
import { TenantService } from '../../../../core/services/tenant.service';
import { Entry, Evolution, PARAMETERS } from '../../documentos/resultados-laboratorio/models/laboratory-measurements.models';
import { LaboratoryMeasurementsService, laboratoryError } from '../../documentos/resultados-laboratorio/services/laboratory-measurements.service';

Chart.register(LineController, LineElement, LinearScale, PointElement, Legend, Tooltip);
const COLORS = ['#075985', '#0f766e', '#7e22ce', '#a16207', '#be123c'];

@Component({
  selector: 'app-laboratory-evolution',
  imports: [DatePipe, FormsModule, RouterLink],
  templateUrl: './laboratory-evolution.html',
})
export class LaboratoryEvolution {
  private readonly api = inject(LaboratoryMeasurementsService);
  private readonly tenant = inject(TenantService);
  private readonly route = inject(ActivatedRoute);
  private readonly canvas = viewChild<ElementRef<HTMLCanvasElement>>('graph');
  protected readonly patient = toSignal(this.route.paramMap.pipe(map((params) => Number(params.get('id')))));
  protected readonly filters = signal({ parametro: 'GLUCOSA', desde: '', hasta: '' });
  protected readonly parameters = Object.entries(PARAMETERS);
  protected readonly data = signal<Evolution | null>(null);
  protected readonly error = signal('');
  protected readonly loading = signal(false);
  protected readonly selected = signal<Entry | null>(null);
  protected readonly unit = signal('');
  protected readonly units = computed(() => [...new Set(this.data()?.series.map((series) => series.unidad))]);
  protected readonly series = computed(() => {
    const unit = this.units().includes(this.unit()) ? this.unit() : this.units()[0];
    return this.data()?.series.filter((item) => item.unidad === unit) ?? [];
  });

  constructor() {
    effect((cleanup) => {
      const id = this.patient();
      const filters = this.filters();
      const clinic = this.tenant.clinicaId();
      const selectedClinic = this.tenant.selectedTenantId();
      this.data.set(null);
      this.selected.set(null);
      this.error.set('');
      this.loading.set(false);
      if (!id || !clinic) return;
      this.loading.set(true);
      const sub = this.api.evolution(id, filters).pipe(
        map((data) => ({ data, error: '' })),
        catchError((error: unknown) => of({ data: null, error: laboratoryError(error) })),
      ).subscribe((response) => {
        if (id !== this.patient() || filters !== this.filters() || clinic !== this.tenant.clinicaId()
            || selectedClinic !== this.tenant.selectedTenantId()) return;
        this.loading.set(false);
        this.data.set(response.data);
        this.error.set(response.error);
      });
      cleanup(() => sub.unsubscribe());
    });
    effect((cleanup) => {
      const canvas = this.canvas()?.nativeElement;
      const series = this.series();
      if (!canvas || !series.length) return;
      const date = (ms: number) => new Intl.DateTimeFormat('es-BO', { timeZone: 'UTC' }).format(ms);
      const chart = new Chart(canvas, {
        type: 'line',
        data: { datasets: series.map((item, index) => ({
          label: [this.data()?.parametros[item.parametro], item.muestra, item.metodo].filter(Boolean).join(' · '),
          data: item.puntos.map((point) => ({ x: Date.parse(point.fecha), y: Number(point.valor) })),
          showLine: item.comparable, borderColor: COLORS[index % COLORS.length],
          backgroundColor: COLORS[index % COLORS.length], pointRadius: 5,
        })) },
        options: {
          maintainAspectRatio: false,
          scales: {
            x: { type: 'linear', ticks: { callback: (value) => date(Number(value)), maxTicksLimit: 6 } },
            y: { title: { display: true, text: series[0].unidad } },
          },
          plugins: {
            legend: { display: series.length < 12 },
            tooltip: { callbacks: {
              title: (items) => items.length ? date(Number(items[0].parsed.x)) : '',
              label: (item) => {
                const datum = series[item.datasetIndex].puntos[item.dataIndex];
                return datum.valor + ' ' + series[item.datasetIndex].unidad;
              },
            } },
          },
          onClick: (_, points) => {
            const point = points[0];
            if (point) this.select(series[point.datasetIndex].puntos[point.index].medicion_id);
          },
        },
      });
      cleanup(() => chart.destroy());
    });
  }

  protected filter(key: 'parametro' | 'desde' | 'hasta', value: string) {
    this.filters.update((filters) => ({ ...filters, [key]: value }));
  }

  protected select(id: string) {
    this.selected.set(this.data()?.mediciones.find((item) => item.medicion_id === id) ?? null);
  }
}
