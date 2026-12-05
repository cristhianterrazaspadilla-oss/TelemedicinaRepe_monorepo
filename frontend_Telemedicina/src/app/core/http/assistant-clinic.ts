import { HttpContextToken } from '@angular/common/http';

// Conserva el contexto al cerrar una conversación de la clínica anterior.
export const ASSISTANT_CLINIC = new HttpContextToken<number | null>(() => null);
