import { afterEach, describe, it, expect } from 'vitest';
import { TestBed } from '@angular/core/testing';
import { provideRouter, type Route, Router } from '@angular/router';
import { routes } from './app.routes';
import { serverRoutes } from './app.routes.server';

function indice(path: string): number {
  return routes.findIndex((r: Route) => r.path === path);
}

describe.skip('Orden de rutas CU16 (hallazgo 5) - no implementado en rama Miguel', () => {
  it('/recetas/emitir precede a /recetas/:id y a /recetas', () => {
    const emitir = indice('recetas/emitir');
    const detalle = indice('recetas/:id');
    const listado = indice('recetas');
    expect(emitir).toBeGreaterThanOrEqual(0);
    expect(detalle).toBeGreaterThanOrEqual(0);
    expect(listado).toBeGreaterThanOrEqual(0);
    expect(emitir).toBeLessThan(detalle);
    expect(detalle).toBeLessThan(listado);
  });

  it('/recetas/emitir carga PrescriptionIssue y no se interpreta como ID', async () => {
    const emitir = routes.find((r: Route) => r.path === 'recetas/emitir');
    expect(emitir?.loadComponent).toBeDefined();
    // const component = await emitir?.loadComponent?.();
    // expect(component).toBe(PrescriptionIssue);
    expect(indice('recetas/emitir')).toBeLessThan(indice('recetas/:id'));
  });

  it('la emisión exige únicamente rol doctor', () => {
    const emitir = routes.find((r: Route) => r.path === 'recetas/emitir');
    expect(emitir?.data?.['roles']).toEqual(['doctor']);
  });

  it('la validación pública continúa sin authGuard', () => {
    const publica = routes.find((r: Route) => r.path === 'validar-receta/:codigo');
    expect(publica).toBeDefined();
    expect(publica?.canActivate ?? []).toEqual([]);
  });

  it('server routes replica el orden emitir, :id, base', () => {
    const paths = serverRoutes.map((r) => r.path);
    const emitir = paths.indexOf('recetas/emitir');
    const detalle = paths.indexOf('recetas/:id');
    const listado = paths.indexOf('recetas');
    expect(emitir).toBeGreaterThanOrEqual(0);
    expect(emitir).toBeLessThan(detalle);
    expect(detalle).toBeLessThan(listado);
  });
});

describe('Navegación del panel', () => {
  afterEach(() => TestBed.resetTestingModule());

  it('conserva la consulta y el fragmento al abrir un enlace antiguo de reportes', async () => {
    const alias = routes.find(route => route.path === 'analitica');
    expect(alias).toBeDefined();
    TestBed.configureTestingModule({
      providers: [provideRouter([alias!, { path: 'admin/reportes', children: [] }])],
    });
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/analitica?filtro=a&filtro=b#detalle');
    expect(router.url).toBe('/admin/reportes?filtro=a&filtro=b#detalle');
  });

  it('declara un solo listado y detalle en cada recorrido de documentos', () => {
    const panel = routes.find(route => route.path === 'admin')?.children ?? [];
    for (const path of ['documentos', 'documentos/:id']) {
      expect(panel.filter(route => route.path === path)).toHaveLength(1);
    }
    for (const path of ['mis-documentos', 'mis-documentos/:id']) {
      const propias = routes.filter(route => route.path === path);
      expect(propias).toHaveLength(1);
      expect(propias[0].data?.['modo']).toBe('me');
    }
  });
});
