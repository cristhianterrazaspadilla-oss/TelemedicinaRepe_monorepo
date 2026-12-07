import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of, Subject } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { MicrophoneActivity } from '../../../core/services/microphone-activity.service';
import { VoiceCaptureService } from '../../../core/services/voice-capture.service';
import { TokenService } from '../../../core/services/token.service';
import { AssistantApi, Booking, HelpReply, Slot } from './assistant-api';
import { AssistantPanel } from './assistant-panel';
import { assistantDestination, assistantScreen } from './help-guides';

const helpReply = (overrides: Partial<HelpReply> = {}): HelpReply => ({
  mensaje: 'Ayuda', guias: [], fuente: 'estatica', intencion: 'descubrir',
  acciones: [], tiene_mas: false, puede_reservar: true, contexto: null, ...overrides,
});

async function openBookingPanel(openDraft = true, welcome: Partial<HelpReply> = {}, clinicId = () => 2) {
  await TestBed.configureTestingModule({
    imports: [AssistantPanel],
    providers: [
      provideRouter([]), provideHttpClient(), provideHttpClientTesting(),
      { provide: AuthService, useValue: {
        isAuthenticated: () => true, currentUser: () => ({ id_usuario: 12 }), isPaciente: () => true,
      } },
      { provide: TenantService, useValue: {
        selectedTenantId: clinicId, clinicaId: clinicId, currentTenant: () => ({ rol: 'PACIENTE' }),
        isClinicaActiva: () => true,
      } },
    ],
  }).compileComponents();

  const fixture = TestBed.createComponent(AssistantPanel);
  const http = TestBed.inject(HttpTestingController);
  const root: HTMLElement = fixture.nativeElement;
  const button = (label: string) => Array.from(root.querySelectorAll('button'))
    .find((item) => item.textContent?.trim() === label);
  const click = (label: string) => {
    button(label)!.click();
    fixture.detectChanges();
  };
  const request = (method: string, path: string) => http.expectOne(
    (match) => match.method === method && match.url.endsWith('/asistente' + path),
  );
  const send = async (text: string) => {
    await fixture.whenStable();
    const input = root.querySelector<HTMLInputElement>('input[name=message]')!;
    input.value = text;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    await fixture.whenStable();
    input.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();
  };
  const booking: Booking = {
    id: 'draft', estado: 'RECOPILANDO', revision: 3, especialidades: [],
    opciones: [], propuesta: null, resultado: null, mensaje: 'Indica tus preferencias',
    preferencias: { fecha: '2027-01-12', especialidad: 'CUALQUIERA', franja: null, modalidad: null },
  };
  fixture.detectChanges();
  click('Asistente');
  const initial = request('POST', '/ayuda');
  expect(initial.request.body.pagina).toBeUndefined();
  initial.flush(helpReply({ intencion: 'bienvenida', mensaje: '¿En qué te puedo ayudar?',
    contexto: openDraft ? 'tema-previo' : null, ...welcome }));
  fixture.detectChanges();
  if (openDraft) {
    click('Reservar');
    request('POST', '/reservas').flush(booking);
    fixture.detectChanges();
  }
  const openHelp = (reply = helpReply({ contexto: 'tema-previo' })) => {
    click('Ayuda');
    const discovery = request('POST', '/ayuda');
    expect(discovery.request.body.pagina).toBe(0);
    discovery.flush(reply);
    fixture.detectChanges();
  };
  return { fixture, http, root, button, click, request, send, booking, openHelp };
}

describe('Panel de ayuda y reservas', () => {
  it('mantiene accesos rápidos en el encabezado y pagina con el contexto vigente', async () => {
    const { fixture, http, root, button, request, send } = await openBookingPanel(false, {
      contexto: 'agenda-firmada',
      accesos_rapidos: { acciones: [{ tipo: 'orientar', id: 'mis_citas', etiqueta: 'Mis citas' }], tiene_mas: true },
    });
    const shortcuts = root.querySelector('header nav[aria-label="Accesos rápidos"]');
    expect(shortcuts?.textContent).toContain('Mis citas');
    expect(root.querySelector('[role="log"]')?.textContent).not.toContain('Mis citas');

    await send('Hola');
    const greeting = request('POST', '/ayuda');
    expect(greeting.request.body.contexto).toBe('agenda-firmada');
    greeting.flush(helpReply({ intencion: 'saludar', contexto: 'agenda-firmada' }));
    fixture.detectChanges();
    expect(root.querySelectorAll('header nav[aria-label="Accesos rápidos"]')).toHaveLength(1);
    button('Más opciones')?.click();
    const more = request('POST', '/ayuda');
    expect(more.request.body).toMatchObject({ pagina: 1, contexto: 'agenda-firmada' });
    more.flush(helpReply({ contexto: 'agenda-firmada' }));
    http.expectNone((req) => req.url.includes('/reservas'));
    http.verify();
  });

  it('evita repetir avisos al alternar Ayuda y Retomar con la misma revisión', async () => {
    const { fixture, http, root, click, request, send, booking, openHelp } = await openBookingPanel();
    const discovery = helpReply({ contexto: 'tema-previo', mensaje: 'Puedo orientar sobre tus funciones.' });
    openHelp(discovery);
    await send('Hola');
    request('POST', '/ayuda').flush(helpReply({ contexto: 'tema-previo', intencion: 'saludar', mensaje: '¡Hola!' }));
    fixture.detectChanges();
    click('Retomar reserva');
    request('GET', '/reservas/draft').flush(booking);
    fixture.detectChanges();
    openHelp(discovery);
    const history = root.querySelector('[role="log"]')?.textContent ?? '';
    expect(history.match(/La reserva sigue en preparación/g)).toHaveLength(1);
    expect(history.match(/Indica tus preferencias/g)).toHaveLength(1);
    expect(history.match(/Puedo orientar sobre tus funciones\./g)).toHaveLength(1);
    expect(history).toContain('TúHola');
    http.expectNone((req) => req.method === 'DELETE' || req.url.endsWith('/confirmar'));
    http.verify();
  });

  it('abre con una bienvenida y muestra el catálogo al pedir Ayuda', async () => {
    const { fixture, http, root, button, openHelp, request, send } = await openBookingPanel(false);
    expect(root.textContent).toContain('¿En qué te puedo ayudar?');
    expect(button('Ayuda')).toBeDefined();
    expect(button('Reservar')).toBeDefined();
    expect(button('Más opciones')).toBeUndefined();
    openHelp(helpReply({
      mensaje: 'Puedo consultar tus citas.', contexto: 'citas-previas', tiene_mas: true,
      acciones: [{ id: 'mis_citas', tipo: 'orientar', etiqueta: 'Mis citas' }],
    }));
    expect(button('Más opciones')).toBeDefined();
    await send('Hola');
    const greeting = request('POST', '/ayuda');
    expect(greeting.request.body).toMatchObject({ mensaje: 'Hola', contexto: 'citas-previas' });
    greeting.flush(helpReply({
      intencion: 'saludar', mensaje: '¡Hola! ¿En qué puedo ayudarte hoy?', contexto: 'citas-previas',
    }));
    fixture.detectChanges();
    expect(root.textContent).toContain('¡Hola! ¿En qué puedo ayudarte hoy?');
    expect(button('Mis citas')).toBeDefined();
    expect(button('Más opciones')).toBeUndefined();
    http.verify();
  });

  it('saluda en la reserva sin cambiar de modo ni tocar el borrador', async () => {
    const { fixture, http, root, request, send, booking } = await openBookingPanel();
    await send('Buenos días');
    const greeting = request('POST', '/ayuda');
    expect(greeting.request.body).toMatchObject({ mensaje: 'Buenos días', contexto: 'tema-previo' });
    greeting.flush(helpReply({ intencion: 'saludar', mensaje: '¡Hola!', contexto: 'tema-previo' }));
    fixture.detectChanges();
    expect(root.textContent).toContain('Indica tus preferencias');
    expect(root.querySelector('button[aria-pressed="true"]')?.textContent?.trim()).toBe('Reservar');
    http.expectNone((req) => req.url.includes('/reservas'));
    await send('Que sea presencial');
    const update = request('POST', '/reservas/draft/mensaje');
    expect(update.request.body.revision).toBe(booking.revision);
    update.flush(booking);
    http.verify();
  });

  it('deriva una consulta precedida por saludo sin cambiar la reserva', async () => {
    const { fixture, http, root, request, send, button } = await openBookingPanel();
    const text = 'Hola, ¿qué citas tengo mañana?';
    await send(text);
    const query = request('POST', '/ayuda');
    expect(query.request.body.mensaje).toBe(text);
    query.flush(helpReply({ intencion: 'consultar', mensaje: 'Citas del día' }));
    fixture.detectChanges();
    expect(root.textContent).toContain('Citas del día');
    expect(button('Retomar reserva')).toBeDefined();
    http.expectNone((req) => req.url.includes('/reservas'));
    http.verify();
  });

  it.each([
    ['Que sea presencial', 'modalidad', 'PRESENCIAL', 'modality'],
    ['Que sea por la tarde', 'franja', 'TARDE', 'time'],
    ['Que sea presencial para luego verla en mis citas', 'modalidad', 'PRESENCIAL', 'modality'],
  ])('envía «%s» como preferencia al borrador vigente', async (phrase, field, value, inputName) => {
    const { fixture, http, root, request, send, booking } = await openBookingPanel();
    await send(phrase);
    const turn = request('POST', '/reservas/draft/mensaje');
    expect(turn.request.body).toEqual({ mensaje: phrase, revision: booking.revision });
    turn.flush({
      ...booking, revision: 4, preferencias: { ...booking.preferencias, [field]: value },
    });
    fixture.detectChanges();
    await fixture.whenStable();
    expect(root.querySelector<HTMLSelectElement>('select[name=' + inputName + ']')?.value).toBe(value);
    http.expectNone((req) => req.url.endsWith('/ayuda') || req.url.endsWith('/confirmar'));
    http.verify();
  });

  it('pide aclaración por un tema aislado y pausa el borrador ante una consulta clara de ayuda', async () => {
    const { fixture, http, root, request, send, click, booking } = await openBookingPanel();
    await send('Mis citas');
    expect(root.textContent).toContain('¿Quieres seguir con la reserva o consultar ayuda?');
    http.expectNone(() => true);

    const question = '¿Cómo consulto mis documentos?';
    await send(question);
    const help = request('POST', '/ayuda');
    expect(help.request.body).toMatchObject({ mensaje: question, contexto: 'tema-previo' });
    help.flush(helpReply({ mensaje: 'Abre Mis documentos.' }));
    fixture.detectChanges();
    expect(root.textContent).toContain('La reserva sigue en preparación');
    click('Retomar reserva');
    request('GET', '/reservas/draft').flush(booking);
    http.expectNone((req) => req.method === 'DELETE' || req.url.endsWith('/confirmar'));
    http.verify();
  });

  it.each(['Ayuda', 'Reservar'])('dicta en %s, conserva el texto y solo envía al pulsar Enviar', async (mode) => {
    const { fixture, root, http, request, click } = await openBookingPanel(mode === 'Reservar');
    const capture = fixture.debugElement.injector.get(VoiceCaptureService);
    const start = vi.spyOn(capture, 'start').mockResolvedValue();
    const stop = vi.spyOn(capture, 'stop').mockResolvedValue({
      blob: new Blob(['audio ficticio'], { type: 'audio/webm' }), filename: 'dictado.webm',
    });
    const input = root.querySelector<HTMLInputElement>('input[name=message]')!;
    const edit = (text: string) => {
      input.value = text;
      input.dispatchEvent(new Event('input', { bubbles: true }));
      fixture.detectChanges();
    };
    edit('Por favor,');
    root.querySelector<HTMLButtonElement>('[aria-label="Iniciar dictado"]')!.click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(start).toHaveBeenCalledOnce();
    expect(root.textContent).toContain('Grabando en español');
    click('Detener');
    await fixture.whenStable();
    expect(stop).toHaveBeenCalledOnce();
    const tx = request('POST', '/transcribir');
    expect([...tx.request.body.keys()]).toEqual(['audio']);
    http.expectNone((req) => req.url.endsWith('/ayuda') || req.url.endsWith('/mensaje') || req.url.endsWith('/confirmar'));
    edit('Texto editado:');
    tx.flush({ texto: mode === 'Reservar' ? 'Confirma la reserva' : 'mis documentos' });
    await fixture.whenStable();
    fixture.detectChanges();
    const text = mode === 'Reservar' ? 'Texto editado: Confirma la reserva' : 'Texto editado: mis documentos';
    expect(input.value).toBe(text);
    http.expectNone((req) => req.url.endsWith('/ayuda') || req.url.endsWith('/mensaje') || req.url.endsWith('/confirmar'));
    edit(mode === 'Ayuda' ? text + ' recientes' : 'Confirma la reserva');
    const submit = root.querySelector<HTMLButtonElement>('.composer button[type="submit"]')!;
    submit.click();
    fixture.detectChanges();
    if (mode === 'Reservar') {
      const turn = request('POST', '/reservas/draft/mensaje');
      expect(turn.request.body).toEqual({ mensaje: 'Confirma la reserva', revision: 3 });
      turn.flush({ id: 'draft', estado: 'RECOPILANDO', revision: 4, resultado: null });
    } else {
      const turn = request('POST', '/ayuda');
      expect(turn.request.body.mensaje).toBe(text + ' recientes');
      turn.flush(helpReply());
    }
    http.expectNone((req) => req.url.endsWith('/confirmar'));
    http.verify();
  });

  it('cancela una transcripción pendiente, bloquea la captura en llamada y conserva el teclado', async () => {
    const { fixture, root, http, request, click, send } = await openBookingPanel(false);
    const capture = fixture.debugElement.injector.get(VoiceCaptureService);
    const microphone = TestBed.inject(MicrophoneActivity);
    const start = vi.spyOn(capture, 'start').mockResolvedValue();
    const cancel = vi.spyOn(capture, 'cancel');
    vi.spyOn(capture, 'stop').mockResolvedValue({ blob: new Blob(['test']), filename: 'dictado.wav' });
    const mic = () => root.querySelector<HTMLButtonElement>('[aria-label="Iniciar dictado"]')!;
    mic().click();
    await fixture.whenStable();
    fixture.detectChanges();
    click('Detener');
    await fixture.whenStable();
    fixture.detectChanges();
    const pending = request('POST', '/transcribir');
    click('Cancelar dictado');
    expect(pending.cancelled).toBe(true);
    expect(cancel).toHaveBeenCalled();
    expect(root.querySelector<HTMLInputElement>('input[name=message]')!.value).toBe('');
    microphone.enterCall();
    fixture.detectChanges();
    expect(mic().disabled).toBe(true);
    expect(start).toHaveBeenCalledOnce();
    await send('Texto por teclado');
    request('POST', '/ayuda').flush(helpReply());
    microphone.leaveCall();
    http.verify();
  });

  it('descarta un permiso tardío al cerrar y un resultado tardío al cambiar de clínica', async () => {
    const clinic = signal(2);
    const { fixture, root, request, click } = await openBookingPanel(false, {}, clinic);
    const capture = fixture.debugElement.injector.get(VoiceCaptureService);
    let permit!: () => void;
    vi.spyOn(capture, 'start').mockImplementationOnce(() => new Promise<void>((resolve) => { permit = resolve; }))
      .mockResolvedValue(undefined);
    vi.spyOn(capture, 'stop').mockResolvedValue({ blob: new Blob(['audio']), filename: 'dictado.wav' });
    const mic = () => root.querySelector<HTMLButtonElement>('[aria-label="Iniciar dictado"]')!;
    mic().click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Solicitando acceso al micrófono');
    click('Cerrar');
    permit();
    await fixture.whenStable();
    click('Asistente');
    expect(mic().disabled).toBe(false);
    mic().click();
    await fixture.whenStable();
    fixture.detectChanges();
    click('Detener');
    await fixture.whenStable();
    const tx = request('POST', '/transcribir');
    clinic.set(3);
    fixture.detectChanges();
    expect(tx.cancelled).toBe(true);
    click('Asistente');
    request('POST', '/ayuda').flush(helpReply());
    fixture.detectChanges();
    expect(root.querySelector<HTMLInputElement>('input[name=message]')!.value).toBe('');
  });

  it('muestra errores en el micrófono, silencio y red sin generar una consulta', async () => {
    const { fixture, root, http, request, click } = await openBookingPanel(false);
    const capture = fixture.debugElement.injector.get(VoiceCaptureService);
    vi.spyOn(capture, 'start').mockRejectedValueOnce(new Error('Permiso de micrófono denegado.'))
      .mockResolvedValue(undefined);
    vi.spyOn(capture, 'stop').mockRejectedValueOnce(new Error('No se detectó voz.'))
      .mockResolvedValue({ blob: new Blob(['test']), filename: 'dictado.wav' });
    const begin = async () => {
      root.querySelector<HTMLButtonElement>('[aria-label="Iniciar dictado"]')!.click();
      await fixture.whenStable();
      fixture.detectChanges();
    };
    await begin();
    expect(root.textContent).toContain('Permiso de micrófono denegado');
    await begin();
    click('Detener');
    await fixture.whenStable();
    fixture.detectChanges();
    expect(root.textContent).toContain('No se detectó voz');
    await begin();
    click('Detener');
    await fixture.whenStable();
    request('POST', '/transcribir').error(new ProgressEvent('error'));
    fixture.detectChanges();
    expect(root.textContent).toContain('No se pudo transcribir');
    http.expectNone((req) => req.url.endsWith('/ayuda') || req.url.endsWith('/mensaje'));
    http.verify();
  });

  it('abre la cita exacta de CU15 y rechaza destinos ajenos con cita_id', async () => {
    const { fixture, http, click, request, send } = await openBookingPanel(false);
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    await send('¿Tengo una videoconsulta próxima?');
    request('POST', '/ayuda').flush(helpReply({
      intencion: 'consultar',
      contexto: 'videoconsultas-firmadas',
      acciones: [
        { tipo: 'abrir', id: 'teleconsulta_paciente', etiqueta: 'Abrir videoconsulta 10', cita_id: 10 },
        { tipo: 'abrir', id: 'mis_documentos', etiqueta: 'Destino inválido', cita_id: 10 },
        { tipo: 'abrir', id: 'teleconsulta_medico', etiqueta: 'Identificador inválido', cita_id: -1 },
      ],
    }));
    fixture.detectChanges();
    click('Destino inválido');
    click('Identificador inválido');
    expect(navigate).not.toHaveBeenCalled();
    click('Abrir videoconsulta 10');
    expect(navigate).toHaveBeenCalledExactlyOnceWith('/citas/10/teleconsulta');
    expect(assistantScreen('/admin/teleconsulta/10')).toBe('teleconsulta_medico');
    expect(assistantScreen('/citas/10/teleconsulta')).toBe('teleconsulta_paciente');
    http.verify();
  });

  it.each(['botón', 'texto'])('navega con los filtros por %s sin perder la reserva', async (entry) => {
    const { fixture, http, click, root, request, send } = await openBookingPanel();
    const router = TestBed.inject(Router);
    const navigate = vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    const action = {
      tipo: 'abrir', id: 'mis_citas', etiqueta: 'Ver listado completo',
      filtros: { fecha: '2027-01-12', desde: null, estado: 'PENDIENTE' },
    } as const;
    await send('¿Cuáles son mis dos próximas citas pendientes?');
    request('POST', '/ayuda').flush(helpReply({
      intencion: 'consultar', contexto: 'citas-locales', mensaje: 'Citas pendientes.',
      registros: [{ titulo: 'Consulta ficticia', fecha: '2027-01-12', hora: '09:00',
        estado: 'PENDIENTE', detalle: 'PRESENCIAL' }],
      acciones: [action],
    }));
    fixture.detectChanges();
    expect(root.querySelector('ul[aria-label="Resultados de la consulta"]')?.textContent).toContain('12/01/2027');
    expect(root.textContent).toContain('La reserva sigue en preparación');
    expect(root.textContent).toContain('Retomar reserva');
    if (entry === 'texto') {
      await send('Ver listado completo');
      const listing = request('POST', '/ayuda');
      expect(listing.request.body).toMatchObject({ mensaje: 'Ver listado completo', contexto: 'citas-locales' });
      listing.flush(helpReply({ intencion: 'abrir', mensaje: 'Abre el listado con los filtros.', acciones: [action] }));
      fixture.detectChanges();
      const messages = root.querySelectorAll('[role="log"] article');
      const button = messages[messages.length - 1].querySelector<HTMLButtonElement>('button');
      expect(button?.textContent?.trim()).toBe('Ver listado completo');
      button?.click();
    } else {
      click('Ver listado completo');
    }
    expect(navigate.mock.calls[0][0].toString()).toBe('/mis-citas?fecha=2027-01-12&estado=PENDIENTE');
    http.expectNone((req) => req.url.endsWith('/confirmar') || req.method === 'DELETE');
    http.verify();
  });

  it.each([
    ['botón', 404, 'Conversación no encontrada', 'Not Found'],
    ['botón', 409, 'La conversación terminó. Inicia otra para reservar.', 'Conflict'],
    ['texto', 404, 'Conversación no encontrada', 'Not Found'],
    ['texto', 409, 'La conversación terminó. Inicia otra para reservar.', 'Conflict'],
  ])('retira el borrador con %s y HTTP %i y exige una acción para abrir otro', async (method, status, detail, statusText) => {
    const { fixture, http, root, button, request, send, click, booking, openHelp } = await openBookingPanel();
    openHelp();
    if (method === 'botón') {
      click('Retomar reserva');
    } else {
      await send('Quiero una consulta');
      request('POST', '/ayuda').flush(helpReply({ intencion: 'reservar' }));
    }
    request('GET', '/reservas/draft').flush({ detail }, { status, statusText });
    fixture.detectChanges();
    expect(root.textContent).toContain('La conversación anterior ya no está disponible');
    expect(button('Retomar reserva')).toBeUndefined();
    http.expectNone(() => true);

    click('Iniciar otra reserva');
    request('POST', '/reservas').flush({ ...booking, id: 'new', revision: 0 });
    fixture.detectChanges();
    await send('Por la tarde');
    request('POST', '/reservas/new/mensaje').flush({ ...booking, id: 'new', revision: 1 });
    http.expectNone((req) => req.url.endsWith('/reservas/draft') || req.url.endsWith('/confirmar'));
    http.verify();
  });

  it('conserva el borrador si el 409 corresponde a revisión después de retomar por texto', async () => {
    const { fixture, http, button, request, send, booking, openHelp } = await openBookingPanel();
    openHelp();
    await send('Quiero una consulta');
    request('POST', '/ayuda').flush(helpReply({ intencion: 'reservar' }));
    request('GET', '/reservas/draft').flush(booking);
    request('POST', '/reservas/draft/mensaje').flush(
      { detail: 'La conversación cambió. Actualiza sus datos antes de continuar.' },
      { status: 409, statusText: 'Conflict' },
    );
    fixture.detectChanges();
    expect(button('Actualizar disponibilidad')).toBeDefined();
    expect(button('Iniciar otra reserva')).toBeUndefined();
    openHelp();
    expect(button('Retomar reserva')).toBeDefined();
    http.verify();
  });

  it('conserva el borrador al recibir un 409 al leerlo sin indicación de expiración', async () => {
    const { fixture, http, root, button, request, click, openHelp } = await openBookingPanel();
    openHelp();
    click('Retomar reserva');
    request('GET', '/reservas/draft').flush(
      { detail: 'Conflicto temporal al recuperar los datos.' }, { status: 409, statusText: 'Conflict' },
    );
    fixture.detectChanges();
    expect(root.textContent).toContain('Conflicto temporal');
    expect(button('Retomar reserva')).toBeDefined();
    expect(button('Iniciar otra reserva')).toBeUndefined();
    http.verify();
  });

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
    const discovery = http.expectOne((request) => request.url.endsWith('/asistente/ayuda'));
    expect(discovery.request.body.pagina).toBe(0);
    discovery.flush(helpReply());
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
