"""Evalúa la ruta de la demo con una fila por persona y dos referencias explícitas."""

import argparse
import json
import math
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import numpy as np
from openpyxl import load_workbook
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

from .clinica import etiqueta_oms, particion, wilson


RAIZ = Path(__file__).resolve().parents[1]
GRUPOS = ("entrenamiento", "calibracion", "prueba")
CORTES = (0, .2, .4, .6, .8, 1)
MINIMO_FRANJA = 15
ANCHO_MAXIMO_IC = .40
DIFERENCIA_MAXIMA = .10
FALTAN_DATOS = ("El conjunto de estudio carece de información suficiente para calibrar "
                "el porcentaje de anemia con los criterios del proyecto.")
REFERENCIA_AUXILIAR = ("Hb medida por debajo de 12 g/dL en mujeres o 13 g/dL en hombres "
                        "de 18 a 65 años, sin ajustar por altitud ni verificar embarazo. "
                        "Este indicador de laboratorio solo se usa en el informe.")


def numero_excel(valor):
    if valor is None or (isinstance(valor, str) and valor.strip() in ("", "_")):
        return None
    numero = float(str(valor).strip().replace(",", "."))
    if not math.isfinite(numero):
        raise ValueError(f"Número inválido en la hoja clínica: {valor!r}")
    return numero


def leer_casos(ruta_zip):
    casos = []
    with ZipFile(ruta_zip) as archivo:
        for centro in ("India", "Italy"):
            nombre = f"dataset anemia/{centro}/{centro}.xlsx"
            libro = load_workbook(BytesIO(archivo.read(nombre)), read_only=True, data_only=True)
            try:
                filas = iter(libro.active.values)
                cabecera = list(next(filas))
                columnas = [cabecera.index(c) for c in ("Number", "Hgb", "Gender", "Age")]
                for fila in filas:
                    numero, hb, sexo, edad = (fila[i] for i in columnas)
                    if numero is None:
                        continue
                    identificador = numero_excel(numero)
                    if identificador is None or not identificador.is_integer():
                        raise ValueError(f"Número de participante no entero en {nombre}: {numero!r}")
                    casos.append({
                        "id": f"{centro}-{int(identificador)}", "centro": centro,
                        "hb": numero_excel(hb), "sexo": str(sexo).strip().upper(),
                        "edad": numero_excel(edad), "altitud": None, "embarazo": None,
                    })
            finally:
                libro.close()
    return casos


def comparar_hb(ficha):
    hb, sexo, edad = (ficha[x] for x in ("hb", "sexo", "edad"))
    if hb is None or hb <= 0 or edad is None or not 18 <= edad <= 65 or sexo not in ("F", "M"):
        return None
    return int(hb < (12 if sexo == "F" else 13))


def unir_mediciones(fichas, mediciones):
    por_id = {m["id"]: m for m in mediciones}
    ids = {f["id"] for f in fichas}
    if len(ids) != len(fichas) or len(por_id) != len(mediciones):
        raise ValueError("La evaluación requiere una sola fila por participante.")
    if por_id.keys() != ids:
        raise ValueError(f"Mediciones y hemogramas no coinciden: "
                         f"{len(ids - por_id.keys())} mediciones ausentes, "
                         f"{len(por_id.keys() - ids)} identificadores desconocidos.")
    grupos = particion(ids)
    casos = []
    for ficha in fichas:
        identidad = ficha["id"]
        m = por_id[identidad]
        motivos, features = m["motivos"], m.get("features")
        if not isinstance(motivos, list) or any(not isinstance(x, str) or not x for x in motivos):
            raise ValueError(f"Motivos de calidad inválidos en {identidad}.")
        if not motivos and (not isinstance(features, list) or len(features) != 3
                            or any(type(x) not in (int, float) or not math.isfinite(x) for x in features)):
            raise ValueError(f"Faltan medidas válidas de color en la foto aceptada {identidad}.")
        if m.get("grupo", grupos[identidad]) != grupos[identidad]:
            raise ValueError(f"La partición de {identidad} ha cambiado.")
        casos.append(dict(ficha, grupo=grupos[identidad], features=features, motivos=motivos,
                          primaria=etiqueta_oms(ficha["hb"], ficha["sexo"], ficha["edad"],
                                                ficha["embarazo"], ficha["altitud"]),
                          exploratoria=comparar_hb(ficha)))
    return casos


def frecuencias(positivos, n):
    return {"n": n, "positivos": positivos, "frecuencia": positivos / n if n else None,
            "ic95_wilson": list(wilson(positivos, n))}


def estadisticas_franjas(y, p):
    franjas = []
    for desde, hasta in zip(CORTES[:-1], CORTES[1:]):
        mascara = (p >= desde) & ((p < hasta) if hasta < 1 else (p <= hasta))
        n = int(mascara.sum())
        franjas.append({"desde": desde, "hasta": hasta, **frecuencias(int(y[mascara].sum()), n),
                        "prediccion_media": float(p[mascara].mean()) if n else None})
    return franjas


def brier(y, p):
    return float(np.mean((p - y) ** 2)) if len(y) else None


def ajustar(entrenamiento, calibracion, etiqueta):
    """Esta interfaz solo acepta las dos particiones que pueden influir en el modelo."""
    x = np.array([f["features"] for f in entrenamiento])
    y = np.array([f[etiqueta] for f in entrenamiento], dtype=int)
    yc = np.array([f[etiqueta] for f in calibracion], dtype=int)
    basal = float(y.mean()) if y.size else None
    resumen = {"n": len(yc), "brier_cruzado": None, "brier_constante": None, "franjas": []}
    if len(set(y)) < 2:
        motivo = FALTAN_DATOS if not len(y) else "El entrenamiento carece de ambas clases."
        return {"habilitado": False, "motivo": motivo, "franjas": []}, resumen, basal
    if min(np.bincount(yc, minlength=2)) < 2:
        motivo = "Se necesitan al menos dos participantes de cada clase en calibración."
        return {"habilitado": False, "motivo": motivo, "franjas": []}, resumen, basal

    escalador = StandardScaler().fit(x)
    base = LogisticRegression(C=1.0, max_iter=1000).fit(escalador.transform(x), y)
    xc = escalador.transform([f["features"] for f in calibracion])
    logit = base.decision_function(xc).reshape(-1, 1)
    # Cada puntuación usada para auditar el respaldo se calcula sin su etiqueta.
    pliegues = min(5, int(np.bincount(yc).min()))
    validacion = StratifiedKFold(n_splits=pliegues, shuffle=True, random_state=512)
    p_cruzada = np.empty(len(yc))
    for ajuste, reserva in validacion.split(logit, yc):
        sigmoide = LogisticRegression(C=1.0, max_iter=1000).fit(logit[ajuste], yc[ajuste])
        p_cruzada[reserva] = sigmoide.predict_proba(logit[reserva])[:, 1]

    sigmoide = LogisticRegression(C=1.0, max_iter=1000).fit(logit, yc)
    pendiente = float(sigmoide.coef_[0, 0])
    error_modelo, error_basal = brier(yc, p_cruzada), brier(yc, basal)
    franjas = estadisticas_franjas(yc, p_cruzada)
    for franja in franjas:
        media = franja["prediccion_media"]
        lo, hi = franja["ic95_wilson"]
        franja["respaldada"] = (franja["n"] >= MINIMO_FRANJA and pendiente > 0
                                and error_modelo < error_basal and lo <= media <= hi
                                and hi - lo <= ANCHO_MAXIMO_IC
                                and abs(media - franja["frecuencia"]) <= DIFERENCIA_MAXIMA)
    respaldo = any(f["respaldada"] for f in franjas)
    parametros = {
        "media": escalador.mean_.tolist(), "escala": escalador.scale_.tolist(),
        "pesos": base.coef_[0].tolist(), "intercepto": float(base.intercept_[0]),
        "pendiente": pendiente, "sesgo": float(sigmoide.intercept_[0]),
        "habilitado": respaldo,
        "motivo": "" if respaldo else "Ninguna franja alcanzó el respaldo exigido en calibración.",
        "franjas": [{k: f[k] for k in ("desde", "hasta", "respaldada")} for f in franjas],
    }
    resumen.update(pliegues=pliegues, brier_cruzado=error_modelo,
                   brier_constante=error_basal, franjas=franjas)
    return parametros, resumen, basal


def puntuaciones(filas, modelo):
    if not filas or "pendiente" not in modelo:
        return {}
    x = np.array([f["features"] for f in filas])
    z = (x - modelo["media"]) / modelo["escala"]
    logit = z @ modelo["pesos"] + modelo["intercepto"]
    p = expit(modelo["pendiente"] * logit + modelo["sesgo"])
    return {f["id"]: float(v) for f, v in zip(filas, p)}


def franja_respaldada(p, modelo):
    return modelo["habilitado"] and any(
        f["respaldada"] and f["desde"] <= p and (p < f["hasta"] or f["hasta"] == 1)
        for f in modelo["franjas"]
    )


def comparar_predicciones(filas, etiqueta, probabilidades, basal):
    comparables = [f for f in filas if f["id"] in probabilidades and f[etiqueta] is not None]
    y = np.array([f[etiqueta] for f in comparables], dtype=int)
    p = np.array([probabilidades[f["id"]] for f in comparables], dtype=float)
    matriz = None
    if len(y):
        pred = p >= .5
        vp, vn = int(np.sum(pred & (y == 1))), int(np.sum(~pred & (y == 0)))
        fp, fn = int(np.sum(pred & (y == 0))), int(np.sum(~pred & (y == 1)))
        matriz = dict(vp=vp, fn=fn, fp=fp, vn=vn,
                      sensibilidad=frecuencias(vp, vp + fn), especificidad=frecuencias(vn, vn + fp))
    return {"n": len(y), "matriz": matriz, "brier": brier(y, p), "brier_constante": brier(y, basal),
            "auc_roc": float(roc_auc_score(y, p)) if len(set(y)) == 2 else None,
            "franjas": estadisticas_franjas(y, p)}


def evaluar_referencia(casos, etiqueta):
    seleccion = {}
    cuentas = {}
    for grupo in GRUPOS:
        conjunto = [f for f in casos if f["grupo"] == grupo]
        con_etiqueta = [f for f in conjunto if f[etiqueta] is not None]
        seleccion[grupo] = [f for f in con_etiqueta if not f["motivos"]]
        cuentas[grupo] = {
            "total": len(conjunto), "con_referencia": len(con_etiqueta),
            "positivos": sum(f[etiqueta] for f in con_etiqueta),
            "aceptadas_con_referencia": len(seleccion[grupo]),
            "positivos_aceptados": sum(f[etiqueta] for f in seleccion[grupo]),
        }
    parametros, calibracion, basal = ajustar(seleccion["entrenamiento"],
                                             seleccion["calibracion"], etiqueta)
    prueba = [f for f in casos if f["grupo"] == "prueba"]
    aceptadas = [f for f in prueba if not f["motivos"]]
    p = puntuaciones(aceptadas, parametros)
    evaluacion = {
        **cuentas["prueba"], "rechazadas_calidad": len(prueba) - len(aceptadas),
        "rechazadas_con_referencia": cuentas["prueba"]["con_referencia"] - len(seleccion["prueba"]),
        "positivos_rechazados_calidad": sum(f[etiqueta] == 1 for f in prueba if f["motivos"]),
        "sobre_fotos_aceptadas": comparar_predicciones(prueba, etiqueta, p, basal),
    }
    resumen = {"participantes": cuentas, "prevalencia_entrenamiento_aceptadas": basal,
               "calibracion": calibracion, "prueba": evaluacion}
    if etiqueta == "primaria":
        emitidas = {k: v for k, v in p.items() if franja_respaldada(v, parametros)}
        evaluacion["emitidas_web"] = len(emitidas)
        evaluacion["sin_estimacion_web"] = len(prueba) - len(emitidas)
        evaluacion["sobre_emitidas_con_referencia"] = comparar_predicciones(prueba, etiqueta, emitidas, basal)
    else:
        # El modelo auxiliar nunca se serializa en app/modelos.
        resumen["referencia"] = REFERENCIA_AUXILIAR
        resumen["parametros_modelo"] = {k: v for k, v in parametros.items()
                                        if k not in ("habilitado", "motivo", "franjas")}
    return resumen, parametros


def motivo_sin_contexto(casos):
    mujeres = [f for f in casos if f["sexo"] == "F"]
    if (mujeres and all(f["altitud"] is None for f in casos)
            and all(f["embarazo"] is None for f in mujeres)):
        return ("El estudio no registró la altitud de residencia ni el estado de embarazo. "
                "Con estos datos no se pudo calibrar un porcentaje de anemia.")
    return None


def evaluar_fotos(fichas, mediciones):
    casos = unir_mediciones(fichas, mediciones)
    primaria, modelo_web = evaluar_referencia(casos, "primaria")
    motivo = motivo_sin_contexto(casos)
    if motivo:
        modelo_web["motivo"] = motivo
    exploratoria, _ = evaluar_referencia(casos, "exploratoria")
    auditoria = {
        "participantes": len(casos),
        "con_hb": sum(f["hb"] is not None for f in casos),
        "18_a_65": sum(f["edad"] is not None and 18 <= f["edad"] <= 65 for f in casos),
        "con_altitud_residencia": sum(f["altitud"] is not None for f in casos),
        "mujeres": sum(f["sexo"] == "F" for f in casos),
        "mujeres_con_dato_embarazo": sum(f["sexo"] == "F" and f["embarazo"] is not None for f in casos),
        "centros": dict(Counter(f["centro"] for f in casos)),
        "por_grupo": {},
    }
    for grupo in GRUPOS:
        filas = [f for f in casos if f["grupo"] == grupo]
        auditoria["por_grupo"][grupo] = {
            "total": len(filas), "aceptadas": sum(not f["motivos"] for f in filas),
            "centros": dict(Counter(f["centro"] for f in filas)),
            "motivos_calidad": dict(Counter(m for f in filas for m in set(f["motivos"]))),
        }
    protocolo = {
        "features": ["a_estrella", "rojo_relativo", "saturacion"],
        "cortes_fijos_franjas": list(CORTES), "umbral_clasificacion": .5,
        "n_minimo_por_franja": MINIMO_FRANJA, "ancho_maximo_ic95_wilson": ANCHO_MAXIMO_IC,
        "error_medio_absoluto_maximo_por_franja": DIFERENCIA_MAXIMA,
        "otros_criterios": ("La media predicha debe caer dentro del intervalo, la pendiente de la "
                            "sigmoide debe ser positiva y el Brier de calibración cruzada debe "
                            "mejorar el de la constante de prevalencia de entrenamiento."),
    }
    return {"auditoria": auditoria, "protocolo": protocolo, "primaria": primaria,
            "exploratoria": exploratoria}, modelo_web


def guardar(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=ruta.parent, delete=False, mode="w", encoding="utf-8") as archivo:
        temporal = Path(archivo.name)
        try:
            archivo.write(json.dumps(datos, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
        except Exception:
            archivo.close()
            temporal.unlink(missing_ok=True)
            raise
    try:
        temporal.replace(ruta)
    finally:
        temporal.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=RAIZ / "datos/eyes-defy-anemia.zip")
    parser.add_argument("--mediciones", type=Path, default=RAIZ / "datos/mediciones.json")
    parser.add_argument("--informe", type=Path, default=RAIZ / "datos/evaluacion.json")
    parser.add_argument("--modelo", type=Path, default=RAIZ / "app/modelos/anemia.json")
    args = parser.parse_args()
    informe, modelo = evaluar_fotos(leer_casos(args.zip), json.loads(args.mediciones.read_text("utf-8")))
    guardar(args.informe, informe)
    guardar(args.modelo, modelo)
    print(f"{informe['auditoria']['participantes']} participantes. "
          f"Porcentaje clínico habilitado: {modelo['habilitado']}.")


if __name__ == "__main__":
    main()
