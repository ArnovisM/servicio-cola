import json
import logging

from servicio import registro


def escribir(**extra):
    r = logging.makeLogRecord({"msg": "evento_x", "levelname": "INFO", **extra})
    return json.loads(registro.FormatoJson().format(r))


def test_incluye_los_identificadores_solo_dentro_del_mensaje():
    with registro.contexto_mensaje("c-1"):
        registro.message_id.set("m-1")
        dentro = escribir(intento=2)
    fuera = escribir()
    assert (dentro["evento"], dentro["intento"]) == ("evento_x", 2)
    assert (dentro["correlation_id"], dentro["message_id"]) == ("c-1", "m-1")
    assert (fuera["correlation_id"], fuera["message_id"]) == (None, None)
