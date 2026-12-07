import { Component, DestroyRef, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule, FormBuilder, FormGroup, Validators } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { Subscription, finalize, map } from 'rxjs';
import { AppointmentService } from '../../../core/services/appointment.service';
import { PatientService } from '../../../core/services/patient.service';
import { MedicoService } from '../../../core/services/medico.service';
import { AuthService } from '../../../core/services/auth.service';
import { Cita, CitaCreateRequest, HorarioSlot } from '../../../core/models/appointment.models';
import { Paciente } from '../../../core/models/patient.models';
import { MedicoResponse } from '../../../core/models/medico.models';

import { ChatFloatingWidgetComponent } from '../../teleconsulta/components/chat-floating-widget/chat-floating-widget.component';

import { appointmentListFilters } from '../appointment-list-filters';

@Component({
  selector: 'app-consultas',
  standalone: true,
  imports: [CommonModule, FormsModule, ReactiveFormsModule, ChatFloatingWidgetComponent],
  templateUrl: './consultas.html',
  styleUrl: './consultas.css'
})
export class ConsultasComponent implements OnInit {
  readonly appointmentService = inject(AppointmentService);
  readonly patientService = inject(PatientService);
  readonly medicoService = inject(MedicoService);
  readonly authService = inject(AuthService);
  readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  readonly filterFrom = signal('');
  private readonly fb = inject(FormBuilder);

  // Estados reactivos con Signals
  readonly searchTerm = signal<string>('');
  readonly selectedFilterDate = signal<string>('');
  readonly selectedStatusFilter = signal<string>('TODOS');
  readonly isEditing = signal<boolean>(false);
  readonly editingCitaId = signal<number | null>(null);
  readonly isFormOpen = signal<boolean>(false);
  readonly showDeleteModal = signal<boolean>(false);
  readonly citaToDelete = signal<Cita | null>(null);
  readonly alertMessage = signal<{ type: 'success' | 'error'; text: string } | null>(null);
  readonly isNewPatient = signal<boolean>(false);


  readonly stats = computed(() => {
    const citas = this.filteredCitas();
    const todayStr = new Date().toISOString().split('T')[0];
    const hoy = citas.filter(c => c.fecha_cita?.startsWith(todayStr)).length;
    const confirmadas = citas.filter(c => c.estado === 'CONFIRMADA').length;
    const pendientes = citas.filter(c => c.estado === 'PENDIENTE').length;
    const canceladas = citas.filter(c => c.estado === 'CANCELADA').length;
    return { hoy, confirmadas, pendientes, canceladas, total: citas.length };
  });


  // Paginación
  readonly currentPage = signal<number>(1);
  readonly pageSize = signal<number>(10);

  readonly paginatedCitas = computed(() => {
    const all = this.filteredCitas();
    const start = (this.currentPage() - 1) * this.pageSize();
    return all.slice(start, start + this.pageSize());
  });
  
  readonly totalPages = computed(() => {
    return Math.ceil(this.filteredCitas().length / this.pageSize()) || 1;
  });

  setPage(page: number): void {
    if (page >= 1 && page <= this.totalPages()) {
      this.currentPage.set(page);
    }
  }

  // Widget flotante de chat CU15
  readonly showChatWidget = signal<boolean>(false);
  readonly chatCitaActiva = signal<Cita | null>(null);

  // Listas para los dropdowns
  readonly pacientesList = signal<Paciente[]>([]);
  readonly medicosList = signal<MedicoResponse[]>([]);

  readonly availableSlots = signal<HorarioSlot[]>([]);
  readonly selectedSlot = signal<HorarioSlot | null>(null);
  readonly tipoConsulta = signal('PRESENCIAL');
  readonly loadingSlots = signal(false);
  readonly slotError = signal<string | null>(null);
  readonly isSaving = signal(false);
  private slotsRequest?: Subscription;

  onFormChange(): void {
    this.selectedSlot.set(null);
    this.appointmentForm.patchValue({ hora_inicio: '' });
    this.cargarHorarios();
  }

  private cargarHorarios(): void {
    this.slotsRequest?.unsubscribe();
    this.availableSlots.set([]);
    this.slotError.set(null);
    const { id_medico, fecha_cita, tipo_consulta } = this.appointmentForm.value;
    if (!id_medico || !fecha_cita) {
      this.loadingSlots.set(false);
      return;
    }
    this.loadingSlots.set(true);
    this.slotsRequest = this.appointmentService.obtenerHorarios(Number(id_medico), fecha_cita, tipo_consulta)
      .pipe(finalize(() => this.loadingSlots.set(false)))
      .subscribe({
        next: slots => this.availableSlots.set(slots),
        error: error => this.slotError.set(this.mensajeError(error, 'No se pudo consultar la agenda.')),
      });
  }

  setTipoConsulta(tipo: string): void {
    if (tipo === this.tipoConsulta()) return;
    this.tipoConsulta.set(tipo);
    this.appointmentForm.patchValue({ tipo_consulta: tipo });
    this.onFormChange();
  }

  selectSlot(slot: HorarioSlot): void {
    this.selectedSlot.set(slot);
    this.appointmentForm.patchValue({ hora_inicio: slot.hora });
  }

  // Formulario reactivo
  appointmentForm!: FormGroup;
  newPatientForm!: FormGroup;

  // Lista filtrada en tiempo real
  readonly filteredCitas = computed(() => {
    const term = this.searchTerm().toLowerCase().trim();
    const status = this.selectedStatusFilter();
    const filterDate = this.selectedFilterDate();
    let list = this.appointmentService.citas();

    if (term) {
      list = list.filter((c) =>
        (c.paciente_nombre?.toLowerCase().includes(term)) ||
        (c.paciente_ci?.toLowerCase().includes(term)) ||
        (c.medico_nombre?.toLowerCase().includes(term)) ||
        (c.especialidad_nombre?.toLowerCase().includes(term)) ||
        (c.motivo?.toLowerCase().includes(term))
      );
    }

    if (status && status !== 'TODOS') {
      list = list.filter((c) => c.estado?.toUpperCase() === status.toUpperCase());
    }

    const from = this.filterFrom();
    if (from) {
      list = list.filter((c) => !!c.fecha_cita && c.fecha_cita >= from &&
        (status !== 'TODOS' || ['PENDIENTE', 'CONFIRMADA'].includes(c.estado)));
    }
    if (filterDate) {
      list = list.filter((c) => c.fecha_cita === filterDate);
    }

    return list;
  });

  ngOnInit(): void {
    if (this.authService.isPaciente()) {
      this.router.navigate(['/mis-citas']);
      return;
    }
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const filters = appointmentListFilters(params);
      this.selectedFilterDate.set(filters.date);
      this.selectedStatusFilter.set(filters.status || 'TODOS');
      this.filterFrom.set(filters.from);
    });
    this.initForm();
    this.cargarDatosIniciales();
  }

  initForm(): void {
    const today = new Date().toISOString().split('T')[0];
    this.appointmentForm = this.fb.group({
      id_paciente: ['', [Validators.required]],
      id_medico: [this.medicosList()[0]?.id_medico ?? null, [Validators.required]],
      fecha_cita: [today, [Validators.required]],
      hora_inicio: ['', [Validators.required]],
      motivo: ['Consulta General'],
      estado: ['PENDIENTE'],
      tipo_consulta: ['PRESENCIAL']
    });
    this.newPatientForm = this.fb.group({
      nombres: ['', [Validators.required, Validators.minLength(2)]],
      apellidos: ['', [Validators.required, Validators.minLength(2)]],
      ci: ['', [Validators.required, Validators.minLength(3)]],
      fecha_nacimiento: ['', [Validators.required]],
      genero: ['M', [Validators.required]],
      telefono: ['', [Validators.required, Validators.minLength(6)]]
    });
  }

  activarNuevoPaciente(): void {
    this.isNewPatient.set(true);
    this.appointmentForm.get('id_paciente')?.clearValidators();
    this.appointmentForm.get('id_paciente')?.updateValueAndValidity();
  }

  seleccionarPacienteRegistrado(): void {
    this.isNewPatient.set(false);
    this.appointmentForm.get('id_paciente')?.setValidators([Validators.required]);
    this.appointmentForm.get('id_paciente')?.updateValueAndValidity();
  }

  cargarDatosIniciales(): void {
    this.appointmentService.listarCitas().subscribe({
      error: error => this.mostrarAlerta('error', this.mensajeError(error, 'No se pudieron cargar las citas.')),
    });
    this.patientService.getPatients(1, 100).subscribe({
      next: res => this.pacientesList.set(res.items),
      error: error => this.mostrarAlerta('error', this.mensajeError(error, 'No se pudieron cargar los pacientes.')),
    });
    const medicos = this.authService.isDoctor()
      ? this.medicoService.obtenerMiPerfil().pipe(map(medico => [medico]))
      : this.medicoService.listarMedicos({ limit: 100 }).pipe(map(res => res.items));
    medicos.subscribe({
      next: items => {
        this.medicosList.set(items);
        if (!this.appointmentForm.value.id_medico && items.length) {
          this.appointmentForm.patchValue({ id_medico: items[0].id_medico });
          if (this.isFormOpen()) this.cargarHorarios();
        }
      },
      error: error => this.mostrarAlerta('error', this.mensajeError(error, 'No se pudieron cargar los médicos.')),
    });
  }

  onSearchChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.searchTerm.set(input.value);
  }

  filtrarPorHoy(): void {
    this.currentPage.set(1);
    const today = new Date().toISOString().split('T')[0];
    if (this.selectedFilterDate() === today) {
      this.selectedFilterDate.set('');
    } else {
      this.selectedFilterDate.set(today);
    }
  }

  limpiarFiltros(): void {
    this.searchTerm.set('');
    this.selectedFilterDate.set('');
    this.selectedStatusFilter.set('TODOS');
    this.filterFrom.set('');
  }

  // EDICIÓN EN TIEMPO REAL
  iniciarEdicion(cita: Cita): void {
    this.isEditing.set(true);
    this.editingCitaId.set(cita.id_cita);
    this.isFormOpen.set(true);
    this.selectedSlot.set(null);
    this.tipoConsulta.set(cita.tipo_consulta === 'PRESENCIAL' ? 'PRESENCIAL' : 'TELEMEDICINA');

    // Asegurar que el paciente de la cita esté en la lista para que el <select> lo muestre
    const pId = Number(cita.id_paciente);
    const mId = Number(cita.id_medico);

    const existePaciente = this.pacientesList().some(p => p.id_paciente === pId);
    if (!existePaciente && cita.paciente_nombre) {
      const parts = cita.paciente_nombre.split(' ');
      const demoP: Paciente = {
        id_paciente: pId,
        nombres: parts[0] || 'Paciente',
        apellidos: parts.slice(1).join(' ') || '',
        ci: cita.paciente_ci?.replace('ID: ', '') || 'S/N',
        complemento: '',
        fecha_nacimiento: '1990-01-01',
        genero: 'M',
        telefono: '+591 70000000',
        estado: 'ACTIVO',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString()
      };
      this.pacientesList.update(prev => [demoP, ...prev]);
    }

    // Asegurar que el médico esté en la lista
    const existeMedico = this.medicosList().some(m => m.id_medico === mId);
    if (!existeMedico && cita.medico_nombre) {
      const mParts = cita.medico_nombre.replace('Dr(a). ', '').replace('Dr. ', '').replace('Dra. ', '').split(' ');
      const demoM: any = {
        id_medico: mId,
        id_usuario: mId,
        matricula_profesional: `MAT-00${mId}`,
        estado: 'activo',
        fecha_registro: new Date().toISOString(),
        usuario: {
          id_usuario: mId,
          nombres: mParts[0] || 'Doctor',
          apellidos: mParts.slice(1).join(' ') || 'Especialista',
          correo: 'doctor@telemedicina.com',
          telefono: '',
          estado: 'activo'
        },
        especialidades: [
          {
            id_especialidad: cita.id_especialidad || 1,
            nombre: cita.especialidad_nombre || 'Medicina General',
            es_principal: true
          }
        ]
      };
      this.medicosList.update(prev => [demoM, ...prev]);
    }

    // Setear valores en el formulario
    this.appointmentForm.patchValue({
      id_paciente: pId,
      id_medico: mId,
      fecha_cita: cita.fecha_cita,
      hora_inicio: cita.hora_inicio,
      motivo: cita.motivo || 'Consulta Médica',
      estado: cita.estado,
      tipo_consulta: cita.tipo_consulta || 'TELEMEDICINA'
    });
    this.cargarHorarios();
  }

  toggleNewPatient(): void {
    this.isNewPatient.set(!this.isNewPatient());
    if (this.isNewPatient()) {
      this.appointmentForm.get('id_paciente')?.clearValidators();
      this.appointmentForm.get('id_paciente')?.updateValueAndValidity();
    } else {
      this.appointmentForm.get('id_paciente')?.setValidators(Validators.required);
      this.appointmentForm.get('id_paciente')?.updateValueAndValidity();
    }
  }

  cancelarEdicion(): void {
    this.isEditing.set(false);
    this.editingCitaId.set(null);
    this.seleccionarPacienteRegistrado();
    this.initForm();
    this.selectedSlot.set(null);
    this.tipoConsulta.set('PRESENCIAL');
    this.slotsRequest?.unsubscribe();
  }

  abrirFormulario(): void {
    this.cancelarEdicion();
    this.isFormOpen.set(true);
    this.cargarHorarios();
  }

  guardarCita(): void {
    if (this.isSaving()) return;
    if (this.appointmentForm.invalid || (this.isNewPatient() && this.newPatientForm.invalid)) {
      this.appointmentForm.markAllAsTouched();
      this.newPatientForm.markAllAsTouched();
      this.mostrarAlerta('error', 'Completa los campos requeridos y selecciona un horario.');
      return;
    }

    this.isSaving.set(true);
    if (this.isNewPatient()) {
      this.patientService.createPatient(this.newPatientForm.value).subscribe({
        next: patient => {
          this.pacientesList.update(items => [patient, ...items]);
          this.seleccionarPacienteRegistrado();
          this.appointmentForm.patchValue({ id_paciente: patient.id_paciente });
          this.guardarCitaParaPaciente(patient.id_paciente);
        },
        error: error => {
          this.isSaving.set(false);
          this.mostrarAlerta('error', this.mensajeError(error, 'No se pudo registrar al paciente.'));
        },
      });
      return;
    }
    this.guardarCitaParaPaciente(Number(this.appointmentForm.value.id_paciente));
  }

  private guardarCitaParaPaciente(idPaciente: number): void {
    const form = this.appointmentForm.value;
    const slot = this.selectedSlot();
    const citaId = this.editingCitaId();
    const datos: CitaCreateRequest = {
      id_paciente: idPaciente,
      id_medico: Number(form.id_medico),
      fecha_cita: form.fecha_cita,
      hora_inicio: form.hora_inicio,
      motivo: form.motivo,
      estado: form.estado,
      tipo_consulta: form.tipo_consulta,
      ...(slot ? { id_servicio: slot.id_servicio, hora_fin: slot.hora_fin } : {}),
    };
    const request = citaId === null
      ? this.appointmentService.crearCita(datos)
      : this.appointmentService.actualizarCita(citaId, datos);
    request.pipe(finalize(() => this.isSaving.set(false))).subscribe({
      next: () => {
        this.isFormOpen.set(false);
        this.cancelarEdicion();
        this.mostrarAlerta('success', citaId === null ? 'Cita agendada.' : 'Cita actualizada.');
      },
      error: (error: HttpErrorResponse) => {
        if (error.status === 409 && slot) this.onFormChange();
        this.mostrarAlerta('error', this.mensajeError(error, 'No se pudo guardar la cita.'));
      },
    });
  }

  private mensajeError(error: HttpErrorResponse, fallback: string): string {
    return typeof error.error?.detail === 'string' ? error.error.detail : fallback;
  }

  // ELIMINACIÓN DINÁMICA
  solicitarEliminar(cita: Cita): void {
    this.citaToDelete.set(cita);
    this.showDeleteModal.set(true);
  }

  cerrarModalEliminar(): void {
    this.citaToDelete.set(null);
    this.showDeleteModal.set(false);
  }

  confirmarEliminar(): void {
    const cita = this.citaToDelete();
    if (!cita) return;

    this.appointmentService.eliminarCita(cita.id_cita).subscribe({
      next: () => {
        this.mostrarAlerta('success', `La cita de ${cita.paciente_nombre} ha sido eliminada instantáneamente.`);
        this.cerrarModalEliminar();
      },
      error: error => {
        this.cerrarModalEliminar();
        this.mostrarAlerta('error', this.mensajeError(error, 'No se pudo eliminar la cita.'));
      },
    });
  }

  // GESTIÓN DEL CHAT FLOTANTE CU15
  abrirChat(cita: Cita): void {
    this.abrirChatCita(cita);
  }

  abrirChatCita(cita: Cita): void {
    if (!cita) return;
    this.chatCitaActiva.set(cita);
    this.showChatWidget.set(true);
  }

  cerrarChatCita(): void {
    this.showChatWidget.set(false);
    this.chatCitaActiva.set(null);
  }

  mostrarAlerta(type: 'success' | 'error', text: string): void {
    this.alertMessage.set({ type, text });
    setTimeout(() => {
      this.alertMessage.set(null);
    }, 4000);
  }

  formatearFechaDisplay(fechaStr: string): string {
    if (!fechaStr) return '';
    try {
      const parts = fechaStr.split('-');
      if (parts.length === 3) {
        const meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
        const dia = parts[2];
        const mes = meses[parseInt(parts[1], 10) - 1] || parts[1];
        const anio = parts[0];
        return `${dia} ${mes} ${anio}`;
      }
      return fechaStr;
    } catch {
      return fechaStr;
    }
  }

  formatearHoraDisplay(hora: string): string {
    if (!hora) return '';
    try {
      const [hStr, mStr] = hora.split(':');
      let h = parseInt(hStr, 10);
      const ampm = h >= 12 ? 'PM' : 'AM';
      h = h % 12;
      h = h ? h : 12;
      const hFormatted = h < 10 ? `0${h}` : `${h}`;
      return `${hFormatted}:${mStr || '00'} ${ampm}`;
    } catch {
      return hora;
    }
  }
}

export { ConsultasComponent as Appointments };
