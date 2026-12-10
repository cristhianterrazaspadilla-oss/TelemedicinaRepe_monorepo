## Decisiones

- Cada sondeo Angular programa el próximo ciclo después de terminar el actual. Cada petición tiene 5 s de plazo y el retroceso crece hasta 8 s. Al salir o cambiar de cita se cancelan los ciclos y las peticiones. Los latidos y las señales periódicas expresan el estado vigente de la sala.
- La consulta de acceso y el POST explícito de ingreso tienen cada uno un plazo de 10 s. Tras un fallo temporal, el reintento de pantalla se limita a un GET; entrar requiere una acción explícita después de una revalidación válida.
- El componente conserva el mensaje de sesión expirada para el 401 y las distinciones 403/404. La cuenta sigue sujeta al cierre por inactividad del interceptor. Los detalles de la cita ajena permanecen ocultos.
- Se preservan la lógica del servidor, el transporte de señalización y CU41. No se cambian la configuración del pool ni los procesos.
