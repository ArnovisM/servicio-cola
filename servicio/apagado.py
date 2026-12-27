"""Aviso de parada que un manejador de señales puede activar sin bloquearse."""

import time

TRAMO = 0.1


class Apagado:
    """Se usa como threading.Event, pero sin candados.

    Python ejecuta el manejador en el hilo principal, en medio de lo que esté haciendo.
    Si interrumpe a Event.wait() mientras tiene su candado, Event.set() espera ese mismo
    candado para siempre. Aquí set() solo asigna un valor.
    """

    def __init__(self) -> None:
        self._pedido = False

    def set(self) -> None:
        self._pedido = True

    def is_set(self) -> bool:
        return self._pedido

    def wait(self, segundos: float) -> bool:
        """Espera en tramos cortos: la señal se nota en 0.1 s como mucho."""
        limite = time.monotonic() + segundos
        while not self._pedido and (resta := limite - time.monotonic()) > 0:
            time.sleep(min(resta, TRAMO))
        return self._pedido
