import { afterNextRender, Component, computed, effect, ElementRef, inject, Injector, signal, untracked, viewChild, viewChildren } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { Router } from '@angular/router';
import { catchError, finalize, Observable, of, Subscription, switchMap, throwError } from 'rxjs';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { TokenService } from '../../../core/services/token.service';
import { AssistantApi, Booking, HelpAction, HelpFilters, HelpReply, HelpTurn, Preferences } from './assistant-api';
import { BookingOptions } from './booking-options';
import { assistantDestination, assistantScreen, HelpGuides } from './help-guides';

interface Message {
  author: 'Tú' | 'Asistente';
  text: string;
  help?: HelpReply;
  actions?: HelpAction[];
  page?: number;
}

@Component({
  selector: 'app-assistant-panel',
  imports: [DatePipe, FormsModule, HelpGuides, BookingOptions],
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
  private lastPause: string | null = null;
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
  protected readonly quickAccess = signal<HelpReply['accesos_rapidos']>(null);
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
    if (this.busy()) return;
    if (this.mode() === 'booking') this.pauseBooking();
    this.help({ pagina: 0 });
  }

  private pauseBooking(): void {
    this.mode.set('help');
    const draft = this.booking();
    if (!draft || draft.resultado) return;
    const key = draft.id + ':' + draft.revision;
    if (this.lastPause === key) return;
    this.lastPause = key;
    this.add({ author: 'Asistente', text: 'La reserva sigue en preparación. Puedes volver con Retomar reserva.' });
  }

  protected startBooking(): void {
    if (!this.canBook() || this.busy() || this.mode() === 'booking') return;
    this.run(this.openBooking(this.booking()), (response) => this.showBooking(response));
  }

  protected send(): void {
    const text = this.message.trim();
    if (!text || this.busy() || !this.visible()) return;
    this.message = '';
    this.add({ author: 'Tú', text });

    const draft = this.booking();
    if (this.mode() === 'booking' && draft && !draft.resultado) {
      switch (this.bookingTurn(text)) {
        case 'booking':
          this.run(this.api.message(draft, text), (response) => this.setBooking(response));
          return;
        case 'clarify':
          this.add({
            author: 'Asistente',
            text: '¿Quieres seguir con la reserva o consultar ayuda? Escribe tu preferencia o pulsa Ayuda.',
          });
          return;
        case 'help':
          this.pauseBooking();
          break;
        case 'greet':
          break;
      }
    }
    this.help({ mensaje: text });
  }

  private bookingTurn(text: string): 'booking' | 'help' | 'clarify' | 'greet' {
    const normalized = text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
      .replace(/[¿?¡!.,;:]+/g, ' ').trim();
    const phrase = normalized.replace(/^(?:(?:hola(?: asistente)?|buen dia|buenos dias|buenas tardes|buenas noches|buenas|que tal|como estas)(?:\s+|$))+/, '');
    if (normalized && !phrase) return 'greet';
    if (/^(?:ayuda|(?:volver|vuelve|volvamos) a (?:la )?ayuda|(?:quiero|necesito) ayuda|que puedes hacer)$/.test(phrase) ||
        /\b(?:como empiezo aqui|para que sirve esta pantalla|que puedo hacer aqui)\b/.test(phrase)) {
      return 'help';
    }
    const namesAnotherFeature = /\b(?:mis(?: \w+){0,3} citas|documentos|buscar especialistas)\b/.test(phrase);
    const asksForRecords = /^(?:que|cuales|cuantas|tengo|dame|muestrame)\b/.test(phrase) &&
      /\b(?:documentos|citas)\b/.test(phrase);
    if (!namesAnotherFeature && !asksForRecords) return 'booking';

    const asksForAccess = /^(?:(?:y\s+)?(?:como|donde)\s+(?:puedo\s+)?|(?:quiero|necesito)\s+)?(?:consultar|consulto|consulta|ver|veo|abrir|abro|abre|entrar|entro|encontrar|encuentro|acceder|accedo|buscar|busco)\b/.test(phrase);
    const statesPreference = /\b(?:que sea|prefiero|mejor|cambia(?:r)?|modifica(?:r)?)\b/.test(phrase);
    if ((asksForAccess || asksForRecords) && !statesPreference) return 'help';
    if (statesPreference && !asksForAccess) return 'booking';
    return 'clarify';
  }

  protected choose(action: HelpAction): void {
    if (this.busy()) return;
    if (action.tipo === 'orientar') {
      if (this.mode() === 'booking') this.pauseBooking();
      this.help({ tema: action.id });
    } else if (action.tipo === 'abrir') {
      this.navigate(action.id, action.filtros, action.cita_id);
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
    this.run(this.openBooking(booking).pipe(switchMap((current) => !current || current.resultado
      ? of(current)
      : this.api.search(current, current.preferencias))), (response) => this.showBooking(response));
  }

  protected navigate(id: string, filters?: HelpFilters | null, citaId?: number | null): void {
    let route = assistantDestination(id);
    if (citaId != null) {
      if (!Number.isSafeInteger(citaId) || citaId < 1) return;
      if (id === 'teleconsulta_medico') route = '/admin/teleconsulta/' + citaId;
      else if (id === 'teleconsulta_paciente') route = '/citas/' + citaId + '/teleconsulta';
      else return;
    }
    if (!route) return;
    this.open.set(false);
    const queryParams = filters && (id === 'consultas' || id === 'mis_citas')
      ? { fecha: filters.fecha, desde: filters.desde, estado: filters.estado }
      : undefined;
    void this.router.navigateByUrl(queryParams ? this.router.createUrlTree([route], { queryParams }) : route);
  }

  private help(turn: HelpTurn): void {
    const scope = this.scope();
    const generation = this.generation;
    const current = () => this.scope() === scope && this.generation === generation;
    const response = this.api.help(assistantScreen(this.router.url), { ...turn, contexto: this.helpContext });
    this.run(response.pipe(switchMap((reply): Observable<HelpReply | Booking | null> => {
      if (!current()) return of(reply);
      this.helpContext = reply.contexto ?? null;
      if (reply.accesos_rapidos) this.quickAccess.set(reply.accesos_rapidos);
      this.bookingAllowed.set(reply.puede_reservar);
      const text = turn.mensaje;
      if (reply.intencion !== 'reservar' || !text || !this.canBook()) return of(reply);
      const draft = this.booking();
      if (draft?.resultado) return of(reply);
      return this.openBooking(draft).pipe(switchMap((started) => {
        if (!started || started.resultado || !current()) return of(started);
        this.enterBooking(started);
        return this.api.message(started, text);
      }));
    })), (value) => {
      if (value && 'intencion' in value) {
        if (turn.pagina === 0 && this.history().some((item) =>
          item.page === 0 && item.help?.intencion === 'descubrir' && item.text === value.mensaje &&
          item.help.tiene_mas === value.tiene_mas &&
          JSON.stringify(item.actions) === JSON.stringify(value.acciones))) return;
        this.add({ author: 'Asistente', text: value.mensaje, help: value, actions: value.acciones,
          page: turn.pagina ?? 0 });
      } else {
        this.showBooking(value);
      }
    });
  }

  private openBooking(draft: Booking | null): Observable<Booking | null> {
    if (!draft) return this.api.start();

    // Only the read can use the status alone for a missing conversation.
    return this.api.read(draft.id).pipe(catchError((err: HttpErrorResponse) =>
      err.status === 404 || this.bookingEnded(err) ? of(null) : throwError(() => err),
    ));
  }

  private bookingEnded(err: HttpErrorResponse): boolean {
    return err.status === 409 && err.error?.detail === 'La conversación terminó. Inicia otra para reservar.';
  }

  private enterBooking(booking: Booking): void {
    this.bookingClinic = this.tenant.clinicaId();
    this.booking.set(booking);
    this.mode.set('booking');
  }

  private showBooking(booking: Booking | null): void {
    if (booking) {
      const previous = this.booking();
      const sameRevision = previous?.id === booking.id && previous.revision === booking.revision;
      this.enterBooking(booking);
      if (!sameRevision || previous.mensaje !== booking.mensaje) {
        this.add({ author: 'Asistente', text: booking.mensaje });
      }
      return;
    }
    this.booking.set(null);
    this.bookingClinic = null;
    this.mode.set('help');
    this.add({
      author: 'Asistente',
      text: 'La conversación anterior ya no está disponible. Inicia otra para reservar.',
      actions: [{ tipo: 'reservar', id: 'reservar_consulta', etiqueta: 'Iniciar otra reserva' }],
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
        if (this.mode() === 'booking' && this.booking() && (
          this.bookingEnded(err) || (err.status === 404 && detail === 'Conversación no encontrada')
        )) {
          this.showBooking(null);
          return;
        }
        if (err.status === 409 && this.mode() === 'booking' && this.booking()) {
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
    this.lastPause = null;
    this.quickAccess.set(null);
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
