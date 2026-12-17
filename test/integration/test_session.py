import socket

import pytest

from app.db.session import get_databse
from app.main import app

pytestmark = pytest.mark.integration


def test_get_db_return():
    # No abre conexión: el cliente de pymongo conecta de forma perezosa.
    db = get_databse()
    assert db is not None
    assert db.name == "dbAnaliticaDesarrollo"


def test_get_db_devuelve_siempre_la_misma_instancia():
    assert get_databse() is get_databse()


async def test_async_client_reemplaza_la_base_por_la_falsa(async_client, fake_db):
    # La fixture async_client inyecta la base falsa en lugar de la real.
    assert app.dependency_overrides[get_databse]() is fake_db


async def test_la_base_falsa_se_limpia_entre_pruebas_a(fake_db):
    await fake_db.get_collection("transacciones").insert_one({"x": 1})
    assert await fake_db.get_collection("transacciones").count_documents({}) == 1


async def test_la_base_falsa_se_limpia_entre_pruebas_b(fake_db):
    # Si la base se compartiera entre pruebas, aquí habría 1 documento.
    assert await fake_db.get_collection("transacciones").count_documents({}) == 0


async def test_override_se_retira_al_terminar(async_client):
    # Mientras la fixture está activa, el override existe.
    assert get_databse in app.dependency_overrides


def test_override_no_queda_activo_fuera_de_la_fixture():
    assert get_databse not in app.dependency_overrides


def test_las_pruebas_no_pueden_usar_la_red():
    with pytest.raises(RuntimeError, match="no pueden usar la red"):
        socket.getaddrinfo("mongo-tita", 27017)


def test_las_pruebas_no_pueden_abrir_conexiones_hacia_fuera():
    with socket.socket() as sock:
        with pytest.raises(RuntimeError, match="no pueden usar la red"):
            sock.connect(("10.255.255.1", 27017))
        with pytest.raises(RuntimeError, match="no pueden usar la red"):
            sock.connect_ex(("mongo-tita", 27017))


def test_el_loopback_sigue_permitido_para_que_asyncio_cree_su_event_loop():
    # En Windows asyncio conecta un par de sockets por 127.0.0.1.
    with socket.socket() as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(1)
        with socket.socket() as cliente:
            cliente.connect(servidor.getsockname())

    assert socket.getaddrinfo("localhost", 80)
