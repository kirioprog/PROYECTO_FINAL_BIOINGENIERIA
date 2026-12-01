import { analizarTejido } from '/inferencia.mjs';
import { medir } from '/analisis.mjs';

async function leerImagen(url) {
  const respuesta = await fetch(url);
  if (!respuesta.ok) throw new Error('No se pudo abrir ' + url);
  const bitmap = await createImageBitmap(await respuesta.blob(), { imageOrientation: 'from-image' });
  const lienzo = document.createElement('canvas');
  lienzo.width = bitmap.width;
  lienzo.height = bitmap.height;
  const ctx = lienzo.getContext('2d', { willReadFrequently: true, colorSpace: 'srgb' });
  ctx.drawImage(bitmap, 0, 0);
  bitmap.close();
  const imagen = ctx.getImageData(0, 0, lienzo.width, lienzo.height);
  lienzo.width = lienzo.height = 1;
  return imagen;
}

export async function medirCaso(caso) {
  const imagen = await leerImagen('./foto/' + caso.id);
  if (imagen.width !== caso.dimensiones[0] || imagen.height !== caso.dimensiones[1]) {
    throw new Error('La orientación de la foto no coincide con su referencia: ' + caso.id);
  }
  const r = await analizarTejido(imagen);
  let dice = null, aExperta = null;
  if (caso.mascara) {
    const experta = await leerImagen('./mascara/' + caso.id);
    if (experta.width !== r.anchoMascara || experta.height !== r.altoMascara) {
      throw new Error('Dimensiones incompatibles en la referencia: ' + caso.id);
    }
    const binaria = new Uint8Array(r.mascara.length);
    let interseccion = 0, areas = 0;
    for (let i = 0; i < binaria.length; i++) {
      binaria[i] = Number(experta.data[4 * i] >= 128);
      interseccion += binaria[i] * r.mascara[i];
      areas += binaria[i] + r.mascara[i];
    }
    dice = areas ? 2 * interseccion / areas : null;
    aExperta = medir(imagen.data, imagen.width, imagen.height, binaria, experta.width, experta.height).features[0];
  }
  const { features, validos, nitidez, reflejos, oscuros, cobertura } = r.medicion;
  return { features, motivos: r.motivos, dice, a_experta: aExperta, validos, nitidez, reflejos,
    oscuros, cobertura, confianza: r.confianza };
}

export async function mascaraParaFigura(id) {
  const imagen = await leerImagen('./foto/' + id);
  const r = await analizarTejido(imagen);
  return Array.from(r.mascara);
}
