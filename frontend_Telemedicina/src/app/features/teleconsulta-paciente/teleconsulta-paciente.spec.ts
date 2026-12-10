import { HttpErrorResponse, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { BehaviorSubject, of, throwError } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { authInterceptor } from '../../core/interceptors/auth.interceptor';
import { AuthService } from '../../core/services/auth.service';
import { WebrtcTeleconsultaService } from '../../core/services/webrtc-teleconsulta.service';
import { TeleconsultaPacienteComponent } from './teleconsulta-paciente';

describe('Comprobación web de la videoconsulta del paciente', () => {
  let fixture: ComponentFixture<TeleconsultaPacienteComponent>;
  let http: HttpTestingController;
  let cambiarCita: (id: string) => void;
  const auth = {
    getAccessToken: () => 'sesion-ficticia',
    getRefreshToken: vi.fn(),
    refreshToken: vi.fn(),
    logoutLocal: vi.fn(),
  };
  const acceso = (id: string) => (request: { url: string }) =>
    request.url.endsWith('/citas/' + id + '/teleconsulta/acceso');
  const cita = { id_cita: 12, acceso: 'DISPONIBLE', rol: 'PACIENTE', medico: 'Médica ficticia' };

  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    auth.getRefreshToken.mockReturnValue(null);
    const params = new BehaviorSubject(convertToParamMap({ id: '12' }));
    const queryParamMap = convertToParamMap({});
    const route = { paramMap: params, queryParamMap: of(queryParamMap), snapshot: { paramMap: params.value, queryParamMap } };
    cambiarCita = id => {
      route.snapshot.paramMap = convertToParamMap({ id });
      params.next(route.snapshot.paramMap);
    };
    TestBed.configureTestingModule({
      imports: [TeleconsultaPacienteComponent],
      providers: [
        provideRouter([]), provideHttpClient(withInterceptors([authInterceptor])), provideHttpClientTesting(),
        { provide: ActivatedRoute, useValue: route },
        { provide: AuthService, useValue: auth },
        { provide: WebrtcTeleconsultaService, useValue: {} },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(TeleconsultaPacienteComponent);
    fixture.detectChanges();
  });

  afterEach(() => {
    fixture.destroy();
    http.verify();
    vi.useRealTimers();
  });

  it('termina la espera y el botón de reintento vuelve a consultar sin enviar presencia', async () => {
    const lenta = http.expectOne(acceso('12'));
    await vi.advanceTimersByTimeAsync(10000);
    expect(lenta.cancelled).toBe(true);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain('temporalmente');
    fixture.nativeElement.querySelector('button').click();
    http.expectOne(acceso('12')).flush({ ...cita, acceso: 'ANTES_DEL_HORARIO' });
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('La sala se habilita al comenzar el horario.');
    expect(auth.logoutLocal).not.toHaveBeenCalled();
  });

  it.each([
    [401, 'Tu sesión expiró', false],
    [403, 'no tiene permiso', false],
    [404, 'No se encontró esta videoconsulta', false],
    [503, 'temporalmente', true],
  ])('distingue HTTP %s y ofrece solo la acción que corresponde', (status, mensaje, reintenta) => {
    http.expectOne(acceso('12')).flush({}, { status, statusText: 'Error' });
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain(mensaje);
    expect(Boolean(fixture.nativeElement.querySelector('button'))).toBe(reintenta);
    expect(Boolean(fixture.nativeElement.querySelector('a[href="/login"]'))).toBe(status === 401);
    expect(auth.logoutLocal).not.toHaveBeenCalled();
  });

  it('conserva la sesión ante un fallo temporal del refresh', () => {
    auth.getRefreshToken.mockReturnValue('refresh-ficticio');
    auth.refreshToken.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 503 })));
    http.expectOne(acceso('12')).flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(fixture.componentInstance.errorAcceso()?.reintentar).toBe(true);
    expect(auth.logoutLocal).not.toHaveBeenCalled();
  });

  it('reintenta una entrada fallida mediante GET y cancela el GET anterior al cambiar de cita', async () => {
    http.expectOne(acceso('12')).flush(cita);
    const componente = fixture.componentInstance;
    componente.comprobarAcceso(true);
    http.expectOne(acceso('12')).flush(cita);
    const entrada = http.expectOne(req => req.method === 'POST' && req.url.endsWith('/12/presencia'));
    await vi.advanceTimersByTimeAsync(10000);
    expect(entrada.cancelled).toBe(true);
    expect(componente.errorAcceso()?.reintentar).toBe(true);

    componente.comprobarAcceso();
    const anterior = http.expectOne(acceso('12'));
    cambiarCita('14');
    expect(anterior.cancelled).toBe(true);
    http.expectOne(acceso('14')).flush({ ...cita, id_cita: 14 });
    expect(componente.acceso()?.id_cita).toBe(14);
    expect(componente.estadoSala()).toBe('consulta');
  });
});
