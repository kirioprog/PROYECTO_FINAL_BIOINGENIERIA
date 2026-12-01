"""Genera el informe de la demo a partir de las mediciones guardadas."""

import json
from collections import Counter

import numpy as np

from .clinica import particion
from .datos_imagen import RAIZ
from .figura import guardar_figura


def leer(nombre):
    return json.loads((RAIZ / "datos" / nombre).read_text(encoding="utf-8"))


def num(x, decimales=3):
    return "—" if x is None else f"{x:.{decimales}f}".replace(".", ",")


def porcentaje(x):
    return "—" if x is None else f"{num(100 * x, 1)} %"


def intervalo(ic, formato):
    if None in ic:
        return "—"
    return f"{formato(ic[0])} a {formato(ic[1])}"


def fila_dice(nombre, casos):
    valores = np.asarray([c["dice"] for c in casos if c["dice"] is not None])
    rechazadas = sum(bool(c["motivos"]) for c in casos)
    if not len(valores):
        return f"| {nombre} | {len(casos)} | 0 | — | — | — | {rechazadas} |"
    rng = np.random.default_rng(179)
    medias = rng.choice(valores, size=(4000, len(valores)), replace=True).mean(axis=1)
    ic = intervalo(np.quantile(medias, [.025, .975]), num)
    return (f"| {nombre} | {len(casos)} | {len(valores)} | {num(valores.mean())} | {ic} | "
            f"{num(np.median(valores))} | {rechazadas} |")


def tabla_franjas(franjas):
    lineas = [
        "| Franja de puntuación | Personas | Positivos de laboratorio | Media predicha | Frecuencia observada | IC 95 % de Wilson |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for f in franjas:
        lo, hi = f["desde"] * 100, f["hasta"] * 100
        lineas.append(f"| {lo:.0f}–{hi:.0f} % | {f['n']} | {f['positivos']} | "
                      f"{porcentaje(f['prediccion_media'])} | {porcentaje(f['frecuencia'])} | "
                      f"{intervalo(f['ic95_wilson'], porcentaje)} |")
    return "\n".join(lineas)


def generar():
    mediciones = leer("mediciones.json")
    fichas = leer("segmentacion.json")["casos"]
    ajuste = leer("entrenamiento_segmentacion.json")
    evaluacion = leer("evaluacion.json")
    auditoria = evaluacion["auditoria"]
    primaria = evaluacion["primaria"]["prueba"]
    aux = evaluacion["exploratoria"]
    validacion = aux["calibracion"]
    prueba = aux["prueba"]
    met = prueba["sobre_fotos_aceptadas"]
    grupos = particion(c["id"] for c in fichas)
    reservas = [c for c in mediciones if grupos[c["id"]] == "prueba"]
    a_entrenamiento = [c["a_experta"] for c in mediciones if grupos[c["id"]] == "entrenamiento"
                       and c["a_experta"] is not None]
    corte = float(np.quantile(a_entrenamiento, .25))
    palidas = [c for c in reservas if c["a_experta"] is not None and c["a_experta"] <= corte]
    otras = [c for c in reservas if c["a_experta"] is not None and c["a_experta"] > corte]
    n_alineadas = sum(bool(c["mascara"]) for c in fichas)
    exclusiones = Counter(c["exclusion"].split(" (")[0] for c in fichas if not c["mascara"])
    causa = ". ".join(f"{razon} ({n})" for razon, n in exclusiones.most_common())
    exclusiones_texto = f" Motivos de exclusión registrados en el manifiesto. {causa}." if causa else ""
    figura = guardar_figura(fichas, reservas)
    tabla = []
    for clave, nombre in (("entrenamiento", "Entrenamiento"), ("calibracion", "Calibración"), ("prueba", "Prueba reservada")):
        g = auditoria["por_grupo"][clave]
        pares = sum(grupos[c["id"]] == clave and bool(c["mascara"]) for c in fichas)
        tabla.append(f"| {nombre} | {g['total']} | {g['centros'].get('India', 0)} | "
                     f"{g['centros'].get('Italy', 0)} | {pares} | {g['aceptadas']} | "
                     f"{aux['participantes'][clave]['con_referencia']} |")
    matriz = met["matriz"]
    if matriz:
        sensibilidad = matriz["sensibilidad"]
        especificidad = matriz["especificidad"]
        rendimiento = f"""| Referencia auxiliar del hemograma | Clasificadas por debajo del corte | Clasificadas por encima o en el corte |
|---|---:|---:|
| Por debajo del corte | {matriz['vp']} | {matriz['fn']} |
| Por encima o en el corte | {matriz['fp']} | {matriz['vn']} |

Con un umbral experimental de 0,50, la sensibilidad para el indicador auxiliar fue {porcentaje(sensibilidad['frecuencia'])} (IC 95 % de Wilson de {intervalo(sensibilidad['ic95_wilson'], porcentaje)}). La especificidad fue {porcentaje(especificidad['frecuencia'])} (IC 95 % de {intervalo(especificidad['ic95_wilson'], porcentaje)}). El área bajo la curva ROC fue {num(met['auc_roc'])}."""
    else:
        rendimiento = "Faltaron observaciones comparables para calcular la matriz de resultados."
    motivos = auditoria["por_grupo"]["prueba"]["motivos_calidad"]
    razones = (" ".join(f"{n} con el aviso «{m}»." for m, n in motivos.items())
               if motivos else "Todas las fotografías reservadas pasaron los controles técnicos.")
    dice_aceptadas = [m["dice"] for m in reservas if not m["motivos"] and m["dice"] is not None]
    if dice_aceptadas:
        razones += f" El menor Dice entre las tomas aceptadas fue {num(min(dice_aceptadas))}."
    respaldadas = sum(bool(f["respaldada"]) for f in validacion["franjas"])
    texto = f"""# Evaluación de la demo de análisis de la conjuntiva

La web mide el color de la cara interna del párpado inferior. En la prueba reservada se analizaron **{len(reservas)} fotografías originales de {len(reservas)} personas**. La aplicación se abstuvo de estimar la probabilidad de anemia en **{primaria['sin_estimacion_web']} casos**. Faltan los datos individuales de altitud de residencia y embarazo necesarios para establecer la referencia clínica del proyecto.

## Fotografías y separación de participantes

Eyes-defy-anemia reúne {len(fichas)} participantes de Chennai y Bari. Hay {auditoria['con_hb']} valores de hemoglobina de laboratorio y {auditoria['18_a_65']} participantes de 18 a 65 años. Los autores usaron un Samsung Galaxy S6 con óptica de aumento, distancia fija y luz LED controlada. La luz ambiente y las cámaras de los usuarios quedan fuera de estas condiciones. [Datos de Eyes-defy-anemia](https://doi.org/10.21227/t5s2-4j73) · [Artículo de los autores](https://doi.org/10.1016/j.artmed.2022.102477)

Se asignó cada persona a un único grupo antes de entrenar, manteniendo la proporción de los dos centros. La asignación usa el identificador del participante y una semilla fija, sin acceder a su foto ni a su hemoglobina.

| Grupo | Personas | India | Italia | Máscaras verificadas | Fotos que pasaron calidad | Con referencia auxiliar de laboratorio |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(tabla)}

## Contorno y calidad de la fotografía

Se aplicó la orientación EXIF del original y se comparó la textura del recorte experto con la de la foto correspondiente. Se verificaron **{n_alineadas}/{len(fichas)}** máscaras palpebrales.{exclusiones_texto} La evaluación de calidad incluyó los {len(mediciones)} originales.

La U-Net usa un codificador MobileNetV2 inicializado en ImageNet y cuatro conexiones laterales. Se entrenó con {len(ajuste['personas_ajuste'])} personas, {ajuste['epocas']} épocas y lotes de {ajuste['lote']}. Se eligió de antemano la última época. El teléfono recibe el modelo ONNX. El navegador procesa el marco completo a 192 × 192 y conserva la mayor región conectada de probabilidad de tejido ≥ 0,5. Después proyecta la máscara a las dimensiones de la foto y mide los píxeles originales.

Dice mide el solapamiento entre la región predicha y la marcada por el experto. Vale 1 para una coincidencia perfecta y 0 cuando las regiones son disjuntas. Se calculó por persona a 192 × 192 e incluye todas las referencias verificadas, aun cuando la foto no pasara calidad. El intervalo de la media se estimó por remuestreo de participantes con 4.000 repeticiones.

| Prueba reservada | Fotos | Con Dice medible | Dice medio | IC 95 % de la media | Mediana | Rechazadas por calidad |
|---|---:|---:|---:|---|---:|---:|
{fila_dice('Todas', reservas)}
{fila_dice('Menor componente rojo (a*)', palidas)}
{fila_dice('Resto con color experto medible', otras)}

El subgrupo de menor componente rojo se definió por el cuartil inferior de a* medido **en las máscaras expertas del entrenamiento** (a* ≤ {num(corte, 2)}). Es una aproximación fotográfica a la palidez. La inspección de enfoque, exposición, reflejos y superficie visible usa reglas técnicas independientes de a*. {razones}

{figura}

## Estimación clínica y abstenciones

La referencia prevista compara la hemoglobina con los criterios de la OMS para adultos de 18 a 65 años fuera del embarazo y ajusta por la altitud de residencia. En esta cohorte, {auditoria['con_altitud_residencia']} participantes tienen altitud de residencia documentada y {auditoria['mujeres_con_dato_embarazo']} de {auditoria['mujeres']} mujeres tienen el estado de embarazo registrado. La ciudad donde se tomó la foto solo identifica el centro de captura. [Guía de la OMS, 2024](https://www.who.int/publications/i/item/9789240088542)

En las {len(reservas)} personas reservadas hay {primaria['con_referencia']} referencias clínicas completas. La sensibilidad, la especificidad y la calibración para **anemia clínica** quedan sin determinar. La web devuelve «Estimación no concluyente» y, cuando hay tejido medible, presenta el contorno, el histograma y las tres medidas de color.

## Comparación exploratoria con hemoglobina observada

Se estudió por separado la Hb de laboratorio en adultos, con cortes descriptivos de <12 g/dL para mujeres y <13 g/dL para hombres. La comparación prescinde del ajuste por altitud y del dato de embarazo. Sus puntuaciones se usan exclusivamente en este informe.

La regresión logística se ajustó a los promedios de a* CIELAB D65, rojo relativo R/(R+G+B) y saturación HSV dentro del contorno automático. Se excluyeron reflejos casi blancos y píxeles casi negros. El escalado y la regresión se ajustaron en entrenamiento. Una segunda regresión sigmoidal se ajustó en calibración. El criterio de respaldo se evaluó allí con predicciones cruzadas, antes de abrir la prueba.

De las {prueba['total']} personas reservadas, {prueba['con_referencia']} tenían referencia auxiliar. De ellas, {prueba['rechazadas_con_referencia']} quedaron fuera por calidad fotográfica, incluidas {prueba['positivos_rechazados_calidad']} con Hb por debajo del corte. La siguiente comparación incluye **{met['n']} personas** con foto aceptada y hemograma interpretable para este indicador.

{rendimiento}

### Calibración del indicador auxiliar

La referencia constante siempre predice la prevalencia del entrenamiento ({porcentaje(aux['prevalencia_entrenamiento_aceptadas'])}). En la puntuación de Brier, valores más bajos indican menores errores cuadráticos de probabilidad.

| Comparación | Personas | Brier del modelo | Brier de la referencia constante |
|---|---:|---:|---:|
| Calibración cruzada | {validacion['n']} | {num(validacion['brier_cruzado'])} | {num(validacion['brier_constante'])} |
| Prueba reservada | {met['n']} | {num(met['brier'])} | {num(met['brier_constante'])} |

Se exigieron al menos 15 participantes por franja de calibración, diferencia absoluta entre media predicha y frecuencia observada ≤ 0,10 e intervalo de Wilson de ancho ≤ 0,40 que incluyera esa media. También se exigieron una pendiente positiva y un Brier cruzado menor que el de la referencia constante. El número de franjas auxiliares con respaldo fue **{respaldadas} de 5**. La tabla muestra lo observado después, en la prueba reservada. Cada frontera compartida pertenece a la franja superior.

{tabla_franjas(met['franjas'])}

## Alcance en Android

La prueba funcional se ejecutó en Chromium de escritorio y con un perfil Pixel 7 emulado sobre HTTP, como en una conexión Wi-Fi local. Se comprobó que el botón de cámara abre el selector correspondiente, que la foto produce un contorno y un histograma, y que una imagen plana desencadena un aviso. Las solicitudes de red observadas se limitaron a leer recursos del servidor local.

Los resultados cuantitativos proceden de las fotografías del estudio. Para medir repetibilidad con un teléfono concreto se necesitan varias tomas del mismo ojo en condiciones comparables. Para estimar exactitud clínica en esa cámara se requieren además hemogramas contemporáneos y los datos clínicos del protocolo. La prueba con cámara física y la validación externa siguen pendientes. SEWA Rural requiere acceso académico autorizado. [Colección externa de SEWA Rural](https://huggingface.co/datasets/sewa-rural-care/anemia-survey-data)

La guía de ejecución incluye el comando que regenera las mediciones, la evaluación y este informe. Los archivos JSON conservan los denominadores, los intervalos por franja y los resultados por partición. [Guía de ejecución](README.md) · [Resultados agregados](datos/evaluacion.json) · [Registro de entrenamiento](datos/entrenamiento_segmentacion.json)
"""
    (RAIZ / "INFORME.md").write_text(texto, encoding="utf-8")
    print("INFORME.md regenerado.")


if __name__ == "__main__":
    generar()
