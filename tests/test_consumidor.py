"""Flujo completo: consumidor, procesador, cliente y SQLite reales.

Solo son falsos el canal de RabbitMQ, la sesión HTTP y las esperas.
"""

import json
import logging
from types import SimpleNamespace

import pytest
from pika.exceptions import AMQPConnectionError, ConnectionClosedByBroker

from servicio import consumidor, registro
from servicio.cliente_api import ClienteApi
from servicio.consumidor import Consumidor
from servicio.procesador import Procesador
from servicio.repositorio import Repositorio
from servicio.salud import EstadoSalud
from tests.ayudas import CONFIG, POST, EventoFalso, SesionFalsa, filas, respuesta

M1 = json.dumps({"message_id": "m-1", "post_id": 1}).encode()


class CanalFalso:
    """Entrega los mensajes y después simula SIGTERM para cerrar el bucle."""

    def __init__(self, entorno, mensajes, correlation_id):
        self.entorno, self.mensajes, self.correlation_id = entorno, mensajes, correlation_id

    def exchange_declare(self, *a, **k): ...
    def queue_declare(self, *a, **k): ...
    def queue_bind(self, *a, **k): ...
    def basic_qos(self, prefetch_count):
        assert prefetch_count == 1

    def consume(self, cola, inactivity_timeout):
        for tag, cuerpo in enumerate(self.mensajes, 1):
            if cuerpo is None:  # un ciclo sin mensajes
                yield None, None, None
                continue
            propiedades = SimpleNamespace(correlation_id=self.correlation_id)
            yield SimpleNamespace(delivery_tag=tag), propiedades, cuerpo
        self.entorno.detener.set()
        yield None, None, None

    def basic_ack(self, delivery_tag):
        if self.entorno.falla_ack:
            raise self.entorno.falla_ack.pop()
        # Las filas visibles en este instante prueban que el commit fue antes.
        self.entorno.eventos.append(("ack", len(filas(self.entorno.ruta))))

    def basic_nack(self, delivery_tag, requeue):
        self.entorno.eventos.append(
            ("reencolar" if requeue else "dlq", len(filas(self.entorno.ruta)))
        )


class Entorno:
    def __init__(self, ruta, *respuestas, sigterm_en_espera=False):
        self.ruta = ruta
        self.eventos, self.falla_ack, self.fallas_conexion = [], [], []
        self.detener = EventoFalso(sigterm_en_espera)
        self.sesion = SesionFalsa(*respuestas)
        self.repo = Repositorio(str(ruta), 0.01)
        self.salud = EstadoSalud()
        self.cliente = ClienteApi(CONFIG, self.detener, self.sesion, azar=lambda a, b: 0)

    def ejecutar(self, *entregas, correlation_id="c-1"):
        """Cada entrega es la lista de mensajes que da una conexión."""
        pendientes = list(entregas)

        def conectar(config):
            if self.fallas_conexion:
                raise self.fallas_conexion.pop()
            canal = CanalFalso(self, pendientes.pop(0), correlation_id)
            return SimpleNamespace(channel=lambda: canal, is_open=False)

        Consumidor(
            CONFIG,
            Procesador(self.repo, self.cliente),
            self.repo,
            self.salud,
            self.detener,
            conectar,
        ).ejecutar()


@pytest.fixture
def crear(tmp_path):
    entornos = []

    def _crear(*respuestas, **opciones):
        entornos.append(Entorno(tmp_path / "r.db", *respuestas, **opciones))
        return entornos[-1]

    yield _crear
    for e in entornos:
        e.repo.cerrar()


def test_flujo_principal_hace_commit_y_despues_ack(crear):
    e = crear(respuesta(200, POST))
    e.ejecutar([M1])
    assert e.eventos == [("ack", 1)]
    assert filas(e.ruta)[0][:4] == ("m-1", 1, "c-1", "EXITO")


def test_error_de_negocio_se_guarda_con_una_llamada(crear):
    e = crear(respuesta(404, {}))
    e.ejecutar([M1])
    assert e.eventos == [("ack", 1)]
    assert filas(e.ruta)[0][3] == "NO_ENCONTRADO"
    assert len(e.sesion.llamadas) == 1


def test_error_tecnico_agota_reintentos_y_va_a_la_dlq(crear):
    e = crear(respuesta(503))
    e.ejecutar([M1])
    assert e.eventos == [("dlq", 0)]
    assert len(e.sesion.llamadas) == 4


def test_mensaje_invalido_va_a_la_dlq_sin_llamar_a_la_api(crear):
    e = crear(respuesta(200, POST))
    e.ejecutar([b"hola"])
    assert e.eventos == [("dlq", 0)]
    assert e.sesion.llamadas == []


def test_mismo_mensaje_dos_veces_deja_una_fila(crear):
    e = crear(respuesta(200, POST))
    e.ejecutar([M1, M1])
    assert e.eventos == [("ack", 1), ("ack", 1)]
    assert len(e.sesion.llamadas) == 1


def test_una_falla_tecnica_no_impide_reprocesar(crear):
    e = crear(*[respuesta(500)] * 4, respuesta(200, POST))
    e.ejecutar([M1, M1])
    assert e.eventos == [("dlq", 0), ("ack", 1)]


def test_sigterm_durante_la_espera_devuelve_el_mensaje(crear):
    e = crear(respuesta(500), sigterm_en_espera=True)
    e.ejecutar([M1])
    assert e.eventos == [("reencolar", 0)]
    assert len(e.sesion.llamadas) == 1


def test_sigterm_durante_la_llamada_termina_y_no_toma_otro(crear):
    e = crear(respuesta(200, POST))
    e.sesion.al_llamar = e.detener.set
    e.ejecutar([M1, M1.replace(b"m-1", b"m-2")])
    assert e.eventos == [("ack", 1)]
    assert len(e.sesion.llamadas) == 1


def test_conexion_perdida_entre_commit_y_ack(crear):
    e = crear(respuesta(200, POST))
    e.falla_ack = [ConnectionClosedByBroker(320, "reinicio")]
    e.ejecutar([M1], [M1])  # RabbitMQ lo reentrega en la segunda conexión
    assert e.eventos == [("ack", 1)]
    assert len(e.sesion.llamadas) == 1


def test_base_bloqueada_reencola_y_queda_no_listo(crear):
    e = crear(respuesta(200, POST))
    otro = Repositorio(str(e.ruta), 1)
    otro._conexion.execute("BEGIN IMMEDIATE")  # bloquea escrituras, permite leer
    estados = []
    e.detener.wait = lambda s: estados.append((s, e.salud.base))
    e.ejecutar([M1])
    otro.cerrar()
    assert e.eventos == [("reencolar", 0)]
    assert estados[0] == (5, False)


def test_excepcion_no_prevista_va_a_la_dlq_con_traza(crear, caplog):
    e = crear(RuntimeError("bug"))
    e.ejecutar([M1])
    assert e.eventos == [("dlq", 0)]
    assert any(r.exc_info and r.levelno == logging.ERROR for r in caplog.records)


def test_reconecta_con_espera_creciente(crear):
    e = crear(respuesta(200, POST))
    e.fallas_conexion = [AMQPConnectionError(), OSError(), AMQPConnectionError()]
    e.ejecutar([M1])
    assert e.detener.esperas == [1, 2, 4]
    assert e.eventos == [("ack", 1)]


def test_genera_correlation_id_si_falta(crear):
    e = crear(respuesta(200, POST))
    e.ejecutar([M1], correlation_id=None)
    guardado = filas(e.ruta)[0][2]
    assert len(guardado) == 36
    assert e.sesion.llamadas[0][1]["headers"]["X-Correlation-ID"] == guardado


def test_correlation_id_generado_se_conserva_en_la_reentrega(crear):
    e = crear(respuesta(500), respuesta(200, POST), sigterm_en_espera=True)
    e.ejecutar([M1], correlation_id=None)  # SIGTERM: el mensaje vuelve a la cola
    e.detener.detener = False
    e.detener.clear()
    e.ejecutar([M1], correlation_id=None)
    primero, segundo = [o["headers"]["X-Correlation-ID"] for _, o in e.sesion.llamadas]
    assert primero == segundo == filas(e.ruta)[0][2]


def test_sin_mensajes_tambien_detecta_la_base_bloqueada(crear):
    e = crear()
    e.salud.base = True
    otro = Repositorio(str(e.ruta), 1)
    otro._conexion.execute("BEGIN IMMEDIATE")
    e.ejecutar([None])
    otro.cerrar()
    assert e.salud.base is False


def test_las_colas_son_durables_y_la_principal_apunta_a_la_dlq():
    colas = {}
    canal = SimpleNamespace(
        exchange_declare=lambda nombre, **k: colas.update({nombre: k}),
        queue_declare=lambda nombre, **k: colas.update({nombre: k}),
        queue_bind=lambda cola, exchange, routing_key: colas.update(
            enlace=(cola, exchange, routing_key)
        ),
    )
    consumidor.declarar_colas(canal, "posts")
    assert all(colas[n]["durable"] for n in ("posts", "posts.dlq", "posts.dlx"))
    assert colas["posts"]["arguments"]["x-dead-letter-exchange"] == "posts.dlx"
    assert colas["posts"]["arguments"]["x-dead-letter-routing-key"] == "posts.dlq"
    assert colas["enlace"] == ("posts.dlq", "posts.dlx", "posts.dlq")


def test_la_conexion_pide_el_heartbeat_configurado(monkeypatch):
    monkeypatch.setattr(consumidor.pika, "BlockingConnection", lambda parametros: parametros)
    assert consumidor.conectar(CONFIG).heartbeat == 120


def test_ready_no_depende_de_la_api_cuando_la_base_se_recupera(crear):
    e = crear(respuesta(200, POST), respuesta(500))
    otro = Repositorio(str(e.ruta), 1)
    otro._conexion.execute("BEGIN IMMEDIATE")
    esperar = e.detener.wait

    def la_base_se_recupera_en_la_pausa(segundos):
        if segundos == consumidor.ESPERA_BASE_CAIDA:
            otro._conexion.rollback()
        return esperar(segundos)

    e.detener.wait = la_base_se_recupera_en_la_pausa
    e.ejecutar([M1, M1])  # en la reentrega la base está sana y la API, caída
    otro.cerrar()
    assert e.eventos == [("reencolar", 0), ("dlq", 0)]
    assert e.salud.base is True


def test_los_logs_de_un_mensaje_invalido_llevan_su_message_id(crear):
    vistos = {}
    manejador = logging.Handler()
    manejador.emit = lambda r: vistos.update({r.getMessage(): registro.message_id.get()})
    raiz = logging.getLogger("servicio")
    raiz.addHandler(manejador)
    raiz.setLevel(logging.INFO)
    try:
        crear().ejecutar([b'{"message_id": "abc", "post_id": "1"}'])
    finally:
        raiz.removeHandler(manejador)
        raiz.setLevel(logging.NOTSET)
    assert vistos["mensaje_invalido"] == vistos["mensaje_terminado"] == "abc"


def test_la_desconexion_antes_del_ack_se_registra_con_los_datos_del_mensaje(crear):
    vistos = []
    manejador = logging.Handler()
    manejador.emit = lambda r: vistos.append(
        (r.getMessage(), registro.correlation_id.get(), registro.message_id.get())
    )
    log = logging.getLogger("servicio.consumidor")
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    try:
        e = crear(respuesta(200, POST))
        e.fallas_conexion = [AMQPConnectionError()]  # antes de recibir ningún mensaje
        e.falla_ack = [ConnectionClosedByBroker(320, "reinicio")]
        e.ejecutar([M1], [M1])
    finally:
        log.removeHandler(manejador)
        log.setLevel(logging.NOTSET)
    assert vistos == [
        ("broker_desconectado", None, None),
        ("broker_conectado", None, None),
        ("broker_desconectado", "c-1", "m-1"),
        ("broker_conectado", None, None),
        ("mensaje_terminado", "c-1", "m-1"),
    ]
