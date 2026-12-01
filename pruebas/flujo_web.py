"""Comprueba la demo completa en Chromium de escritorio y con un perfil Android emulado."""

import io
import tempfile
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from entrenamiento.medir import abrir_navegador
from iniciar import APP, Archivos


class Silencioso(Archivos):
    def log_message(self, *args):
        pass


def probar(contexto, base, movil, capturas):
    solicitudes = []
    errores = []
    contexto.on("request", lambda r: solicitudes.append((r.method, r.url)))
    pagina = contexto.new_page()
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pagina.goto(base)
    pagina.get_by_role("heading", name="Análisis de la conjuntiva").wait_for()
    assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Desbordamiento en la página"
    nombre = "movil" if movil else "escritorio"
    if movil:
        assert not pagina.evaluate("window.isSecureContext"), "Se esperaba HTTP como al conectar desde la Wi-Fi"
    ejemplo = pagina.locator("#usar-ejemplo")
    expect(ejemplo).to_be_visible()
    pagina.screenshot(path=str(capturas / f"{nombre}-inicio.png"), full_page=True)
    ejemplo.click()
    resultado = pagina.locator("#estimacion")
    expect(resultado).to_have_text("Estimación no concluyente", timeout=60_000)
    expect(pagina.locator("#valor-a")).not_to_have_text("—")
    expect(pagina.locator("#panel-histograma")).to_be_visible()
    expect(pagina.locator("#razon-estimacion")).to_contain_text("altitud")
    valor_ejemplo = pagina.locator("#valor-a").inner_text()
    alternar, contorno = pagina.locator("#alternar-contorno"), pagina.locator("#contorno")
    expect(contorno).to_be_visible()
    assert contorno.evaluate("""c => {
        const a = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        return a.some((v, i) => i % 4 === 3 && v > 0);
    }"""), "El contorno dibujado está vacío"
    alternar.click()
    expect(contorno).to_be_hidden()
    alternar.click()
    expect(contorno).to_be_visible()
    assert pagina.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pagina.screenshot(path=str(capturas / f"{nombre}-resultado.png"), full_page=True)
    pagina.locator("#quitar").click()
    expect(pagina.locator("#resultados")).to_be_hidden()

    entrada = "#camara-nativa" if movil else "#archivo"
    if movil:
        expect(pagina.locator(entrada)).to_have_attribute("capture", "environment")
        expect(pagina.locator("#tomar")).to_be_visible()
    with pagina.expect_file_chooser() as mostrar_selector:
        pagina.locator("#tomar" if movil else "#elegir").click()
    selector = mostrar_selector.value
    assert selector.element.get_attribute("id") == entrada[1:]
    selector.set_files({
        "name": "mi-foto-local.jpg", "mimeType": "image/jpeg", "buffer": (APP / "ejemplo.jpg").read_bytes(),
    })
    expect(pagina.locator("#resultados")).to_be_visible(timeout=60_000)
    expect(resultado).to_have_text("Estimación no concluyente", timeout=60_000)
    expect(pagina.locator("#valor-a")).to_have_text(valor_ejemplo)
    expect(pagina.locator("#nombre-foto")).to_contain_text("mi-foto-local.jpg")
    pagina.locator("#quitar").click()
    uniforme = io.BytesIO()
    Image.new("RGB", (320, 240), (126, 126, 126)).save(uniforme, format="PNG")
    pagina.locator("#archivo").set_input_files({
        "name": "captura-plana.png", "mimeType": "image/png", "buffer": uniforme.getvalue(),
    })
    expect(pagina.locator("#motivos")).to_be_visible(timeout=60_000)
    expect(resultado).to_have_text("Estimación no concluyente")
    pagina.locator("#quitar").click()
    expect(pagina.locator("#resultados")).to_be_hidden()
    assert not errores, errores
    for metodo, destino in solicitudes:
        url = urlparse(destino)
        if url.scheme in {"http", "https"}:
            assert metodo in {"GET", "HEAD"} and url.netloc == urlparse(base).netloc, (metodo, destino)
            assert "mi-foto-local" not in destino and "captura-plana" not in destino, destino
    print(f"{nombre}: ejemplo, contorno, color, entrada de archivo, privacidad y rechazo verificados.")


def main():
    assert (APP / "modelos" / "conjuntiva.onnx").is_file(), "Falta el modelo entrenado"
    assert (APP / "interfaz.mjs").is_file(), "Falta la interfaz"
    capturas = Path(tempfile.mkdtemp(prefix="anemia-verificacion-"))
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=str(APP))) as servidor:
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        try:
            argumentos = ["--host-resolver-rules=MAP demo-wifi.test 127.0.0.1", "--no-proxy-server"]
            with sync_playwright() as p, abrir_navegador(p, args=argumentos) as navegador:
                print(f"Motor Chromium {navegador.version}", flush=True)
                for movil in (False, True):
                    host = "demo-wifi.test" if movil else "127.0.0.1"
                    base = f"http://{host}:{servidor.server_port}/"
                    perfil = p.devices["Pixel 7"] if movil else {"viewport": {"width": 1366, "height": 880}}
                    with navegador.new_context(**perfil) as contexto:
                        probar(contexto, base, movil, capturas)
        finally:
            servidor.shutdown()
            hilo.join()
    print(f"Capturas de comprobación: {capturas}")


if __name__ == "__main__":
    main()
