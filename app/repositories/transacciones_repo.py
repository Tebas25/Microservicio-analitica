from datetime import datetime

from pymongo.asynchronous.collection import AsyncCollection
from typing import Any, Optional


class TransactionsRepository:
    def __init__(self, collection: AsyncCollection):
        self.collection = collection

    async def create_transaction(self, transactions_data: dict[str, Any]):
        result = await self.collection.insert_one(transactions_data)
        return str(result.inserted_id)

    async def obtain_sales_metrics(self, event_id: str, cobot_id: str) -> dict:
        """
        Obtener un resumen de ventas totales (USD)
        Obtener el total de bebidas servidas.
        Obtener el tiempo total de actividad del COBOT JAKA
        Obtener el último evento registrado, si es actividad normal o si ocurrió un errro en el sistema
        """
        pipeline = [
            {"$match": {"evento_id": event_id, "cobot_id": cobot_id}},
            {
                "$facet": {
                    "sales": [
                        {"$group": {"_id": None, "total": {"$sum": "$ingreso"}}},
                        {"$project": {"total": {"$round": ["$total", 2]}}},
                    ],
                    "drinks_count": [{"$count": "total"}],
                }
            },
        ]

        cursor = await self.collection.aggregate(pipeline)
        result = await cursor.to_list(length=1)

        facet = result[0] if result else {"sales": [], "drinks_count": []}
        total_sales = facet["sales"][0]["total"] if facet["sales"] else 0.0
        total_drinks = facet["drinks_count"][0]["total"] if facet["drinks_count"] else 0

        return {"total_sales": total_sales, "total_drinks": total_drinks}

    async def obtain_drinks_ranking(self, event_id: str, cobot_id: str) -> dict:
        """Obtener ranking de bebidas vendidas ordenadas de mayor a menor"""
        pipeline = [
            {"$match": {"evento_id": event_id, "cobot_id": cobot_id}},
            {"$group": {"_id": "$item", "total": {"$sum": 1}}},
            {"$sort": {"total": -1}},
        ]
        cursor = await self.collection.aggregate(pipeline)
        return await cursor.to_list(length=None)

    # ------------------------------------------------------------------
    # Dashboard de transacciones (por cobot y rango de fechas)
    # ------------------------------------------------------------------

    @staticmethod
    def _build_match(
        cobot_id: str,
        fecha_inicio: Optional[datetime],
        fecha_fin: Optional[datetime],
    ) -> dict[str, Any]:
        match: dict[str, Any] = {"cobot_id": cobot_id}
        fecha_filter: dict[str, Any] = {}
        if fecha_inicio:
            fecha_filter["$gte"] = fecha_inicio
        if fecha_fin:
            fecha_filter["$lte"] = fecha_fin
        if fecha_filter:
            match["fecha"] = fecha_filter
        return match

    async def obtain_dashboard(
        self,
        cobot_id: str,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        tz: str,
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Una sola agregación con cuatro "facets":
        - kpis: ingresos totales y número de pedidos
        - por_dia: pedidos e ingresos por día (en la zona horaria `tz`)
        - por_hora: pedidos por hora del día 0-23 (en la zona horaria `tz`)
        - ranking: pedidos e ingresos por bebida
        Solo se devuelven los días y horas que tienen datos.
        """
        pipeline = [
            {"$match": self._build_match(cobot_id, fecha_inicio, fecha_fin)},
            {
                "$facet": {
                    "kpis": [
                        {
                            "$group": {
                                "_id": None,
                                "total_ingresos": {"$sum": "$ingreso"},
                                "total_pedidos": {"$sum": 1},
                            }
                        }
                    ],
                    "por_dia": [
                        {
                            "$group": {
                                "_id": {
                                    "$dateToString": {
                                        "format": "%Y-%m-%d",
                                        "date": "$fecha",
                                        "timezone": tz,
                                    }
                                },
                                "pedidos": {"$sum": 1},
                                "ingresos": {"$sum": "$ingreso"},
                            }
                        },
                        {"$sort": {"_id": 1}},
                    ],
                    "por_hora": [
                        {
                            "$group": {
                                "_id": {"$hour": {"date": "$fecha", "timezone": tz}},
                                "pedidos": {"$sum": 1},
                            }
                        },
                        {"$sort": {"_id": 1}},
                    ],
                    "ranking": [
                        {
                            "$group": {
                                "_id": "$item",
                                "pedidos": {"$sum": 1},
                                "ingresos": {"$sum": "$ingreso"},
                            }
                        },
                        {"$sort": {"pedidos": -1, "ingresos": -1, "_id": 1}},
                    ],
                }
            },
        ]

        cursor = await self.collection.aggregate(pipeline)
        result = await cursor.to_list(length=1)
        return (
            result[0]
            if result
            else {"kpis": [], "por_dia": [], "por_hora": [], "ranking": []}
        )

    async def get_transactions_page(
        self,
        cobot_id: str,
        fecha_inicio: Optional[datetime],
        fecha_fin: Optional[datetime],
        skip: int,
        limit: int,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Transacciones más recientes primero, paginadas en la base de datos."""
        match = self._build_match(cobot_id, fecha_inicio, fecha_fin)
        total = await self.collection.count_documents(match)
        cursor = (
            self.collection.find(match, {"_id": 0, "fecha": 1, "item": 1, "ingreso": 1})
            .sort("fecha", -1)
            .skip(skip)
            .limit(limit)
        )
        items = await cursor.to_list(length=limit)
        return total, items
