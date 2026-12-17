from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.integration

UTC = timezone.utc
BASE = "/api/v1/analytics"


# ---------------------------------------------------------------------------
# POST /transactions
# ---------------------------------------------------------------------------


async def test_create_transaction_endpoint(async_client, fake_db):
    response = await async_client.post(
        f"{BASE}/transactions",
        json={
            "evento_id": "EVT-001",
            "cobot_id": "COBOT-01",
            "item": "Ron de prueba",
            "ingreso": 12.0,
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "success"
    assert "id_insertado" in data

    guardado = await fake_db.get_collection("transacciones").find_one(
        {"item": "Ron de prueba"}
    )
    assert guardado is not None
    assert str(guardado["_id"]) == data["id_insertado"]
    assert guardado["ingreso"] == 12.0
    assert guardado["cobot_id"] == "COBOT-01"
    assert "fecha" in guardado


async def test_create_transaction_acepta_evento_id_nulo(async_client, fake_db):
    response = await async_client.post(
        f"{BASE}/transactions",
        json={
            "evento_id": None,
            "cobot_id": "COBOT-01",
            "item": "Ron",
            "ingreso": 1.0,
        },
    )

    assert response.status_code == 201
    guardado = await fake_db.get_collection("transacciones").find_one({"item": "Ron"})
    assert "evento_id" not in guardado


@pytest.mark.parametrize(
    "payload",
    [
        {"evento_id": "E", "cobot_id": "C", "item": "ab", "ingreso": 1.0},
        {"evento_id": "E", "cobot_id": "C", "item": "x" * 51, "ingreso": 1.0},
        {"evento_id": "E", "cobot_id": "C", "item": "Ron", "ingreso": -1.0},
        {"evento_id": "E", "item": "Ron", "ingreso": 1.0},
        {"evento_id": "E", "cobot_id": "C", "item": "Ron"},
    ],
    ids=["item_corto", "item_largo", "ingreso_negativo", "sin_cobot", "sin_ingreso"],
)
async def test_create_transaction_payload_invalido_devuelve_422(
    async_client, fake_db, payload
):
    response = await async_client.post(f"{BASE}/transactions", json=payload)

    assert response.status_code == 422
    assert await fake_db.get_collection("transacciones").count_documents({}) == 0


# ---------------------------------------------------------------------------
# POST /events
# ---------------------------------------------------------------------------


async def test_create_event_endpoint(async_client, fake_db):
    response = await async_client.post(
        f"{BASE}/events",
        json={
            "evento_id": "EVT-001",
            "cobot_id": "COBOT-01",
            "tipo_evento": "Warning",
            "descripcion": "Prueba de evento",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "success"
    assert data["message"] == "Evento registrado"

    guardado = await fake_db.get_collection("eventos").find_one(
        {"evento_id": "EVT-001"}
    )
    assert guardado["tipo_evento"] == "Warning"
    assert guardado["descripcion"] == "Prueba de evento"


async def test_create_event_tipo_invalido_devuelve_422(async_client, fake_db):
    response = await async_client.post(
        f"{BASE}/events",
        json={
            "evento_id": "EVT-001",
            "cobot_id": "COBOT-01",
            "tipo_evento": "NoExiste",
            "descripcion": "x",
        },
    )

    assert response.status_code == 422
    assert await fake_db.get_collection("eventos").count_documents({}) == 0


# ---------------------------------------------------------------------------
# GET /summary/{cobot_id}
# ---------------------------------------------------------------------------


async def test_get_summary_endpoint(async_client):
    event_id = "TEST-SUMMARY-EVT"
    cobot_id = "COBOT-01"

    await async_client.post(
        f"{BASE}/transactions",
        json={
            "evento_id": event_id,
            "cobot_id": cobot_id,
            "item": "Ron",
            "ingreso": 10.0,
        },
    )
    await async_client.post(
        f"{BASE}/events",
        json={
            "evento_id": event_id,
            "cobot_id": cobot_id,
            "tipo_evento": "Warning",
            "descripcion": "Prueba",
        },
    )

    response = await async_client.get(
        f"{BASE}/summary/{cobot_id}", params={"event_id": event_id}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_sales"] == 10.0
    assert data["total_drinks_sold"] == 1
    assert data["active_time"] == "00:00:00"


async def test_get_summary_calcula_el_tiempo_activo(async_client, fake_db):
    eventos = fake_db.get_collection("eventos")
    await eventos.insert_many(
        [
            {
                "evento_id": "E",
                "cobot_id": "C",
                "fecha": datetime(2026, 9, 1, 10, 0, 0, tzinfo=UTC),
                "tipo_evento": "InfoRobot",
                "descripcion": "inicio",
            },
            {
                "evento_id": "E",
                "cobot_id": "C",
                "fecha": datetime(2026, 9, 1, 11, 30, 5, tzinfo=UTC),
                "tipo_evento": "InfoRobot",
                "descripcion": "fin",
            },
        ]
    )

    response = await async_client.get(f"{BASE}/summary/C", params={"event_id": "E"})

    assert response.status_code == 200
    assert response.json()["active_time"] == "01:30:05"


async def test_get_summary_sin_datos_devuelve_ceros(async_client):
    response = await async_client.get(
        f"{BASE}/summary/COBOT-X", params={"event_id": "NO-EXISTE"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "total_sales": 0.0,
        "total_drinks_sold": 0,
        "active_time": "00:00:00",
    }


async def test_get_summary_requiere_event_id(async_client):
    response = await async_client.get(f"{BASE}/summary/COBOT-01")

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /drinks-ranking/{cobot_id}
# ---------------------------------------------------------------------------


async def test_get_drinks_ranking_endpoint(async_client):
    event_id = "TEST-RANKING-EVT"
    cobot_id = "COBOT-TEST"

    await async_client.post(
        f"{BASE}/transactions",
        json={
            "evento_id": event_id,
            "cobot_id": cobot_id,
            "item": "Ron",
            "ingreso": 10.0,
        },
    )
    await async_client.post(
        f"{BASE}/transactions",
        json={
            "evento_id": event_id,
            "cobot_id": cobot_id,
            "item": "Ron",
            "ingreso": 8.0,
        },
    )

    response = await async_client.get(
        f"{BASE}/drinks-ranking/{cobot_id}", params={"event_id": event_id}
    )

    assert response.status_code == 200
    data = response.json()
    assert data[0]["drink"] == "Ron"
    assert data[0]["number"] == 2


async def test_get_drinks_ranking_ordena_de_mayor_a_menor(async_client):
    for item in ["Vodka", "Ron", "Ron", "Gin", "Ron", "Gin"]:
        await async_client.post(
            f"{BASE}/transactions",
            json={"evento_id": "E", "cobot_id": "C", "item": item, "ingreso": 1.0},
        )

    response = await async_client.get(
        f"{BASE}/drinks-ranking/C", params={"event_id": "E"}
    )

    assert [(r["drink"], r["number"]) for r in response.json()] == [
        ("Ron", 3),
        ("Gin", 2),
        ("Vodka", 1),
    ]


async def test_get_drinks_ranking_sin_datos_devuelve_lista_vacia(async_client):
    response = await async_client.get(
        f"{BASE}/drinks-ranking/C", params={"event_id": "NO-EXISTE"}
    )

    assert response.status_code == 200
    assert response.json() == []


async def test_get_drinks_ranking_requiere_event_id(async_client):
    response = await async_client.get(f"{BASE}/drinks-ranking/C")

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /transactions/dashboard
# ---------------------------------------------------------------------------

DASHBOARD_PATH = f"{BASE}/transactions/dashboard"


@pytest.fixture
async def transacciones_insertadas(fake_db):
    coleccion = fake_db.get_collection("transacciones")
    documentos = [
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
    await coleccion.insert_many(documentos)
    return documentos


def _rango(**extra):
    params = {
        "cobot_id": "cobot-A",
        "fecha_inicio": "2026-08-01T00:00:00Z",
        "fecha_fin": "2026-10-01T00:00:00Z",
    }
    params.update(extra)
    return params


async def test_dashboard_requiere_parametros(async_client):
    response = await async_client.get(DASHBOARD_PATH)

    assert response.status_code == 422


@pytest.mark.parametrize("faltante", ["cobot_id", "fecha_inicio", "fecha_fin"])
async def test_dashboard_requiere_cada_parametro(async_client, faltante):
    params = _rango()
    params.pop(faltante)

    response = await async_client.get(DASHBOARD_PATH, params=params)

    assert response.status_code == 422


async def test_dashboard_devuelve_kpis_y_series(async_client, transacciones_insertadas):
    response = await async_client.get(DASHBOARD_PATH, params=_rango())

    assert response.status_code == 200
    data = response.json()
    assert data["kpis"] == {
        "total_ingresos": 23.5,
        "total_pedidos": 3,
        "ticket_promedio": 7.83,
    }
    assert data["por_dia"] == [
        {"dia": "2026-08-31", "pedidos": 1, "ingresos": 10.0},
        {"dia": "2026-09-01", "pedidos": 1, "ingresos": 8.0},
        {"dia": "2026-09-02", "pedidos": 1, "ingresos": 5.5},
    ]
    assert data["por_hora"] == [
        {"hora": 5, "pedidos": 1},
        {"hora": 10, "pedidos": 1},
        {"hora": 22, "pedidos": 1},
    ]
    assert data["ranking_bebidas"] == [
        {"bebida": "Ron", "pedidos": 2, "ingresos": 18.0},
        {"bebida": "Vodka", "pedidos": 1, "ingresos": 5.5},
    ]


async def test_dashboard_usa_la_zona_horaria_pedida(
    async_client, transacciones_insertadas
):
    response = await async_client.get(DASHBOARD_PATH, params=_rango(tz="UTC"))

    assert response.status_code == 200
    data = response.json()
    assert [d["dia"] for d in data["por_dia"]] == ["2026-09-01", "2026-09-02"]
    assert [h["hora"] for h in data["por_hora"]] == [3, 10, 15]


async def test_dashboard_no_incluye_otros_cobots(async_client, transacciones_insertadas):
    response = await async_client.get(DASHBOARD_PATH, params=_rango(cobot_id="cobot-B"))

    data = response.json()
    assert data["kpis"]["total_pedidos"] == 1
    assert data["ranking_bebidas"][0]["bebida"] == "Gin"


async def test_dashboard_sin_datos_devuelve_ceros(async_client):
    response = await async_client.get(DASHBOARD_PATH, params=_rango())

    assert response.status_code == 200
    assert response.json() == {
        "kpis": {"total_ingresos": 0.0, "total_pedidos": 0, "ticket_promedio": 0.0},
        "por_dia": [],
        "por_hora": [],
        "ranking_bebidas": [],
    }


async def test_dashboard_fechas_sin_zona_se_asumen_utc(
    async_client, transacciones_insertadas
):
    response = await async_client.get(
        DASHBOARD_PATH,
        params=_rango(
            fecha_inicio="2026-09-01T12:00:00", fecha_fin="2026-09-01T18:00:00"
        ),
    )

    assert response.status_code == 200
    # Solo cae la transacción de las 15:00Z del cobot-A.
    assert response.json()["kpis"]["total_pedidos"] == 1


async def test_dashboard_fecha_inicio_posterior_a_fecha_fin_devuelve_422(
    async_client,
):
    response = await async_client.get(
        DASHBOARD_PATH,
        params=_rango(
            fecha_inicio="2026-10-01T00:00:00Z", fecha_fin="2026-09-01T00:00:00Z"
        ),
    )

    assert response.status_code == 422
    assert "fecha_inicio" in response.json()["detail"]


async def test_dashboard_mezcla_de_fecha_con_y_sin_zona_se_compara_bien(
    async_client,
):
    # Una con zona y otra sin zona: si no se normalizaran, la comparación
    # lanzaría TypeError (500) en lugar de responder.
    response = await async_client.get(
        DASHBOARD_PATH,
        params=_rango(
            fecha_inicio="2026-09-01T00:00:00", fecha_fin="2026-09-02T00:00:00Z"
        ),
    )

    assert response.status_code == 200


@pytest.mark.parametrize("tz", ["", "no valida!", "a" * 65, "UTC;drop"])
async def test_dashboard_tz_con_formato_invalido_devuelve_422(async_client, tz):
    response = await async_client.get(DASHBOARD_PATH, params=_rango(tz=tz))

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /get-transactions
# ---------------------------------------------------------------------------

LIST_PATH = f"{BASE}/get-transactions"


@pytest.fixture
async def transacciones_paginadas(fake_db):
    await fake_db.get_collection("transacciones").insert_many(
        [
            {
                "cobot_id": "cobot-A",
                "evento_id": "E1",
                "item": f"Bebida {i}",
                "ingreso": float(i),
                "fecha": datetime(2026, 9, i, 12, 0, tzinfo=UTC),
            }
            for i in range(1, 6)
        ]
        + [
            {
                "cobot_id": "cobot-B",
                "evento_id": "E1",
                "item": "Otra",
                "ingreso": 99.0,
                "fecha": datetime(2026, 9, 3, 12, 0, tzinfo=UTC),
            }
        ]
    )


async def test_get_transactions_requiere_cobot_id(async_client):
    response = await async_client.get(LIST_PATH)

    assert response.status_code == 422


async def test_get_transactions_devuelve_total_e_items(
    async_client, transacciones_paginadas
):
    response = await async_client.get(LIST_PATH, params={"cobot_id": "cobot-A"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 5
    assert [i["item"] for i in data["items"]] == [f"Bebida {n}" for n in (5, 4, 3, 2, 1)]


async def test_get_transactions_solo_expone_los_campos_del_dto(
    async_client, transacciones_paginadas
):
    response = await async_client.get(
        LIST_PATH, params={"cobot_id": "cobot-A", "limit": 1}
    )

    item = response.json()["items"][0]
    assert set(item.keys()) == {"fecha", "item", "ingreso"}


async def test_get_transactions_fecha_se_serializa_con_zona_utc(
    async_client, transacciones_paginadas
):
    response = await async_client.get(
        LIST_PATH, params={"cobot_id": "cobot-A", "limit": 1}
    )

    fecha = response.json()["items"][0]["fecha"]
    assert fecha == "2026-09-05T12:00:00+00:00"


async def test_get_transactions_paginacion(async_client, transacciones_paginadas):
    response = await async_client.get(
        LIST_PATH, params={"cobot_id": "cobot-A", "skip": 2, "limit": 2}
    )

    data = response.json()
    assert data["total"] == 5
    assert [i["item"] for i in data["items"]] == ["Bebida 3", "Bebida 2"]


async def test_get_transactions_limit_por_defecto_es_15(async_client, fake_db):
    await fake_db.get_collection("transacciones").insert_many(
        [
            {
                "cobot_id": "C",
                "item": f"Bebida {i:02d}",
                "ingreso": 1.0,
                "fecha": datetime(2026, 9, 1, 0, i, tzinfo=UTC),
            }
            for i in range(20)
        ]
    )

    response = await async_client.get(LIST_PATH, params={"cobot_id": "C"})

    data = response.json()
    assert data["total"] == 20
    assert len(data["items"]) == 15


async def test_get_transactions_filtra_por_rango_de_fechas(
    async_client, transacciones_paginadas
):
    response = await async_client.get(
        LIST_PATH,
        params={
            "cobot_id": "cobot-A",
            "fecha_inicio": "2026-09-02T00:00:00Z",
            "fecha_fin": "2026-09-04T00:00:00Z",
        },
    )

    data = response.json()
    assert data["total"] == 2
    assert [i["item"] for i in data["items"]] == ["Bebida 3", "Bebida 2"]


async def test_get_transactions_fechas_sin_zona_se_asumen_utc(
    async_client, transacciones_paginadas
):
    response = await async_client.get(
        LIST_PATH,
        params={"cobot_id": "cobot-A", "fecha_inicio": "2026-09-04T00:00:00"},
    )

    assert response.json()["total"] == 2


async def test_get_transactions_cobot_sin_datos(async_client, transacciones_paginadas):
    response = await async_client.get(LIST_PATH, params={"cobot_id": "no-existe"})

    assert response.status_code == 200
    assert response.json() == {"total": 0, "items": []}


@pytest.mark.parametrize(
    "extra",
    [{"skip": -1}, {"limit": 0}, {"limit": 101}, {"skip": "abc"}],
    ids=["skip_negativo", "limit_cero", "limit_mayor_a_100", "skip_no_numerico"],
)
async def test_get_transactions_parametros_invalidos_devuelven_422(async_client, extra):
    response = await async_client.get(LIST_PATH, params={"cobot_id": "c", **extra})

    assert response.status_code == 422


async def test_get_transactions_limit_maximo_100_es_valido(async_client):
    response = await async_client.get(
        LIST_PATH, params={"cobot_id": "c", "limit": 100}
    )

    assert response.status_code == 200


# ---------------------------------------------------------------------------
# GET /get-events
# ---------------------------------------------------------------------------

GET_EVENTS_PATH = f"{BASE}/get-events"


def _eventos_de_prueba_endpoint():
    """
    Documentos insertados directamente en la colección (no vía el endpoint
    de creación, porque este último no acepta cobot_id/fecha en su payload).
    """
    return [
        {
            "evento_id": "EVT-ENDPOINT-1",
            "cobot_id": "cobot-endpoint",
            "fecha": datetime(2026, 9, 1, 8, 0, 0, tzinfo=UTC),
            "tipo_evento": "InfoRobot",
            "descripcion": "cobot-endpoint InfoRobot dia 1",
        },
        {
            "evento_id": "EVT-ENDPOINT-2",
            "cobot_id": "cobot-endpoint",
            "fecha": datetime(2026, 9, 5, 12, 0, 0, tzinfo=UTC),
            "tipo_evento": "Warning",
            "descripcion": "cobot-endpoint Warning dia 5",
        },
        {
            "evento_id": "EVT-ENDPOINT-3",
            "cobot_id": "cobot-endpoint-otro",
            "fecha": datetime(2026, 9, 5, 12, 0, 0, tzinfo=UTC),
            "tipo_evento": "Warning",
            "descripcion": "otro cobot, mismo dia",
        },
    ]


@pytest.fixture
async def eventos_insertados(fake_db):
    """Inserta eventos de prueba en la base falsa (se descarta al terminar)."""
    documentos = _eventos_de_prueba_endpoint()
    await fake_db.get_collection("eventos").insert_many(documentos)
    return documentos


async def test_get_events_requiere_cobot_id(async_client):
    response = await async_client.get(GET_EVENTS_PATH)
    assert response.status_code == 422


async def test_get_events_devuelve_solo_los_del_cobot_id(
    async_client, eventos_insertados
):
    response = await async_client.get(
        GET_EVENTS_PATH, params={"cobot_id": "cobot-endpoint"}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert all(evento["cobot_id"] == "cobot-endpoint" for evento in data)


async def test_get_events_filtra_por_tipo_evento(async_client, eventos_insertados):
    response = await async_client.get(
        GET_EVENTS_PATH,
        params={"cobot_id": "cobot-endpoint", "tipo_evento": "InfoRobot"},
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["evento_id"] == "EVT-ENDPOINT-1"


async def test_get_events_multiples_tipo_evento(async_client, eventos_insertados):
    response = await async_client.get(
        GET_EVENTS_PATH,
        params=[
            ("cobot_id", "cobot-endpoint"),
            ("tipo_evento", "InfoRobot"),
            ("tipo_evento", "Warning"),
        ],
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


async def test_get_events_filtra_por_rango_de_fechas(async_client, eventos_insertados):
    response = await async_client.get(
        GET_EVENTS_PATH,
        params={
            "cobot_id": "cobot-endpoint",
            "fecha_inicio": "2026-09-04T00:00:00Z",
            "fecha_fin": "2026-09-09T00:00:00Z",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["evento_id"] == "EVT-ENDPOINT-2"


async def test_get_events_tipo_evento_invalido_devuelve_422(async_client):
    response = await async_client.get(
        GET_EVENTS_PATH,
        params={"cobot_id": "cobot-endpoint", "tipo_evento": "NoExiste"},
    )
    assert response.status_code == 422


async def test_get_events_cobot_sin_eventos_devuelve_lista_vacia(
    async_client, eventos_insertados
):
    response = await async_client.get(
        GET_EVENTS_PATH, params={"cobot_id": "cobot-sin-eventos"}
    )

    assert response.status_code == 200
    assert response.json() == []


async def test_get_events_respuesta_solo_tiene_campos_del_dto(
    async_client, eventos_insertados
):
    response = await async_client.get(
        GET_EVENTS_PATH, params={"cobot_id": "cobot-endpoint"}
    )

    data = response.json()[0]
    assert set(data.keys()) == {
        "cobot_id",
        "fecha",
        "evento_id",
        "tipo_evento",
        "descripcion",
    }


async def test_get_events_ordena_del_mas_reciente_al_mas_antiguo(
    async_client, eventos_insertados
):
    response = await async_client.get(
        GET_EVENTS_PATH, params={"cobot_id": "cobot-endpoint"}
    )

    assert [e["evento_id"] for e in response.json()] == [
        "EVT-ENDPOINT-2",
        "EVT-ENDPOINT-1",
    ]
