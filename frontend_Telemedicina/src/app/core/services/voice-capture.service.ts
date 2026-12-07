import { inject, Injectable } from '@angular/core';
import { MicrophoneActivity } from './microphone-activity.service';

export interface CapturedAudio {
  blob: Blob;
  filename: string;
}

const RECORDING_TYPES = [
  { mime: 'audio/webm;codecs=opus', extension: 'webm' },
  { mime: 'audio/webm', extension: 'webm' },
  { mime: 'audio/ogg;codecs=opus', extension: 'ogg' },
  { mime: 'audio/ogg', extension: 'ogg' },
  { mime: 'audio/mp4', extension: 'mp4' },
] as const;

@Injectable({ providedIn: 'root' })
export class VoiceCaptureService {
  private readonly microphone = inject(MicrophoneActivity);
  private stream: MediaStream | null = null;
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private version = 0;
  private starting = false;
  private rejectStop: ((reason: Error) => void) | null = null;

  private audioContext?: AudioContext;
  private levelTimer?: ReturnType<typeof setInterval>;
  private samples = 0;
  private heard = false;
  private bytes = 0;
  private onInterrupted?: () => void;
  private readonly interrupt = () => {
    const notify = this.onInterrupted;
    this.cancel();
    notify?.();
  };

  async start(onError: () => void, detectSilence = false): Promise<void> {
    if (typeof window === 'undefined' || typeof navigator === 'undefined' ||
        typeof MediaRecorder === 'undefined' ||
        typeof MediaRecorder.isTypeSupported !== 'function' || !navigator.mediaDevices?.getUserMedia) {
      throw new Error('Este navegador no permite grabar audio. Escribe la solicitud manualmente.');
    }
    if (!window.isSecureContext) {
      throw new Error('El micrófono requiere HTTPS o localhost. Escribe la solicitud manualmente.');
    }
    if (this.starting || this.recorder) throw new Error('Ya hay una grabación en curso.');
    const format = RECORDING_TYPES.find((item) => MediaRecorder.isTypeSupported(item.mime));
    if (!format) throw new Error('El navegador no ofrece un formato de audio compatible.');
    if (!this.microphone.claimRecording(this.interrupt)) {
      throw new Error(this.microphone.inCall()
        ? 'El micrófono está reservado para la videoconsulta.'
        : 'Ya hay una grabación en curso.');
    }
    this.onInterrupted = onError;
    const version = ++this.version;
    this.starting = true;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      if (version !== this.version) return;
      this.cancel();
      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        throw new Error('Permiso de micrófono denegado. Puedes escribir la solicitud.');
      }
      if (error instanceof DOMException && error.name === 'NotFoundError') {
        throw new Error('No se encontró un micrófono disponible.');
      }
      throw new Error('No se pudo acceder al micrófono. Puedes escribir la solicitud.');
    }
    if (version !== this.version) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    try {
      const recorder = new MediaRecorder(stream, { mimeType: format.mime });
      this.stream = stream;
      this.recorder = recorder;
      this.chunks = [];
      this.bytes = 0;
      if (detectSilence) this.monitorAudio(stream);
      recorder.ondataavailable = (event) => {
        if (this.recorder !== recorder || !event.data.size) return;
        this.bytes += event.data.size;
        if (this.bytes > 5 * 1024 * 1024) {
          this.interrupt();
          return;
        }
        this.chunks.push(event.data);
      };
      recorder.onerror = () => {
        this.cancel();
        onError();
      };
      recorder.onstop = () => {
        if (this.recorder === recorder) {
          this.cancel();
          onError();
        }
      };
      recorder.start(1000);
    } catch {
      this.cancel();
      stream.getTracks().forEach((track) => track.stop());
      throw new Error('No se pudo iniciar la grabación. Puedes escribir la solicitud.');
    } finally {
      this.starting = false;
    }
  }

  stop(): Promise<CapturedAudio> {
    const recorder = this.recorder;
    if (!recorder || recorder.state !== 'recording') {
      return Promise.reject(new Error('No hay una grabación activa.'));
    }
    const mime = recorder.mimeType.split(';', 1)[0];
    const format = RECORDING_TYPES.find((item) => item.mime.split(';', 1)[0] === mime);
    return new Promise((resolve, reject) => {
      this.rejectStop = reject;
      recorder.onstop = () => {
        this.rejectStop = null;
        this.recorder = null;
        this.microphone.releaseRecording(this.interrupt);
        this.onInterrupted = undefined;
        const blob = new Blob(this.chunks, { type: mime });
        this.chunks = [];
        if (this.samples >= 2 && !this.heard) {
          reject(new Error('No se detectó voz. Vuelve a intentarlo o escribe el mensaje.'));
        } else if (!format || !blob.size) {
          reject(new Error('La grabación está vacía o no tiene un formato admitido.'));
        } else {
          resolve({ blob, filename: `dictado.${format.extension}` });
        }
      };
      try {
        recorder.stop();
        this.stopTracks();
      } catch {
        this.cancel();
        reject(new Error('No se pudo finalizar la grabación.'));
      }
    });
  }

  cancel(): void {
    this.version++;
    this.microphone.releaseRecording(this.interrupt);
    this.onInterrupted = undefined;
    this.starting = false;
    if (this.rejectStop) {
      this.rejectStop(new Error('Grabación cancelada.'));
      this.rejectStop = null;
    }
    const recorder = this.recorder;
    this.recorder = null;
    if (recorder) {
      recorder.onstop = null;
      recorder.ondataavailable = null;
      recorder.onerror = null;
      if (recorder.state !== 'inactive') {
        try { recorder.stop(); } catch { /* Track cleanup still runs below. */ }
      }
    }
    this.stopTracks();
    this.chunks = [];
  }

  private monitorAudio(stream: MediaStream): void {
    this.samples = 0;
    this.heard = false;
    if (typeof AudioContext === 'undefined') return;
    try {
      const context = new AudioContext();
      this.audioContext = context;
      const analyser = context.createAnalyser();
      context.createMediaStreamSource(stream).connect(analyser);
      const frame = new Float32Array(analyser.fftSize);
      this.levelTimer = setInterval(() => {
        if (context.state !== 'running') return;
        analyser.getFloatTimeDomainData(frame);
        this.samples++;
        const energy = frame.reduce((sum, point) => sum + point * point, 0) / frame.length;
        if (energy > 0.000025) this.heard = true;
      }, 100);
    } catch { /* Some browsers support recording without metering. */ }
  }

  private stopTracks(): void {
    clearInterval(this.levelTimer);
    this.levelTimer = undefined;
    if (this.audioContext) void this.audioContext.close().catch(() => {});
    this.audioContext = undefined;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }
}
