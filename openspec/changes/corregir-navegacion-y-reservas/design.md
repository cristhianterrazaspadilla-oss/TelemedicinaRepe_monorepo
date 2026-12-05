## Decisions

- CU30 administra solicitudes, acuerdos y ciclo institucional. CU02 mantiene el registro directo y gestión de estado en el directorio de clínicas. El menú global identifica ambos recorridos.
- Los reportes usan un hijo del panel con su guard CU22. La redirección conserva consulta y fragmento. Los enlaces públicos de documentos conservan sus rutas y sus modos.
- La agenda se resuelve con servicio activo, día ISO, franjas configuradas, modalidad y bloqueos pendientes/aprobados. La reserva lee ocupación por el identificador global CU29 sin divulgar datos de otras clínicas.
- Las escrituras que asignan un turno usan el bloqueo de fila PostgreSQL del médico y verifican después los intervalos en la transacción READ COMMITTED existente. CU25, las ofertas CU07 y la emisión CU09 comparten ese bloqueo. CU25 serializa la edición de cada cita y los estados de otros flujos se verifican con la fila bloqueada si pueden competir con una cancelación. Los índices existentes de médico y fecha se conservan.
- Se mantiene el historial. Una cita con fecha conocida e intervalo inválido o incompleto bloquea ese día para el médico hasta revisión. No hay relleno inferido ni migración de datos. La duración de 20 minutos documentada por CU07 se conserva para una oferta manual sin fin y no se aplica al historial CU25.
