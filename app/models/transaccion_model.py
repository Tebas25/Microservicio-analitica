from typing import Annotated, Optional
from bson import ObjectId
from pydantic import BaseModel, Field, BeforeValidator, ConfigDict
from datetime import datetime, timezone

PyObjectId = Annotated[
    str, BeforeValidator(lambda v: str(v) if isinstance(v, ObjectId) else v)
]


class TransactionsEntity(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    evento_id: Optional[str] = None
    cobot_id: str
    fecha: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    item: str
    ingreso: float

    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
    )
