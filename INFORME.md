# Evaluación de la demo de análisis de la conjuntiva

La web mide el color de la cara interna del párpado inferior. En la prueba reservada se analizaron **44 fotografías originales de 44 personas**. La aplicación se abstuvo de estimar la probabilidad de anemia en **44 casos**. Faltan los datos individuales de altitud de residencia y embarazo necesarios para establecer la referencia clínica del proyecto.

## Fotografías y separación de participantes

Eyes-defy-anemia reúne 218 participantes de Chennai y Bari. Hay 217 valores de hemoglobina de laboratorio y 199 participantes de 18 a 65 años. Los autores usaron un Samsung Galaxy S6 con óptica de aumento, distancia fija y luz LED controlada. La luz ambiente y las cámaras de los usuarios quedan fuera de estas condiciones. [Datos de Eyes-defy-anemia](https://doi.org/10.21227/t5s2-4j73) · [Artículo de los autores](https://doi.org/10.1016/j.artmed.2022.102477)

Se asignó cada persona a un único grupo antes de entrenar, manteniendo la proporción de los dos centros. La asignación usa el identificador del participante y una semilla fija, sin acceder a su foto ni a su hemoglobina.

| Grupo | Personas | India | Italia | Máscaras verificadas | Fotos que pasaron calidad | Con referencia auxiliar de laboratorio |
|---|---:|---:|---:|---:|---:|---:|
| Entrenamiento | 130 | 57 | 73 | 130 | 130 | 117 |
| Calibración | 44 | 19 | 25 | 44 | 44 | 41 |
| Prueba reservada | 44 | 19 | 25 | 44 | 44 | 40 |

## Contorno y calidad de la fotografía

Se aplicó la orientación EXIF del original y se comparó la textura del recorte experto con la de la foto correspondiente. Se verificaron **218/218** máscaras palpebrales. La evaluación de calidad incluyó los 218 originales.

La U-Net usa un codificador MobileNetV2 inicializado en ImageNet y cuatro conexiones laterales. Se entrenó con 130 personas, 32 épocas y lotes de 8. Se eligió de antemano la última época. El teléfono recibe el modelo ONNX. El navegador procesa el marco completo a 192 × 192 y conserva la mayor región conectada de probabilidad de tejido ≥ 0,5. Después proyecta la máscara a las dimensiones de la foto y mide los píxeles originales.

Dice mide el solapamiento entre la región predicha y la marcada por el experto. Vale 1 para una coincidencia perfecta y 0 cuando las regiones son disjuntas. Se calculó por persona a 192 × 192 e incluye todas las referencias verificadas, aun cuando la foto no pasara calidad. El intervalo de la media se estimó por remuestreo de participantes con 4.000 repeticiones.

| Prueba reservada | Fotos | Con Dice medible | Dice medio | IC 95 % de la media | Mediana | Rechazadas por calidad |
|---|---:|---:|---:|---|---:|---:|
| Todas | 44 | 44 | 0,811 | 0,781 a 0,839 | 0,837 | 0 |
| Menor componente rojo (a*) | 9 | 9 | 0,740 | 0,659 a 0,801 | 0,756 | 0 |
| Resto con color experto medible | 35 | 35 | 0,829 | 0,800 a 0,857 | 0,870 | 0 |

El subgrupo de menor componente rojo se definió por el cuartil inferior de a* medido **en las máscaras expertas del entrenamiento** (a* ≤ 33,14). Es una aproximación fotográfica a la palidez. La inspección de enfoque, exposición, reflejos y superficie visible usa reglas técnicas independientes de a*. Todas las fotografías reservadas pasaron los controles técnicos. El menor Dice entre las tomas aceptadas fue 0,462.

![Contornos expertos y predichos en dos participantes de prueba](datos/contornos_prueba.jpg)

Cada fila muestra un recorte de una foto reservada de *Eyes-defy-anemia*, de Dimauro, Maglietta, Bai y Kasiviswanathan. El amarillo marca la referencia experta y el verde marca el contorno dibujado por la web. La segunda fila muestra el mayor desacuerdo observado. [Colección original](https://doi.org/10.21227/T5S2-4J73) · [Licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## Estimación clínica y abstenciones

La referencia prevista compara la hemoglobina con los criterios de la OMS para adultos de 18 a 65 años fuera del embarazo y ajusta por la altitud de residencia. En esta cohorte, 0 participantes tienen altitud de residencia documentada y 0 de 86 mujeres tienen el estado de embarazo registrado. La ciudad donde se tomó la foto solo identifica el centro de captura. [Guía de la OMS, 2024](https://www.who.int/publications/i/item/9789240088542)

En las 44 personas reservadas hay 0 referencias clínicas completas. La sensibilidad, la especificidad y la calibración para **anemia clínica** quedan sin determinar. La web devuelve «Estimación no concluyente» y, cuando hay tejido medible, presenta el contorno, el histograma y las tres medidas de color.

## Comparación exploratoria con hemoglobina observada

Se estudió por separado la Hb de laboratorio en adultos, con cortes descriptivos de <12 g/dL para mujeres y <13 g/dL para hombres. La comparación prescinde del ajuste por altitud y del dato de embarazo. Sus puntuaciones se usan exclusivamente en este informe.

La regresión logística se ajustó a los promedios de a* CIELAB D65, rojo relativo R/(R+G+B) y saturación HSV dentro del contorno automático. Se excluyeron reflejos casi blancos y píxeles casi negros. El escalado y la regresión se ajustaron en entrenamiento. Una segunda regresión sigmoidal se ajustó en calibración. El criterio de respaldo se evaluó allí con predicciones cruzadas, antes de abrir la prueba.

De las 44 personas reservadas, 40 tenían referencia auxiliar. De ellas, 0 quedaron fuera por calidad fotográfica, incluidas 0 con Hb por debajo del corte. La siguiente comparación incluye **40 personas** con foto aceptada y hemograma interpretable para este indicador.

| Referencia auxiliar del hemograma | Clasificadas por debajo del corte | Clasificadas por encima o en el corte |
|---|---:|---:|
| Por debajo del corte | 14 | 3 |
| Por encima o en el corte | 7 | 16 |

Con un umbral experimental de 0,50, la sensibilidad para el indicador auxiliar fue 82,4 % (IC 95 % de Wilson de 59,0 % a 93,8 %). La especificidad fue 69,6 % (IC 95 % de 49,1 % a 84,4 %). El área bajo la curva ROC fue 0,870.

### Calibración del indicador auxiliar

La referencia constante siempre predice la prevalencia del entrenamiento (35,9 %). En la puntuación de Brier, valores más bajos indican menores errores cuadráticos de probabilidad.

| Comparación | Personas | Brier del modelo | Brier de la referencia constante |
|---|---:|---:|---:|
| Calibración cruzada | 41 | 0,090 | 0,266 |
| Prueba reservada | 40 | 0,148 | 0,249 |

Se exigieron al menos 15 participantes por franja de calibración, diferencia absoluta entre media predicha y frecuencia observada ≤ 0,10 e intervalo de Wilson de ancho ≤ 0,40 que incluyera esa media. También se exigieron una pendiente positiva y un Brier cruzado menor que el de la referencia constante. El número de franjas auxiliares con respaldo fue **1 de 5**. La tabla muestra lo observado después, en la prueba reservada. Cada frontera compartida pertenece a la franja superior.

| Franja de puntuación | Personas | Positivos de laboratorio | Media predicha | Frecuencia observada | IC 95 % de Wilson |
|---|---:|---:|---:|---:|---|
| 0–20 % | 12 | 0 | 8,8 % | 0,0 % | 0,0 % a 24,2 % |
| 20–40 % | 5 | 2 | 29,3 % | 40,0 % | 11,8 % a 76,9 % |
| 40–60 % | 6 | 3 | 51,3 % | 50,0 % | 18,8 % a 81,2 % |
| 60–80 % | 7 | 3 | 67,3 % | 42,9 % | 15,8 % a 75,0 % |
| 80–100 % | 10 | 9 | 89,9 % | 90,0 % | 59,6 % a 98,2 % |

## Alcance en Android

La prueba funcional se ejecutó en Chromium de escritorio y con un perfil Pixel 7 emulado sobre HTTP, como en una conexión Wi-Fi local. Se comprobó que el botón de cámara abre el selector correspondiente, que la foto produce un contorno y un histograma, y que una imagen plana desencadena un aviso. Las solicitudes de red observadas se limitaron a leer recursos del servidor local.

Los resultados cuantitativos proceden de las fotografías del estudio. Para medir repetibilidad con un teléfono concreto se necesitan varias tomas del mismo ojo en condiciones comparables. Para estimar exactitud clínica en esa cámara se requieren además hemogramas contemporáneos y los datos clínicos del protocolo. La prueba con cámara física y la validación externa siguen pendientes. SEWA Rural requiere acceso académico autorizado. [Colección externa de SEWA Rural](https://huggingface.co/datasets/sewa-rural-care/anemia-survey-data)

La guía de ejecución incluye el comando que regenera las mediciones, la evaluación y este informe. Los archivos JSON conservan los denominadores, los intervalos por franja y los resultados por partición. [Guía de ejecución](README.md) · [Resultados agregados](datos/evaluacion.json) · [Registro de entrenamiento](datos/entrenamiento_segmentacion.json)
