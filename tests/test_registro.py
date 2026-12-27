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


def test_un_texto_que_no_es_utf8_no_pierde_el_log():
    with registro.contexto_mensaje("c-1"):
        registro.message_id.set("ñ\ud800")
        linea = registro.FormatoJson().format(logging.makeLogRecord({"msg": "evento_x"}))
    linea.encode("utf-8")  # stdout fallaría aquí y el log se perdería
    assert "ñ" in linea
    assert json.loads(linea)["message_id"] == "ñ\ud800"
