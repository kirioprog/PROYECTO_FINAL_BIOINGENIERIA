import test from 'node:test';
import assert from 'node:assert/strict';

const core = await import('../app/analisis.mjs').catch(() => ({}));

test('mide el color original y excluye el fondo de la máscara', () => {
  assert.equal(typeof core.medir, 'function');
  const w = 16, h = 16, rgb = new Uint8ClampedArray(w*h*4);
  const mascara = new Uint8Array(w*h);
  for (let i=0; i<w*h; i++) {
    rgb.set(i < 128 ? [180,120,110,255] : [25,220,240,255], 4*i);
    mascara[i] = i < 128 ? 1 : 0;
  }
  const r = core.medir(rgb, w, h, mascara);
  assert.equal(r.validos, 128);
  assert.ok(Math.abs(r.features[1] - 180 / 410) < 1e-6);
  assert.equal(r.histograma.reduce((a,b)=>a+b, 0), 128);
});

test('se abstiene si falta calibración o la franja no tiene respaldo', () => {
  assert.equal(typeof core.estimar, 'function');
  assert.equal(core.estimar([10,.4,.2], {habilitado:false}), null);
  const model = {habilitado:true, media:[0,0,0], escala:[1,1,1],
    pesos:[0,0,0], intercepto:0, pendiente:1, sesgo:0,
    franjas:[{desde:0,hasta:1,respaldada:false}]};
  assert.equal(core.estimar([10,.4,.2],model), null);
  model.franjas[0].respaldada=true;
  assert.equal(core.estimar([10,.4,.2],model), .5);
});

test('falta de tejido o imagen plana impiden el cálculo', () => {
  assert.equal(typeof core.medir, 'function');
  assert.equal(typeof core.calidad, 'function');
  const pixels=new Uint8ClampedArray(64*64*4).fill(120);
  const mask=new Uint8Array(64*64).fill(0);
  assert.ok(core.calidad(core.medir(pixels,64,64,mask), 0).length);
  mask.fill(1,64*20,64*32);
  assert.ok(core.calidad(core.medir(pixels,64,64,mask),.95).some(x=>/enfoque|borrosa/i.test(x)));
});
