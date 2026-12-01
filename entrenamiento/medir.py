"""Evalúa los originales en un navegador con el mismo motor ONNX y JS de la web."""

import json
import secrets
import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import Error, sync_playwright

from iniciar import APP, Archivos
from .datos_imagen import MANIFIESTO, RAIZ, ZIP


SALIDA = RAIZ / "datos" / "mediciones.json"


@contextmanager
def servidor_estudio(casos):
    indice = {c["id"]: c for c in casos}
    prefijo = "/" + secrets.token_urlsafe(16)
    with ZipFile(ZIP) as fotos:
        class Estudio(Archivos):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(APP), **kwargs)

            def log_message(self, *args):
                pass

            def enviar(self, tipo, contenido):
                self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(contenido)))
                self.end_headers()
                self.wfile.write(contenido)

            def do_GET(self):
                ruta = urlsplit(self.path).path
                if not ruta.startswith(prefijo + "/"):
                    return super().do_GET()
                recurso = ruta[len(prefijo) + 1:]
                if recurso == "":
                    return self.enviar("text/html; charset=utf-8", b"<!doctype html><title>Evaluacion local</title>")
                if recurso == "evaluacion.mjs":
                    return self.enviar("text/javascript", Path(__file__).with_name("medir_navegador.mjs").read_bytes())
                tipo, _, identidad = recurso.partition("/")
                caso = indice.get(identidad)
                if caso and tipo == "foto":
                    return self.enviar("image/jpeg", fotos.read(caso["original"]))
                if caso and tipo == "mascara" and caso["mascara"]:
                    return self.enviar("image/png", (RAIZ / caso["mascara"]).read_bytes())
                self.send_error(404)

        with ThreadingHTTPServer(("127.0.0.1", 0), Estudio) as servidor:
            hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
            hilo.start()
            try:
                yield f"http://127.0.0.1:{servidor.server_port}{prefijo}/"
            finally:
                servidor.shutdown()
                hilo.join()


def abrir_navegador(playwright, **opciones):
    try:
        return playwright.chromium.launch(**opciones)
    except Error:
        # En Windows la demo también se puede verificar con el Edge instalado.
        return playwright.chromium.launch(channel="msedge", **opciones)


def medir_todos():
    casos = json.loads(MANIFIESTO.read_text(encoding="utf-8"))["casos"]
    resultados = []
    with servidor_estudio(casos) as base, sync_playwright() as p, abrir_navegador(p) as navegador:
        pagina = navegador.new_page()
        pagina.goto(base)
        pagina.evaluate("async () => { window.medirCaso = (await import('./evaluacion.mjs')).medirCaso; }")
        for i, caso in enumerate(casos):
            datos = pagina.evaluate("caso => medirCaso(caso)", {
                "id": caso["id"], "mascara": bool(caso["mascara"]), "dimensiones": caso["dimensiones"],
            })
            resultados.append({"id": caso["id"], **datos})
            if (i + 1) % 20 == 0 or i + 1 == len(casos):
                print(f"{i + 1}/{len(casos)} originales medidos", flush=True)
    temporal = SALIDA.with_suffix(".tmp")
    temporal.write_text(json.dumps(resultados, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporal.replace(SALIDA)
    print(f"Mediciones guardadas en {SALIDA.name}", flush=True)


if __name__ == "__main__":
    medir_todos()
