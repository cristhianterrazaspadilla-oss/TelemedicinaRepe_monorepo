import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, Subject } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { TokenService } from '../../../core/services/token.service';
import { AssistantApi, Booking, HelpReply, Slot } from './assistant-api';
import { AssistantPanel } from './assistant-panel';
import { assistantDestination, assistantScreen } from './help-guides';

const helpReply = (overrides: Partial<HelpReply> = {}): HelpReply => ({
  mensaje: 'Ayuda', guias: [], fuente: 'estatica', intencion: 'descubrir',
  acciones: [], tiene_mas: false, puede_reservar: true, contexto: null, ...overrides,
});

describe('Panel de ayuda y reservas', () => {
  it('descarta una respuesta tardía cuando cambia la clínica', async () => {
    const selectedTenantId = signal<number | null>(2);
    const jti = signal('primera-sesion');
    const authenticated = signal(true);
    const delayed = new Subject<HelpReply>();
    const help = vi.fn()
      .mockReturnValueOnce(delayed)
      .mockReturnValueOnce(of(helpReply({ mensaje: 'Ayuda actual', contexto: 'actual' })))
      .mockReturnValueOnce(of(helpReply({ mensaje: 'Otra sesión' })));
    await TestBed.configureTestingModule({
      imports: [AssistantPanel],
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: {
          isAuthenticated: authenticated, currentUser: () => ({ id_usuario: 12 }), isPaciente: () => false,
        } },
        { provide: TenantService, useValue: {
          selectedTenantId, clinicaId: selectedTenantId, currentTenant: () => ({ rol: 'MEDICO' }),
          isClinicaActiva: () => true,
        } },
        { provide: AssistantApi, useValue: { help } },
        { provide: TokenService, useValue: { decodeToken: () => ({ jti: jti() }) } },
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(AssistantPanel);
    fixture.detectChanges();
    const root: HTMLElement = fixture.nativeElement;
    root.querySelector('button')?.click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Procesando');
    selectedTenantId.set(3);
    delayed.next(helpReply({ mensaje: 'Respuesta de la clínica anterior', contexto: 'anterior' }));
    fixture.detectChanges();
    root.querySelector('button')?.click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Ayuda actual');
    expect(root.textContent).not.toContain('Respuesta de la clínica anterior');
    jti.set('otra-sesion');
    fixture.detectChanges();
    root.querySelector('button')?.click();
    fixture.detectChanges();
    expect(help).toHaveBeenLastCalledWith('inicio', { contexto: null });
    expect(root.textContent).not.toContain('Ayuda actual');
    authenticated.set(false);
    fixture.detectChanges();
    expect(root.querySelector('button')).toBeNull();
  });

  it('resuelve identificadores y rutas de detalle mediante la lista autorizada', () => {
    expect(assistantDestination('reportes')).toBe('/admin/reportes');
    expect(assistantDestination('https://example.test')).toBeUndefined();
    expect(assistantDestination('__proto__')).toBeUndefined();
    expect(assistantScreen('/admin/documentos/57?tab=0')).toBe('documentos_panel');
  });

  it('envía la frase exacta a reservas, hidrata el formulario y anuncia la respuesta sin mover el historial leído', async () => {
    await TestBed.configureTestingModule({
      imports: [AssistantPanel],
      providers: [
        provideRouter([]), provideHttpClient(), provideHttpClientTesting(),
        { provide: AuthService, useValue: {
          isAuthenticated: () => true, currentUser: () => ({ id_usuario: 12 }), isPaciente: () => true,
        } },
        { provide: TenantService, useValue: {
          selectedTenantId: () => 2, clinicaId: () => 2, currentTenant: () => ({ rol: 'PACIENTE' }),
          isClinicaActiva: () => true,
        } },
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(AssistantPanel);
    const http = TestBed.inject(HttpTestingController);
    const root: HTMLElement = fixture.nativeElement;
    const button = (label: string) => Array.from(root.querySelectorAll('button'))
      .find((item) => item.textContent?.trim() === label);
    const booking: Booking = {
      id: 'spanish-date', estado: 'RECOPILANDO', revision: 0, especialidades: ['Medicina familiar'],
      opciones: [], propuesta: null, resultado: null, mensaje: 'Indica tus preferencias',
      preferencias: { fecha: null, especialidad: null, franja: null, modalidad: null },
    };
    fixture.detectChanges();
    button('Asistente')?.click();
    http.expectOne((request) => request.url.endsWith('/asistente/ayuda')).flush(helpReply());
    fixture.detectChanges();
    await fixture.whenStable();
    const message = root.querySelector<HTMLInputElement>('input[name=message]')!;
    const phrase = 'Quiero una consulta el 12 de enero de 2027, cualquier especialidad, franja y modalidad.';
    message.value = phrase;
    message.dispatchEvent(new Event('input', { bubbles: true }));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(button('Enviar')?.disabled).toBe(false);
    button('Enviar')!.click();
    const intent = http.expectOne((request) => request.url.endsWith('/asistente/ayuda'));
    expect(intent.request.body.mensaje).toBe(phrase);
    intent.flush(helpReply({ intencion: 'reservar' }));
    http.expectOne((request) => request.url.endsWith('/asistente/reservas')).flush(booking);
    const turn = http.expectOne((request) => request.url.endsWith('/spanish-date/mensaje'));
    expect(turn.request.body).toEqual({ revision: 0, mensaje: phrase });
    fixture.detectChanges();
    expect(button('Enviar')?.disabled).toBe(true);
    expect(root.textContent).toContain('Procesando…');
    const viewport = root.querySelector<HTMLElement>('.history')!;
    Object.defineProperties(viewport, { scrollHeight: { value: 900 }, clientHeight: { value: 300 } });
    viewport.scrollTop = 50;
    viewport.dispatchEvent(new Event('scroll'));
    turn.flush({
      ...booking, revision: 1, interpretacion: 'respaldo', mensaje: 'Conservé tus datos. No hay turnos.',
      preferencias: { fecha: '2027-01-12', especialidad: 'CUALQUIERA', franja: 'CUALQUIERA', modalidad: 'CUALQUIERA' },
    });
    fixture.detectChanges();
    await fixture.whenStable();
    expect(root.querySelector<HTMLInputElement>('input[name=date]')?.value).toBe('2027-01-12');
    expect(root.querySelector<HTMLSelectElement>('select[name=modality]')?.value).toBe('CUALQUIERA');
    expect(viewport.scrollTop).toBe(50);
    expect(button('Ver respuesta nueva')).toBeDefined();
    button('Ver respuesta nueva')?.click();
    fixture.detectChanges();
    expect(button('Ver respuesta nueva')).toBeUndefined();
    button('Buscar horarios')?.click();
    button('Buscar horarios')?.click();
    const search = http.expectOne((request) => request.url.endsWith('/spanish-date/buscar'));
    expect(search.request.body.preferencias.fecha).toBe('2027-01-12');
    search.flush({ ...booking, revision: 2, mensaje: 'No hay turnos', preferencias: search.request.body.preferencias });
    http.expectNone((request) => request.url.endsWith('/confirmar'));
    http.verify();
  });

  it('confirma la propuesta mostrada y espera el recibo incluso si hay un error y se reintenta', async () => {
    const slot: Slot = {
      id: 'slot', fecha: '2027-01-12', hora_inicio: '09:00', hora_fin: '09:30',
      zona: 'America/La_Paz', medico: 'Médica de prueba', especialidad: 'Pediatría',
      servicio: 'Consulta', modalidad: 'PRESENCIAL', duracion_minutos: 30, precio: '120.00', moneda: 'BOB',
    };
    const booking: Booking = {
      id: 'conversation', estado: 'OPCIONES', revision: 1, especialidades: ['Pediatría'],
      opciones: [slot], resultado: null, mensaje: 'Revisa los datos',
      preferencias: { fecha: slot.fecha, especialidad: slot.especialidad, franja: 'MANANA', modalidad: slot.modalidad },
      propuesta: null,
    };
    await TestBed.configureTestingModule({
      imports: [AssistantPanel],
      providers: [
        provideRouter([]), provideHttpClient(), provideHttpClientTesting(),
        { provide: AuthService, useValue: {
          isAuthenticated: () => true, currentUser: () => ({ id_usuario: 12 }), isPaciente: () => true,
        } },
        { provide: TenantService, useValue: {
          selectedTenantId: () => 2, clinicaId: () => 2, currentTenant: () => ({ rol: 'PACIENTE' }),
          isClinicaActiva: () => true,
        } },
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(AssistantPanel);
    const http = TestBed.inject(HttpTestingController);
    const root: HTMLElement = fixture.nativeElement;
    const button = (label: string) => Array.from(root.querySelectorAll('button'))
      .find((item) => item.textContent?.trim() === label);
    fixture.detectChanges();

    button('Asistente')?.click();
    http.expectOne((request) => request.url.endsWith('/asistente/ayuda')).flush(helpReply({
      acciones: [{ tipo: 'reservar', id: 'reservar_consulta', etiqueta: 'Reservar consulta' }],
    }));
    fixture.detectChanges();
    button('Reservar consulta')?.click();
    http.expectOne((request) => request.url.endsWith('/asistente/reservas')).flush(booking);
    fixture.detectChanges();
    button('Elegir horario')?.click();
    const prepare = http.expectOne((request) => request.url.endsWith('/conversation/propuesta'));
    expect(prepare.request.body).toEqual({ revision: 1, opcion_id: slot.id });
    const proposal: Booking = {
      ...booking, estado: 'PROPUESTA', revision: 2,
      propuesta: { id: 'visible-proposal', vence: '2027-01-12T12:00:00Z', turno: slot },
    };
    prepare.flush(proposal);
    fixture.detectChanges();
    button('Ayuda')?.click();
    fixture.detectChanges();
    expect(button('Confirmar reserva')).toBeUndefined();
    expect(root.textContent).toContain('La reserva sigue en preparación');
    button('Retomar reserva')?.click();
    const resume = http.expectOne((request) => request.url.endsWith('/reservas/conversation'));
    expect(resume.request.method).toBe('GET');
    resume.flush(proposal);
    fixture.detectChanges();
    http.expectNone((request) => request.method === 'DELETE');
    expect(root.textContent).toContain('120.00 BOB');

    await fixture.whenStable();
    const message = root.querySelector<HTMLInputElement>('input[name=message]')!;
    message.value = 'Confirma la reserva';
    message.dispatchEvent(new Event('input', { bubbles: true }));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(button('Enviar')?.disabled).toBe(false);
    message.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    const text = http.expectOne((request) => request.url.endsWith('/conversation/mensaje'));
    expect(text.request.body.mensaje).toBe('Confirma la reserva');
    text.flush(proposal);
    fixture.detectChanges();
    http.expectNone((request) => request.url.endsWith('/confirmar'));
    button('Confirmar reserva')?.click();
    const confirm = http.expectOne((request) => request.url.endsWith('/conversation/confirmar'));
    expect(confirm.request.method).toBe('POST');
    expect(confirm.request.body).toEqual({ propuesta_id: 'visible-proposal' });
    expect(root.textContent).not.toContain('Cita #228 registrada');
    confirm.flush({ detail: 'Servicio temporalmente indisponible' }, { status: 503, statusText: 'Service Unavailable' });
    fixture.detectChanges();
    expect(root.textContent).toContain('Servicio temporalmente indisponible');
    expect(root.textContent).not.toContain('Cita #228 registrada');
    button('Confirmar reserva')?.click();
    const retry = http.expectOne((request) => request.url.endsWith('/conversation/confirmar'));
    expect(retry.request.body).toEqual({ propuesta_id: 'visible-proposal' });
    retry.flush({ id_cita: 228, estado: 'PENDIENTE', destino: 'mis_citas' });
    fixture.detectChanges();
    expect(root.textContent).toContain('Cita #228 registrada');
    http.verify();
  });
});
