"""Abre la demo estática. Para el teléfono, usa --red en la misma red Wi-Fi."""

import argparse
import ipaddress
import socket
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


APP = Path(__file__).resolve().parent / "app"


class Archivos(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".mjs": "text/javascript", ".wasm": "application/wasm",
                      ".onnx": "application/octet-stream"}

    def list_directory(self, path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()


def direcciones_red():
    entradas = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    direcciones = {ipaddress.ip_address(info[4][0]) for info in entradas}
    return sorted(ip for ip in direcciones if ip.is_private and not ip.is_loopback and not ip.is_link_local)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--red", action="store_true", help="Permitir conexiones desde tu red local")
    parser.add_argument("--puerto", type=int, default=8765, help="Puerto HTTP (0 elige uno libre)")
    parser.add_argument("--sin-abrir", action="store_true", help="Iniciar sin abrir el navegador")
    args = parser.parse_args()
    if not 0 <= args.puerto <= 65535:
        parser.error("El puerto debe estar entre 0 y 65535")
    anfitrion = "0.0.0.0" if args.red else "127.0.0.1"
    handler = partial(Archivos, directory=str(APP))
    try:
        servidor = ThreadingHTTPServer((anfitrion, args.puerto), handler)
    except OSError as error:
        # Otra aplicación puede estar usando el puerto sugerido.
        if error.errno not in {48, 98, 10048}:
            raise
        servidor = ThreadingHTTPServer((anfitrion, 0), handler)
    with servidor:
        puerto = servidor.server_port
        local = f"http://127.0.0.1:{puerto}/"
        print(f"Demo en este equipo: {local}", flush=True)
        if args.red:
            for ip in direcciones_red():
                print(f"En tu teléfono, con la misma Wi-Fi: http://{ip}:{puerto}/", flush=True)
        print("Mantén esta ventana abierta. Ctrl+C cierra el servidor.", flush=True)
        if not args.sin_abrir:
            webbrowser.open(local)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
