from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_serializer


class TransactionsDTO(BaseModel):
    evento_id: Optional[str]
    cobot_id: str
    item: str = Field(min_length=3, max_length=50)
    ingreso: float = Field(ge=0)


class RankingDrinkDTO(BaseModel):
    drink: str
    number: int


# ---------- Dashboard de transacciones ----------


class DashboardKpisDTO(BaseModel):
    total_ingresos: float
    total_pedidos: int
    ticket_promedio: float


class DailySalesDTO(BaseModel):
    dia: str  # "YYYY-MM-DD" en la zona horaria pedida
    pedidos: int
    ingresos: float


class HourlyOrdersDTO(BaseModel):
    hora: int  # 0-23 en la zona horaria pedida
    pedidos: int


class DrinkSalesDTO(BaseModel):
    bebida: str
    pedidos: int
    ingresos: float


class TransactionsDashboardDTO(BaseModel):
    kpis: DashboardKpisDTO
    por_dia: list[DailySalesDTO]
    por_hora: list[HourlyOrdersDTO]
    ranking_bebidas: list[DrinkSalesDTO]


# ---------- Tabla de transacciones ----------


class TransactionItemDTO(BaseModel):
    fecha: datetime
    item: str
    ingreso: float

    @field_serializer("fecha")
    def serialize_fecha(self, value: datetime) -> str:
        # Mongo devuelve datetimes sin zona (UTC). Se marca explícitamente
        # como UTC para que el frontend no lo interprete como hora local.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()


class TransactionsPageDTO(BaseModel):
    total: int
    items: list[TransactionItemDTO]
