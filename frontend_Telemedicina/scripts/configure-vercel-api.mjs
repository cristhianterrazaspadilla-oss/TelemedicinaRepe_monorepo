import { writeFileSync } from 'node:fs';
import { isIP } from 'node:net';

const api = new URL(process.env.API_BASE_URL ?? '');
if (api.protocol !== 'https:' || api.username || api.password || api.pathname !== '/'
    || api.search || api.hash || isIP(api.hostname.replace(/^\[|\]$/g, ''))
    || !api.hostname.includes('.') || /\.(local|localhost)\.?$/.test(api.hostname)) {
  throw new Error('API_BASE_URL debe ser el origen HTTPS de Render, sin credenciales ni ruta.');
}

const target = new URL('../src/environments/api-origin.ts', import.meta.url);
writeFileSync(target, 'export const API_ORIGIN = ' + JSON.stringify(api.origin) + ';\n');
