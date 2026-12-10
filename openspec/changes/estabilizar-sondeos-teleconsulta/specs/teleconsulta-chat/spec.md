## ADDED Requirements

### Requirement: Sondeos acotados de la sala web

The web client SHALL keep at most one request in progress per recurring channel, bound its duration, and back off after failures. It SHALL cancel recurring I/O on exit or appointment change.

#### Scenario: Latencia, salida y regreso a la sala
- **Given** la sala abierta y una respuesta de sondeo demorada
- **When** vence el intervalo normal del sondeo
- **Then** no se inicia otra petición del mismo canal hasta que la anterior termine o agote su plazo
- **And** al salir se cancelan las peticiones y al volver se restaura un solo ciclo por canal

### Requirement: Comprobación acotada del acceso del paciente

The patient web client SHALL distinguish an expired session, denied access, missing appointment and temporary failure. It SHALL permit explicit revalidation after temporary failures without changing session state.

#### Scenario: Error temporal al comprobar acceso
- **Given** una cita seleccionada cuya comprobación no responde
- **When** vence el plazo de comprobación
- **Then** el paciente puede reintentar el GET sin volver a enviar presencia automáticamente
- **And** los estados de horario y la validación del ingreso continúan a cargo del servidor
