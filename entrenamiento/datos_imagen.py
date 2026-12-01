"""Prepara los originales orientados y verifica las anotaciones palpebrales del ZIP."""

import argparse
import io
import json
import struct
import zlib
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageOps


RAIZ = Path(__file__).resolve().parents[1]
ZIP = RAIZ / "datos" / "eyes-defy-anemia.zip"
MANIFIESTO = RAIZ / "datos" / "segmentacion.json"
CACHE = RAIZ / "datos" / "cache_segmentacion"
LADO = 192


def abrir_original(archivo, nombre):
    with Image.open(io.BytesIO(archivo.read(nombre))) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def leer_png(contenido):
    """Omite sólo un perfil ICC con CRC inválido. Verifica IHDR, IDAT y demás chunks."""
    firma = b"\x89PNG\r\n\x1a\n"
    if not contenido.startswith(firma):
        raise ValueError("Firma PNG inválida")
    limpio = bytearray(firma)
    posicion = len(firma)
    perfil_omitido = False
    while posicion < len(contenido):
        if posicion + 12 > len(contenido):
            raise ValueError("PNG truncado")
        longitud, tipo = struct.unpack_from(">I4s", contenido, posicion)
        final = posicion + 12 + longitud
        if final > len(contenido):
            raise ValueError("Bloque PNG truncado")
        crc = struct.unpack_from(">I", contenido, final - 4)[0]
        if zlib.crc32(contenido[posicion + 4 : final - 4]) != crc:
            if tipo != b"iCCP":
                raise ValueError(f"CRC inválido en bloque PNG {tipo!r}")
            perfil_omitido = True
        else:
            limpio.extend(contenido[posicion:final])
        posicion = final
    with Image.open(io.BytesIO(limpio)) as im:
        im.load()
        return im.copy(), perfil_omitido


def extraer_anotacion(imagen):
    if imagen.mode == "RGBA":
        alfa = imagen.getchannel("A")
        if alfa.getextrema()[0] < 128:
            return alfa.point(lambda valor: 255 if valor >= 128 else 0)
        imagen = imagen.convert("RGB")
    # Algunos recortes exportados en RGB sustituyen la transparencia por un
    # color de fondo uniforme. Se reconoce por las esquinas y su frecuencia.
    if imagen.mode != "RGB":
        raise ValueError("Modo de anotación desconocido")
    rgb = np.asarray(imagen)
    fondo = rgb[0, 0]
    esquinas = rgb[[0, 0, -1, -1], [0, -1, 0, -1]]
    mascara = (rgb != fondo).any(axis=2)
    if not np.all(esquinas == fondo) or np.mean(~mascara) < 0.45:
        raise ValueError("Fondo RGB de la anotación ambiguo")
    return Image.fromarray(mascara.astype(np.uint8) * 255)


def comprobar_alineacion(original, anotacion, mascara):
    """Comprueba texturas y colores de la referencia antes de usar su silueta."""
    if abs((original.width / original.height) / (anotacion.width / anotacion.height) - 1) > 0.01:
        raise ValueError("Relación de aspecto incompatible")
    escala = min(1, 800 / anotacion.width)
    tam = (round(anotacion.width * escala), round(anotacion.height * escala))
    recorte = np.asarray(anotacion.convert("RGB").resize(tam, Image.Resampling.BILINEAR))
    region = np.asarray(mascara.resize(tam, Image.Resampling.NEAREST)) > 0
    if not 0.002 < region.mean() < 0.55:
        raise ValueError("Superficie anotada fuera de rango")
    # La diferencia fotométrica se comprueba dentro del recorte experto, no
    # contra un prototipo de color. También admite mucosa con poco rojo.
    valida = region.copy()
    valida[1:] &= region[:-1]
    valida[:-1] &= region[1:]
    valida[:, 1:] &= region[:, :-1]
    valida[:, :-1] &= region[:, 1:]
    referencia = recorte[valida].astype(np.float32)
    original_reducido = np.asarray(original.resize(tam, Image.Resampling.LANCZOS))
    foto = original_reducido[valida].astype(np.float32)
    mae = np.abs(foto - referencia).mean()
    gris_foto = foto.mean(axis=1)
    gris_ref = referencia.mean(axis=1)
    if gris_foto.std() == 0 or gris_ref.std() == 0:
        raise ValueError("Textura insuficiente para verificar alineación")
    correlacion = np.corrcoef(gris_foto, gris_ref)[0, 1]
    correspondencia = mae <= 10 and correlacion >= 0.80
    if not correspondencia and correlacion >= 0.98:
        # Un recorte puede haber sido exportado con otro balance de color.
        # Exigimos que la textura de CADA canal coincida, incluso después
        # de retirar diferencias de brillo/ganancia. La máscara sólo aporta
        # geometría: esos colores jamás pasan al entrenamiento clínico.
        cor_canales = [np.corrcoef(foto[:, k], referencia[:, k])[0, 1] for k in range(3)]
        correspondencia = np.min(cor_canales) >= 0.98
    if not correspondencia:
        raise ValueError(f"Sin correspondencia fotométrica (MAE {mae:.2f}, r {correlacion:.3f})")
    return {"mae_rgb": round(float(mae), 3), "correlacion_luminancia": round(float(correlacion), 5)}


def preparar(ruta_zip=ZIP):
    CACHE.mkdir(parents=True, exist_ok=True)
    casos = []
    with ZipFile(ruta_zip) as archivo:
        carpetas = defaultdict(list)
        for nombre in archivo.namelist():
            ruta = PurePosixPath(nombre)
            if ruta.parent.name.isdecimal():
                carpetas[ruta.parent].append(nombre)
        for carpeta in sorted(carpetas, key=lambda p: (p.parent.name, int(p.name))):
            miembros = carpetas[carpeta]
            originales = [p for p in miembros if p.lower().endswith(".jpg")]
            if len(originales) != 1:
                raise ValueError(f"Se esperaba un original en {carpeta}")
            nombre = originales[0]
            identidad = f"{carpeta.parent.name}-{int(carpeta.name)}"
            caso = {"id": identidad, "original": nombre, "mascara": None}
            casos.append(caso)
            try:
                foto = abrir_original(archivo, nombre)
                caso["dimensiones"] = list(foto.size)
                miniatura = CACHE / f"{identidad}-rgb.png"
                foto.resize((LADO, LADO), Image.Resampling.BILINEAR).save(miniatura)
                caso["miniatura"] = miniatura.relative_to(RAIZ).as_posix()
                candidatos = [
                    p for p in miembros if "fornic" not in p.lower()
                    and p.lower().endswith(("_palpebral.png", "_papebral.png", "_palplebral.png"))
                ]
                if len(candidatos) != 1:
                    raise ValueError("Falta una única anotación palpebral")
                caso["anotacion"] = candidatos[0]
                anotacion, caso["perfil_icc_omitido"] = leer_png(archivo.read(candidatos[0]))
                mascara = extraer_anotacion(anotacion)
                caso.update(comprobar_alineacion(foto, anotacion, mascara))
                salida = CACHE / f"{identidad}-mascara.png"
                mascara.resize((LADO, LADO), Image.Resampling.NEAREST).save(salida)
                caso["mascara"] = salida.relative_to(RAIZ).as_posix()
            except (OSError, ValueError) as error:
                caso["exclusion"] = str(error)
    manifiesto = {"lado": LADO, "casos": casos}
    temporal = MANIFIESTO.with_suffix(".tmp")
    temporal.write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")
    temporal.replace(MANIFIESTO)
    return manifiesto


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=ZIP)
    opciones = parser.parse_args()
    casos = preparar(opciones.zip)["casos"]
    print(f"{sum(c['mascara'] is not None for c in casos)}/{len(casos)} pares verificados")
    print(Counter(c.get("exclusion", "verificada").split(" (")[0] for c in casos))
