from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import app.main as main_module

pytestmark = pytest.mark.unit


def test_lifespan_cierra_el_cliente_de_mongo_al_apagar(monkeypatch):
    cliente = AsyncMock()
    monkeypatch.setattr(main_module, "client", cliente)

    with TestClient(main_module.app) as test_client:
        assert test_client.get("/").status_code == 200
        cliente.close.assert_not_awaited()

    cliente.close.assert_awaited_once()


def test_root_devuelve_estado_ok():
    response = TestClient(main_module.app).get("/")

    assert response.json() == {
        "status": "ok",
        "message": "Estructura base configurada y en línea.",
    }
