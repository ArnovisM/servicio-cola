import pytest

from servicio.errores import MensajeInvalido
from servicio.modelos import Mensaje


def test_mensaje_valido():
    mensaje = Mensaje.desde_json(b'{"message_id": "m-1", "post_id": 1}', "c-1")
    assert mensaje == Mensaje("m-1", 1, "c-1")


@pytest.mark.parametrize(
    "cuerpo",
    [
        b"hola",
        b"\xff\xfe\xfa",
        b"[]",
        b"{}",
        b'{"message_id": "m-1"}',
        b'{"message_id": "", "post_id": 1}',
        b'{"message_id": 5, "post_id": 1}',
        b'{"message_id": "m-1", "post_id": "1"}',
        b'{"message_id": "m-1", "post_id": true}',
        b'{"message_id": "m-1", "post_id": 0}',
    ],
)
def test_mensaje_invalido(cuerpo):
    with pytest.raises(MensajeInvalido):
        Mensaje.desde_json(cuerpo, "c-1")
