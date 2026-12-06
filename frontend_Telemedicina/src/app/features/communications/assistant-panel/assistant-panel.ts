import { afterNextRender, Component, computed, effect, ElementRef, inject, Injector, signal, untracked, viewChild, viewChildren } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { finalize, Observable, of, Subscription, switchMap } from 'rxjs';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { TokenService } from '../../../core/services/token.service';
import { AssistantApi, Booking, HelpAction, HelpReply, HelpTurn, Preferences } from './assistant-api';
import { BookingOptions } from './booking-options';
import { assistantDestination, assistantScreen, HelpGuides } from './help-guides';

interface Message {
  author: 'Tú' | 'Asistente';
  text: string;
  help?: HelpReply;
  page?: number;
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
  private readonly tokens = inject(TokenService);
  private readonly router = inject(Router);
  private readonly api = inject(AssistantApi);
  private readonly injector = inject(Injector);
  private readonly viewport = viewChild<ElementRef<HTMLElement>>('viewport');
  private readonly composer = viewChild<ElementRef<HTMLInputElement>>('composer');
  private readonly launcher = viewChild<ElementRef<HTMLButtonElement>>('launcher');
  private readonly renderedMessages = viewChildren<ElementRef<HTMLElement>>('renderedMessage');
  private following = true;
  private request?: Subscription;
  private generation = 0;
  private bookingClinic: number | null = null;
  private helpContext: string | null = null;
  private readonly bookingAllowed = signal(false);
  protected readonly visible = computed(() => this.auth.isAuthenticated() && !!this.auth.currentUser());
  protected readonly canBook = computed(() => this.bookingAllowed() && this.auth.isPaciente() &&
    this.tenant.isClinicaActiva() && !!this.tenant.clinicaId());
  private readonly scope = computed(() => {
    if (!this.visible()) return '';
    return [this.auth.currentUser()?.id_usuario, this.tokens.decodeToken()?.jti, this.tenant.clinicaId(),
      this.tenant.selectedTenantId(), this.tenant.currentTenant()?.rol, this.tenant.isClinicaActiva()].join('|');
  });
  protected readonly open = signal(false);
  protected readonly busy = signal(false);
  protected readonly mode = signal<'help' | 'booking'>('help');
  protected readonly history = signal<Message[]>([]);
  protected readonly booking = signal<Booking | null>(null);
  protected readonly notice = signal('');
  protected readonly refreshAvailable = signal(false);
  protected readonly unreadReply = signal(false);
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
    if (this.open()) {
      if (!this.history().length && !this.busy()) this.help({});
      else if (this.following && this.history().length) this.showLatestReply();
    }
    afterNextRender(() => {
      if (this.open()) this.composer()?.nativeElement.focus({ preventScroll: true });
      else this.launcher()?.nativeElement.focus({ preventScroll: true });
    }, { injector: this.injector });
  }

  protected startOver(): void {
    if (this.busy()) return;
    this.reset(true);
    this.help({});
  }

  protected showHelp(): void {
    if (this.busy() || this.mode() === 'help') return;
    this.pauseBooking();
    if (!this.history().some((item) => item.help)) this.help({});
  }

  private pauseBooking(): void {
    this.mode.set('help');
    if (this.booking() && !this.booking()?.resultado) {
      this.add({ author: 'Asistente', text: 'La reserva sigue en preparación. Puedes volver con Retomar reserva.' });
    }
  }

  protected startBooking(): void {
    if (!this.canBook() || this.busy() || this.mode() === 'booking') return;
    const draft = this.booking();
    this.run(draft ? this.api.read(draft.id) : this.api.start(), (response) => {
      this.bookingClinic = this.tenant.clinicaId();
      this.mode.set('booking');
      this.setBooking(response);
    }, !!draft);
  }

  protected send(): void {
    const text = this.message.trim();
    if (!text || this.busy() || !this.visible()) return;
    this.message = '';
    if (this.mode() === 'booking' && this.isHelpTurn(text)) this.pauseBooking();
    const draft = this.booking();
    this.add({ author: 'Tú', text });
    if (this.mode() === 'booking' && draft && !draft.resultado) {
      this.run(this.api.message(draft, text), (response) => this.setBooking(response));
    } else {
      this.help({ mensaje: text });
    }
  }

  private isHelpTurn(text: string): boolean {
    const normalized = text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
    return /^[¿¡\s]*(?:ayuda|(?:y\s+)?(?:como|donde|que)\b|vol(?:ver|vamos) a (?:la )?ayuda)\b/.test(normalized) ||
      /\b(?:mis citas|mis documentos|buscar especialistas)\b/.test(normalized);
  }

  protected choose(action: HelpAction): void {
    if (this.busy()) return;
    if (action.tipo === 'orientar') {
      if (this.mode() === 'booking') this.pauseBooking();
      this.help({ tema: action.id });
    } else if (action.tipo === 'abrir') {
      this.navigate(action.id);
    } else if (action.tipo === 'reservar' && action.id === 'reservar_consulta') {
      this.startBooking();
    }
  }

  protected more(page: number): void {
    if (this.mode() === 'help') this.help({ pagina: page + 1 });
  }

  protected rememberScroll(): void {
    const box = this.viewport()?.nativeElement;
    if (box) this.following = box.scrollHeight - box.clientHeight - box.scrollTop <= 48;
  }

  protected showLatestReply(focus = false): void {
    this.unreadReply.set(false);
    afterNextRender(() => {
      if (!focus && !this.following) {
        if (this.history().at(-1)?.author === 'Asistente') this.unreadReply.set(true);
        return;
      }
      const box = this.viewport()?.nativeElement;
      const reply = this.renderedMessages().at(-1)?.nativeElement;
      if (box && reply) {
        box.scrollTop += reply.getBoundingClientRect().top - box.getBoundingClientRect().top - 8;
        if (focus) reply.focus({ preventScroll: true });
      }
    }, { injector: this.injector });
  }

  protected search(preferences: Preferences): void {
    const booking = this.booking();
    if (this.mode() === 'booking' && booking) {
      this.run(this.api.search(booking, preferences), (response) => this.setBooking(response));
    }
  }

  protected propose(id: string): void {
    const booking = this.booking();
    if (this.mode() === 'booking' && booking) {
      this.run(this.api.propose(booking, id), (response) => this.setBooking(response));
    }
  }

  protected confirm(id: string): void {
    const booking = this.booking();
    if (this.mode() !== 'booking' || !booking || booking.propuesta?.id !== id) return;
    this.run(this.api.confirm(booking, id), (receipt) => {
      this.booking.set({ ...booking, estado: 'REGISTRADA', opciones: [], propuesta: null, resultado: receipt });
      this.add({ author: 'Asistente', text: 'La cita está registrada. Puedes consultarla en Mis citas.' });
    });
  }

  protected refresh(): void {
    const booking = this.booking();
    if (this.mode() !== 'booking' || !booking) return;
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

  private help(turn: HelpTurn): void {
    const scope = this.scope();
    const generation = this.generation;
    const current = () => this.scope() === scope && this.generation === generation;
    const response = this.api.help(assistantScreen(this.router.url), { ...turn, contexto: this.helpContext });
    this.run(response.pipe(switchMap((reply): Observable<HelpReply | Booking> => {
      if (!current()) return of(reply);
      this.helpContext = reply.contexto ?? null;
      this.bookingAllowed.set(reply.puede_reservar);
      if (reply.intencion !== 'reservar' || !turn.mensaje || !this.canBook()) return of(reply);
      const draft = this.booking();
      if (draft?.resultado) return of(reply);
      const start = draft ? this.api.read(draft.id) : this.api.start();
      return start.pipe(switchMap((started) => {
        if (!current()) return of(started);
        this.bookingClinic = this.tenant.clinicaId();
        this.booking.set(started);
        this.mode.set('booking');
        return this.api.message(started, turn.mensaje!);
      }));
    })), (value) => {
      if ('intencion' in value) {
        this.add({ author: 'Asistente', text: value.mensaje, help: value, page: turn.pagina ?? 0 });
      } else {
        this.setBooking(value);
      }
    });
  }

  private setBooking(booking: Booking): void {
    this.booking.set(booking);
    this.add({ author: 'Asistente', text: booking.mensaje });
  }

  private add(message: Message): void {
    this.history.update((items) => [...items, message].slice(-20));
    if (message.author === 'Asistente') {
      if (this.open() && this.following) this.showLatestReply();
      else this.unreadReply.set(true);
    } else if (this.following) {
      this.showLatestReply();
    }
  }

  private run<T>(observable: Observable<T>, apply: (value: T) => void, resuming = false): void {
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
        if (resuming && (err.status === 409 || err.status === 404)) {
          this.booking.set(null);
          this.bookingClinic = null;
        } else if (err.status === 409 && this.mode() === 'booking' && this.booking()) {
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
    this.helpContext = null;
    this.bookingAllowed.set(false);
    this.following = true;
    this.unreadReply.set(false);
    this.mode.set('help');
    this.booking.set(null);
    this.busy.set(false);
    this.notice.set('');
    this.refreshAvailable.set(false);
    this.history.set([]);
    this.message = '';
  }
}
