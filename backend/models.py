"""Internal domain dataclasses mirroring PostgreSQL tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass(frozen=True)
class CustomerRecord:
    id: UUID
    name: str
    normalized_name: str
    aliases: list[str] = field(default_factory=list)
    phone: Optional[str] = None
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class TransactionRecord:
    id: UUID
    customer_id: Optional[UUID]
    type: str  # CREDIT_GIVEN | PAYMENT_RECEIVED | CASH_SALE
    amount_paise: int
    raw_transcript: str
    created_at: Optional[datetime] = None
    voided_at: Optional[datetime] = None
    supersedes_id: Optional[UUID] = None
    batch_id: Optional[UUID] = None
