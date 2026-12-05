export const PARAMETERS = {
  GLUCOSA: 'Glucosa', HEMOGLOBINA: 'Hemoglobina', CREATININA: 'Creatinina',
  LEUCOCITOS: 'Leucocitos', PLAQUETAS: 'Plaquetas', NITRITOS: 'Nitritos',
} as const;
export type Parameter = keyof typeof PARAMETERS;

export interface Row {
  id: string;
  nombre_original: string;
  parametro: Parameter | null;
  tipo: 'NUMERICO' | 'CUALITATIVO' | 'INTERVALO';
  valor_original: string | null;
  valor_numerico: string | null;
  operador: '<' | '>' | '≤' | '≥' | null;
  intervalo_min: string | null;
  intervalo_max: string | null;
  unidad_original: string | null;
  referencia_original: string | null;
  referencia_min: string | null;
  referencia_max: string | null;
  fecha_examen: string | null;
  muestra: string | null;
  metodo: string | null;
  pagina: number | null;
  fragmento: string | null;
  revisada: boolean;
}

export interface Measurement extends Row {
  unidad_normalizada: string | null;
}

export interface Version {
  medicion_id: string;
  id_resultado: number;
  version: number;
  vigente: boolean;
  autor: number;
  registrado_en: string;
  motivo: string | null;
  fila: Measurement;
}

export interface Job {
  estado: 'PROCESANDO' | 'BORRADOR' | 'FALLIDO' | 'CONFIRMADO';
  revision: number;
  intentos: number;
  identidad: 'COINCIDE' | 'DISCREPA' | 'INDETERMINADA' | 'VERIFICADA';
  error: string | null;
  filas: Measurement[];
  mediciones: Version[];
  puede_revisar: boolean;
}

export interface Entry extends Version {
  fecha: string;
  fecha_de_resultado: boolean;
}

export interface Series {
  parametro: Parameter;
  unidad: string;
  muestra: string | null;
  metodo: string | null;
  comparable: boolean;
  puntos: { medicion_id: string; fecha: string; valor: string }[];
  diferencia: string | null;
}

export interface Evolution {
  parametros: Record<Parameter, string>;
  mediciones: Entry[];
  series: Series[];
  avisos: string[];
}
