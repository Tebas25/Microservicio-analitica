from fastapi import APIRouter, Depends

from app.repositories.eventos_repo import EventRepository
from app.services.transaccion_service import TransactionsService
from app.schemas.transacciones_dto import (
    TransactionsDTO,
    TransactionsDashboardDTO,
    TransactionsPageDTO,
)
from app.services.evento_service import EventService
from app.schemas.eventos_dto import EventsDTO, EventosResponseDTO, TipoEvento
from app.schemas.dashboard_response_dto import DashboardSummaryResponseDTO
from app.services.analytics_service import AnalyticsService
from app.api.dependencies import (
    get_transaction_service,
    get_events_service,
    get_analytics_service,
)

from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

router = APIRouter()


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Si la fecha llega sin zona horaria se asume UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@router.post("/transactions", status_code=201)
async def create_transactions(
    dto: TransactionsDTO,
    service: TransactionsService = Depends(get_transaction_service),
):
    result = await service.create_transaction(dto)
    return {"status": "success", "id_insertado": result}


@router.post("/events", status_code=201)
async def create_event(
    event_dto: EventsDTO, service: EventService = Depends(get_events_service)
):
    await service.create_event(event_dto)
    return {"status": "success", "message": "Evento registrado"}


@router.get("/summary/{cobot_id}")
async def obtain_transactions_metrics(
    event_id: str,
    cobot_id: str,
    service: AnalyticsService = Depends(get_analytics_service),
) -> DashboardSummaryResponseDTO:
    return await service.obtain_transaction_metrics(event_id, cobot_id)


@router.get("/drinks-ranking/{cobot_id}")
async def obtain_drinks_ranking(
    cobot_id: str,
    event_id: str,
    service: TransactionsService = Depends(get_transaction_service),
) -> list:
    return await service.obtain_drink_ranking(event_id, cobot_id)


@router.get("/transactions/dashboard", response_model=TransactionsDashboardDTO)
async def obtain_transactions_dashboard(
    cobot_id: str = Query(...),
    fecha_inicio: datetime = Query(...),
    fecha_fin: datetime = Query(...),
    # Nombre IANA ("America/Guayaquil"): los días y horas se agrupan en esa zona.
    tz: str = Query("America/Guayaquil", pattern=r"^[A-Za-z0-9_+\-/]{1,64}$"),
    service: TransactionsService = Depends(get_transaction_service),
):
    fecha_inicio = _as_utc(fecha_inicio)
    fecha_fin = _as_utc(fecha_fin)
    if fecha_inicio > fecha_fin:
        raise HTTPException(
            status_code=422,
            detail="fecha_inicio no puede ser posterior a fecha_fin",
        )
    return await service.obtain_dashboard(cobot_id, fecha_inicio, fecha_fin, tz)


@router.get("/get-transactions", response_model=TransactionsPageDTO)
async def list_transactions(
    cobot_id: str = Query(...),
    fecha_inicio: Optional[datetime] = Query(None),
    fecha_fin: Optional[datetime] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=100),
    service: TransactionsService = Depends(get_transaction_service),
):
    return await service.get_transactions_page(
        cobot_id, _as_utc(fecha_inicio), _as_utc(fecha_fin), skip, limit
    )


@router.get("/get-events", response_model=list[EventosResponseDTO])
async def listar_eventos(
    cobot_id: str = Query(...),
    fecha_inicio: Optional[datetime] = Query(None),
    fecha_fin: Optional[datetime] = Query(None),
    tipo_evento: Optional[list[TipoEvento]] = Query(None),
    service: EventService = Depends(get_events_service),
):
    events = await service.event_repository.get_events_filtered(
        cobot_id=cobot_id,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        tipos_evento=tipo_evento,
    )
    return events
