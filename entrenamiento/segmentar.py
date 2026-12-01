"""Entrena la U-Net MobileNetV2 y exporta su probabilidad por píxel a ONNX."""

import argparse
import hashlib
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from torch import nn
from torchvision.models import mobilenet_v2

from .clinica import particion
from .datos_imagen import LADO, MANIFIESTO, RAIZ, preparar


PESOS = RAIZ / "datos" / "mobilenet_v2-7ebf99e0.pth"
MODELO = RAIZ / "app" / "modelos" / "conjuntiva.onnx"
RESUMEN = RAIZ / "datos" / "entrenamiento_segmentacion.json"


class Fusion(nn.Module):
    """Recupera resolución y combina las características del codificador."""

    def __init__(self, entrada, lateral, salida):
        super().__init__()
        self.lateral = nn.Sequential(
            nn.Conv2d(entrada, salida, 1, bias=False),
            nn.BatchNorm2d(salida),
            nn.ReLU(inplace=True),
        )
        self.fusion = nn.Sequential(
            nn.Conv2d(salida + lateral, salida, 3, padding=1, bias=False),
            nn.BatchNorm2d(salida),
            nn.ReLU(inplace=True),
            nn.Conv2d(salida, salida, 3, padding=1, bias=False),
            nn.BatchNorm2d(salida),
            nn.ReLU(inplace=True),
        )

    def forward(self, profundo, lateral):
        x = F.interpolate(self.lateral(profundo), size=lateral.shape[-2:], mode="bilinear", align_corners=False)
        return self.fusion(torch.cat((x, lateral), dim=1))


class Conjuntiva(nn.Module):
    def __init__(self, ruta_pesos):
        super().__init__()
        red = mobilenet_v2(weights=None)
        red.load_state_dict(torch.load(ruta_pesos, map_location="cpu", weights_only=True))
        self.bloques = red.features[:18]
        self.d16 = Fusion(320, 96, 64)
        self.d8 = Fusion(64, 32, 48)
        self.d4 = Fusion(48, 24, 32)
        self.d2 = Fusion(32, 16, 16)
        self.salida = nn.Conv2d(16, 1, 1)
        self.register_buffer("media", torch.tensor([0.485, 0.456, 0.406]).reshape(1, 3, 1, 1))
        self.register_buffer("desv", torch.tensor([0.229, 0.224, 0.225]).reshape(1, 3, 1, 1))

    def logits(self, imagen):
        x = (imagen - self.media) / self.desv
        laterales = []
        for i, capa in enumerate(self.bloques):
            x = capa(x)
            if i in (1, 3, 6, 13):
                laterales.append(x)
        s2, s4, s8, s16 = laterales
        x = self.d16(x, s16)
        x = self.d8(x, s8)
        x = self.d4(x, s4)
        x = self.d2(x, s2)
        return F.interpolate(self.salida(x), size=imagen.shape[-2:], mode="bilinear", align_corners=False)

    def forward(self, imagen):
        return torch.sigmoid(self.logits(imagen))


def leer_lote(casos, dispositivo):
    fotos = []
    mascaras = []
    for caso in casos:
        with Image.open(RAIZ / caso["miniatura"]) as foto:
            fotos.append(np.asarray(foto).copy())
        with Image.open(RAIZ / caso["mascara"]) as mascara:
            mascaras.append(np.asarray(mascara).copy())
    rgb = torch.from_numpy(np.stack(fotos)).permute(0, 3, 1, 2).to(dispositivo)
    roi = torch.from_numpy(np.stack(mascaras))[:, None].to(dispositivo)
    return rgb, roi


def aumentar(fotos, mascaras):
    # Una misma transformación para la geometría de la foto y su máscara.
    n = fotos.shape[0]
    device = fotos.device
    aleatorio = torch.rand(n, 8, device=device)
    angulo = (aleatorio[:, 0] * 2 - 1) * math.radians(15)
    escala = 0.85 + 0.30 * aleatorio[:, 1]
    reflejo = torch.where(aleatorio[:, 2] < 0.5, -1, 1)
    c = escala * angulo.cos()
    s = escala * angulo.sin()
    tx = (aleatorio[:, 3] - 0.5) * 0.24
    ty = (aleatorio[:, 4] - 0.5) * 0.24
    matriz = torch.stack((c * reflejo, -s, tx, s * reflejo, c, ty), dim=1).reshape(n, 2, 3)
    malla = F.affine_grid(matriz, fotos.shape, align_corners=False)
    fotos = F.grid_sample(fotos, malla, mode="bilinear", padding_mode="border", align_corners=False)
    mascaras = F.grid_sample(mascaras, malla, mode="nearest", padding_mode="border", align_corners=False)
    # La variación de saturación incluye tejido pálido y no afecta las
    # medidas de color que posteriormente se harán en las fotos originales.
    gris = fotos.mean(dim=1, keepdim=True)
    sat = 0.45 + 0.95 * aleatorio[:, 5, None, None, None]
    ganancia = 0.80 + 0.40 * aleatorio[:, 6, None, None, None]
    brillo = (aleatorio[:, 7, None, None, None] - 0.5) * 0.12
    balance = 0.93 + 0.14 * torch.rand(n, 3, 1, 1, device=device)
    return ((gris + sat * (fotos - gris)) * ganancia * balance + brillo).clamp(0, 1), mascaras


def perdida(logits, objetivo):
    probabilidad = logits.sigmoid()
    interseccion = (probabilidad * objetivo).sum(dim=(2, 3))
    total = (probabilidad + objetivo).sum(dim=(2, 3))
    perdida_dice = 1 - ((2 * interseccion + 1) / (total + 1)).mean()
    peso_positivo = logits.new_tensor(2.0)
    return perdida_dice + F.binary_cross_entropy_with_logits(logits, objetivo, pos_weight=peso_positivo)


def entrenar(epocas, semilla, dispositivo, usar_cache, lote):
    inicio = time.perf_counter()
    manifiesto = json.loads(MANIFIESTO.read_text(encoding="utf-8")) if usar_cache else preparar()
    casos = manifiesto["casos"]
    conjuntos = particion([c["id"] for c in casos])
    ajuste = [c for c in casos if conjuntos[c["id"]] == "entrenamiento" and c["mascara"]]
    if len(ajuste) < 2:
        raise ValueError("Faltan máscaras verificadas de personas asignadas al entrenamiento")
    random.seed(semilla)
    np.random.seed(semilla)
    torch.manual_seed(semilla)
    torch.set_num_threads(min(6, torch.get_num_threads()))
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    red = Conjuntiva(PESOS).to(dispositivo)
    imagenes, referencias = leer_lote(ajuste, dispositivo)
    decodificador = [v for k, v in red.named_parameters() if not k.startswith("bloques.")]
    optimizador = torch.optim.AdamW([
        {"params": red.bloques.parameters(), "lr": 0.00035},
        {"params": decodificador, "lr": 0.0018},
    ], weight_decay=0.0001)
    programa = torch.optim.lr_scheduler.CosineAnnealingLR(optimizador, T_max=epocas, eta_min=0.00002)
    historial = []
    print(f"{len(ajuste)} pares de entrenamiento en {dispositivo}, {epocas} épocas", flush=True)
    for epoca in range(1, epocas + 1):
        red.train()
        acumulado = torch.zeros((), device=dispositivo)
        for indices in torch.randperm(len(ajuste), device=dispositivo).split(lote):
            x, y = aumentar(imagenes[indices].float() / 255, referencias[indices].float() / 255)
            optimizador.zero_grad(set_to_none=True)
            coste = perdida(red.logits(x), y)
            coste.backward()
            optimizador.step()
            acumulado += coste.detach() * len(indices)
        programa.step()
        valor = float(acumulado / len(ajuste))
        if not math.isfinite(valor):
            raise RuntimeError("Pérdida no finita durante el entrenamiento")
        historial.append(round(valor, 6))
        if epoca == 1 or epoca % 4 == 0 or epoca == epocas:
            print(f"Época {epoca:02d}/{epocas}, pérdida de entrenamiento {valor:.4f}", flush=True)

    # Se entrega la última época fijada de antemano; ni la calibración ni
    # la prueba participan en el ajuste o la selección del modelo.
    red.cpu().eval()
    MODELO.parent.mkdir(parents=True, exist_ok=True)
    destino = MODELO.with_suffix(".tmp")
    muestra = torch.zeros(1, 3, LADO, LADO)
    torch.onnx.export(red, muestra, str(destino), input_names=["imagen"],
                      output_names=["probabilidad"], opset_version=17, dynamo=False)
    import onnx
    import onnxruntime as ort

    onnx.checker.check_model(str(destino))
    # El control de exportación usa sólo una imagen del conjunto de ajuste.
    una = imagenes[:1].float().cpu() / 255
    with torch.no_grad():
        esperado = red(una).numpy()
    opciones_ort = ort.SessionOptions()
    opciones_ort.intra_op_num_threads = 2
    runtime = ort.InferenceSession(str(destino), sess_options=opciones_ort, providers=["CPUExecutionProvider"])
    obtenido = runtime.run(None, {"imagen": una.numpy()})[0]
    error_maximo = float(np.abs(esperado - obtenido).max())
    if not np.allclose(esperado, obtenido, atol=1e-4, rtol=1e-4):
        raise ValueError(f"La exportación ONNX difiere de PyTorch: {error_maximo:g}")
    del runtime
    destino.replace(MODELO)
    resumen = {
        "arquitectura": "U-Net con MobileNetV2 ImageNet y cuatro conexiones laterales",
        "lado": LADO, "semilla": semilla, "epocas": epocas, "lote": lote,
        "seleccion": "Última época prefijada. Sólo se ajustó con participantes de entrenamiento.",
        "personas_ajuste": [c["id"] for c in ajuste], "perdida_ajuste": historial,
        "dispositivo": str(dispositivo), "segundos": round(time.perf_counter() - inicio, 1),
        "pesos_iniciales_sha256": hashlib.sha256(PESOS.read_bytes()).hexdigest(),
        "onnx_sha256": hashlib.sha256(MODELO.read_bytes()).hexdigest(),
        "error_maximo_exportacion": error_maximo,
    }
    RESUMEN.write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"ONNX exportado y comprobado. Error máximo {error_maximo:.3g}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epocas", type=int, default=32)
    parser.add_argument("--semilla", type=int, default=179)
    parser.add_argument("--lote", type=int, default=8)
    parser.add_argument("--dispositivo", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--usar-cache", action="store_true", help="Reutiliza el manifiesto de datos_imagen")
    opciones = parser.parse_args()
    if opciones.epocas < 1 or opciones.lote < 1:
        parser.error("El número de épocas y el tamaño del lote deben ser positivos")
    entrenar(opciones.epocas, opciones.semilla, opciones.dispositivo, opciones.usar_cache, opciones.lote)
