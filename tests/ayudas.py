"""Dobles de prueba: ni red real ni esperas reales."""

import json
import sqlite3

import requests

from servicio.apagado import Apagado
from servicio.config import Config

POST = {"userId": 1, "id": 1, "title": "t", "body": "b"}
CONFIG = Config.desde_entorno({"RABBITMQ_USER": "u", "RABBITMQ_PASSWORD": "p"})


def respuesta(estado, cuerpo=None, **cabeceras):
    r = requests.Response()
    r.status_code = estado
    r._content = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
    r.headers.update({k.replace("_", "-"): v for k, v in cabeceras.items()})
    return r


class SesionFalsa:
    """Devuelve las respuestas en orden y repite la última."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = []
        self.al_llamar = lambda: None

    def get(self, url, **opciones):
        self.llamadas.append((url, opciones))
        self.al_llamar()
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        if isinstance(r, Exception):
            raise r
        return r


class EventoFalso(Apagado):
    """Anota las esperas sin esperar. Con detener=True, SIGTERM llega en la primera."""

    def __init__(self, detener=False):
        super().__init__()
        self.detener = detener
        self.esperas = []

    def wait(self, timeout=None):
        self.esperas.append(timeout)
        if self.detener:
            self.set()
        return self.is_set()

    def clear(self):
        self._pedido = False


def filas(ruta):
    """Lee con otra conexión: solo ve lo que ya tiene commit."""
    con = sqlite3.connect(ruta)
    try:
        return con.execute(
            "SELECT message_id, post_id, correlation_id, estado, datos FROM resultados"
        ).fetchall()
    finally:
        con.close()
