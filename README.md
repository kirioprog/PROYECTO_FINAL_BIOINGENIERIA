# Proyecto Final de Bioingeniería · Análisis de la conjuntiva

Demo educativa en español que localiza la cara interna del párpado inferior y mide su color. La foto se procesa en la memoria de tu navegador. El modelo ONNX y el motor de inferencia se descargan con la web.

[Abrir la demo en GitHub Pages](https://kirioprog.github.io/PROYECTO_FINAL_BIOINGENIERIA/) · [Informe con los resultados del estudio](INFORME.md)

En el PC o en Chrome para Android, abre la demo y toca **Analizar ejemplo**, **Elegir archivo** o **Tomar foto** si tu dispositivo ofrece cámara. El primer análisis descarga unos 11 MB de GitHub Pages entre el modelo y el motor de inferencia. El tiempo depende de tu conexión.

## Abrir una copia local en Windows

1. Haz doble clic en **Abrir demo.cmd**. Se abrirá la aplicación en el navegador. Mantén abierta la ventana del servidor mientras la uses.
2. Elige **Analizar ejemplo** para probar la foto incluida, o **Elegir archivo** para usar una foto propia. Una toma de cerca, bien enfocada y bajo luz difusa permite distinguir mejor el tejido.
3. Revisa si el contorno sigue la cara interna del párpado. Puedes ocultarlo para comparar con la foto. El panel de color muestra el histograma de a*, el rojo relativo y la saturación.

El modelo entrenado y ONNX Runtime Web están incluidos en la carpeta `app`. Para abrir la demo basta Python 3. La cámara y la galería funcionan mediante el selector de archivos del navegador. El navegador tiene que admitir módulos JavaScript, WebAssembly SIMD y trabajadores web.

Se admiten JPG, PNG y WebP de hasta 24 megapíxeles, 8192 píxeles por lado y 48 MB. La aplicación conserva la orientación de la cámara y las dimensiones originales para medir el color.

## Abrir la copia local desde Android

Conecta el teléfono y el PC a la misma Wi-Fi. Desde PowerShell, en la carpeta del proyecto, ejecuta el siguiente comando y abre en Chrome del teléfono la dirección que la consola indique para la red local.

```powershell
& '.\Abrir demo.cmd' --red
```

Si Windows solicita acceso, permite el servidor en tu red privada. En Android toca **Tomar foto** para abrir la cámara o **Elegir archivo** para usar la galería. El selector disponible depende del navegador y del teléfono. La web procesa la imagen en el teléfono y funciona sin Internet una vez que el equipo y el móvil pueden comunicarse por la red local.

Para probar la repetibilidad, toma tres fotos del mismo ojo con iluminación, distancia y encuadre similares. Compara el contorno, el promedio de a* y los avisos de calidad. El informe separa la evaluación con el conjunto de estudio de la validación pendiente con una cámara física.

## Interpretar la salida

- **Contorno** delimita la región propuesta por la red neuronal. Una región mal situada invalida la interpretación de sus colores.
- **Calidad** revisa superficie de tejido, confianza de segmentación, reflejos, sombras y enfoque. Un aviso incluye la corrección que puedes hacer al repetir la foto.
- **Color** se calcula en los píxeles de la fotografía original dentro del contorno. El histograma agrupa el eje verde–rojo a* en intervalos de ocho unidades.
- **Estimación no concluyente** es la salida clínica de esta versión. El estudio carece de la altitud individual de residencia y del estado de embarazo. Los umbrales del protocolo y el informe con hemoglobina observada están documentados. La confirmación de anemia requiere un hemograma. [Criterios de la OMS](https://www.who.int/publications/i/item/9789240088542)

## Repetir el entrenamiento y la evaluación

Crea un entorno virtual con Python 3.12 e instala las versiones de `requirements.txt`. El entrenamiento admite CPU o CUDA y aprovecha una GPU compatible cuando PyTorch la detecta. Para usar CUDA 12.6 puedes instalar primero la compilación de PyTorch que se usó en esta entrega.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu126
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

La segunda línea es opcional en equipos que usan CPU. Para medir se puede usar Chromium instalado por Playwright o Edge en Windows. Guarda la colección original como `datos/eyes-defy-anemia.zip` y los pesos iniciales como `datos/mobilenet_v2-7ebf99e0.pth`. Ejecuta el comando siguiente para verificar las máscaras, entrenar el modelo, medir las fotos y regenerar el informe. [Colección de imágenes](https://doi.org/10.21227/t5s2-4j73) · [Pesos MobileNetV2 de TorchVision](https://download.pytorch.org/models/mobilenet_v2-7ebf99e0.pth)

```powershell
.\.venv\Scripts\python.exe -m entrenamiento.reproducir
```

| Comando (después de activar el entorno) | Resultado |
|---|---|
| `python -m entrenamiento.segmentar` | Máscaras verificadas, partición por persona y modelo ONNX entrenado |
| `python -m entrenamiento.medir` | Medición de los originales con ONNX y los mismos módulos JavaScript que utiliza la aplicación |
| `python -m entrenamiento.evaluar` | Comparación con hemogramas, calibración auxiliar y estado de la estimación clínica |
| `python -m entrenamiento.informar` | Actualización de `INFORME.md` con los resultados anteriores |

## Comprobar la entrega

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s pruebas
node --test pruebas/*.test.mjs
.\.venv\Scripts\python.exe -m pruebas.flujo_web
```

La última prueba abre la aplicación con un perfil de escritorio y un perfil móvil emulado, usa la imagen de ejemplo, carga un archivo y comprueba el tratamiento de una foto inadecuada. La medición de repetibilidad con un teléfono físico requiere fotografías tomadas en ese dispositivo.

## Datos y componentes

La imagen de ejemplo corresponde a `India-1`, participante de entrenamiento. Es una versión orientada y reducida a 900 × 1200 píxeles, exportada sin metadatos de captura. La figura del informe usa recortes de dos fotos reservadas con los contornos superpuestos. Las imágenes proceden de *Eyes-defy-anemia*, de Giovanni Dimauro, Rosalia Maglietta, Thulasi Bai y Sivachandar Kasiviswanathan (IEEE DataPort, 2022). [Colección original](https://doi.org/10.21227/T5S2-4J73) · [Licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

El repositorio incluye el código, el modelo ONNX y los resultados agregados. El ZIP original y los resultados por participante se usan para reproducir el informe en local.

El conjunto fue publicado por Giovanni Dimauro y colaboradores. Los autores documentaron el sistema de adquisición, la segmentación de la conjuntiva y el contexto de los métodos ópticos de evaluación de anemia. [Estudio y conjunto de datos](https://doi.org/10.1016/j.artmed.2022.102477) · [Estudio de segmentación](https://doi.org/10.3390/electronics9060997) · [Revisión de los autores](https://doi.org/10.3390/app10144804)

La aplicación incluye el motor WASM de `onnxruntime-web` 1.22.0 distribuido por Microsoft. Los archivos de licencia están en `app/vendor`. [Documentación de ONNX Runtime Web](https://onnxruntime.ai/docs/tutorials/web/) · [MobileNetV2 de TorchVision](https://docs.pytorch.org/vision/stable/models/mobilenetv2.html)
