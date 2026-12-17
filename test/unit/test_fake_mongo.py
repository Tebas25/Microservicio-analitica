"""Pruebas del propio Mongo falso: si falla, los demás tests no son confiables."""

from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from test import fake_mongo
from test.fake_mongo import FakeDatabase

pytestmark = pytest.mark.unit

UTC = timezone.utc


@pytest.fixture
def col(fake_db):
    return fake_db.get_collection("c")


# --------------------------- base de datos -------------------------------


async def test_command_ping(fake_db):
    assert (await fake_db.command("ping"))["ok"] == 1.0


async def test_command_desconocido_falla_en_voz_alta(fake_db):
    with pytest.raises(NotImplementedError):
        await fake_db.command("dropDatabase")


async def test_get_collection_devuelve_siempre_la_misma(fake_db):
    assert fake_db.get_collection("x") is fake_db.get_collection("x")
    assert fake_db["x"] is fake_db.get_collection("x")
    assert fake_db.x is fake_db.get_collection("x")


async def test_list_collection_names(fake_db):
    fake_db.get_collection("b")
    fake_db.get_collection("a")

    assert await fake_db.list_collection_names() == ["a", "b"]


def test_atributo_privado_inexistente_lanza_attribute_error(fake_db):
    with pytest.raises(AttributeError):
        fake_db._no_existe


def test_cada_base_tiene_sus_propias_colecciones():
    a, b = FakeDatabase(), FakeDatabase()

    assert a.get_collection("c") is not b.get_collection("c")


# --------------------------- inserción y lectura --------------------------


async def test_insert_one_devuelve_id_y_lo_agrega_al_documento(col):
    doc = {"campo": "valor"}

    result = await col.insert_one(document=doc)

    assert isinstance(result.inserted_id, ObjectId)
    assert doc["_id"] == result.inserted_id


async def test_insert_one_respeta_un_id_dado(col):
    result = await col.insert_one({"_id": "mi-id", "x": 1})

    assert result.inserted_id == "mi-id"
    assert (await col.find_one({"_id": "mi-id"}))["x"] == 1


async def test_insert_many_devuelve_los_ids(col):
    result = await col.insert_many([{"a": 1}, {"a": 2}])

    assert len(result.inserted_ids) == 2
    assert await col.count_documents({}) == 2


async def test_find_one_no_encontrado_devuelve_none(col):
    assert await col.find_one({"a": 1}) is None


async def test_lo_guardado_es_una_copia(col):
    doc = {"lista": [1, 2]}
    await col.insert_one(doc)
    doc["lista"].append(3)

    assert (await col.find_one({}))["lista"] == [1, 2]


async def test_lo_leido_es_una_copia(col):
    await col.insert_one({"a": 1})
    leido = await col.find_one({})
    leido["a"] = 99

    assert (await col.find_one({}))["a"] == 1


async def test_fechas_con_zona_vuelven_sin_zona_en_utc_y_en_milisegundos(col):
    guayaquil = timezone(timedelta(hours=-5))
    await col.insert_one(
        {"f": datetime(2026, 9, 1, 10, 0, 0, 123456, tzinfo=guayaquil)}
    )

    leido = (await col.find_one({}))["f"]

    assert leido.tzinfo is None
    assert leido == datetime(2026, 9, 1, 15, 0, 0, 123000)


async def test_filtro_con_fecha_con_zona_compara_contra_fechas_guardadas(col):
    await col.insert_one({"f": datetime(2026, 9, 1, 12, 0, tzinfo=UTC)})

    assert await col.count_documents({"f": {"$gte": datetime(2026, 9, 1, tzinfo=UTC)}}) == 1
    assert await col.count_documents({"f": {"$lt": datetime(2026, 9, 1, tzinfo=UTC)}}) == 0


# --------------------------- filtros --------------------------------------


@pytest.fixture
async def numeros(col):
    await col.insert_many([{"n": n, "g": "a" if n < 3 else "b"} for n in range(1, 6)])
    return col


@pytest.mark.parametrize(
    "filtro, esperados",
    [
        ({"n": 3}, [3]),
        ({"n": {"$eq": 3}}, [3]),
        ({"n": {"$ne": 3}}, [1, 2, 4, 5]),
        ({"n": {"$gt": 3}}, [4, 5]),
        ({"n": {"$gte": 3}}, [3, 4, 5]),
        ({"n": {"$lt": 3}}, [1, 2]),
        ({"n": {"$lte": 3}}, [1, 2, 3]),
        ({"n": {"$in": [1, 5]}}, [1, 5]),
        ({"n": {"$nin": [1, 5]}}, [2, 3, 4]),
        ({"n": {"$gte": 2, "$lt": 4}}, [2, 3]),
        ({"g": "b", "n": {"$gt": 3}}, [4, 5]),
        ({"no_existe": 1}, []),
    ],
)
async def test_filtros(numeros, filtro, esperados):
    docs = await numeros.find(filtro).sort("n", 1).to_list(length=None)

    assert [d["n"] for d in docs] == esperados


async def test_filtro_igual_a_none_encuentra_campos_ausentes(col):
    await col.insert_one({"a": 1})

    assert await col.count_documents({"b": None}) == 1


async def test_operador_de_filtro_desconocido_falla_en_voz_alta(numeros):
    with pytest.raises(NotImplementedError):
        await numeros.count_documents({"n": {"$regex": "x"}})


async def test_operador_de_nivel_superior_desconocido_falla_en_voz_alta(numeros):
    with pytest.raises(NotImplementedError):
        await numeros.count_documents({"$or": [{"n": 1}]})


async def test_campos_anidados(col):
    await col.insert_one({"a": {"b": 5}})

    assert await col.count_documents({"a.b": 5}) == 1


# --------------------------- cursor ---------------------------------------


async def test_sort_ascendente_y_descendente(numeros):
    asc = await numeros.find({}).sort("n", 1).to_list(length=None)
    desc = await numeros.find({}).sort("n", -1).to_list(length=None)

    assert [d["n"] for d in asc] == [1, 2, 3, 4, 5]
    assert [d["n"] for d in desc] == [5, 4, 3, 2, 1]


async def test_sort_con_lista_de_claves_mixtas(numeros):
    docs = await numeros.find({}).sort([("g", -1), ("n", 1)]).to_list(length=None)

    assert [d["n"] for d in docs] == [3, 4, 5, 1, 2]


async def test_sort_deja_los_valores_nulos_primero_en_ascendente(col):
    await col.insert_many([{"n": 2}, {}, {"n": 1}])

    docs = await col.find({}).sort("n", 1).to_list(length=None)

    assert [d.get("n") for d in docs] == [None, 1, 2]


async def test_skip_y_limit(numeros):
    docs = await numeros.find({}).sort("n", 1).skip(1).limit(2).to_list(length=None)

    assert [d["n"] for d in docs] == [2, 3]


async def test_to_list_con_length(numeros):
    docs = await numeros.find({}).sort("n", 1).to_list(length=2)

    assert [d["n"] for d in docs] == [1, 2]


async def test_proyeccion_de_inclusion_sin_id(numeros):
    docs = await numeros.find({"n": 1}, {"_id": 0, "n": 1}).to_list(length=None)

    assert docs == [{"n": 1}]


async def test_proyeccion_de_inclusion_conserva_id_por_defecto(numeros):
    docs = await numeros.find({"n": 1}, {"n": 1}).to_list(length=None)

    assert set(docs[0].keys()) == {"_id", "n"}


async def test_proyeccion_de_exclusion(numeros):
    docs = await numeros.find({"n": 1}, {"g": 0}).to_list(length=None)

    assert set(docs[0].keys()) == {"_id", "n"}


async def test_iteracion_asincrona(numeros):
    vistos = [d["n"] async for d in numeros.find({}).sort("n", 1)]

    assert vistos == [1, 2, 3, 4, 5]


# --------------------------- borrado y conteo -----------------------------


async def test_delete_one_borra_solo_uno(numeros):
    result = await numeros.delete_one({"g": "b"})

    assert result.deleted_count == 1
    assert await numeros.count_documents({}) == 4


async def test_delete_one_sin_coincidencia(numeros):
    assert (await numeros.delete_one({"n": 99})).deleted_count == 0


async def test_delete_many(numeros):
    result = await numeros.delete_many({"g": "b"})

    assert result.deleted_count == 3
    assert await numeros.count_documents({}) == 2


# --------------------------- agregación -----------------------------------


async def _agregar(col, pipeline):
    cursor = await col.aggregate(pipeline)
    return await cursor.to_list(length=None)


@pytest.fixture
async def ventas(col):
    await col.insert_many(
        [
            {"item": "Ron", "ingreso": 10.0, "f": datetime(2026, 9, 1, 3, 30, tzinfo=UTC)},
            {"item": "Ron", "ingreso": 8.0, "f": datetime(2026, 9, 1, 15, 0, tzinfo=UTC)},
            {"item": "Gin", "ingreso": 5.5, "f": datetime(2026, 9, 2, 10, 0, tzinfo=UTC)},
        ]
    )
    return col


async def test_aggregate_se_espera_y_devuelve_cursor(ventas):
    cursor = await ventas.aggregate([{"$match": {"item": "Ron"}}])

    assert len(await cursor.to_list(length=None)) == 2


async def test_group_por_campo_con_sum_de_uno_y_de_campo(ventas):
    docs = await _agregar(
        ventas,
        [
            {
                "$group": {
                    "_id": "$item",
                    "n": {"$sum": 1},
                    "total": {"$sum": "$ingreso"},
                }
            },
            {"$sort": {"n": -1}},
        ],
    )

    assert docs == [
        {"_id": "Ron", "n": 2, "total": 18.0},
        {"_id": "Gin", "n": 1, "total": 5.5},
    ]


async def test_group_con_id_nulo_agrupa_todo(ventas):
    docs = await _agregar(
        ventas, [{"$group": {"_id": None, "total": {"$sum": "$ingreso"}}}]
    )

    assert docs == [{"_id": None, "total": 23.5}]


async def test_group_sobre_entrada_vacia_no_devuelve_documentos(col):
    # Igual que MongoDB: $group con _id nulo sobre nada no produce salida.
    assert await _agregar(col, [{"$group": {"_id": None, "t": {"$sum": 1}}}]) == []


async def test_group_ignora_valores_no_numericos_en_sum(col):
    await col.insert_many([{"v": 1}, {"v": "texto"}, {}])

    docs = await _agregar(col, [{"$group": {"_id": None, "t": {"$sum": "$v"}}}])

    assert docs[0]["t"] == 1


async def test_count_sobre_entrada_vacia_no_devuelve_documentos(col):
    assert await _agregar(col, [{"$count": "total"}]) == []


async def test_count(ventas):
    assert await _agregar(ventas, [{"$count": "total"}]) == [{"total": 3}]


async def test_project_con_round_conserva_el_id(ventas):
    docs = await _agregar(
        ventas,
        [
            {"$group": {"_id": None, "total": {"$sum": "$ingreso"}}},
            {"$project": {"total": {"$round": ["$total", 1]}}},
        ],
    )

    assert docs == [{"_id": None, "total": 23.5}]


async def test_project_inclusion_y_exclusion_de_id(ventas):
    docs = await _agregar(
        ventas, [{"$project": {"_id": 0, "item": 1}}, {"$limit": 1}]
    )

    assert docs == [{"item": "Ron"}]


async def test_skip_y_limit_en_pipeline(ventas):
    docs = await _agregar(
        ventas, [{"$sort": {"ingreso": 1}}, {"$skip": 1}, {"$limit": 1}]
    )

    assert docs[0]["ingreso"] == 8.0


async def test_date_to_string_usa_la_zona_horaria(ventas):
    docs = await _agregar(
        ventas,
        [
            {
                "$group": {
                    "_id": {
                        "$dateToString": {
                            "format": "%Y-%m-%d",
                            "date": "$f",
                            "timezone": "America/Guayaquil",
                        }
                    },
                    "n": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ],
    )

    assert [d["_id"] for d in docs] == ["2026-08-31", "2026-09-01", "2026-09-02"]


async def test_date_to_string_sin_zona_usa_utc(ventas):
    docs = await _agregar(
        ventas,
        [
            {
                "$group": {
                    "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$f"}},
                    "n": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ],
    )

    assert [(d["_id"], d["n"]) for d in docs] == [("2026-09-01", 2), ("2026-09-02", 1)]


async def test_hour_usa_la_zona_horaria(ventas):
    docs = await _agregar(
        ventas,
        [
            {
                "$group": {
                    "_id": {"$hour": {"date": "$f", "timezone": "America/Guayaquil"}},
                    "n": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ],
    )

    assert [d["_id"] for d in docs] == [5, 10, 22]


async def test_hour_con_fecha_nula_devuelve_nulo(col):
    await col.insert_one({"x": 1})

    docs = await _agregar(
        col, [{"$group": {"_id": {"$hour": {"date": "$f"}}, "n": {"$sum": 1}}}]
    )

    assert docs == [{"_id": None, "n": 1}]


async def test_facet_entrega_un_documento_con_todas_las_ramas(ventas):
    docs = await _agregar(
        ventas,
        [
            {
                "$facet": {
                    "total": [{"$count": "n"}],
                    "ron": [{"$match": {"item": "Ron"}}, {"$count": "n"}],
                }
            }
        ],
    )

    assert docs == [{"total": [{"n": 3}], "ron": [{"n": 2}]}]


async def test_facet_sobre_entrada_vacia_devuelve_ramas_vacias(col):
    docs = await _agregar(col, [{"$facet": {"a": [{"$count": "n"}], "b": []}}])

    assert docs == [{"a": [], "b": []}]


async def test_etapa_desconocida_falla_en_voz_alta(ventas):
    with pytest.raises(NotImplementedError):
        await ventas.aggregate([{"$lookup": {}}])


async def test_expresion_desconocida_falla_en_voz_alta(ventas):
    with pytest.raises(NotImplementedError):
        await ventas.aggregate(
            [{"$group": {"_id": {"$toUpper": "$item"}, "n": {"$sum": 1}}}]
        )


async def test_acumulador_desconocido_falla_en_voz_alta(ventas):
    with pytest.raises(NotImplementedError):
        await ventas.aggregate([{"$group": {"_id": None, "m": {"$avg": "$ingreso"}}}])


async def test_aggregate_no_modifica_los_datos_guardados(ventas):
    await _agregar(ventas, [{"$group": {"_id": "$item", "n": {"$sum": 1}}}])

    assert await ventas.count_documents({}) == 3
    assert (await ventas.find_one({"item": "Gin"}))["ingreso"] == 5.5


# --------------------------- zonas horarias --------------------------------


def test_zona_conocida_sin_base_iana_usa_el_offset_de_respaldo(monkeypatch):
    def sin_base(name):
        raise fake_mongo.ZoneInfoNotFoundError(name)

    monkeypatch.setattr(fake_mongo, "ZoneInfo", sin_base)

    local = fake_mongo._local(datetime(2026, 9, 1, 3, 30), "America/Guayaquil")

    assert (local.day, local.hour) == (31, 22)


def test_zona_desconocida_sin_base_iana_falla_con_mensaje_claro(monkeypatch):
    def sin_base(name):
        raise fake_mongo.ZoneInfoNotFoundError(name)

    monkeypatch.setattr(fake_mongo, "ZoneInfo", sin_base)

    with pytest.raises(ValueError, match="tzdata"):
        fake_mongo._local(datetime(2026, 9, 1), "Mars/Olympus")


def test_sin_nombre_de_zona_se_usa_utc():
    assert fake_mongo._local(datetime(2026, 9, 1, 3), None).hour == 3
