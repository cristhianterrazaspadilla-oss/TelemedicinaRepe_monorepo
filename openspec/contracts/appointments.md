# Citas y disponibilidad CU25

Rutas existentes `/appointments/consultas` y `/citas`. Se requiere Bearer y el contexto de clínica autenticado. Si se envía `X-Tenant-ID`, las dependencias vigentes comprueban que se pueda operar en esa clínica.

## Reserva y edición

`POST` devuelve 201 tras guardar. `PUT /{id_cita}` devuelve 200 tras guardar. Los campos existentes conservan sus tipos. `id_servicio` entero positivo es opcional en ambas solicitudes y distingue servicios cuyos turnos coinciden. Ejemplo compatible con el móvil:

```json
{"id_paciente":17,"id_medico":23,"fecha_cita":"2027-01-12","hora_inicio":"09:00","tipo_consulta":"TELEMEDICINA"}
```

La clínica, día, hora, modalidad y, si se envían, servicio y hora de fin, deben identificar un único turno configurado. `TELEMEDICINA`, `TELECONSULTA` y `VIRTUAL` representan la misma modalidad. `hora_inicio` y `hora_fin` son horas locales `HH:MM` o `HH:MM:SS`. Si falta el fin en una reserva o reprogramación, se usa la duración del servicio identificado. Si coincide más de un servicio se elige mediante `id_servicio`. Una actualización que solo cambia datos ajenos al horario conserva la franja existente. Una ficha vigente vinculada conserva su asignación y bloquea cambiar titular o turno hasta cancelar la ficha.

El paciente solo opera sobre su ficha en la entidad seleccionada. Puede reservar como PENDIENTE y modificar su propia reserva pendiente, o cancelarla según su estado. No puede cambiar la titularidad, borrar la cita ni establecer estados operativos. Administración y recepción gestionan pacientes de su clínica. El médico opera con su propio perfil habilitado. La respuesta mantiene los campos anteriores. Reservar no realiza un pago.

- 403 cuando el rol, titularidad o estado prohíben la operación.
- 404 cuando una referencia autorizada no existe en la clínica o la cita no es visible.
- 409 cuando el turno está bloqueado, se solapa con otro, o la ocupación heredada impide verificarlo. Repetir una reserva incompatible no crea otra cita.
- 422 cuando la hora o el turno son inválidos o la selección es ambigua.

Las operaciones de consulta y mutación comprueban también la clínica de la ficha del paciente. Una cita histórica con la ficha en otra clínica o sin clínica queda fuera del listado clínico y su detalle devuelve 404. Se conserva el registro histórico.

## Disponibilidad

`GET /horarios-disponibles?id_medico=23&fecha=2027-01-12` conserva los campos `hora` y `disponible`. Acepta los filtros opcionales `tipo_consulta` e `id_servicio`. Cada turno incluye `hora_fin` e `id_servicio` para que web pueda distinguir opciones; los clientes anteriores pueden seguir leyendo las dos claves originales. Un día sin agenda devuelve una lista vacía. Los bloqueos pendientes y aprobados inhabilitan los turnos de su servicio. Se considera la ocupación entre clínicas por médico, sin devolver datos de esas citas.
