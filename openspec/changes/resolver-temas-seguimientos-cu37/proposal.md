## Why

La revisión del PR #4 en producción detectó problemas de resolución del tema y de contexto de navegación en CU37. Una consulta de espera puede asociarse a altas de clínicas, el catálogo pierde la referencia a laboratorio al usar «del», y un turno genérico de acceso puede disparar lecturas de videoconsulta.

## What Changes

- Reconocer Solicitudes de ingreso por su mención cualificada y conservar las lecturas de Lista de espera mediante el alcance vigente de CU07.
- Resolver variantes de la preposición y el artículo en los nombres del catálogo, con la misma autorización de guías y destinos.
- Resolver referencias de navegación con un tema o consulta autorizados de la sesión. Pedir el apartado cuando no se pueda resolver, y conservar la revalidación de las videoconsultas identificadas.

## Impact

Backend CU37, contratos y pruebas HTTP aisladas. Los clientes actuales y el compositor de texto y dictado conservan el mismo contrato. El borrador de reserva, la confirmación y WebRTC quedan fuera del cambio.
