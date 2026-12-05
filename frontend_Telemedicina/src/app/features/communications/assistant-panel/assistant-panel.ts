import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { finalize, Observable, of, Subscription, switchMap } from 'rxjs';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { AssistantApi, Booking, Guide, Preferences } from './assistant-api';
import { BookingOptions } from './booking-options';
import { assistantDestination, assistantScreen, HelpGuides } from './help-guides';

interface Message {
  author: 'Tú' | 'Asistente';
  text: string;
  guides?: Guide[];
}

@Component({
  selector: 'app-assistant-panel',
  imports: [FormsModule, HelpGuides, BookingOptions],
  templateUrl: './assistant-panel.html',
  styleUrl: './assistant-panel.css',
})
export class AssistantPanel {
  private readonly auth = inject(AuthService);
  private readonly tenant = inject(TenantService);
  private readonly router = inject(Router);
  private readonly api = inject(AssistantApi);
  private request?: Subscription;
  private generation = 0;
  private bookingClinic: number | null = null;
  protected readonly visible = computed(() => this.auth.isAuthenticated() && !!this.auth.currentUser());
  protected readonly canBook = computed(() => this.auth.isPaciente() && this.tenant.isClinicaActiva() &&
    !!this.tenant.clinicaId());
  private readonly scope = computed(() => {
    if (!this.visible()) return '';
    return [this.auth.currentUser()?.id_usuario, this.tenant.clinicaId(),
      this.tenant.selectedTenantId(), this.tenant.currentTenant()?.rol].join('|');
  });
  protected readonly open = signal(false);
  protected readonly busy = signal(false);
  protected readonly mode = signal<'help' | 'booking'>('help');
  protected readonly history = signal<Message[]>([]);
  protected readonly booking = signal<Booking | null>(null);
  protected readonly notice = signal('');
  protected readonly refreshAvailable = signal(false);
  protected message = '';

  constructor() {
    effect(() => {
      const scope = this.scope();
      untracked(() => {
        this.reset(!!scope);
        this.open.set(false);
      });
    });
    this.router.events.pipe(takeUntilDestroyed()).subscribe(() => {
      if (this.router.url === '/logout') this.open.set(false);
    });
  }

  protected toggle(): void {
    this.open.update((open) => !open);
    if (this.open() && !this.history().length && !this.busy()) this.help('');
  }

  protected startOver(): void {
    const mode = this.mode();
    this.reset(true);
    if (mode === 'booking' && this.canBook()) this.startBooking();
    else this.help('');
  }

  protected showHelp(): void {
    if (this.mode() === 'help') return;
    this.reset(true);
    this.help('');
  }

  protected startBooking(): void {
    if (!this.canBook() || this.busy() || this.booking()) return;
    this.mode.set('booking');
    this.history.set([]);
    this.run(this.api.start(), (booking) => {
      this.bookingClinic = this.tenant.clinicaId();
      this.setBooking(booking);
    });
  }

  protected send(): void {
    const text = this.message.trim();
    if (!text || this.busy() || !this.visible()) return;
    this.message = '';
    const booking = this.booking();
    if (this.mode() === 'booking') {
      if (!booking || booking.resultado) return;
      this.add({ author: 'Tú', text });
      this.run(this.api.message(booking, text), (response) => this.setBooking(response));
    } else if (this.canBook() && /\b(?:reservar|agendar|programar)\b/i.test(text) && !/^\s*(?:c[oó]mo|d[oó]nde)\b/i.test(text)) {
      this.history.set([{ author: 'Tú', text }]);
      this.mode.set('booking');
      this.run(this.api.start().pipe(switchMap((started) => this.api.message(started, text))), (response) => {
        this.bookingClinic = this.tenant.clinicaId();
        this.setBooking(response);
      });
    } else {
      this.help(text);
    }
  }

  protected search(preferences: Preferences): void {
    const booking = this.booking();
    if (booking) this.run(this.api.search(booking, preferences), (response) => this.setBooking(response));
  }

  protected propose(id: string): void {
    const booking = this.booking();
    if (booking) this.run(this.api.propose(booking, id), (response) => this.setBooking(response));
  }

  protected confirm(id: string): void {
    const booking = this.booking();
    if (!booking || booking.propuesta?.id !== id) return;
    this.run(this.api.confirm(booking, id), (receipt) => {
      this.booking.set({ ...booking, estado: 'REGISTRADA', opciones: [], propuesta: null, resultado: receipt });
    });
  }

  protected refresh(): void {
    const booking = this.booking();
    if (!booking) return;
    this.run(this.api.read(booking.id).pipe(switchMap((current) => current.resultado
      ? of(current)
      : this.api.search(current, current.preferencias))), (response) => this.setBooking(response));
  }

  protected navigate(id: string): void {
    const route = assistantDestination(id);
    if (!route) return;
    this.open.set(false);
    void this.router.navigateByUrl(route);
  }

  private help(text: string): void {
    if (text) this.add({ author: 'Tú', text });
    this.run(this.api.help(assistantScreen(this.router.url), text), (answer) => {
      this.add({ author: 'Asistente', text: answer.mensaje, guides: answer.guias });
    });
  }

  private setBooking(booking: Booking): void {
    this.booking.set(booking);
    this.add({ author: 'Asistente', text: booking.mensaje });
  }

  private add(message: Message): void {
    this.history.update((items) => [...items, message].slice(-20));
  }

  private run<T>(observable: Observable<T>, apply: (value: T) => void): void {
    if (this.busy()) return;
    const generation = this.generation;
    const scope = this.scope();
    const current = () => this.generation === generation && this.scope() === scope;
    this.notice.set('');
    this.refreshAvailable.set(false);
    this.busy.set(true);
    this.request = observable.pipe(finalize(() => {
      if (current()) this.busy.set(false);
    })).subscribe({
      next: (value) => { if (current()) apply(value); },
      error: (err: HttpErrorResponse) => {
        if (!current()) return;
        const detail = err.error?.detail;
        if (err.status === 409 && this.booking()) {
          this.refreshAvailable.set(true);
          this.booking.update((booking) => booking && { ...booking, estado: 'RECOPILANDO', propuesta: null, opciones: [] });
        }
        this.notice.set(typeof detail === 'string' ? detail :
          'No se recibió respuesta. Puedes volver a intentar la acción.');
      },
    });
  }

  private reset(close: boolean): void {
    const existing = this.booking();
    const clinic = this.bookingClinic;
    this.generation += 1;
    this.request?.unsubscribe();
    if (close && existing && clinic) this.api.close(existing.id, clinic).subscribe({ error: () => {} });
    this.bookingClinic = null;
    this.mode.set('help');
    this.booking.set(null);
    this.busy.set(false);
    this.notice.set('');
    this.refreshAvailable.set(false);
    this.history.set([]);
    this.message = '';
  }
}
