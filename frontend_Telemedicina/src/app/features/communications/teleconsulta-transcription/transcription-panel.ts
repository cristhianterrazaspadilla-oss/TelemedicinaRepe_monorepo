import { Component, computed, DestroyRef, effect, inject, input, signal, untracked } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { finalize, Observable, Subscription, timeout } from 'rxjs';
import { TranscriptApi, TranscriptState } from './transcription-api';

const FORMATS = [
  ['audio/webm;codecs=opus', 'webm'], ['audio/webm', 'webm'],
  ['audio/ogg;codecs=opus', 'ogg'], ['audio/mp4', 'mp4'],
] as const;

@Component({
  selector: 'app-transcription-panel',
  imports: [FormsModule],
  templateUrl: './transcription-panel.html',
})
export class TranscriptionPanel {
  readonly cita = input.required<number>();
  readonly sala = input(false);
  readonly audio = input<() => MediaStreamTrack | undefined>(() => undefined);

  private readonly api = inject(TranscriptApi);
  private readonly destroyRef = inject(DestroyRef);
  private readonly cliente = globalThis.crypto?.randomUUID?.() ?? '';
  private readonly mime = typeof MediaRecorder === 'undefined'
    ? undefined : FORMATS.find(([format]) => MediaRecorder.isTypeSupported(format));
  protected readonly compatible = !!this.mime && !!this.cliente;
  protected readonly estado = signal<TranscriptState | null>(null);
  protected readonly error = signal('');
  protected readonly grabando = signal(false);
  protected readonly cargando = signal(false);
  protected readonly texto = signal('');
  protected readonly modificado = computed(() => this.texto().trim() !== (this.estado()?.resumen ?? ''));
  protected readonly consented = signal(false);
  protected readonly vozAusente = computed(() => {
    const segmentos = this.estado()?.segmentos ?? [];
    if (!segmentos.length) return '';
    if (!segmentos.some((segmento) => segmento.rol === 'DOCTOR')) return 'médico';
    if (!segmentos.some((segmento) => segmento.rol === 'PACIENTE')) return 'paciente';
    return '';
  });
  private destroyed = false;
  private recorder?: MediaRecorder;
  private segmentTimer?: ReturnType<typeof setTimeout>;
  private poll?: Subscription;
  private readonly uploads = new Set<Subscription>();
  private sequence = 0;
  private clock?: { sampledAt: number; elapsed: number; uncertainty: number };

  constructor() {
    effect((cleanup) => {
      const id = this.cita();
      const inRoom = this.sala();
      untracked(() => this.refrescar(id));
      const timer = setInterval(() => {
        if (inRoom || (this.estado()?.pendientes ?? 0) > 0) this.refrescar(id);
      }, 2200);
      cleanup(() => {
        clearInterval(timer);
        this.poll?.unsubscribe();
        this.limpiarCaptura();
      });
    });
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      this.detener();
    });
  }

  private limpiarCaptura(): void {
    this.consented.set(false);
    this.detener();
  }

  protected refrescar(id = this.cita()): void {
    if (this.poll && !this.poll.closed || this.cargando()) return;
    const sent = performance.now();
    this.poll = this.api.state(id, this.cliente || undefined).pipe(timeout(6000), takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (state) => {
        if (id !== this.cita()) return;
        this.aplicar(state, sent);
      },
      error: (err) => {
        this.detener();
        if (!this.sala() && err?.status !== 404) this.error.set('No se pudo consultar la transcripción.');
      },
    });
  }

  protected consentimiento(acepta: boolean): void {
    if (!this.cliente || (acepta && !this.compatible) || this.cargando()) return;
    if (!acepta) {
      this.consented.set(false);
      this.detener();
    }
    this.ejecutar(this.api.consent(this.cita(), acepta, this.cliente), () => { this.consented.set(acepta); });
  }

  protected borrador(): void {
    if (!this.estado()?.pendientes) this.ejecutar(this.api.draft(this.cita()));
  }

  protected guardar(): void {
    const state = this.estado();
    if (state && this.texto().trim()) this.ejecutar(
      this.api.edit(this.cita(), this.texto().trim(), state.revision),
    );
  }

  protected confirmar(): void {
    const state = this.estado();
    if (state?.resumen && !this.modificado() && !state.confirmado_en)
      this.ejecutar(this.api.confirm(this.cita(), state.revision));
  }

  private ejecutar(operation: Observable<TranscriptState>, before?: () => void): void {
    if (this.cargando()) return;
    const id = this.cita();
    this.poll?.unsubscribe();
    const sent = performance.now();
    this.cargando.set(true);
    this.error.set('');
    operation.pipe(timeout(30000), takeUntilDestroyed(this.destroyRef), finalize(() => this.cargando.set(false)))
      .subscribe({
        next: (state) => {
          if (id !== this.cita()) return;
          before?.();
          this.aplicar(state, sent);
        },
        error: (error) => {
          this.error.set(typeof error?.error?.detail === 'string' ? error.error.detail :
            'La acción no se completó. Vuelve a intentarlo.');
        },
      });
  }

  private aplicar(state: TranscriptState, sent: number): void {
    const old = this.estado();
    if (old && state.epoca < old.epoca) return;
    const now = performance.now();
    const halfRtt = Math.ceil((now - sent) / 2);
    this.clock = halfRtt <= 3500
      ? { sampledAt: now, elapsed: state.transcurrido_ms + halfRtt, uncertainty: halfRtt + 100 }
      : undefined;
    if (old && (state.epoca !== old.epoca || !state.captura_propia || !this.clock)) {
      this.detener(!state.finalizada);
    }
    if (this.consented() && state.activa && !state.captura_propia) this.consented.set(false);
    if (!old || state.revision !== old.revision) this.texto.set(state.resumen ?? '');
    this.estado.set(state);
    if (state.captura_propia && !this.audio()() && this.recorder?.state === 'recording') {
      this.recorder.stop();
    } else {
      this.grabar(state);
    }
  }

  private grabar(state: TranscriptState): void {
    const started = performance.now();
    const clock = this.clock;
    if (this.destroyed || !this.sala() || !this.consented() || !state.captura_propia
      || !this.mime || this.recorder || !clock || started - clock.sampledAt > 8000) return;
    const track = this.audio()();
    if (!track) return;
    const [type, ext] = this.mime;
    const id = this.cita();
    const epoca = state.epoca;
    const sequence = ++this.sequence;
    const startMs = Math.max(0, Math.round(clock.elapsed + started - clock.sampledAt));
    const chunks: Blob[] = [];
    try {
      const recorder = new MediaRecorder(new MediaStream([track]), { mimeType: type });
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recorder.onerror = () => {
        this.detener();
        this.error.set('La captura se interrumpió. La videollamada continúa.');
      };
      recorder.onstop = () => {
        if (this.recorder !== recorder) return;
        this.recorder = undefined;
        this.grabando.set(false);
        const current = this.estado();
        if (!this.consented() || !current?.captura_propia || current.epoca !== epoca || this.cita() !== id) return;
        const mime = type.split(';')[0];
        const blob = new Blob(chunks, { type: mime });
        const durationMs = Math.round(performance.now() - started);
        if (!blob.size || blob.size > 5 * 1024 * 1024 || durationMs > 20_000 || this.uploads.size >= 3) {
          this.error.set('Se omitió un fragmento. La transcripción puede quedar incompleta.');
        } else {
          const upload = this.api.upload(id, blob, 'fragmento.' + ext, this.cliente, epoca, crypto.randomUUID(), {
            secuencia: sequence, inicio_ms: startMs, duracion_ms: Math.max(1, durationMs),
            incertidumbre_ms: clock.uncertainty,
          }).pipe(timeout(35000), takeUntilDestroyed(this.destroyRef)).subscribe({
            error: () => this.error.set('Un fragmento no se transcribió. La transcripción puede quedar incompleta.'),
          });
          this.uploads.add(upload);
          upload.add(() => this.uploads.delete(upload));
        }
        this.grabar(current);

      };
      this.recorder = recorder;
      recorder.start();
      this.grabando.set(true);
      this.segmentTimer = setTimeout(() => {
        if (this.recorder === recorder && recorder.state === 'recording') recorder.stop();
      }, 13000);
    } catch {
      this.detener();
      this.error.set('No se pudo capturar el micrófono. La videollamada continúa.');
    }
  }

  private detener(cancelUploads = true): void {
    clearTimeout(this.segmentTimer);
    if (cancelUploads) this.uploads.forEach((upload) => upload.unsubscribe());
    const recorder = this.recorder;
    this.recorder = undefined;
    this.grabando.set(false);
    if (recorder && recorder.state !== 'inactive') recorder.stop();
  }
}
