from datetime import datetime, timezone

import pytest

from app.repositories.eventos_repo import EventRepository
from app.repositories.transacciones_repo import TransactionsRepository
from app.schemas.eventos_dto import TipoEvento

pytestmark = pytest.mark.integration

UTC = timezone.utc


# ---------------------------------------------------------------------------
# Inserción
# ---------------------------------------------------------------------------


async def test_transactions_repository_insert(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    data = {
        "evento_id": "EVT-001",
        "cobot_id": "COBOT-01",
        "item": "Vodka",
        "ingreso": 20.0,
    }
    inserted_id = await repo.create_transaction(data)

    assert inserted_id is not None
    found = await collection.find_one({"item": "Vodka"})
    assert found is not None
    assert found["ingreso"] == 20.0
    assert str(found["_id"]) == inserted_id


async def test_event_repository_insert(fake_db):
    collection = fake_db.get_collection("eventos")
    repo = EventRepository(collection)

    data = {
        "evento_id": "EVT-001",
        "cobot_id": "COBOT-01",
        "tipo_evento": "Warning",
        "descripcion": "Nivel bajo de stock",
    }
    inserted_id = await repo.create_event(data)

    assert inserted_id is not None
    found = await collection.find_one({"tipo_evento": "Warning"})
    assert found is not None
    assert found["descripcion"] == "Nivel bajo de stock"
    assert str(found["_id"]) == inserted_id


# ---------------------------------------------------------------------------
# Métricas de ventas y ranking
# ---------------------------------------------------------------------------


async def test_transactions_repository_sales_metrics(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Ron",
                "ingreso": 10.0,
            },
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Vodka",
                "ingreso": 5.0,
            },
        ]
    )

    metrics = await repo.obtain_sales_metrics("TEST-EVT", "COBOT-01")

    assert metrics["total_sales"] == 15.0
    assert metrics["total_drinks"] == 2


async def test_transactions_repository_sales_metrics_filters_by_cobot(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Ron",
                "ingreso": 10.0,
            },
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-02",
                "item": "Vodka",
                "ingreso": 100.0,
            },
        ]
    )

    metrics = await repo.obtain_sales_metrics("TEST-EVT", "COBOT-01")

    assert metrics["total_sales"] == 10.0
    assert metrics["total_drinks"] == 1


async def test_transactions_repository_sales_metrics_filters_by_event(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {"evento_id": "EVT-A", "cobot_id": "C1", "item": "Ron", "ingreso": 10.0},
            {"evento_id": "EVT-B", "cobot_id": "C1", "item": "Ron", "ingreso": 99.0},
        ]
    )

    metrics = await repo.obtain_sales_metrics("EVT-A", "C1")

    assert metrics == {"total_sales": 10.0, "total_drinks": 1}


async def test_transactions_repository_sales_metrics_sin_datos(fake_db):
    repo = TransactionsRepository(fake_db.get_collection("transacciones"))

    metrics = await repo.obtain_sales_metrics("NO-EXISTE", "COBOT-01")

    assert metrics == {"total_sales": 0.0, "total_drinks": 0}


async def test_transactions_repository_sales_metrics_redondea_a_2_decimales(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {"evento_id": "E", "cobot_id": "C", "item": "Ron", "ingreso": 0.1},
            {"evento_id": "E", "cobot_id": "C", "item": "Ron", "ingreso": 0.2},
        ]
    )

    metrics = await repo.obtain_sales_metrics("E", "C")

    assert metrics["total_sales"] == 0.3


async def test_transactions_repository_drinks_ranking(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Ron",
                "ingreso": 10.0,
            },
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Ron",
                "ingreso": 8.0,
            },
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "item": "Vodka",
                "ingreso": 5.0,
            },
        ]
    )

    ranking = await repo.obtain_drinks_ranking("TEST-EVT", "COBOT-01")

    assert ranking[0]["_id"] == "Ron"
    assert ranking[0]["total"] == 2
    assert ranking[1]["_id"] == "Vodka"
    assert ranking[1]["total"] == 1


async def test_transactions_repository_drinks_ranking_filtra_por_cobot_y_evento(
    fake_db,
):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)

    await collection.insert_many(
        [
            {"evento_id": "E1", "cobot_id": "C1", "item": "Ron", "ingreso": 1.0},
            {"evento_id": "E1", "cobot_id": "C2", "item": "Gin", "ingreso": 1.0},
            {"evento_id": "E1", "cobot_id": "C2", "item": "Gin", "ingreso": 1.0},
            {"evento_id": "E2", "cobot_id": "C1", "item": "Vodka", "ingreso": 1.0},
            {"evento_id": "E2", "cobot_id": "C1", "item": "Vodka", "ingreso": 1.0},
        ]
    )

    ranking = await repo.obtain_drinks_ranking("E1", "C1")

    assert ranking == [{"_id": "Ron", "total": 1}]


async def test_transactions_repository_drinks_ranking_sin_datos(fake_db):
    repo = TransactionsRepository(fake_db.get_collection("transacciones"))

    assert await repo.obtain_drinks_ranking("NO-EXISTE", "COBOT-01") == []


# ---------------------------------------------------------------------------
# TransactionsRepository.obtain_dashboard
# ---------------------------------------------------------------------------
# Zona horaria usada: America/Guayaquil (UTC-5, sin horario de verano).
#   03:30Z del 1/sep  -> 22:30 del 31/ago (hora local 22)
#   15:00Z del 1/sep  -> 10:00 del  1/sep (hora local 10)
#   10:00Z del 2/sep  -> 05:00 del  2/sep (hora local 5)


def _transacciones_dashboard():
    return [
        {
            "cobot_id": "cobot-A",
            "evento_id": "E1",
            "item": "Ron",
            "ingreso": 10.0,
            "fecha": datetime(2026, 9, 1, 3, 30, tzinfo=UTC),
        },
        {
            "cobot_id": "cobot-A",
            "evento_id": "E1",
            "item": "Ron",
            "ingreso": 8.0,
            "fecha": datetime(2026, 9, 1, 15, 0, tzinfo=UTC),
        },
        {
            "cobot_id": "cobot-A",
            "evento_id": "E1",
            "item": "Vodka",
            "ingreso": 5.5,
            "fecha": datetime(2026, 9, 2, 10, 0, tzinfo=UTC),
        },
        {
            "cobot_id": "cobot-B",
            "evento_id": "E1",
            "item": "Gin",
            "ingreso": 100.0,
            "fecha": datetime(2026, 9, 1, 15, 0, tzinfo=UTC),
        },
    ]


RANGO_COMPLETO = (
    datetime(2026, 8, 1, tzinfo=UTC),
    datetime(2026, 10, 1, tzinfo=UTC),
)


async def test_transactions_repository_obtain_dashboard_kpis(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard(
        "cobot-A", *RANGO_COMPLETO, "America/Guayaquil"
    )

    assert data["kpis"] == [
        {"_id": None, "total_ingresos": 23.5, "total_pedidos": 3}
    ]


async def test_transactions_repository_obtain_dashboard_por_dia_usa_la_zona(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard(
        "cobot-A", *RANGO_COMPLETO, "America/Guayaquil"
    )

    assert data["por_dia"] == [
        {"_id": "2026-08-31", "pedidos": 1, "ingresos": 10.0},
        {"_id": "2026-09-01", "pedidos": 1, "ingresos": 8.0},
        {"_id": "2026-09-02", "pedidos": 1, "ingresos": 5.5},
    ]


async def test_transactions_repository_obtain_dashboard_por_dia_en_utc(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard("cobot-A", *RANGO_COMPLETO, "UTC")

    assert [row["_id"] for row in data["por_dia"]] == ["2026-09-01", "2026-09-02"]
    assert data["por_dia"][0]["pedidos"] == 2


async def test_transactions_repository_obtain_dashboard_por_hora(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard(
        "cobot-A", *RANGO_COMPLETO, "America/Guayaquil"
    )

    assert data["por_hora"] == [
        {"_id": 5, "pedidos": 1},
        {"_id": 10, "pedidos": 1},
        {"_id": 22, "pedidos": 1},
    ]


async def test_transactions_repository_obtain_dashboard_ranking(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard(
        "cobot-A", *RANGO_COMPLETO, "America/Guayaquil"
    )

    assert data["ranking"] == [
        {"_id": "Ron", "pedidos": 2, "ingresos": 18.0},
        {"_id": "Vodka", "pedidos": 1, "ingresos": 5.5},
    ]


async def test_transactions_repository_obtain_dashboard_respeta_el_rango(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    data = await repo.obtain_dashboard(
        "cobot-A",
        datetime(2026, 9, 1, 12, 0, tzinfo=UTC),
        datetime(2026, 9, 2, 12, 0, tzinfo=UTC),
        "UTC",
    )

    assert data["kpis"][0]["total_pedidos"] == 2
    assert data["kpis"][0]["total_ingresos"] == 13.5


async def test_transactions_repository_obtain_dashboard_rango_inclusivo(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    exacta = datetime(2026, 9, 1, 15, 0, tzinfo=UTC)
    data = await repo.obtain_dashboard("cobot-A", exacta, exacta, "UTC")

    assert data["kpis"][0]["total_pedidos"] == 1


async def test_transactions_repository_obtain_dashboard_sin_datos(fake_db):
    repo = TransactionsRepository(fake_db.get_collection("transacciones"))

    data = await repo.obtain_dashboard("cobot-A", *RANGO_COMPLETO, "UTC")

    assert data == {"kpis": [], "por_dia": [], "por_hora": [], "ranking": []}


# ---------------------------------------------------------------------------
# TransactionsRepository.get_transactions_page
# ---------------------------------------------------------------------------


def _transacciones_paginadas(cantidad=5):
    return [
        {
            "cobot_id": "cobot-A",
            "evento_id": "E1",
            "item": f"Bebida {i}",
            "ingreso": float(i),
            "fecha": datetime(2026, 9, i, 12, 0, tzinfo=UTC),
        }
        for i in range(1, cantidad + 1)
    ]


async def test_transactions_repository_page_mas_recientes_primero(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, items = await repo.get_transactions_page("cobot-A", None, None, 0, 15)

    assert total == 5
    assert [i["item"] for i in items] == [f"Bebida {n}" for n in (5, 4, 3, 2, 1)]


async def test_transactions_repository_page_skip_y_limit(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, items = await repo.get_transactions_page("cobot-A", None, None, 1, 2)

    assert total == 5
    assert [i["item"] for i in items] == ["Bebida 4", "Bebida 3"]


async def test_transactions_repository_page_skip_fuera_de_rango(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, items = await repo.get_transactions_page("cobot-A", None, None, 50, 10)

    assert total == 5
    assert items == []


async def test_transactions_repository_page_solo_devuelve_campos_del_dto(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas(1))

    _, items = await repo.get_transactions_page("cobot-A", None, None, 0, 10)

    assert set(items[0].keys()) == {"fecha", "item", "ingreso"}


async def test_transactions_repository_page_filtra_por_cobot(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_dashboard())

    total, items = await repo.get_transactions_page("cobot-B", None, None, 0, 10)

    assert total == 1
    assert items[0]["item"] == "Gin"


async def test_transactions_repository_page_filtra_por_rango(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, items = await repo.get_transactions_page(
        "cobot-A",
        datetime(2026, 9, 2, tzinfo=UTC),
        datetime(2026, 9, 4, tzinfo=UTC),
        0,
        10,
    )

    assert total == 2
    assert [i["item"] for i in items] == ["Bebida 3", "Bebida 2"]


async def test_transactions_repository_page_solo_fecha_inicio(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, _ = await repo.get_transactions_page(
        "cobot-A", datetime(2026, 9, 4, tzinfo=UTC), None, 0, 10
    )

    assert total == 2


async def test_transactions_repository_page_solo_fecha_fin(fake_db):
    collection = fake_db.get_collection("transacciones")
    repo = TransactionsRepository(collection)
    await collection.insert_many(_transacciones_paginadas())

    total, _ = await repo.get_transactions_page(
        "cobot-A", None, datetime(2026, 9, 2, tzinfo=UTC), 0, 10
    )

    assert total == 1


async def test_transactions_repository_page_sin_datos(fake_db):
    repo = TransactionsRepository(fake_db.get_collection("transacciones"))

    total, items = await repo.get_transactions_page("cobot-A", None, None, 0, 10)

    assert (total, items) == (0, [])


# ---------------------------------------------------------------------------
# EventRepository.get_active_time
# ---------------------------------------------------------------------------


async def test_event_repository_get_active_time(fake_db):
    collection = fake_db.get_collection("eventos")
    repo = EventRepository(collection)

    await collection.insert_many(
        [
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "fecha": datetime(2026, 9, 6, 10, 0, 0, tzinfo=UTC),
                "tipo_evento": "InfoRobot",
                "descripcion": "inicio",
            },
            {
                "evento_id": "TEST-EVT",
                "cobot_id": "COBOT-01",
                "fecha": datetime(2026, 9, 6, 11, 0, 0, tzinfo=UTC),
                "tipo_evento": "InfoRobot",
                "descripcion": "fin",
            },
        ]
    )

    first_date, last_date = await repo.get_active_time("TEST-EVT", "COBOT-01")

    assert first_date is not None
    assert last_date is not None
    assert (last_date - first_date).total_seconds() == 3600


async def test_event_repository_get_active_time_sin_eventos(fake_db):
    repo = EventRepository(fake_db.get_collection("eventos"))

    assert await repo.get_active_time("NO-EXISTE", "COBOT-01") == (None, None)


# ---------------------------------------------------------------------------
# EventRepository.get_events_filtered
# ---------------------------------------------------------------------------


def _eventos_de_prueba():
    """Set de documentos para probar filtros de cobot_id, fecha y tipo_evento."""
    return [
        {
            "evento_id": "EVT-FILTRO-1",
            "cobot_id": "cobot-A",
            "fecha": datetime(2026, 9, 1, 8, 0, 0, tzinfo=UTC),
            "tipo_evento": "InfoRobot",
            "descripcion": "cobot-A InfoRobot dia 1",
        },
        {
            "evento_id": "EVT-FILTRO-2",
            "cobot_id": "cobot-A",
            "fecha": datetime(2026, 9, 5, 12, 0, 0, tzinfo=UTC),
            "tipo_evento": "Warning",
            "descripcion": "cobot-A Warning dia 5",
        },
        {
            "evento_id": "EVT-FILTRO-3",
            "cobot_id": "cobot-A",
            "fecha": datetime(2026, 9, 10, 9, 0, 0, tzinfo=UTC),
            "tipo_evento": "ErrorRobot",
            "descripcion": "cobot-A ErrorRobot dia 10",
        },
        {
            "evento_id": "EVT-FILTRO-4",
            "cobot_id": "cobot-B",
            "fecha": datetime(2026, 9, 5, 12, 0, 0, tzinfo=UTC),
            "tipo_evento": "Warning",
            "descripcion": "cobot-B Warning dia 5 (otro cobot)",
        },
    ]


@pytest.fixture
async def repo_eventos(fake_db):
    collection = fake_db.get_collection("eventos")
    await collection.insert_many(_eventos_de_prueba())
    return EventRepository(collection)


async def test_event_repository_get_events_filtered_por_cobot_id(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(cobot_id="cobot-A")

    assert len(resultados) == 3
    assert all(evento["cobot_id"] == "cobot-A" for evento in resultados)


async def test_event_repository_get_events_filtered_por_rango_fechas(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(
        cobot_id="cobot-A",
        fecha_inicio=datetime(2026, 9, 4, tzinfo=UTC),
        fecha_fin=datetime(2026, 9, 9, tzinfo=UTC),
    )

    assert len(resultados) == 1
    assert resultados[0]["evento_id"] == "EVT-FILTRO-2"


async def test_event_repository_get_events_filtered_solo_fecha_inicio(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(
        cobot_id="cobot-A", fecha_inicio=datetime(2026, 9, 5, tzinfo=UTC)
    )

    assert {e["evento_id"] for e in resultados} == {"EVT-FILTRO-2", "EVT-FILTRO-3"}


async def test_event_repository_get_events_filtered_solo_fecha_fin(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(
        cobot_id="cobot-A", fecha_fin=datetime(2026, 9, 5, 12, 0, tzinfo=UTC)
    )

    assert {e["evento_id"] for e in resultados} == {"EVT-FILTRO-1", "EVT-FILTRO-2"}


async def test_event_repository_get_events_filtered_por_tipo_evento(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(
        cobot_id="cobot-A",
        tipos_evento=[TipoEvento.INFO_ROBOT, TipoEvento.ERROR_ROBOT],
    )

    tipos_encontrados = {evento["tipo_evento"] for evento in resultados}
    assert len(resultados) == 2
    assert tipos_encontrados == {"InfoRobot", "ErrorRobot"}


async def test_event_repository_get_events_filtered_sin_tipo_trae_todos(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(
        cobot_id="cobot-A", tipos_evento=[]
    )

    assert len(resultados) == 3


async def test_event_repository_get_events_filtered_ordena_por_fecha_descendente(
    repo_eventos,
):
    resultados = await repo_eventos.get_events_filtered(cobot_id="cobot-A")

    fechas = [evento["fecha"] for evento in resultados]
    assert fechas == sorted(fechas, reverse=True)


async def test_event_repository_get_events_filtered_cobot_sin_eventos(repo_eventos):
    resultados = await repo_eventos.get_events_filtered(cobot_id="cobot-inexistente")

    assert resultados == []
