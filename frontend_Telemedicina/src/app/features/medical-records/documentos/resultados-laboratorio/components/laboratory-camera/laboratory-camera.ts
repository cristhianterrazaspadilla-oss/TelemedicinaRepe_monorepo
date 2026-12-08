import { Component, ElementRef, OnDestroy, output, signal, viewChild } from '@angular/core';

@Component({
  selector: 'app-laboratory-camera',
  templateUrl: './laboratory-camera.html',
})
export class LaboratoryCamera implements OnDestroy {
  readonly foto = output<File>();
  protected readonly video = viewChild<ElementRef<HTMLVideoElement>>('preview');
  protected readonly abierta = signal(false);
  protected readonly lista = signal(false);
  protected readonly imagen = signal<string | null>(null);
  protected readonly error = signal('');
  private stream?: MediaStream;
  private archivo?: File;
  private operacion = 0;

  protected async abrir(): Promise<void> {
    this.cerrar();
    const intento = this.operacion;
    this.error.set('');
    if (!navigator.mediaDevices?.getUserMedia) {
      this.error.set('La cámara requiere HTTPS o localhost. Puedes adjuntar un archivo.');
      return;
    }
    this.abierta.set(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1440 } },
        audio: false,
      });
      if (intento !== this.operacion) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      this.stream = stream;
      const vista = this.video()?.nativeElement;
      if (!vista) { this.cerrar(); return; }
      vista.srcObject = stream;
      await vista.play();
      if (intento === this.operacion) this.lista.set(true);
    } catch (error) {
      if (intento !== this.operacion) return;
      this.cerrar();
      this.error.set(error instanceof DOMException && error.name === 'NotAllowedError'
        ? 'El permiso de cámara fue denegado. Puedes habilitarlo o adjuntar un archivo.'
        : 'No se pudo abrir la cámara. Puedes reintentar o adjuntar un archivo.');
    }
  }

  protected tomar(): void {
    const intento = this.operacion;
    const vista = this.video()?.nativeElement;
    if (!vista || !this.lista() || !vista.videoWidth || !vista.videoHeight) return;
    const canvas = document.createElement('canvas');
    const escala = Math.min(1, 2560 / Math.max(vista.videoWidth, vista.videoHeight));
    canvas.width = Math.round(vista.videoWidth * escala);
    canvas.height = Math.round(vista.videoHeight * escala);
    const context = canvas.getContext('2d');
    if (!context) {
      this.error.set('No se pudo tomar la fotografía. Intenta de nuevo o adjunta un archivo.');
      return;
    }
    context.drawImage(vista, 0, 0, canvas.width, canvas.height);
    this.lista.set(false);
    canvas.toBlob((blob) => {
      if (intento !== this.operacion) return;
      if (!blob) {
        this.cerrar();
        this.error.set('No se pudo preparar la fotografía. Intenta de nuevo o adjunta un archivo.');
        return;
      }
      this.archivo = new File([blob], 'informe-camara.jpg', { type: 'image/jpeg' });
      this.imagen.set(URL.createObjectURL(blob));
      this.detenerVideo();
    }, 'image/jpeg', .94);
  }

  protected aceptar(): void {
    const archivo = this.archivo;
    if (!archivo) return;
    this.cerrar();
    this.foto.emit(archivo);
  }

  protected cerrar(): void {
    this.operacion++;
    this.detenerVideo();
    const old = this.imagen();
    if (old) URL.revokeObjectURL(old);
    this.imagen.set(null);
    this.abierta.set(false);
    this.lista.set(false);
    this.archivo = undefined;
  }

  private detenerVideo(): void {
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = undefined;
    const vista = this.video()?.nativeElement;
    if (vista) vista.srcObject = null;
  }

  ngOnDestroy(): void { this.cerrar(); }
}
