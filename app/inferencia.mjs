import { calidad, estimar, medir, prepararEntrada, seleccionarRegion } from './analisis.mjs';

const LADO = 192;
let sesionPendiente;
let modeloClinico;

async function cargarMotor() {
  const ort = await import('./vendor/ort.wasm.min.mjs');
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = new URL('./vendor/', import.meta.url).href;
  ort.env.logLevel = 'error';
  const sesion = await ort.InferenceSession.create(new URL('./modelos/conjuntiva.onnx', import.meta.url).href,
    { executionProviders: ['wasm'] });
  return { ort, sesion };
}

export async function analizarTejido(imagen) {
  sesionPendiente ??= cargarMotor().catch(error => { sesionPendiente = undefined; throw error; });
  const { ort, sesion } = await sesionPendiente;
  const entrada = new ort.Tensor('float32', prepararEntrada(imagen, LADO), [1, 3, LADO, LADO]);
  let salida;
  try {
    const prediccion = await sesion.run({ [sesion.inputNames[0]]: entrada });
    salida = prediccion[sesion.outputNames[0]];
    if (salida.data.length !== LADO * LADO) throw new Error('El tamaño de la máscara es incompatible.');
    const { mascara, confianza } = seleccionarRegion(salida.data, LADO, LADO);
    const medicion = medir(imagen.data, imagen.width, imagen.height, mascara, LADO, LADO);
    return { mascara, anchoMascara: LADO, altoMascara: LADO, confianza, medicion, motivos: calidad(medicion, confianza) };
  } finally {
    entrada.dispose();
    salida?.dispose();
  }
}

async function cargarReferencia() {
  const r = await fetch(new URL('./modelos/anemia.json', import.meta.url), { cache: 'no-cache' });
  if (!r.ok) throw new Error('No se pudo leer la calibración del estudio.');
  return r.json();
}

async function analizarConReferencia(imagen) {
  const tejido = await analizarTejido(imagen);
  let probabilidad = null;
  let motivoEstimacion = 'Se necesita otra fotografía para interpretar el color de la región.';
  if (!tejido.motivos.length) {
    try {
      modeloClinico ??= await cargarReferencia();
      probabilidad = estimar(tejido.medicion.features, modeloClinico);
      motivoEstimacion = probabilidad !== null
        ? 'Porcentaje experimental referido a la población del estudio.'
        : modeloClinico.motivo || 'La calibración disponible no respalda un porcentaje para esta imagen.';
    } catch {
      motivoEstimacion = 'No está disponible el archivo de calibración del estudio. Vuelve a abrir la demo.';
    }
  }
  return { ...tejido, probabilidad, motivoEstimacion };
}

let trabajador;
let solicitud;

export function cancelarAnalisis() {
  if (!solicitud) return;
  trabajador?.terminate();
  trabajador = undefined;
  solicitud.reject(new DOMException('Se cambió la fotografía.', 'AbortError'));
  solicitud = undefined;
}

// La copia de píxeles obtenida con getImageData pasa al trabajador; el lienzo
// original permanece en pantalla. Las imágenes nunca se convierten en peticiones HTTP.
export function analizarImagen(imagen) {
  cancelarAnalisis();
  trabajador ??= new Worker(new URL(import.meta.url), { type: 'module' });
  return new Promise((resolve, reject) => {
    solicitud = { resolve, reject };
    trabajador.onmessage = ({ data }) => {
      solicitud = undefined;
      if (data.error) reject(new Error(data.error));
      else resolve(data.resultado);
    };
    trabajador.onerror = () => {
      trabajador.terminate();
      trabajador = undefined;
      solicitud = undefined;
      reject(new Error('No se pudo iniciar el análisis local. Vuelve a cargar la página.'));
    };
    trabajador.postMessage(imagen, [imagen.data.buffer]);
  });
}

if (typeof WorkerGlobalScope !== 'undefined' && globalThis instanceof WorkerGlobalScope) {
  globalThis.onmessage = async ({ data }) => {
    try {
      const resultado = await analizarConReferencia(data);
      globalThis.postMessage({ resultado }, [resultado.mascara.buffer]);
    } catch (e) {
      globalThis.postMessage({ error: 'No se pudo analizar la imagen. Comprueba los archivos del modelo y vuelve a intentarlo.' });
      console.error(e);
    }
  };
}
