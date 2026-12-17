from datetime import datetime
from typing import Optional

from app.repositories.transacciones_repo import TransactionsRepository
from app.schemas.transacciones_dto import (
    TransactionsDTO,
    RankingDrinkDTO,
    DashboardKpisDTO,
    DailySalesDTO,
    HourlyOrdersDTO,
    DrinkSalesDTO,
    TransactionsDashboardDTO,
    TransactionItemDTO,
    TransactionsPageDTO,
)
from app.models.transaccion_model import TransactionsEntity


class TransactionsService:
    def __init__(self, transaction_repository: TransactionsRepository):
        self.transactions_repository = transaction_repository

    async def create_transaction(self, transaction_dto: TransactionsDTO):
        transactions = TransactionsEntity(**transaction_dto.model_dump())
        transactions_dict = transactions.model_dump(by_alias=True, exclude_none=True)
        return await self.transactions_repository.create_transaction(transactions_dict)

    async def obtain_drink_ranking(self, event_id: str, cobot_id: str) -> list:
        ranking_drinks = await self.transactions_repository.obtain_drinks_ranking(
            event_id, cobot_id
        )
        clean_ranking_drinks = list()

        for drink in ranking_drinks:
            dto = RankingDrinkDTO(drink=drink["_id"], number=drink["total"])
            clean_ranking_drinks.append(dto)

        return clean_ranking_drinks

    async def obtain_dashboard(
        self,
        cobot_id: str,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        tz: str,
    ) -> TransactionsDashboardDTO:
        data = await self.transactions_repository.obtain_dashboard(
            cobot_id, fecha_inicio, fecha_fin, tz
        )

        kpis_raw = data["kpis"][0] if data["kpis"] else None
        total_ingresos = round(kpis_raw["total_ingresos"], 2) if kpis_raw else 0.0
        total_pedidos = kpis_raw["total_pedidos"] if kpis_raw else 0
        ticket_promedio = (
            round(total_ingresos / total_pedidos, 2) if total_pedidos else 0.0
        )

        return TransactionsDashboardDTO(
            kpis=DashboardKpisDTO(
                total_ingresos=total_ingresos,
                total_pedidos=total_pedidos,
                ticket_promedio=ticket_promedio,
            ),
            por_dia=[
                DailySalesDTO(
                    dia=row["_id"],
                    pedidos=row["pedidos"],
                    ingresos=round(row["ingresos"], 2),
                )
                for row in data["por_dia"]
            ],
            por_hora=[
                HourlyOrdersDTO(hora=row["_id"], pedidos=row["pedidos"])
                for row in data["por_hora"]
            ],
            ranking_bebidas=[
                DrinkSalesDTO(
                    bebida=row["_id"],
                    pedidos=row["pedidos"],
                    ingresos=round(row["ingresos"], 2),
                )
                for row in data["ranking"]
            ],
        )

    async def get_transactions_page(
        self,
        cobot_id: str,
        fecha_inicio: Optional[datetime],
        fecha_fin: Optional[datetime],
        skip: int,
        limit: int,
    ) -> TransactionsPageDTO:
        total, items = await self.transactions_repository.get_transactions_page(
            cobot_id, fecha_inicio, fecha_fin, skip, limit
        )
        return TransactionsPageDTO(
            total=total,
            items=[TransactionItemDTO(**item) for item in items],
        )
