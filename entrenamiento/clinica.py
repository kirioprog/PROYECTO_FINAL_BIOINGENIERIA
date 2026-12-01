"""Referencia del protocolo y partición independiente de fotos y hemogramas."""

import hashlib
import math
from collections import defaultdict
from numbers import Real
from statistics import NormalDist


def _finito(valor):
    return isinstance(valor, Real) and not isinstance(valor, bool) and math.isfinite(valor)


def etiqueta_oms(hb, sexo, edad, embarazo, altitud):
    """Hb en g/dL, edad en años, altitud de residencia en m. None indica exclusión.

    Se aplican a la población del proyecto (18–65) las tablas 2 y 4 de la
    guía OMS de 2024. No se extrapola la tabla por encima de su último tramo.
    """
    if not _finito(edad) or not 18 <= edad <= 65 or not _finito(hb) or hb <= 0:
        return None
    if sexo not in ("M", "F") or embarazo is True or (sexo == "F" and embarazo is not False):
        return None
    if not _finito(altitud) or altitud >= 5000:
        return None
    ajustes_gl = (0, 4, 8, 11, 14, 18, 21, 25, 29, 33)
    indice = max(0, int(altitud // 500))
    corte_gl = 130 if sexo == "M" else 120
    return int(hb < (corte_gl + ajustes_gl[indice]) / 10)


def _cupos(tamanos, total):
    """Reparte una cuota global por centro con el método del resto mayor."""
    n = sum(tamanos.values())
    if not n:
        return dict.fromkeys(tamanos, 0)
    cupos = {s: k * total // n for s, k in tamanos.items()}
    orden = sorted(tamanos, key=lambda s: (-(tamanos[s] * total % n), s))
    for centro in orden[:total - sum(cupos.values())]:
        cupos[centro] += 1
    return cupos


def particion(ids):
    """Asigna IDs únicos por centro, de forma estable y ajena a cualquier etiqueta."""
    centros = defaultdict(list)
    for identidad in set(ids):
        centros[identidad.split("-", 1)[0]].append(identidad)
    tamanos = {s: len(grupo) for s, grupo in centros.items()}
    objetivo = round(sum(tamanos.values()) / 5)
    prueba = _cupos(tamanos, objetivo)
    calibracion = _cupos({s: n - prueba[s] for s, n in tamanos.items()}, objetivo)
    asignacion = {}
    for centro, grupo in sorted(centros.items()):
        orden = sorted(grupo, key=lambda x: hashlib.sha256(f"anemia-v1|{x}".encode()).digest())
        p = prueba[centro]
        c = p + calibracion[centro]
        asignacion.update(dict.fromkeys(orden[:p], "prueba"))
        asignacion.update(dict.fromkeys(orden[p:c], "calibracion"))
        asignacion.update(dict.fromkeys(orden[c:], "entrenamiento"))
    return asignacion


def wilson(positivos, n):
    """IC binomial de Wilson bilateral del 95 %. Sin denominador, devuelve None."""
    if not 0 <= positivos <= n:
        raise ValueError("Los positivos deben estar entre cero y el total.")
    if n == 0:
        return None, None
    z = NormalDist().inv_cdf(0.975)
    p = positivos / n
    divisor = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / divisor
    radio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / divisor
    return (0.0 if positivos == 0 else centro - radio,
            1.0 if positivos == n else centro + radio)
