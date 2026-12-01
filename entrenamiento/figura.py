"""Compara contornos de prueba con la misma máscara que calcula la demo."""

from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright

from .datos_imagen import LADO, RAIZ, ZIP, abrir_original
from .medir import abrir_navegador, servidor_estudio


def encuadre(foto, union):
    """Recorta ambas versiones al mismo marco de la foto, alrededor de las dos máscaras."""
    x0, y0, x1, y1 = union.getbbox()
    ancho, alto = foto.size
    centro_x, centro_y = (x0 + x1) / 2, (y0 + y1) / 2
    aspecto = 436 / 230
    w = min(ancho, alto * aspecto, max(1.28 * (x1 - x0), 1.65 * (y1 - y0) * aspecto))
    h = w / aspecto
    x = min(max(0, centro_x - w / 2), ancho - w)
    y = min(max(0, centro_y - h / 2), alto - h)
    return tuple(round(k) for k in (x, y, x + w, y + h))


def vista(foto, mascara, caja, color):
    imagen = foto.crop(caja).resize((436, 230), Image.Resampling.LANCZOS)
    zona = mascara.crop(caja).resize(imagen.size, Image.Resampling.NEAREST)
    borde = ImageChops.subtract(zona.filter(ImageFilter.MaxFilter(3)), zona.filter(ImageFilter.MinFilter(3)))
    imagen.paste("#153531", mask=borde.filter(ImageFilter.MaxFilter(3)))
    imagen.paste(color, mask=borde)
    return imagen


def guardar_figura(fichas, reservas):
    medibles = sorted((m for m in reservas if m["dice"] is not None), key=lambda m: (m["dice"], m["id"]))
    if not medibles:
        return ""
    mediana = np.median([m["dice"] for m in medibles])
    ejemplos = [("Caso cercano a la mediana", min(medibles, key=lambda m: abs(m["dice"] - mediana))),
                ("Menor solapamiento", medibles[0])]
    por_id = {c["id"]: c for c in fichas}
    figura = Image.new("RGB", (924, 626), "#f7f8f4")
    texto = ImageDraw.Draw(figura)
    letra = ImageFont.load_default(size=20)
    texto.text((18, 13), "Referencia experta", font=letra, fill="#283c37")
    texto.text((470, 13), "Contorno de la web", font=letra, fill="#283c37")
    with servidor_estudio(fichas) as base, sync_playwright() as p, abrir_navegador(p) as navegador, ZipFile(ZIP) as z:
        pagina = navegador.new_page()
        pagina.goto(base)
        for i, (descripcion, m) in enumerate(ejemplos):
            id_caso = m["id"]
            c = por_id[id_caso]
            pred = pagina.evaluate("async id => (await import('./evaluacion.mjs')).mascaraParaFigura(id)", id_caso)
            region = np.asarray(pred, dtype=np.uint8).reshape(LADO, LADO)
            with Image.open(RAIZ / c["mascara"]) as im:
                experta = im.convert("L")
            referencia = np.asarray(experta) > 0
            dice = 2 * (region * referencia).sum() / (region.sum() + referencia.sum())
            if not np.isclose(dice, m["dice"], atol=0.0001):
                raise ValueError(f"El modelo actual y las mediciones guardadas difieren en {id_caso}.")
            foto = abrir_original(z, c["original"])
            foto.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            experta = experta.resize(foto.size, Image.Resampling.NEAREST)
            predicha = Image.fromarray(region * 255).resize(foto.size, Image.Resampling.NEAREST)
            caja = encuadre(foto, ImageChops.lighter(experta, predicha))
            y = 52 + 286 * i
            etiqueta = f"{descripcion}   ·   {id_caso}   ·   Dice {dice:.3f}".replace(".", ",")
            texto.text((18, y), etiqueta, font=letra, fill="#283c37")
            figura.paste(vista(foto, experta, caja, "#ffdd78"), (18, y + 32))
            figura.paste(vista(foto, predicha, caja, "#88ffe1"), (470, y + 32))
    figura.save(RAIZ / "datos" / "contornos_prueba.jpg", quality=92, optimize=True)
    return (
        "![Contornos expertos y predichos en dos participantes de prueba](datos/contornos_prueba.jpg)\n\n"
        "Cada fila muestra un recorte de una foto reservada de *Eyes-defy-anemia*, de Dimauro, Maglietta, Bai "
        "y Kasiviswanathan. El amarillo marca la referencia experta y el verde marca el contorno dibujado por la web. "
        "La segunda fila muestra el mayor desacuerdo observado. "
        "[Colección original](https://doi.org/10.21227/T5S2-4J73) · "
        "[Licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)"
    )
