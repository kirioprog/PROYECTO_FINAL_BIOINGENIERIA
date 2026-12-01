// CIELAB D65 a partir de sRGB, con linealización de cada canal de ocho bits.
const lineal = Array.from({ length: 256 }, (_, valor) => {
  const c = valor / 255;
  return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
});
const fLab = t => t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116;

function filtroBilineal(origen, destino) {
  const escala = origen / destino;
  const radio = Math.max(1, escala);
  return Array.from({ length: destino }, (_, j) => {
    const centro = (j + .5) * escala;
    const inicio = Math.max(0, Math.floor(centro - radio + .5));
    const fin = Math.min(origen, Math.floor(centro + radio + .5));
    const pesos = [];
    let suma = 0;
    for (let i = inicio; i < fin; i++) {
      const peso = Math.max(0, 1 - Math.abs((i + .5 - centro) / radio));
      pesos.push(peso);
      suma += peso;
    }
    return { inicio, pesos: pesos.map(p => p / suma) };
  });
}

// Filtro triangular separable, con antialias y redondeo a 8 bits entre ejes
// como el resize BILINEAR usado en el entrenamiento con Pillow.
export function prepararEntrada({ data, width, height }, lado = 192) {
  const horizontal = filtroBilineal(width, lado);
  const vertical = filtroBilineal(height, lado);
  const filas = new Uint8Array(height * lado * 3);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < lado; x++) {
      const { inicio, pesos } = horizontal[x];
      let p = 4 * (y * width + inicio);
      let r = 0, g = 0, b = 0;
      for (let k = 0; k < pesos.length; k++, p += 4) {
        const t = pesos[k];
        r += data[p] * t;
        g += data[p + 1] * t;
        b += data[p + 2] * t;
      }
      const i = (y * lado + x) * 3;
      filas[i] = Math.round(r);
      filas[i + 1] = Math.round(g);
      filas[i + 2] = Math.round(b);
    }
  }
  const plano = lado * lado;
  const tensor = new Float32Array(3 * plano);
  for (let y = 0; y < lado; y++) {
    const { inicio, pesos } = vertical[y];
    for (let x = 0; x < lado; x++) {
      let r = 0, g = 0, b = 0;
      let p = (inicio * lado + x) * 3;
      for (let k = 0; k < pesos.length; k++, p += 3 * lado) {
        const t = pesos[k];
        r += filas[p] * t;
        g += filas[p + 1] * t;
        b += filas[p + 2] * t;
      }
      const i = y * lado + x;
      tensor[i] = Math.round(r) / 255;
      tensor[plano + i] = Math.round(g) / 255;
      tensor[2 * plano + i] = Math.round(b) / 255;
    }
  }
  return tensor;
}

// El estudio anota una región palpebral en un ojo. Retenemos la mayor
// componente de ocho vecinos con probabilidad de tejido >= 0,5.
export function seleccionarRegion(probabilidades, ancho, alto) {
  const n = ancho * alto;
  const etiquetas = new Int32Array(n);
  const cola = new Int32Array(n);
  let etiqueta = 0, elegida = 0, mayor = 0, confianza = 0;
  for (let i = 0; i < n; i++) {
    if (etiquetas[i] || !(probabilidades[i] >= .5)) continue;
    etiqueta++;
    etiquetas[i] = etiqueta;
    cola[0] = i;
    let fin = 1, suma = 0;
    for (let inicio = 0; inicio < fin; inicio++) {
      const k = cola[inicio], x = k % ancho, y = Math.floor(k / ancho);
      suma += probabilidades[k];
      for (let v = Math.max(0, y - 1); v <= Math.min(alto - 1, y + 1); v++) {
        for (let u = Math.max(0, x - 1); u <= Math.min(ancho - 1, x + 1); u++) {
          const otro = v * ancho + u;
          if (!etiquetas[otro] && probabilidades[otro] >= .5) {
            etiquetas[otro] = etiqueta;
            cola[fin++] = otro;
          }
        }
      }
    }
    if (fin > mayor) {
      mayor = fin;
      elegida = etiqueta;
      confianza = suma / fin;
    }
  }
  const mascara = new Uint8Array(n);
  if (mayor) for (let i = 0; i < n; i++) mascara[i] = Number(etiquetas[i] === elegida);
  return { mascara, confianza };
}

function tramosPorFila(mascara, anchoMascara, altoMascara, ancho) {
  const borde = x => Math.max(0, Math.min(ancho, Math.ceil(x * ancho / anchoMascara - .5)));
  return Array.from({ length: altoMascara }, (_, y) => {
    const tramos = [];
    let x = 0;
    while (x < anchoMascara) {
      if (!mascara[y * anchoMascara + x]) { x++; continue; }
      const inicio = x++;
      while (x < anchoMascara && mascara[y * anchoMascara + x]) x++;
      tramos.push([borde(inicio), borde(x)]);
    }
    return tramos;
  });
}

function luminancia(datos, i) {
  return .2126 * datos[i] + .7152 * datos[i + 1] + .0722 * datos[i + 2];
}

export function medir(datos, ancho, alto, mascara, anchoMascara = ancho, altoMascara = alto) {
  if (datos.length !== ancho * alto * 4 || mascara.length !== anchoMascara * altoMascara) {
    throw new Error('Las dimensiones de la foto y de la máscara son incompatibles.');
  }
  const filas = tramosPorFila(mascara, anchoMascara, altoMascara, ancho);
  const histograma = Array(32).fill(0);
  const paso = Math.max(1, Math.round(Math.max(ancho, alto) / 720));
  let total = 0, validos = 0, reflejos = 0, oscuros = 0;
  let sumaA = 0, sumaRojo = 0, sumaSat = 0;
  let bordes = 0, sumaLap = 0, sumaLap2 = 0;
  for (let y = 0; y < alto; y++) {
    const fila = Math.floor((y + .5) * altoMascara / alto);
    for (const [inicio, fin] of filas[fila]) {
      for (let x = inicio; x < fin; x++) {
        const i = 4 * (y * ancho + x);
        total++;
        if (datos[i + 3] < 128) continue;
        const r = datos[i], g = datos[i + 1], b = datos[i + 2];
        const min = Math.min(r, g, b), max = Math.max(r, g, b);
        if (min >= 238 && max - min <= 18) { reflejos++; continue; }
        if (max <= 20) { oscuros++; continue; }
        const R = lineal[r], G = lineal[g], B = lineal[b];
        const X = (.4124564 * R + .3575761 * G + .1804375 * B) / .95047;
        const Y = .2126729 * R + .7151522 * G + .072175 * B;
        const a = 500 * (fLab(X) - fLab(Y));
        sumaA += a;
        sumaRojo += r / (r + g + b);
        sumaSat += (max - min) / max;
        histograma[Math.max(0, Math.min(31, Math.floor((a + 128) / 8)))]++;
        validos++;
        if (y % paso === 0 && x % paso === 0 && x >= paso && x + paso < ancho &&
            y >= paso && y + paso < alto) {
          const dx = paso * 4, dy = ancho * dx;
          const lap = luminancia(datos, i - dx) + luminancia(datos, i + dx)
            + luminancia(datos, i - dy) + luminancia(datos, i + dy) - 4 * luminancia(datos, i);
          bordes++;
          sumaLap += lap;
          sumaLap2 += lap * lap;
        }
      }
    }
  }
  return {
    features: validos ? [sumaA / validos, sumaRojo / validos, sumaSat / validos] : [null, null, null],
    histograma, validos, total, cobertura: total / (ancho * alto),
    reflejos: total ? reflejos / total : 0, oscuros: total ? oscuros / total : 0,
    nitidez: bordes ? Math.sqrt(Math.max(0, sumaLap2 / bordes - (sumaLap / bordes) ** 2)) : 0,
  };
}

// Umbrales técnicos de la demo, independientes de las etiquetas de hemoglobina.
// La palidez y la saturación baja nunca se usan como criterio de rechazo.
export function calidad(r, confianza) {
  if (!r.total || r.cobertura < .003 || r.cobertura > .60 || !(confianza >= .60)) {
    return ['No se delimitó suficiente conjuntiva con confianza. Encuadra de cerca un solo párpado inferior.'];
  }
  const motivos = [];
  if (r.reflejos > .30) motivos.push('Hay demasiado reflejo. Evita el flash y cambia el ángulo de la luz.');
  if (r.oscuros > .30) motivos.push('La imagen está subexpuesta. Busca una luz más uniforme.');
  if (r.validos < 64 || r.validos < .45 * r.total) motivos.push('Hay muy pocos píxeles útiles dentro del contorno.');
  if (r.nitidez < 2.5) motivos.push('El tejido aparece plano o borroso. Ajusta el enfoque y mantén el teléfono quieto.');
  return motivos;
}

export function estimar(features, modelo) {
  const tresFinitos = v => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
  if (modelo?.habilitado !== true || !tresFinitos(features) || !tresFinitos(modelo.pesos)
      || !tresFinitos(modelo.media) || !tresFinitos(modelo.escala) || modelo.escala.some(x => x <= 0)
      || ![modelo.intercepto, modelo.pendiente, modelo.sesgo].every(Number.isFinite)
      || !Array.isArray(modelo.franjas)) return null;
  let score = modelo.intercepto;
  for (let i = 0; i < 3; i++) score += modelo.pesos[i] * (features[i] - modelo.media[i]) / modelo.escala[i];
  const p = 1 / (1 + Math.exp(-(modelo.pendiente * score + modelo.sesgo)));
  const banda = modelo.franjas.find(b => p >= b.desde && (p < b.hasta || (p === 1 && b.hasta === 1)));
  return banda?.respaldada === true ? p : null;
}
