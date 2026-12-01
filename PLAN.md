# Detector PoC de anemia por análisis de color de la mucosa conjuntival

La demo será una **aplicación web en español para Android y PC**. Podrás tomar una foto del interior del párpado inferior o elegirla de tu galería. La app localizará automáticamente la conjuntiva, dibujará el contorno sobre la foto y mostrará **«Estimación experimental de anemia · XX %»** cuando la imagen y la calibración del modelo permitan calcularlo. Si la toma sale borrosa o con demasiado reflejo, te indicará qué corregir.

## 1. Preparar los datos de entrenamiento

- Usar **Eyes-defy-anemia** como punto de partida. Contiene 218 casos de Italia e India con imágenes originales y regiones marcadas por expertos. Hay 217 con hemoglobina registrada antes de aplicar otros filtros. Se comprobará que cada máscara coincida con su foto. Los autores usaron iluminación y distancia fijas, una diferencia importante frente a las fotos de tu galería. [Datos originales](https://doi.org/10.21227/t5s2-4j73) · [Estudio de los autores](https://doi.org/10.1016/j.artmed.2022.102477)
- Empezar con adultos de **18 a 65 años**, fuera del embarazo. La etiqueta de anemia saldrá de la **hemoglobina medida en sangre**, aplicando los criterios de la OMS según sexo y el ajuste por altitud cuando corresponda. Los casos con información insuficiente podrán servir para enseñar al programa a localizar la conjuntiva. [Guía de la OMS](https://www.who.int/publications/i/item/9789240088542)
- Para una prueba con otra cámara, usar, si se obtiene acceso académico, **SEWA Rural**. Incluye fotos de conjuntiva tomadas con Android, datos de captura y hemoglobina venosa. [Repositorio de SEWA Rural](https://huggingface.co/datasets/sewa-rural-care/anemia-survey-data)

## 2. Procesar la foto y entrenar el detector

1. **Localizar el tejido.** Entrenar una U-Net ligera con MobileNetV2 para marcar la cara interna del párpado inferior. Tú solo encuadras el ojo. La app comprobará enfoque, exposición, reflejos y cantidad de tejido visible antes de continuar. Se probarán también conjuntivas muy pálidas para evitar que el algoritmo descarte precisamente los casos que interesa detectar. [Repositorio de segmentación](https://github.com/qubvel-org/segmentation_models.pytorch)
2. **Medir el color.** Sobre los píxeles originales dentro de la máscara, calcular el componente rojo-verde de CIELAB (`a*`), la proporción de rojo y la saturación. La pantalla mostrará la foto, el contorno y el histograma de la región. Así podrás explicar en la exposición qué parte de la imagen produjo el resultado. [Repositorio de referencia para extracción de color conjuntival](https://github.com/bsaldivaremc2/palpebral_conjunctiva_01)
3. **Aprender la relación con anemia.** Entrenar una regresión logística con esas medidas y las etiquetas del hemograma. Calibrar su salida con predicciones sobre personas que el modelo no haya visto durante el ajuste. Para interpretar un **70 %**, por ejemplo, se comprobará si alrededor de 7 de cada 10 participantes con puntuaciones similares tenían anemia en el hemograma. [Calibración de probabilidades](https://scikit-learn.org/stable/modules/calibration.html)

## 3. Llevarlo a tu celular

El proyecto se encuentra en su propia carpeta, `C:\Users\danie\Documents\Proyecto Anemia`. El entrenamiento se ejecutará en Python y la web usará el modelo exportado con ONNX Runtime. La cámara y la galería funcionarán desde Chrome en Android, y en PC podrás abrir un archivo. **La foto se procesará en la memoria del dispositivo.** La guía de captura pedirá un primer plano con luz uniforme, sin flash ni filtros. [ONNX Runtime Web](https://onnxruntime.ai/docs/tutorials/web/)

## 4. Comprobar que funciona y entregar la demo

- **Prueba con hemogramas.** Reservar un 20 % de los participantes antes de entrenar y mantener juntas todas las imágenes de cada persona. Evaluar el recorrido completo desde la foto original. El informe mostrará cuánto coincide el contorno con el marcado por expertos, cuántos casos de anemia detectó, cuántos pasó por alto y cuántas fotos rechazó.
- **Prueba del porcentaje.** Comparar las predicciones con la frecuencia real de anemia por franjas, con intervalos de incertidumbre, y con una referencia sencilla que siempre predice la prevalencia del entrenamiento. Si una franja carece de respaldo suficiente, la app mostrará **«Estimación no concluyente»**.
- **Prueba en tu Android.** Usar tus fotos para comprobar cámara, galería, segmentación y repetibilidad al fotografiar el mismo ojo bajo luz similar. El porcentaje estará identificado como una estimación basada en la población del estudio. Para medir su exactitud en usuarios de tu celular harán falta fotos emparejadas con hemogramas del mismo día.

**La entrega incluirá la web funcional, el modelo entrenado, el comando para repetir el entrenamiento y un informe con resultados reales.** El primer hito será abrir una foto de tu Android y ver el contorno automático correctamente dibujado sobre la conjuntiva: de ese paso depende que el porcentaje use el tejido correcto.
