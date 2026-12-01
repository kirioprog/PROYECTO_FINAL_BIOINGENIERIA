import { analizarImagen, cancelarAnalisis } from './inferencia.mjs';

const porId = id => document.getElementById(id);
const foto = porId('foto');
const contorno = porId('contorno');
const zona = porId('zona-carga');
const archivo = porId('archivo');
const camara = porId('camara-nativa');
const fotoEjemplo = porId('foto-ejemplo');
const contexto = foto.getContext('2d', { alpha: false, willReadFrequently: true });
const formatoNumero = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 1 });
const formatoEntero = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 });
const formatoPorcentaje = new Intl.NumberFormat('es-PE', { style: 'percent', maximumFractionDigits: 1 });
const formatoProbabilidad = new Intl.NumberFormat('es-PE', { style: 'percent', maximumFractionDigits: 0 });
const formatos = ['image/jpeg', 'image/png', 'image/webp'];
let version = 0;
let resultadoActual = null;
let mostrarContorno = true;
let entradasArrastradas = 0;
let descargaEjemplo;
// Un puntero externo o una pantalla horizontal pueden hacer que Android declare un puntero preciso.
document.documentElement.classList.toggle('camara-movil', Boolean(navigator.userAgentData?.mobile) || /Android|iPhone|iPad|iPod/i.test(navigator.userAgent));

function progreso(texto = '') {
  porId('mensaje-proceso').textContent = texto;
  porId('estado-proceso').hidden = !texto;
}

function nuevaSeleccion() {
  version += 1;
  cancelarAnalisis();
  descargaEjemplo?.abort();
  descargaEjemplo = undefined;
  resultadoActual = null;
  mostrarContorno = true;
  entradasArrastradas = 0;
  zona.classList.remove('con-foto', 'arrastrando');
  porId('visor').hidden = true;
  porId('portada-carga').hidden = false;
  porId('quitar').hidden = true;
  porId('alternar-contorno').hidden = true;
  porId('resultados').hidden = true;
  porId('color').hidden = true;
  porId('ver-resultado').hidden = true;
  porId('error').hidden = true;
  porId('error').textContent = '';
  porId('anuncio').textContent = '';
  porId('nombre-foto').textContent = '';
  porId('etiqueta-elegir').textContent = 'Elegir archivo';
  contorno.hidden = true;
  contorno.width = contorno.height = 1;
  foto.width = foto.height = 1;
  foto.setAttribute('aria-label', 'Fotografía seleccionada del párpado inferior');
  archivo.value = camara.value = '';
  progreso();
  return version;
}

function validarArchivo(blob) {
  if (blob.size > 48 * 1024 * 1024) {
    throw new Error('El archivo supera los 48 MB. Elige una copia JPG, PNG o WebP de menor tamaño.');
  }
  if (!blob.size) throw new Error('El archivo está vacío. Elige otra fotografía.');
  if (blob.type && !formatos.includes(blob.type.toLowerCase())) {
    throw new Error('Elige una imagen JPG, PNG o WebP. Si tu cámara usa otro formato, exporta una copia.');
  }
}

async function decodificar(blob) {
  if (typeof createImageBitmap === 'function') {
    try {
      return await createImageBitmap(blob, { imageOrientation: 'from-image' });
    } catch {
      // Algunos navegadores solo aceptan la orientación EXIF mediante HTMLImageElement.
    }
  }
  const url = URL.createObjectURL(blob);
  const imagen = new Image();
  try {
    imagen.src = url;
    await imagen.decode();
    return imagen;
  } catch {
    throw new Error('El navegador no pudo abrir la imagen. Prueba con otra fotografía JPG, PNG o WebP.');
  } finally {
    URL.revokeObjectURL(url);
  }
}

function presentarFoto(imagen, nombre) {
  const ancho = imagen.naturalWidth || imagen.width;
  const alto = imagen.naturalHeight || imagen.height;
  if (ancho < 64 || alto < 64) throw new Error('La fotografía necesita al menos 64 píxeles por lado.');
  if (ancho * alto > 24_000_000 || Math.max(ancho, alto) > 8192) {
    throw new Error('La fotografía supera el límite de 24 megapíxeles o de 8192 píxeles por lado. Selecciona una copia de menor resolución.');
  }
  if (!contexto) throw new Error('Este navegador no pudo abrir el lienzo de análisis. Abre la aplicación en Chrome.');
  foto.width = ancho;
  foto.height = alto;
  // Se conservan las dimensiones orientadas del original para medir sobre sus píxeles.
  contexto.fillStyle = '#fff';
  contexto.fillRect(0, 0, ancho, alto);
  contexto.drawImage(imagen, 0, 0);
  zona.classList.add('con-foto');
  porId('portada-carga').hidden = true;
  porId('visor').hidden = false;
  porId('quitar').hidden = false;
  porId('nombre-foto').textContent = nombre + ' · ' + ancho + ' × ' + alto + ' px';
  porId('etiqueta-elegir').textContent = 'Cambiar foto';
}

function dibujarContorno() {
  if (!resultadoActual || !mostrarContorno || contorno.hidden) return;
  const { mascara, anchoMascara, altoMascara } = resultadoActual;
  const tamano = foto.getBoundingClientRect();
  if (!tamano.width || !tamano.height) return;
  const escala = Math.min(window.devicePixelRatio || 1, 3);
  contorno.width = Math.max(1, Math.round(tamano.width * escala));
  contorno.height = Math.max(1, Math.round(tamano.height * escala));
  const lienzo = contorno.getContext('2d');
  if (!lienzo) return;
  const pasoX = tamano.width / anchoMascara;
  const pasoY = tamano.height / altoMascara;
  lienzo.setTransform(contorno.width / tamano.width, 0, 0, contorno.height / tamano.height, 0, 0);
  lienzo.lineJoin = lienzo.lineCap = 'round';
  lienzo.beginPath();
  function borde(x, y, finX, finY) {
    lienzo.moveTo(x * pasoX, y * pasoY);
    lienzo.lineTo(finX * pasoX, finY * pasoY);
  }
  // Cada segmento sigue el límite de una celda binaria en las coordenadas de la foto.
  for (let y = 0; y < altoMascara; y++) {
    for (let x = 0; x < anchoMascara; x++) {
      const i = y * anchoMascara + x;
      if (!mascara[i]) continue;
      if (y === 0 || !mascara[i - anchoMascara]) borde(x, y, x + 1, y);
      if (y === altoMascara - 1 || !mascara[i + anchoMascara]) borde(x, y + 1, x + 1, y + 1);
      if (x === 0 || !mascara[i - 1]) borde(x, y, x, y + 1);
      if (x === anchoMascara - 1 || !mascara[i + 1]) borde(x + 1, y, x + 1, y + 1);
    }
  }
  lienzo.strokeStyle = '#143b38';
  lienzo.lineWidth = 3.6;
  lienzo.stroke();
  lienzo.strokeStyle = '#8dffe3';
  lienzo.lineWidth = 1.75;
  lienzo.stroke();
}

function configurarContorno() {
  const { mascara, anchoMascara, altoMascara } = resultadoActual;
  const disponible = mascara?.length === anchoMascara * altoMascara && mascara.some(Boolean);
  porId('alternar-contorno').hidden = !disponible;
  contorno.hidden = !disponible || !mostrarContorno;
  porId('alternar-contorno').setAttribute('aria-pressed', String(mostrarContorno));
  porId('etiqueta-contorno').textContent = mostrarContorno ? 'Ocultar contorno' : 'Mostrar contorno';
  foto.setAttribute('aria-label', contorno.hidden ? 'Fotografía seleccionada, sin contorno visible' : 'Fotografía seleccionada con el contorno de la conjuntiva propuesto por el modelo');
  dibujarContorno();
}

function presentarHistograma(histograma) {
  const valores = Array.from(histograma || []);
  const total = valores.reduce((suma, n) => suma + n, 0);
  const valido = valores.length === 32 && valores.every(n => Number.isFinite(n) && n >= 0) && total > 0;
  porId('panel-histograma').hidden = !valido;
  const barras = porId('barras');
  barras.replaceChildren();
  if (!valido) return;
  const maximo = Math.max(...valores);
  const dominante = valores.indexOf(maximo);
  const primero = Math.max(0, valores.findIndex(n => n > 0) - 1);
  let ultimo = valores.length - 1;
  while (valores[ultimo] === 0) ultimo--;
  ultimo = Math.min(valores.length - 1, ultimo + 1);
  const borde = i => -128 + 8 * i;
  for (let i = primero; i <= ultimo; i++) {
    const barra = document.createElement('span');
    barra.className = 'barra';
    barra.style.height = valores[i] / maximo * 100 + '%';
    barra.style.backgroundColor = i < 16 ? '#648a70' : '#b96568';
    barra.title = 'a* de ' + borde(i) + ' a ' + borde(i + 1) + ' · ' + formatoEntero.format(valores[i]) + ' píxeles';
    barras.append(barra);
  }
  const maxPorcentaje = formatoPorcentaje.format(maximo / total);
  porId('eje-y-max').textContent = maxPorcentaje;
  porId('eje-x-min').textContent = 'a* ' + borde(primero);
  porId('eje-x-max').textContent = 'a* ' + borde(ultimo + 1);
  const resumen = 'El ' + maxPorcentaje + ' de los píxeles cae en el intervalo más frecuente, de a* ' + borde(dominante) + ' a ' + borde(dominante + 1) + '.';
  porId('resumen-histograma').textContent = resumen;
  porId('grafico').setAttribute('aria-label', 'Histograma de proporción de píxeles por intervalos de ocho unidades de a*. ' + resumen);
}

function presentarResultado(resultado) {
  resultadoActual = resultado;
  configurarContorno();
  const { medicion, motivos, probabilidad } = resultado;
  const problemas = [...new Set(motivos || [])];
  const estado = porId('calidad');
  estado.textContent = problemas.length ? 'Revisar la toma' : 'Apta para medir color';
  estado.classList.toggle('revisar', problemas.length > 0);
  const lista = porId('motivos');
  lista.replaceChildren(...problemas.map(motivo => {
    const li = document.createElement('li');
    li.textContent = motivo;
    return li;
  }));
  lista.hidden = !problemas.length;
  const respaldada = !problemas.length && Number.isFinite(probabilidad) && probabilidad >= 0 && probabilidad <= 1;
  const estimacion = respaldada ? 'Estimación experimental de anemia · ' + formatoProbabilidad.format(probabilidad) : 'Estimación no concluyente';
  porId('estimacion').textContent = estimacion;
  porId('razon-estimacion').textContent = resultado.motivoEstimacion || (respaldada ? 'Porcentaje referido a la población del estudio.' : 'La imagen y la calibración disponibles no permiten interpretar un porcentaje.');
  const validos = medicion?.validos || 0;
  porId('recuento').textContent = validos ? formatoEntero.format(validos) + ' píxeles válidos dentro del contorno.' : 'La región detectada carece de píxeles válidos para medir el color.';
  const [a, rojo, saturacion] = medicion?.features || [];
  porId('valor-a').textContent = validos && Number.isFinite(a) ? formatoNumero.format(a) : '—';
  porId('valor-rojo').textContent = validos && Number.isFinite(rojo) ? formatoPorcentaje.format(rojo) : '—';
  porId('valor-saturacion').textContent = validos && Number.isFinite(saturacion) ? formatoPorcentaje.format(saturacion) : '—';
  presentarHistograma(medicion?.histograma);
  porId('resultados').hidden = false;
  porId('color').hidden = false;
  porId('ver-resultado').hidden = false;
  porId('anuncio').textContent = 'Análisis terminado. ' + estado.textContent + '. ' + estimacion + '.';
}

async function cargar(origen) {
  const id = nuevaSeleccion();
  let imagen;
  try {
    progreso('Abriendo la fotografía…');
    let blob = origen;
    const esEjemplo = !origen;
    if (esEjemplo) {
      descargaEjemplo = new AbortController();
      const respuesta = await fetch(fotoEjemplo.src, { signal: descargaEjemplo.signal });
      if (!respuesta.ok) throw new Error('La fotografía de ejemplo no está disponible. Elige un archivo.');
      blob = await respuesta.blob();
    }
    if (id !== version) return;
    validarArchivo(blob);
    imagen = await decodificar(blob);
    if (id !== version) return;
    presentarFoto(imagen, esEjemplo ? 'Ejemplo del estudio' : origen.name || 'Fotografía');
    imagen.close?.();
    imagen = null;
    progreso('Localizando la conjuntiva y midiendo el color…');
    const pixeles = contexto.getImageData(0, 0, foto.width, foto.height);
    const resultado = await analizarImagen(pixeles);
    if (id === version) presentarResultado(resultado);
  } catch (error) {
    if (id !== version) return;
    const aviso = porId('error');
    aviso.textContent = error instanceof Error && error.message ? error.message : 'No se pudo leer la fotografía. Elige otro archivo.';
    aviso.hidden = false;
  } finally {
    imagen?.close?.();
    if (id === version) {
      descargaEjemplo = undefined;
      progreso();
    }
  }
}

porId('elegir').addEventListener('click', () => archivo.click());
porId('tomar').addEventListener('click', () => camara.click());
for (const entrada of [archivo, camara]) {
  entrada.addEventListener('change', () => {
    if (entrada.files?.length) cargar(entrada.files[0]);
  });
}
porId('quitar').addEventListener('click', () => {
  nuevaSeleccion();
  porId('anuncio').textContent = 'Fotografía retirada del análisis.';
  porId('elegir').focus();
});
porId('alternar-contorno').addEventListener('click', () => {
  mostrarContorno = !mostrarContorno;
  configurarContorno();
});
if (typeof ResizeObserver === 'function') new ResizeObserver(dibujarContorno).observe(foto);
else window.addEventListener('resize', dibujarContorno);

function arrastraArchivo(evento) {
  return Array.from(evento.dataTransfer?.types || []).includes('Files');
}
zona.addEventListener('dragenter', evento => {
  if (!arrastraArchivo(evento)) return;
  evento.preventDefault();
  entradasArrastradas++;
  zona.classList.add('arrastrando');
});
zona.addEventListener('dragleave', () => {
  entradasArrastradas = Math.max(0, entradasArrastradas - 1);
  if (!entradasArrastradas) zona.classList.remove('arrastrando');
});
zona.addEventListener('dragover', evento => {
  if (!arrastraArchivo(evento)) return;
  evento.preventDefault();
  evento.dataTransfer.dropEffect = 'copy';
});
zona.addEventListener('drop', evento => {
  if (!arrastraArchivo(evento)) return;
  evento.preventDefault();
  entradasArrastradas = 0;
  zona.classList.remove('arrastrando');
  const ficheros = evento.dataTransfer.files;
  if (ficheros.length) cargar(ficheros[0]);
});
fotoEjemplo.addEventListener('load', () => { porId('figura-ejemplo').hidden = false; });
fotoEjemplo.src = new URL('./ejemplo.jpg', import.meta.url).href;
porId('usar-ejemplo').addEventListener('click', () => {
  cargar();
  document.querySelector('.panel-foto').scrollIntoView({ block: 'start' });
});

function actualizarNavegacion() {
  const hash = location.hash === '#resultados' ? '#analisis' : location.hash || '#analisis';
  if (hash === '#metodo') porId('metodo').open = true;
  for (const enlace of document.querySelectorAll('nav a')) {
    if (enlace.hash === hash) enlace.setAttribute('aria-current', 'location');
    else enlace.removeAttribute('aria-current');
  }
}
document.querySelector('nav a[href="#metodo"]').addEventListener('click', () => { porId('metodo').open = true; });
window.addEventListener('hashchange', actualizarNavegacion);
actualizarNavegacion();
