import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ChatConsultaRealtimeService } from './chat-consulta-realtime.service';
import { TeleconsultaAccesoService } from './teleconsulta-acceso.service';
import { WebrtcTeleconsultaService } from './webrtc-teleconsulta.service';

describe('Sondeos de teleconsulta con latencia', () => {
  let http: HttpTestingController;
  let chat: ChatConsultaRealtimeService;
  const porRuta = (ruta: string, metodo = 'GET') =>
    (req: { url: string; method: string }) => req.url.endsWith(ruta) && req.method === metodo;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    http = TestBed.inject(HttpTestingController);
    chat = TestBed.inject(ChatConsultaRealtimeService);
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('mantiene un sondeo por canal de la médica y deja comprobar el acceso del paciente por separado', async () => {
    chat.iniciarSesion(12, 'Paciente ficticio');
    chat.iniciarPresenciaDoctor('Médica ficticia');
    await vi.advanceTimersByTimeAsync(2600);

    const presencia = http.expectOne(porRuta('/12/presencia'));
    const mensajes = http.expectOne(porRuta('/12/chat/realtime'));
    const latido = http.expectOne(porRuta('/12/presencia', 'POST'));
    const acceso = vi.fn();
    TestBed.inject(TeleconsultaAccesoService).consultar(12).subscribe(acceso);
    http.expectOne(porRuta('/12/teleconsulta/acceso')).flush({ acceso: 'DISPONIBLE' });
    expect(acceso).toHaveBeenCalledWith({ acceso: 'DISPONIBLE' });

    chat.detenerPresenciaDoctor();
    expect([presencia, mensajes, latido].every(req => req.cancelled)).toBe(true);
    http.expectOne(porRuta('/12/presencia', 'POST')).flush({});
    await vi.advanceTimersByTimeAsync(10000);
    http.verify();
  });

  it('cancela al cambiar de cita, reentra sin duplicados y recupera el chat tras timeout y 503', async () => {
    chat.iniciarSesion(12, 'Paciente ficticio');
    const anterior = http.expectOne(porRuta('/12/chat/realtime'));
    chat.iniciarSesion(13, 'Otra persona ficticia');
    chat.iniciarSesion('13', 'Otra persona ficticia');
    expect(anterior.cancelled).toBe(true);
    const lento = http.expectOne(porRuta('/13/chat/realtime'));
    await vi.advanceTimersByTimeAsync(5001);
    expect(lento.cancelled).toBe(true);
    http.expectNone(porRuta('/13/chat/realtime'));
    await vi.advanceTimersByTimeAsync(2399);
    http.expectOne(porRuta('/13/chat/realtime')).flush({}, { status: 503, statusText: 'Unavailable' });
    await vi.advanceTimersByTimeAsync(4799);
    http.expectNone(porRuta('/13/chat/realtime'));
    await vi.advanceTimersByTimeAsync(1);
    http.expectOne(porRuta('/13/chat/realtime')).flush([{ id: 'uno', texto: 'Recuperado' }]);
    expect(chat.mensajes().map(m => m.texto)).toEqual(['Recuperado']);
    chat.detenerPresenciaPaciente();
    await vi.advanceTimersByTimeAsync(10000);
    http.verify({ ignoreCancelled: true });
  });

  it('cancela señales anteriores y vuelve a procesarlas después de un error temporal', async () => {
    const webrtc = TestBed.inject(WebrtcTeleconsultaService);
    http.expectOne(porRuta('/citas/teleconsulta/config')).flush({});
    const internals = webrtc as unknown as {
      construirPeerConnection: () => void;
      iniciarRelayVideo: () => void;
      peerConnection?: RTCPeerConnection;
    };
    vi.spyOn(internals, 'construirPeerConnection').mockImplementation(() => {
      internals.peerConnection = { close: vi.fn() } as unknown as RTCPeerConnection;
    });
    vi.spyOn(internals, 'iniciarRelayVideo').mockImplementation(() => {});
    const stream = {} as MediaStream;
    const señales = (id: number) => porRuta('/' + id + '/webrtc/signal?para=PACIENTE');
    const join = (id: number) => porRuta('/' + id + '/webrtc/signal', 'POST');

    const primeraSala = webrtc.iniciarP2P(12, 'PACIENTE', stream);
    http.expectOne(join(12)).flush({});
    await primeraSala;
    await webrtc.iniciarP2P('12', 'PACIENTE', stream);
    await vi.advanceTimersByTimeAsync(1100);
    const anterior = http.expectOne(señales(12));
    const nuevaSala = webrtc.iniciarP2P(13, 'PACIENTE', stream);
    http.expectOne(join(13)).flush({});
    await nuevaSala;
    expect(anterior.cancelled).toBe(true);

    http.expectOne(señales(13)).flush({}, { status: 503, statusText: 'Unavailable' });
    await vi.advanceTimersByTimeAsync(899);
    http.expectNone(señales(13));
    await vi.advanceTimersByTimeAsync(1);
    http.expectOne(señales(13)).flush([{ id: 'mic', tipo: 'MICROFONO_ESTADO', data: { activo: false } }]);
    await vi.advanceTimersByTimeAsync(450);
    expect(webrtc.microfonoRemotoActivo()).toBe(false);
    const pendiente = http.expectOne(señales(13));
    webrtc.cerrarConexion();
    expect(pendiente.cancelled).toBe(true);
    await vi.advanceTimersByTimeAsync(10000);
    http.verify();
  });
});
