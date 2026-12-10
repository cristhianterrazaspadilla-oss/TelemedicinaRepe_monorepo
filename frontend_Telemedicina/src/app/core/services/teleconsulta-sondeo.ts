import { catchError, concatMap, defer, EMPTY, ignoreElements, Observable, repeat, timeout, timer } from 'rxjs';

export const PLAZO_SONDEO_TELECONSULTA_MS = 5000;
const RETROCESO_MAXIMO_MS = 8000;

/** Programa el siguiente ciclo al terminar el actual, sin encadenar reintentos de una escritura. */
export function sondearTeleconsulta<T>(
  solicitud: () => Observable<T>,
  intervaloMs: number,
  procesar: (valor: T) => void | Promise<void> = () => {},
): Observable<never> {
  return defer(() => {
    let demora = intervaloMs;
    return defer(solicitud).pipe(
      timeout({ first: PLAZO_SONDEO_TELECONSULTA_MS }),
      concatMap(async valor => {
        await procesar(valor);
        demora = intervaloMs;
      }),
      ignoreElements(),
      catchError(() => {
        demora = Math.min(demora * 2, RETROCESO_MAXIMO_MS);
        return EMPTY;
      }),
      repeat({ delay: () => timer(demora) }),
    );
  });
}
