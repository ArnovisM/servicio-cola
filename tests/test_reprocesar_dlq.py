from types import SimpleNamespace

import pytest

from scripts.reprocesar_dlq import reprocesar


class CanalFalso:
    """Cada mensaje publicado vuelve enseguida a la DLQ, como uno malformado."""

    def __init__(self, *cuerpos, falla_al_publicar=False):
        self.dlq = list(cuerpos)
        self.falla_al_publicar = falla_al_publicar
        self.eventos = []

    def queue_declare(self, cola, passive):
        return SimpleNamespace(method=SimpleNamespace(message_count=len(self.dlq)))

    def basic_get(self, cola):
        cuerpo = self.dlq.pop(0)
        return SimpleNamespace(delivery_tag=cuerpo), SimpleNamespace(correlation_id="c-1"), cuerpo

    def basic_publish(self, exchange, cola, cuerpo, propiedades, mandatory):
        if self.falla_al_publicar:
            raise ConnectionError
        assert (propiedades.correlation_id, propiedades.delivery_mode) == ("c-1", 2)
        self.eventos.append(("publicar", cuerpo))
        self.dlq.append(cuerpo)

    def basic_ack(self, delivery_tag):
        self.eventos.append(("ack", delivery_tag))


def test_mueve_cada_mensaje_una_sola_vez():
    canal = CanalFalso(b"a", b"b")
    assert reprocesar(canal, "posts") == 2
    assert canal.eventos == [("publicar", b"a"), ("ack", b"a"), ("publicar", b"b"), ("ack", b"b")]


def test_si_falla_la_publicacion_no_hace_ack():
    canal = CanalFalso(b"a", falla_al_publicar=True)
    with pytest.raises(ConnectionError):
        reprocesar(canal, "posts")
    assert canal.eventos == []
