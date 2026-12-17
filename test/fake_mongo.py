"""Mongo falso en memoria para las pruebas (sin red y sin dependencias extra).

Imita la parte de la API asíncrona de pymongo que usa el microservicio:

    AsyncCollection: insert_one, insert_many, find, find_one, count_documents,
                     delete_one, delete_many, aggregate
    AsyncCursor:     sort, skip, limit, to_list
    AsyncDatabase:   name, get_collection, command

Solo implementa lo que la aplicación necesita. Cualquier operador o etapa de
agregación que no conozca lanza ``NotImplementedError``: es preferible fallar a
devolver un resultado distinto del de Mongo real.

Limitación importante: esto verifica la lógica de la aplicación, no que los
pipelines de agregación sean válidos en un servidor MongoDB de verdad.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bson import ObjectId

# Offsets fijos de respaldo: en Windows ``zoneinfo`` no trae la base IANA salvo
# que esté instalado el paquete ``tzdata``.
_FALLBACK_OFFSETS = {
    "UTC": 0,
    "Etc/UTC": 0,
    "America/Guayaquil": -5,
    "America/Bogota": -5,
    "America/Lima": -5,
}


# --------------------------------------------------------------------------
# Normalización de valores (igual que el viaje de ida y vuelta a Mongo)
# --------------------------------------------------------------------------


def _normalize(value: Any) -> Any:
    """Copia el valor como lo devolvería Mongo.

    Los datetime con zona se guardan en UTC, se devuelven sin zona (pymongo
    por defecto) y con precisión de milisegundos.
    """
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.replace(microsecond=(value.microsecond // 1000) * 1000)
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    return copy.copy(value)


def _get_field(doc: dict, path: str) -> Any:
    current: Any = doc
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


# --------------------------------------------------------------------------
# Filtros (find / $match / count_documents / delete)
# --------------------------------------------------------------------------

_COMPARISONS = {
    "$eq": lambda a, b: a == b,
    "$ne": lambda a, b: a != b,
    "$gt": lambda a, b: a is not None and a > b,
    "$gte": lambda a, b: a is not None and a >= b,
    "$lt": lambda a, b: a is not None and a < b,
    "$lte": lambda a, b: a is not None and a <= b,
    "$in": lambda a, b: a in b,
    "$nin": lambda a, b: a not in b,
}


def _matches(doc: dict, query: Optional[dict]) -> bool:
    for field, condition in (query or {}).items():
        if field.startswith("$"):
            raise NotImplementedError(f"Operador de filtro no soportado: {field}")
        actual = _get_field(doc, field)
        if isinstance(condition, dict) and any(k.startswith("$") for k in condition):
            for op, expected in condition.items():
                if op not in _COMPARISONS:
                    raise NotImplementedError(f"Operador no soportado: {op}")
                if not _COMPARISONS[op](actual, expected):
                    return False
        elif actual != condition:
            return False
    return True


def _apply_projection(doc: dict, projection: Optional[dict]) -> dict:
    if not projection:
        return doc
    include = {k for k, v in projection.items() if v and k != "_id"}
    keep_id = projection.get("_id", 1) not in (0, False)
    if not include:
        excluded = {k for k, v in projection.items() if not v and k != "_id"}
        return {
            k: v
            for k, v in doc.items()
            if k not in excluded and (k != "_id" or keep_id)
        }
    result = {}
    if keep_id and "_id" in doc:
        result["_id"] = doc["_id"]
    for key in include:
        if key in doc:
            result[key] = doc[key]
    return result


def _sort_docs(docs: list[dict], spec: Iterable[tuple[str, int]]) -> list[dict]:
    result = list(docs)
    # Orden estable: se aplica de la última clave a la primera.
    for key, direction in reversed(list(spec)):
        result.sort(
            key=lambda d, k=key: (_get_field(d, k) is not None, _get_field(d, k)),
            reverse=direction < 0,
        )
    return result


def _sort_spec(key_or_list: Any, direction: int = 1) -> list[tuple[str, int]]:
    if isinstance(key_or_list, str):
        return [(key_or_list, direction)]
    return [(k, d) for k, d in key_or_list]


# --------------------------------------------------------------------------
# Expresiones de agregación
# --------------------------------------------------------------------------


def _tzinfo(name: Optional[str]):
    if not name:
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        if name in _FALLBACK_OFFSETS:
            return timezone(timedelta(hours=_FALLBACK_OFFSETS[name]))
        raise ValueError(
            f"Zona horaria desconocida en el Mongo falso: {name!r} "
            "(instala el paquete tzdata o agrega el offset a _FALLBACK_OFFSETS)"
        )


def _local(value: datetime, tz_name: Optional[str]) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_tzinfo(tz_name))


def _eval(expr: Any, doc: dict) -> Any:
    if isinstance(expr, str) and expr.startswith("$"):
        return _get_field(doc, expr[1:])
    if isinstance(expr, dict) and len(expr) == 1:
        (op, args), = expr.items()
        if op == "$dateToString":
            value = _eval(args["date"], doc)
            if value is None:
                return None
            return _local(value, args.get("timezone")).strftime(args["format"])
        if op == "$hour":
            if isinstance(args, dict):
                value = _eval(args["date"], doc)
                tz_name = args.get("timezone")
            else:
                value, tz_name = _eval(args, doc), None
            return None if value is None else _local(value, tz_name).hour
        if op == "$round":
            number = _eval(args[0], doc)
            places = _eval(args[1], doc) if len(args) > 1 else 0
            return None if number is None else round(number, places)
        raise NotImplementedError(f"Expresión no soportada: {op}")
    return expr


# --------------------------------------------------------------------------
# Etapas de agregación
# --------------------------------------------------------------------------


def _stage_group(docs: list[dict], spec: dict) -> list[dict]:
    spec = dict(spec)
    key_expr = spec.pop("_id")
    groups: dict[Any, dict] = {}
    for doc in docs:
        key = _eval(key_expr, doc)
        group = groups.setdefault(key, {"_id": key})
        for out_field, accumulator in spec.items():
            ((op, arg),) = accumulator.items()
            if op != "$sum":
                raise NotImplementedError(f"Acumulador no soportado: {op}")
            value = _eval(arg, doc)
            number = value if isinstance(value, (int, float)) else 0
            group[out_field] = group.get(out_field, 0) + number
    return list(groups.values())


def _stage_project(docs: list[dict], spec: dict) -> list[dict]:
    result = []
    for doc in docs:
        out: dict[str, Any] = {}
        if spec.get("_id", 1) not in (0, False) and "_id" in doc:
            out["_id"] = doc["_id"]
        for field, rule in spec.items():
            if field == "_id":
                continue
            if rule in (1, True):
                if field in doc:
                    out[field] = doc[field]
            elif rule in (0, False):
                continue
            else:
                out[field] = _eval(rule, doc)
        result.append(out)
    return result


def _run_pipeline(docs: list[dict], pipeline: list[dict]) -> list[dict]:
    for stage in pipeline:
        ((name, spec),) = stage.items()
        if name == "$match":
            docs = [d for d in docs if _matches(d, spec)]
        elif name == "$group":
            docs = _stage_group(docs, spec)
        elif name == "$sort":
            docs = _sort_docs(docs, list(spec.items()))
        elif name == "$project":
            docs = _stage_project(docs, spec)
        elif name == "$count":
            docs = [{spec: len(docs)}] if docs else []
        elif name == "$skip":
            docs = docs[spec:]
        elif name == "$limit":
            docs = docs[:spec]
        elif name == "$facet":
            docs = [{key: _run_pipeline(docs, sub) for key, sub in spec.items()}]
        else:
            raise NotImplementedError(f"Etapa de agregación no soportada: {name}")
    return docs


# --------------------------------------------------------------------------
# API pública (misma forma que pymongo asíncrono)
# --------------------------------------------------------------------------


@dataclass
class InsertOneResult:
    inserted_id: Any


@dataclass
class InsertManyResult:
    inserted_ids: list


@dataclass
class DeleteResult:
    deleted_count: int


class FakeCursor:
    """Cursor de ``find`` / ``aggregate``: encadenable y con ``to_list``."""

    def __init__(self, docs: list[dict], projection: Optional[dict] = None):
        self._docs = docs
        self._projection = projection
        self._skip = 0
        self._limit = 0

    def sort(self, key_or_list: Any, direction: int = 1) -> "FakeCursor":
        self._docs = _sort_docs(self._docs, _sort_spec(key_or_list, direction))
        return self

    def skip(self, count: int) -> "FakeCursor":
        self._skip = count
        return self

    def limit(self, count: int) -> "FakeCursor":
        self._limit = count
        return self

    def _materialize(self) -> list[dict]:
        docs = self._docs[self._skip :]
        if self._limit:
            docs = docs[: self._limit]
        return [
            copy.deepcopy(_apply_projection(d, self._projection)) for d in docs
        ]

    async def to_list(self, length: Optional[int] = None) -> list[dict]:
        docs = self._materialize()
        return docs if length is None else docs[:length]

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        for doc in self._materialize():
            yield doc


class FakeCollection:
    def __init__(self, name: str):
        self.name = name
        self._docs: list[dict] = []

    async def insert_one(self, document: dict) -> InsertOneResult:
        # pymongo agrega "_id" al diccionario original, igual que aquí.
        document.setdefault("_id", ObjectId())
        self._docs.append(_normalize(document))
        return InsertOneResult(document["_id"])

    async def insert_many(self, documents: list[dict]) -> InsertManyResult:
        ids = []
        for document in documents:
            ids.append((await self.insert_one(document)).inserted_id)
        return InsertManyResult(ids)

    def find(self, filter: Optional[dict] = None, projection: Optional[dict] = None):
        query = _normalize(filter or {})
        return FakeCursor([d for d in self._docs if _matches(d, query)], projection)

    async def find_one(self, filter: Optional[dict] = None, projection=None):
        docs = await self.find(filter, projection).limit(1).to_list(length=1)
        return docs[0] if docs else None

    async def count_documents(self, filter: dict) -> int:
        query = _normalize(filter)
        return sum(1 for d in self._docs if _matches(d, query))

    async def delete_one(self, filter: dict) -> DeleteResult:
        query = _normalize(filter)
        for index, doc in enumerate(self._docs):
            if _matches(doc, query):
                del self._docs[index]
                return DeleteResult(1)
        return DeleteResult(0)

    async def delete_many(self, filter: dict) -> DeleteResult:
        query = _normalize(filter)
        kept = [d for d in self._docs if not _matches(d, query)]
        deleted = len(self._docs) - len(kept)
        self._docs = kept
        return DeleteResult(deleted)

    async def aggregate(self, pipeline: list[dict]) -> FakeCursor:
        # Igual que AsyncCollection.aggregate: se espera y devuelve el cursor.
        docs = copy.deepcopy(self._docs)
        return FakeCursor(_run_pipeline(docs, _normalize(pipeline)))


class FakeDatabase:
    def __init__(self, name: str = "dbAnaliticaPruebas"):
        self.name = name
        self._collections: dict[str, FakeCollection] = {}

    def get_collection(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection(name)
        return self._collections[name]

    __getitem__ = get_collection

    def __getattr__(self, name: str) -> FakeCollection:
        if name.startswith("_"):
            raise AttributeError(name)
        return self.get_collection(name)

    async def command(self, command: str, *args: Any, **kwargs: Any) -> dict:
        if command == "ping":
            return {"ok": 1.0}
        raise NotImplementedError(f"Comando no soportado: {command}")

    async def list_collection_names(self) -> list[str]:
        return sorted(self._collections)


__all__ = [
    "FakeCollection",
    "FakeCursor",
    "FakeDatabase",
    "DeleteResult",
    "InsertManyResult",
    "InsertOneResult",
]
