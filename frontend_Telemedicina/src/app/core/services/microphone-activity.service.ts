import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class MicrophoneActivity {
  private readonly call = signal(false);
  private recording: (() => void) | null = null;
  readonly inCall = this.call.asReadonly();

  claimRecording(cancel: () => void): boolean {
    if (this.call() || this.recording) return false;
    this.recording = cancel;
    return true;
  }

  releaseRecording(cancel: () => void): void {
    if (this.recording === cancel) this.recording = null;
  }

  enterCall(): void {
    this.call.set(true);
    this.recording?.();
  }

  leaveCall(): void {
    this.call.set(false);
  }
}
