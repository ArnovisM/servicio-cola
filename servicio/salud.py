"""Endpoints de salud. El hilo HTTP solo lee EstadoSalud; nunca toca RabbitMQ ni SQLite."""

import json
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


@dataclass
class EstadoSalud:
    broker: bool = False
    base: bool = False
    ultimo_ciclo: float = field(default_factory=time.monotonic)

    def latir(self) -> None:
        """El bucle principal avisa que sigue avanzando."""
        self.ultimo_ciclo = time.monotonic()


def iniciar_servidor(estado: EstadoSalud, puerto: int, umbral: float) -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            segundos = time.monotonic() - estado.ultimo_ciclo
            avanza = segundos < umbral
            if self.path == "/health/live":
                sano, datos = avanza, {"segundos_sin_avanzar": round(segundos, 1)}
            elif self.path == "/health/ready":
                datos = {"bucle": avanza, "broker": estado.broker, "base": estado.base}
                sano = all(datos.values())
            else:
                self.send_error(404)
                return
            cuerpo = json.dumps(datos).encode()
            self.send_response(200 if sano else 503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *args: object) -> None:
            """Sin log por consulta: el HEALTHCHECK llenaría la salida."""

    servidor = ThreadingHTTPServer(("", puerto), Manejador)
    # daemon: este hilo no impide que el proceso termine.
    Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor
