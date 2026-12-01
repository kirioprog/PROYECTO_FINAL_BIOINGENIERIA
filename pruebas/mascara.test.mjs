import test from 'node:test';
import assert from 'node:assert/strict';
import { medir, calidad, seleccionarRegion, prepararEntrada, estimar } from '../app/analisis.mjs';

test('proyecta la máscara pequeña sobre los centros de los píxeles originales', () => {
  const pixeles = new Uint8ClampedArray(8 * 2 * 4);
  for (let i = 0; i < 16; i++) pixeles.set([100 + (i % 8) * 10, 60, 60, 255], i * 4);
  const datos = medir(pixeles, 8, 2, Uint8Array.of(0, 1, 0), 3, 1);
  assert.equal(datos.validos, 4);
  assert.ok(Math.abs(datos.features[1] - (130 / 250 + 140 / 260) / 2) < 1e-7);
});

test('el contorno conserva la mayor región conexa de la salida del modelo', () => {
  const p = Float32Array.from([.8, .9, 0, 0, .7, 0, 0, 0, .99]);
  const { mascara, confianza } = seleccionarRegion(p, 3, 3);
  // El último píxel toca la región por la diagonal y forma parte de ella.
  assert.deepEqual([...mascara], [1, 1, 0, 0, 1, 0, 0, 0, 1]);
  assert.ok(confianza > .84 && confianza < .85);
  const separadas = seleccionarRegion(Float32Array.from([.99, 0, 0, .6, .8]), 5, 1);
  assert.deepEqual([...separadas.mascara], [0, 0, 0, 1, 1]);
});

test('prepara RGB en planos, en [0,1], e integra detalles al reducir', () => {
  const pixels = new Uint8ClampedArray(4 * 4 * 4);
  for (let i = 0; i < 16; i++) pixels.set([i % 2 ? 255 : 0, 64, 0, 255], i * 4);
  const tensor = prepararEntrada({ data: pixels, width: 4, height: 4 }, 1);
  assert.ok(Math.abs(tensor[0] - .5) < .005);
  assert.ok(Math.abs(tensor[1] - 64 / 255) < 1e-6);
  assert.equal(tensor[2], 0);
});

test('los parámetros incompletos y las medidas no finitas producen abstención', () => {
  const modelo = { habilitado: true, media: [0, 0, 0], escala: [1, 1, 1],
    pesos: [0, 0, 0], intercepto: 0, pendiente: 1, sesgo: 0,
    franjas: [{ desde: 0, hasta: 1, respaldada: true }] };
  assert.equal(estimar([2, NaN, .3], modelo), null);
  assert.equal(estimar([2, null, .3], modelo), null);
  assert.equal(estimar([2, .3, .3], { ...modelo, escala: [0, 1, 1] }), null);
});

test('el tejido claro con textura se conserva y el recorte de exposición produce un aviso', () => {
  const pixeles = new Uint8ClampedArray(64 * 64 * 4);
  const mascara = new Uint8Array(64 * 64);
  mascara.fill(1, 64 * 20, 64 * 40);
  for (let i = 0; i < mascara.length; i++) {
    const gris = (i % 2) === (Math.floor(i / 64) % 2) ? 210 : 225;
    pixeles.set([gris, gris, gris, 255], 4 * i);
  }
  const clara = medir(pixeles, 64, 64, mascara);
  assert.ok(Math.abs(clara.features[0]) < .001);
  assert.deepEqual(calidad(clara, .95), []);
  pixeles.fill(255);
  assert.ok(calidad(medir(pixeles, 64, 64, mascara), .95).some(m => m.includes('reflejo')));
  for (let i = 0; i < mascara.length; i++) pixeles.set([5, 5, 5, 255], 4 * i);
  assert.ok(calidad(medir(pixeles, 64, 64, mascara), .95).some(m => m.includes('subexpuesta')));
});
