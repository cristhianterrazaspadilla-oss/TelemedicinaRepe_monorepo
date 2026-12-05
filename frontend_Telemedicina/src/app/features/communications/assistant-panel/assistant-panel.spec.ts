import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, Subject } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';

import { AuthService } from '../../../core/services/auth.service';
import { TenantService } from '../../../core/services/tenant.service';
import { AssistantApi, Booking, Guide, Slot } from './assistant-api';
import { AssistantPanel } from './assistant-panel';
import { assistantDestination, assistantScreen } from './help-guides';

describe('Panel de ayuda y reservas', () => {
  it('descarta una respuesta tardía cuando cambia la clínica', async () => {
    const selectedTenantId = signal<number | null>(2);
    const authenticated = signal(true);
    const delayed = new Subject<{ mensaje: string; guias: Guide[] }>();
    const help = vi.fn()
      .mockReturnValueOnce(delayed)
      .mockReturnValueOnce(of({ mensaje: 'Ayuda actual', guias: [] }));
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
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(AssistantPanel);
    fixture.detectChanges();
    const root: HTMLElement = fixture.nativeElement;
    root.querySelector('button')?.click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Procesando');
    selectedTenantId.set(3);
    delayed.next({ mensaje: 'Respuesta de la clínica anterior', guias: [] });
    fixture.detectChanges();
    root.querySelector('button')?.click();
    fixture.detectChanges();
    expect(root.textContent).toContain('Ayuda actual');
    expect(root.textContent).not.toContain('Respuesta de la clínica anterior');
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
    http.expectOne((request) => request.url.endsWith('/asistente/ayuda')).flush({ mensaje: 'Ayuda', guias: [] });
    fixture.detectChanges();
    button('Reservar')?.click();
    http.expectOne((request) => request.url.endsWith('/asistente/reservas')).flush(booking);
    fixture.detectChanges();
    button('Elegir horario')?.click();
    const prepare = http.expectOne((request) => request.url.endsWith('/conversation/propuesta'));
    expect(prepare.request.body).toEqual({ revision: 1, opcion_id: slot.id });
    prepare.flush({
      ...booking, estado: 'PROPUESTA', revision: 2,
      propuesta: { id: 'visible-proposal', vence: '2027-01-12T12:00:00Z', turno: slot },
    });
    fixture.detectChanges();

    expect(root.textContent).toContain('120.00 BOB');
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
