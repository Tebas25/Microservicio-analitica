"""Configuración compartida de las pruebas.

Garantías:
- Ninguna prueba usa la base real: la conexión se reemplaza por un Mongo falso
  en memoria (``test/fake_mongo.py``) y cada prueba parte de una base vacía.
- Ninguna prueba abre una conexión de red. Si algo intenta resolver un host o
  conectarse, falla al instante con un mensaje claro en lugar de quedarse
  esperando (que es lo que provocaba el cuelgue en ``getaddrinfo``).
"""

import os
import socket

# Debe ir ANTES de importar ``app``: ``app.core.config`` lee esta variable al
# importarse y ``load_dotenv`` no pisa una variable que ya existe. Se fuerza
# para que nunca se use la cadena de conexión real del .env.
os.environ["CONNECTION_STRING"] = "mongodb://sin-red.invalid:27017"

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.session import get_databse  # noqa: E402
from app.main import app  # noqa: E402

from .fake_mongo import FakeDatabase  # noqa: E402


_LOCALES = {"localhost", "127.0.0.1", "::1", "", None}


def _es_local(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode(errors="ignore")
    return host in _LOCALES


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Bloquea la resolución de DNS y las conexiones hacia fuera de esta máquina.

    El loopback (127.0.0.1 / ::1 / localhost) sí se permite: en Windows asyncio
    crea su event loop con un par de sockets conectados por loopback, y sin esto
    ninguna prueba asíncrona podría arrancar.
    """

    def _error():
        return RuntimeError(
            "Las pruebas no pueden usar la red. Usa la fixture 'fake_db' "
            "en lugar de la base real."
        )

    getaddrinfo = socket.getaddrinfo
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def _getaddrinfo(host, *args, **kwargs):
        if not _es_local(host):
            raise _error()
        return getaddrinfo(host, *args, **kwargs)

    def _connect(self, address, *args, **kwargs):
        if not _es_local(address[0] if isinstance(address, tuple) else address):
            raise _error()
        return connect(self, address, *args, **kwargs)

    def _connect_ex(self, address, *args, **kwargs):
        if not _es_local(address[0] if isinstance(address, tuple) else address):
            raise _error()
        return connect_ex(self, address, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", _getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", _connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _connect_ex)


@pytest.fixture
def fake_db() -> FakeDatabase:
    """Base de datos falsa y vacía, nueva en cada prueba."""
    return FakeDatabase()


@pytest.fixture
async def async_client(fake_db):
    """Cliente HTTP contra la app, con la base inyectada reemplazada por la falsa."""
    app.dependency_overrides[get_databse] = lambda: fake_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_databse, None)
