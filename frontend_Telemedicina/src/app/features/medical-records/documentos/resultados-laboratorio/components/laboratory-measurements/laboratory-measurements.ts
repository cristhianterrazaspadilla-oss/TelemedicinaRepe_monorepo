import { Component, DestroyRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable, Subscription, finalize, timer } from 'rxjs';
import { TenantService } from '../../../../../../core/services/tenant.service';
import { Job, Measurement, Version } from '../../models/laboratory-measurements.models';
import { LaboratoryMeasurementsService, laboratoryError } from '../../services/laboratory-measurements.service';
import { MeasurementEditor } from './measurement-editor';

@Component({
  selector: 'app-laboratory-measurements',
  imports: [FormsModule, MeasurementEditor],
  templateUrl: './laboratory-measurements.html',
})
export class LaboratoryMeasurements {
  private readonly api = inject(LaboratoryMeasurementsService);
  private readonly tenant = inject(TenantService);
  readonly idResultado = input.required<number>();
  readonly editable = input.required<boolean>();
  private readonly scope = computed(() =>
    [this.idResultado(), this.tenant.clinicaId(), this.tenant.selectedTenantId()].join('|'));
  private request?: Subscription;
  private operation?: string;
  protected readonly job = signal<Job | null>(null);
  protected readonly rows = signal<Measurement[]>([]);
  protected readonly dirty = signal(false);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly correction = signal<{ version: Version; row: Measurement } | null>(null);
  protected reason = '';
  protected readonly canConfirm = computed(() => !this.dirty() && !!this.rows().length
    && this.rows().every((row) => row.revisada)
    && ['COINCIDE', 'VERIFICADA'].includes(this.job()?.identidad ?? ''));

  constructor() {
    inject(DestroyRef).onDestroy(() => this.request?.unsubscribe());
    effect(() => {
      this.scope();
      untracked(() => {
        this.request?.unsubscribe();
        this.loading.set(false);
        this.job.set(null);
        this.rows.set([]);
        this.correction.set(null);
        this.reason = '';
        this.operation = undefined;
        this.fetch();
      });
    });
    effect((cleanup) => {
      if (this.job()?.estado === 'PROCESANDO' && !this.loading() && !this.error()) {
        const poll = timer(1800).subscribe(() => this.fetch());
        cleanup(() => poll.unsubscribe());
      }
    });
  }

  protected fetch() { this.run(this.api.read(this.idResultado())); }

  protected start(retry = false) { this.run(this.api.start(this.idResultado(), retry)); }

  protected edit(row: Measurement) {
    this.rows.update((rows) => rows.map((item) => item.id === row.id ? row : item));
    this.dirty.set(true);
  }

  protected discard(id: string) {
    this.rows.update((rows) => rows.filter((row) => row.id !== id));
    this.dirty.set(true);
  }

  protected save() {
    const job = this.job();
    if (job) this.run(this.api.save(this.idResultado(), job.revision, this.rows()));
  }

  protected verify() {
    const job = this.job();
    if (job && this.reason.trim().length >= 10) {
      this.run(this.api.verify(this.idResultado(), job.revision, this.reason.trim()));
    }
  }

  protected confirm() {
    const job = this.job();
    if (job && this.canConfirm()) {
      this.operation ??= crypto.randomUUID();
      this.run(this.api.confirm(this.idResultado(), job.revision, this.operation));
    }
  }

  protected openCorrection(version: Version) {
    this.operation = undefined;
    this.reason = '';
    this.correction.set({ version, row: { ...version.fila, revisada: false } });
  }

  protected changeCorrection(row: Measurement) {
    this.operation = undefined;
    this.correction.update((editing) => editing && { ...editing, row });
  }

  protected rectify() {
    const item = this.correction();
    if (item?.row.revisada && this.reason.trim().length >= 10) {
      this.operation ??= crypto.randomUUID();
      this.run(this.api.rectify(this.idResultado(), item.row, item.version.version, this.reason.trim(), this.operation));
    }
  }

  private run(request: Observable<Job | null>) {
    if (this.loading()) return;
    const scope = this.scope();
    this.loading.set(true);
    this.error.set('');
    this.request = request.pipe(finalize(() => {
      if (this.scope() === scope) this.loading.set(false);
    })).subscribe({
      next: (job) => {
        if (this.scope() !== scope) return;
        this.job.set(job);
        this.rows.set(job?.filas ?? []);
        this.dirty.set(false);
        this.correction.set(null);
        this.operation = undefined;
        this.reason = '';
      },
      error: (error: unknown) => {
        if (this.scope() === scope) this.error.set(laboratoryError(error));
      },
    });
  }
}
