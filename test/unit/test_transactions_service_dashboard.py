from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from app.schemas.transacciones_dto import (
    TransactionsDashboardDTO,
    TransactionsPageDTO,
)
from app.services.transaccion_service import TransactionsService

pytestmark = pytest.mark.unit

INICIO = datetime(2026, 9, 1, tzinfo=timezone.utc)
FIN = datetime(2026, 9, 30, tzinfo=timezone.utc)


def _datos_dashboard(**override):
    data = {
        "kpis": [{"_id": None, "total_ingresos": 23.5, "total_pedidos": 3}],
        "por_dia": [
            {"_id": "2026-09-01", "pedidos": 2, "ingresos": 18.004},
            {"_id": "2026-09-02", "pedidos": 1, "ingresos": 5.5},
        ],
        "por_hora": [{"_id": 10, "pedidos": 2}, {"_id": 22, "pedidos": 1}],
        "ranking": [
            {"_id": "Ron", "pedidos": 2, "ingresos": 18.0},
            {"_id": "Vodka", "pedidos": 1, "ingresos": 5.5},
        ],
    }
    data.update(override)
    return data


async def test_obtain_dashboard_pide_los_datos_al_repositorio():
    repo = AsyncMock()
    repo.obtain_dashboard.return_value = _datos_dashboard()

    await TransactionsService(repo).obtain_dashboard(
        "COBOT-01", INICIO, FIN, "America/Guayaquil"
    )

    repo.obtain_dashboard.assert_awaited_once_with(
        "COBOT-01", INICIO, FIN, "America/Guayaquil"
    )


async def test_obtain_dashboard_arma_el_dto_completo():
    repo = AsyncMock()
    repo.obtain_dashboard.return_value = _datos_dashboard()

    result = await TransactionsService(repo).obtain_dashboard(
        "COBOT-01", INICIO, FIN, "UTC"
    )

    assert isinstance(result, TransactionsDashboardDTO)
    assert result.kpis.total_ingresos == 23.5
    assert result.kpis.total_pedidos == 3
    assert result.kpis.ticket_promedio == 7.83
    assert [(d.dia, d.pedidos) for d in result.por_dia] == [
        ("2026-09-01", 2),
        ("2026-09-02", 1),
    ]
    assert [(h.hora, h.pedidos) for h in result.por_hora] == [(10, 2), (22, 1)]
    assert [(b.bebida, b.pedidos, b.ingresos) for b in result.ranking_bebidas] == [
        ("Ron", 2, 18.0),
        ("Vodka", 1, 5.5),
    ]


async def test_obtain_dashboard_redondea_ingresos_a_2_decimales():
    repo = AsyncMock()
    repo.obtain_dashboard.return_value = _datos_dashboard(
        kpis=[{"_id": None, "total_ingresos": 10.0049, "total_pedidos": 1}],
        ranking=[{"_id": "Ron", "pedidos": 1, "ingresos": 3.14159}],
    )

    result = await TransactionsService(repo).obtain_dashboard("C", INICIO, FIN, "UTC")

    assert result.kpis.total_ingresos == 10.0
    assert result.por_dia[0].ingresos == 18.0
    assert result.ranking_bebidas[0].ingresos == 3.14


async def test_obtain_dashboard_sin_kpis_devuelve_ceros():
    repo = AsyncMock()
    repo.obtain_dashboard.return_value = {
        "kpis": [],
        "por_dia": [],
        "por_hora": [],
        "ranking": [],
    }

    result = await TransactionsService(repo).obtain_dashboard("C", INICIO, FIN, "UTC")

    assert result.kpis.total_ingresos == 0.0
    assert result.kpis.total_pedidos == 0
    assert result.kpis.ticket_promedio == 0.0
    assert result.por_dia == []
    assert result.por_hora == []
    assert result.ranking_bebidas == []


async def test_obtain_dashboard_ticket_promedio_con_cero_pedidos_no_divide():
    repo = AsyncMock()
    repo.obtain_dashboard.return_value = _datos_dashboard(
        kpis=[{"_id": None, "total_ingresos": 0.0, "total_pedidos": 0}]
    )

    result = await TransactionsService(repo).obtain_dashboard("C", INICIO, FIN, "UTC")

    assert result.kpis.ticket_promedio == 0.0


async def test_get_transactions_page_pasa_los_filtros_al_repositorio():
    repo = AsyncMock()
    repo.get_transactions_page.return_value = (0, [])

    await TransactionsService(repo).get_transactions_page("C", INICIO, FIN, 30, 10)

    repo.get_transactions_page.assert_awaited_once_with("C", INICIO, FIN, 30, 10)


async def test_get_transactions_page_convierte_los_items_a_dto():
    repo = AsyncMock()
    repo.get_transactions_page.return_value = (
        42,
        [
            {"fecha": datetime(2026, 9, 2, 12, 0), "item": "Ron", "ingreso": 10.0},
            {"fecha": datetime(2026, 9, 1, 12, 0), "item": "Gin", "ingreso": 7.5},
        ],
    )

    result = await TransactionsService(repo).get_transactions_page(
        "C", None, None, 0, 15
    )

    assert isinstance(result, TransactionsPageDTO)
    assert result.total == 42
    assert [i.item for i in result.items] == ["Ron", "Gin"]
    assert result.items[0].ingreso == 10.0


async def test_get_transactions_page_sin_resultados():
    repo = AsyncMock()
    repo.get_transactions_page.return_value = (0, [])

    result = await TransactionsService(repo).get_transactions_page(
        "C", None, None, 0, 15
    )

    assert result.total == 0
    assert result.items == []


async def test_transaction_item_serializa_la_fecha_sin_zona_como_utc():
    repo = AsyncMock()
    repo.get_transactions_page.return_value = (
        1,
        [{"fecha": datetime(2026, 9, 2, 12, 0), "item": "Ron", "ingreso": 10.0}],
    )

    result = await TransactionsService(repo).get_transactions_page(
        "C", None, None, 0, 15
    )

    assert result.model_dump()["items"][0]["fecha"] == "2026-09-02T12:00:00+00:00"


async def test_transaction_item_conserva_la_zona_si_ya_la_tiene():
    repo = AsyncMock()
    repo.get_transactions_page.return_value = (
        1,
        [
            {
                "fecha": datetime(2026, 9, 2, 12, 0, tzinfo=timezone.utc),
                "item": "Ron",
                "ingreso": 10.0,
            }
        ],
    )

    result = await TransactionsService(repo).get_transactions_page(
        "C", None, None, 0, 15
    )

    assert result.model_dump()["items"][0]["fecha"] == "2026-09-02T12:00:00+00:00"
