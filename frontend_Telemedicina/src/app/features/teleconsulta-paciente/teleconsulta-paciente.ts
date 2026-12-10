import { HttpErrorResponse } from '@angular/common/http';
import { TranscriptionPanel } from '../communications/teleconsulta-transcription/transcription-panel';
import { combineLatest, distinctUntilChanged, map, Subject, takeUntil, timeout, TimeoutError } from 'rxjs';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AccesoTeleconsulta, ESTADO_ACCESO, TeleconsultaAccesoService } from '../../core/services/teleconsulta-acceso.service';
import { Component, OnInit, OnDestroy, DestroyRef, signal, inject, ViewChild, ElementRef, effect } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, ActivatedRoute } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { ChatConsultaRealtimeService } from '../../core/services/chat-consulta-realtime.service';
import { WebrtcTeleconsultaService } from '../../core/services/webrtc-teleconsulta.service';

@Component({
  selector: 'app-teleconsulta-paciente',
  standalone: true,
  imports: [TranscriptionPanel, CommonModule, FormsModule],
  templateUrl: './teleconsulta-paciente.html',
  styleUrls: ['./teleconsulta-paciente.css']
})
export class TeleconsultaPacienteComponent implements OnInit, OnDestroy {
  private readonly cambioCita = new Subject<void>();
  private readonly destroyRef = inject(DestroyRef);
  private readonly accesoService = inject(TeleconsultaAccesoService);
  readonly acceso = signal<AccesoTeleconsulta | null>(null);
  readonly errorAcceso = signal<{ mensaje: string; reintentar?: boolean; iniciarSesion?: boolean } | null>(null);
  readonly estadoAcceso = ESTADO_ACCESO;
  readonly estadoSala = signal<'consulta' | 'cargando' | 'sala'>('consulta');

  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  readonly authService = inject(AuthService);
  readonly chatService = inject(ChatConsultaRealtimeService);
  readonly webrtcService = inject(WebrtcTeleconsultaService);

  @ViewChild('videoPacienteLocal') videoPacienteLocalRef?: ElementRef<HTMLVideoElement>;
  @ViewChild('videoPantallaCompartida') videoPantallaCompartidaRef?: ElementRef<HTMLVideoElement>;
  @ViewChild('videoDoctorRemoto') videoDoctorRemotoRef?: ElementRef<HTMLVideoElement>;

  private cerrandoPorDoctor = false;
  private inicioVistaTs = Date.now();
  readonly enReunionActiva = signal<boolean>(false);

  constructor() {
    effect(() => {
      if (this.estadoSala() !== 'sala') return;
      const finalizadaChat = this.chatService.consultaFinalizada();
      const finalizadaWebrtc = this.webrtcService.consultaFinalizadaPorRemoto();
      if ((finalizadaChat || finalizadaWebrtc) && !this.cerrandoPorDoctor) {
        // Ignorar señales residuales de cierre durante los primeros 2.5s al acabar de entrar a la sala
        if (Date.now() - this.inicioVistaTs < 2500) {
          this.chatService.consultaFinalizada.set(false);
          this.webrtcService.consultaFinalizadaPorRemoto.set(false);
          return;
        }
        this.cerrandoPorDoctor = true;
        this.cerrarSalaPorFinalizacionDelDoctor();
        return;
      }

      const streamRemoto = this.webrtcService.streamRemoto();
      const conectadoP2P = this.webrtcService.conexionEstablecida();
      const hayVideo = this.webrtcService.hayVideoRemoto();
      const docEnSala = this.doctorConectado();
      const pantallaLocal = this.compartiendoPantalla();

      // Si se establece conexión WebRTC o llega video/audio del doctor, marcar reunión activa
      if ((conectadoP2P || hayVideo || streamRemoto || docEnSala) && !this.enReunionActiva()) {
        this.enReunionActiva.set(true);
      }

      this.sincronizarElementosVideo(streamRemoto, pantallaLocal);
      setTimeout(() => this.sincronizarElementosVideo(streamRemoto, pantallaLocal), 80);
    });
  }

  private cerrarSalaPorFinalizacionDelDoctor(): void {
    this.detenerCamaraPaciente();
    this.detenerCompartirPantalla();
    this.detenerTemporizador();
    this.chatService.detenerPresenciaPaciente();
    this.chatService.consultaFinalizada.set(false);
    this.webrtcService.consultaFinalizadaPorRemoto.set(false);
    setTimeout(() => {
      alert('El médico ha finalizado la teleconsulta. Serás redirigido a tu sección de Recetas Médicas Digitales.');
      this.router.navigate(['/recetas']);
    }, 100);
  }

  readonly requiereHttpsMovil = signal<boolean>(
    typeof window !== 'undefined' &&
      !window.isSecureContext &&
      window.location.hostname !== 'localhost' &&
      window.location.hostname !== '127.0.0.1'
  );

  activarCamaraMicrofonoHttps(): void {
    if (typeof window === 'undefined') return;
    try {
      const local: Record<string, string> = {};
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k) local[k] = localStorage.getItem(k) || '';
      }
      const session: Record<string, string> = {};
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k) session[k] = sessionStorage.getItem(k) || '';
      }
      const payload = btoa(unescape(encodeURIComponent(JSON.stringify({ local, session }))));
      window.location.href = `https://${window.location.host}${window.location.pathname}${window.location.search}#sso=${payload}`;
    } catch {
      window.location.href = `https://${window.location.host}${window.location.pathname}${window.location.search}`;
    }
  }

  private sincronizarElementosVideo(streamRemoto: MediaStream | null, _pantallaLocal: boolean): void {
    const videoRemotoEl = this.videoDoctorRemotoRef?.nativeElement;
    if (videoRemotoEl && streamRemoto) {
      if (videoRemotoEl.srcObject !== streamRemoto) {
        videoRemotoEl.srcObject = streamRemoto;
      }
      videoRemotoEl.muted = true;
      videoRemotoEl.play().catch(() => {});
    }

    const videoLocalEl = this.videoPacienteLocalRef?.nativeElement;
    if (videoLocalEl && this.streamCamaraLocal && this.camaraActiva()) {
      if (videoLocalEl.srcObject !== this.streamCamaraLocal) {
        videoLocalEl.srcObject = this.streamCamaraLocal;
      }
      videoLocalEl.muted = true;
      videoLocalEl.play().catch(() => {});
    }
  }

  // Datos dinámicos de la consulta seleccionada
  readonly cita = signal({
    idCita: '',
    titulo: 'Teleconsulta · Cardiología',
    medicoNombre: 'Dra. Lucía Rojas',
    medicoEspecialidad: 'Cardiología · Clínica Norte',
    medicoIniciales: 'LR',
    clinicaTag: 'Clínica Norte',
    horario: '10:30 - 11:00',
    fichaCodigo: 'Ficha CAR-014',
    duracionSegundos: 0, // Inicia en 00:00
    calidadRed: 'HD 1080p',
    cifrado: true,
    pacienteNombre: 'Ana Gutiérrez',
    pacienteIniciales: 'AG',
  });

  // Presencia del Doctor en tiempo real (Signal del servicio)
  readonly doctorConectado = this.chatService.doctorConectado;

  // Estados de periféricos y llamada
  readonly microfonoActivo = signal<boolean>(true);
  readonly camaraActiva = signal<boolean>(true);
  readonly compartiendoPantalla = signal<boolean>(false);
  readonly chatAbierto = signal<boolean>(true);

  // Chat en tiempo real
  readonly textoMensaje = signal<string>('');
  readonly mensajesChat = this.chatService.mensajes;

  private temporizador?: any;
  private streamCamaraLocal?: MediaStream;
  private aperturaCamara = 0;
  protected readonly audioCu41 = () => this.webrtcService.pistaMicrofonoDe(this.streamCamaraLocal);
  private streamPantalla?: MediaStream;

  extraerIniciales(nombre: string | null | undefined): string {
    if (!nombre) return 'DR';
    const limpio = nombre.replace(/^(Dr\(a\)\.?|Dr\.|Dra\.)\s*/i, '').trim();
    const partes = limpio.split(/\s+/).filter(Boolean);
    if (partes.length >= 2) {
      return (partes[0][0] + partes[1][0]).toUpperCase();
    }
    return partes[0] ? partes[0].substring(0, 2).toUpperCase() : 'DR';
  }

  ngOnInit(): void {
    combineLatest([this.route.paramMap, this.route.queryParamMap]).pipe(
      map(([params, query]) => params.get('id') ?? query.get('idCita')),
      distinctUntilChanged(),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe(() => {
      this.cambioCita.next();
      this.liberarSala();
      this.acceso.set(null);
      this.estadoSala.set('consulta');
      this.comprobarAcceso();
    });
  }

  comprobarAcceso(entrar = false): void {
    if (this.estadoSala() !== 'consulta') return;
    const id = Number(this.route.snapshot.paramMap.get('id') ?? this.route.snapshot.queryParamMap.get('idCita'));
    if (!Number.isSafeInteger(id) || id < 1) {
      this.errorAcceso.set({ mensaje: 'Abre una videoconsulta desde Mis citas.' });
      return;
    }
    this.errorAcceso.set(null);
    this.estadoSala.set('cargando');
    this.accesoService.consultar(id, true).pipe(
      timeout({ first: 10000 }),
      takeUntil(this.cambioCita),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe({
      next: (cita) => {
        this.acceso.set(cita);
        if (!entrar || cita.acceso !== 'DISPONIBLE' || cita.rol !== 'PACIENTE') {
          this.estadoSala.set('consulta');
          return;
        }
        this.accesoService.entrar(cita.id_cita, 'PACIENTE').pipe(
          timeout({ first: 10000 }),
          takeUntil(this.cambioCita),
          takeUntilDestroyed(this.destroyRef),
        ).subscribe({
          next: () => this.abrirSala(cita),
          error: error => this.accesoFallido(error, true),
        });
      },
      error: error => this.accesoFallido(error),
    });
  }

  private accesoFallido(error: unknown, alEntrar = false): void {
    const estado = error instanceof HttpErrorResponse ? error.status : undefined;
    this.acceso.set(null);
    this.estadoSala.set('consulta');

    if (estado === 401) {
      this.errorAcceso.set({ mensaje: 'Tu sesión expiró. Inicia sesión para comprobar el acceso.', iniciarSesion: true });
    } else if (estado === 403) {
      this.errorAcceso.set({ mensaje: 'Tu sesión no tiene permiso para acceder a esta videoconsulta.' });
    } else if (estado === 404) {
      this.errorAcceso.set({ mensaje: 'No se encontró esta videoconsulta para tu sesión.' });
    } else if (alEntrar && estado === 409) {
      this.errorAcceso.set({ mensaje: 'El estado de la sala cambió. Vuelve a comprobar el acceso.', reintentar: true });
    } else if (error instanceof TimeoutError || estado === 0 || estado === 408 || estado === 429 ||
               (estado !== undefined && estado >= 500)) {
      this.errorAcceso.set({ mensaje: 'El servicio tarda en responder o no está disponible temporalmente.', reintentar: true });
    } else {
      this.errorAcceso.set({ mensaje: 'No se pudo comprobar el acceso a esta videoconsulta.' });
    }
  }

  private abrirSala(acceso: AccesoTeleconsulta): void {
    this.inicioVistaTs = Date.now();
    this.cerrandoPorDoctor = false;
    this.webrtcService.consultaFinalizadaPorRemoto.set(false);
    this.cita.update((cita) => ({
      ...cita,
      idCita: String(acceso.id_cita),
      titulo: 'Teleconsulta' + (acceso.especialidad ? ' · ' + acceso.especialidad : ''),
      medicoNombre: acceso.medico,
      medicoEspecialidad: [acceso.especialidad, acceso.clinica].filter(Boolean).join(' · '),
      medicoIniciales: this.extraerIniciales(acceso.medico),
      clinicaTag: acceso.clinica,
      horario: [acceso.hora_inicio, acceso.hora_fin].filter(Boolean).join(' – '),
      fichaCodigo: 'Cita ' + acceso.id_cita,
      pacienteNombre: acceso.paciente,
      pacienteIniciales: this.extraerIniciales(acceso.paciente),
    }));
    this.chatService.iniciarSesion(acceso.id_cita, acceso.paciente);
    this.chatService.iniciarPresenciaPaciente(acceso.paciente);
    this.estadoSala.set('sala');
    this.iniciarTemporizador();
    void this.iniciarCamaraPaciente();
  }

  ngOnDestroy(): void {
    this.liberarSala();
  }

  private liberarSala(): void {
    if (this.estadoSala() !== 'sala') return;
    this.detenerTemporizador();
    this.detenerCamaraPaciente();
    this.detenerCompartirPantalla();
    this.chatService.detenerPresenciaPaciente();
    this.enReunionActiva.set(false);
  }

  iniciarTemporizador(): void {
    this.detenerTemporizador();
    this.temporizador = setInterval(() => {
      // El temporizador de la consulta avanza desde 00:00 cuando está en la reunión o el doctor está conectado
      if (this.enReunionActiva() || this.doctorConectado() || this.webrtcService.conexionEstablecida()) {
        this.cita.update((c) => ({ ...c, duracionSegundos: c.duracionSegundos + 1 }));
      }
    }, 1000);
  }

  detenerTemporizador(): void {
    if (this.temporizador) {
      clearInterval(this.temporizador);
    }
  }

  formatearTiempo(segundos: number): string {
    const min = Math.floor(segundos / 60);
    const seg = segundos % 60;
    return `${min.toString().padStart(2, '0')}:${seg.toString().padStart(2, '0')}`;
  }

  alternarMicrofono(): void {
    const nuevoEstado = !this.microfonoActivo();
    this.microfonoActivo.set(nuevoEstado);
    this.webrtcService.setMicrofonoActivo(nuevoEstado);
  }

  alternarCamara(): void {
    const nuevoEstado = !this.camaraActiva();
    this.camaraActiva.set(nuevoEstado);
    this.webrtcService.setCamaraActiva(nuevoEstado);

    if (nuevoEstado) {
      setTimeout(() => {
        if (this.videoPacienteLocalRef?.nativeElement && this.streamCamaraLocal) {
          this.videoPacienteLocalRef.nativeElement.srcObject = this.streamCamaraLocal;
          this.videoPacienteLocalRef.nativeElement.muted = true;
          this.videoPacienteLocalRef.nativeElement.play().catch(() => {});
        }
      }, 60);
    }
  }

  async alternarCompartirPantalla(): Promise<void> {
    if (this.compartiendoPantalla()) {
      this.detenerCompartirPantalla();
    } else {
      await this.iniciarCompartirPantalla();
    }
  }

  async iniciarCompartirPantalla(): Promise<void> {
    try {
      if (navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia) {
        this.streamPantalla = await navigator.mediaDevices.getDisplayMedia({
          video: true,
          audio: false
        });

        this.compartiendoPantalla.set(true);

        setTimeout(() => {
          if (this.videoPantallaCompartidaRef?.nativeElement && this.streamPantalla) {
            this.videoPantallaCompartidaRef.nativeElement.srcObject = this.streamPantalla;
            this.videoPantallaCompartidaRef.nativeElement.play().catch(() => {});
          }
        }, 100);

        // Transmitir pantalla compartida al doctor en vivo mediante WebRTC
        this.webrtcService.compartirPantalla(this.streamPantalla);

        const videoTrack = this.streamPantalla.getVideoTracks()[0];
        if (videoTrack) {
          videoTrack.onended = () => {
            this.detenerCompartirPantalla();
          };
        }
      } else {
        alert('Tu navegador no soporta la función de compartir pantalla.');
      }
    } catch (err) {
      console.warn('Compartir pantalla cancelado por el usuario:', err);
      this.compartiendoPantalla.set(false);
    }
  }

  detenerCompartirPantalla(): void {
    if (this.streamPantalla) {
      this.streamPantalla.getTracks().forEach((track) => track.stop());
      this.streamPantalla = undefined;
    }
    this.compartiendoPantalla.set(false);
    if (this.streamCamaraLocal) {
      this.webrtcService.detenerCompartirPantalla(this.streamCamaraLocal);
    }
  }

  enviarMensaje(): void {
    const texto = this.textoMensaje().trim();
    if (!texto) return;

    const nombrePaciente = this.cita().pacienteNombre || 'Ana Gutiérrez';
    this.chatService.enviarMensaje(nombrePaciente, false, texto);
    this.textoMensaje.set('');
  }

  adjuntarArchivo(): void {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.pdf,.png,.jpg,.jpeg,.webp,.doc,.docx';
    input.onchange = (e: any) => {
      const file = e.target.files?.[0];
      if (file) {
        const tamKb = Math.max(1, Math.round(file.size / 1024)) + ' KB';
        const tipo = file.name.split('.').pop()?.toUpperCase() || 'DOC';
        const nombrePaciente = this.cita().pacienteNombre || 'Ana Gutiérrez';
        const reader = new FileReader();
        reader.onload = () => {
          const dataUrl = typeof reader.result === 'string' ? reader.result : undefined;
          this.chatService.enviarMensaje(
            nombrePaciente,
            false,
            `Adjunto documento: ${file.name}`,
            file.name,
            tamKb,
            tipo,
            dataUrl
          );
        };
        reader.readAsDataURL(file);
      }
    };
    input.click();
  }

  conectarLlamadaDirecta(): void {
    this.cita.update((c) => ({ ...c, duracionSegundos: 0 }));
    this.enReunionActiva.set(true);
    this.chatService.doctorConectado.set(true);
    this.chatService.iniciarPresenciaPaciente(this.cita().pacienteNombre);
    setTimeout(() => {
      this.sincronizarElementosVideo(this.webrtcService.streamRemoto(), this.compartiendoPantalla());
    }, 80);
  }

  salirDeLaSala(): void {
    if (confirm('¿Desea salir de la videoconsulta? Se le redirigirá a su sección de Recetas Médicas Digitales.')) {
      this.detenerCamaraPaciente();
      this.detenerCompartirPantalla();
      this.detenerTemporizador();
      this.chatService.detenerPresenciaPaciente();
      this.router.navigate(['/recetas']);
    }
  }

  async iniciarCamaraPaciente(): Promise<void> {
    const iniciales = this.cita().pacienteIniciales || 'AG';
    const nombre = this.cita().pacienteNombre || 'Ana Gutiérrez';

    const apertura = ++this.aperturaCamara;
    const idCita = this.cita().idCita;
    const vigente = () => apertura === this.aperturaCamara;
    const stream = await this.webrtcService.crearStreamCamara(iniciales, nombre, 'PACIENTE', vigente);
    if (!stream || !vigente()) return;
    this.streamCamaraLocal = stream;

    this.webrtcService.setMicrofonoActivo(this.microfonoActivo());
    this.webrtcService.setCamaraActiva(this.camaraActiva());

    setTimeout(() => {
      if (vigente() && this.videoPacienteLocalRef?.nativeElement) {
        this.videoPacienteLocalRef.nativeElement.srcObject = stream;
        this.videoPacienteLocalRef.nativeElement.muted = true;
        this.videoPacienteLocalRef.nativeElement.play().catch(() => {});
      }
    }, 80);

    await this.webrtcService.iniciarP2P(idCita, 'PACIENTE', stream);
  }

  detenerCamaraPaciente(): void {
    this.aperturaCamara++;
    if (this.streamCamaraLocal) {
      this.streamCamaraLocal.getTracks().forEach((t) => t.stop());
      this.streamCamaraLocal = undefined;
    }
    this.webrtcService.cerrarConexion();
  }
}
