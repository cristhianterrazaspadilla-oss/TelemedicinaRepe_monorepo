import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { afterEach, expect, it, vi } from 'vitest';

import { WebrtcTeleconsultaService } from './webrtc-teleconsulta.service';

afterEach(() => vi.unstubAllGlobals());

it('entrega a CU41 solo el micrófono físico local que abrió WebRTC', async () => {
  const local = { enabled: true, readyState: 'live', applyConstraints: vi.fn(async () => {}) };
  const remotaOSilenciosa = { enabled: true, readyState: 'live' };
  const stream = { getAudioTracks: () => [local] } as unknown as MediaStream;
  const getUserMedia = vi.fn(async () => stream);
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
  TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
  const webrtc = TestBed.inject(WebrtcTeleconsultaService);

  await webrtc.crearStreamCamara('A', 'Paciente ficticio', 'PACIENTE');

  expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({
    audio: expect.objectContaining({ echoCancellation: true }),
  }));
  expect(webrtc.pistaMicrofonoDe(stream)).toBe(local);
  expect(webrtc.pistaMicrofonoDe({
    getAudioTracks: () => [remotaOSilenciosa],
  } as unknown as MediaStream)).toBeUndefined();
  local.enabled = false;
  expect(webrtc.pistaMicrofonoDe(stream)).toBeUndefined();
});
