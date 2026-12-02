import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from routers.auth import require_token
from core.internal_identity import OWNER_ID

router = APIRouter(
    prefix="/consumption",
    tags=["Nutrition Consumption"],
)

ZONE = ZoneInfo("America/Chicago")
NUTRIENTS = ("calories", "protein_g", "carbs_g", "fat_g")


class ConsumptionEntry(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    id: UUID
    name: str = Field(min_length=1, max_length=250)
    meal_type: Literal[
        "breakfast", "lunch", "dinner", "snack"
    ]
    calories: int | None = Field(
        default=None, ge=0, le=20000
    )
    protein_g: Decimal | None = Field(
        default=None, ge=0, le=2000, decimal_places=2
    )
    carbs_g: Decimal | None = Field(
        default=None, ge=0, le=2000, decimal_places=2
    )
    fat_g: Decimal | None = Field(
        default=None, ge=0, le=2000, decimal_places=2
    )


def owner_id(user):
    if user.user_id != OWNER_ID:
        raise HTTPException(403, "Owner required")

    return OWNER_ID


async def connect():
    return await asyncpg.connect(
        os.environ["DATABASE_URL"],
        timeout=5,
        command_timeout=10,
    )


@router.post("", status_code=201)
async def record_consumption(
    item: ConsumptionEntry,
    user=Depends(require_token),
):
    owner = owner_id(user)
    conn = await connect()

    try:
        async with conn.transaction():
            await conn.execute("""
                INSERT INTO nutrition_consumption_events (
                    id, user_id, name, meal_type,
                    calories, protein_g, carbs_g, fat_g
                )
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                ON CONFLICT (id) DO NOTHING
            """,
                item.id, owner, item.name,
                item.meal_type, item.calories,
                item.protein_g, item.carbs_g,
                item.fat_g,
            )

            row = await conn.fetchrow("""
                SELECT *
                FROM nutrition_consumption_events
                WHERE id = $1 AND user_id = $2
            """, item.id, owner)

            fields = ("name", "meal_type", *NUTRIENTS)

            if not row or any(
                row[key] != getattr(item, key)
                for key in fields
            ):
                raise HTTPException(
                    409, "Conflicting consumption identifier"
                )

            return dict(row)
    finally:
        await conn.close()


@router.get("")
async def daily_consumption(
    day: date | None = None,
    user=Depends(require_token),
):
    owner = owner_id(user)
    day = day or datetime.now(ZONE).date()

    start = datetime.combine(day, time.min, ZONE)
    end = datetime.combine(
        day + timedelta(days=1), time.min, ZONE
    )

    conn = await connect()

    try:
        records = await conn.fetch("""
            SELECT id, name, meal_type, calories,
                   protein_g, carbs_g, fat_g, consumed_at
            FROM nutrition_consumption_events
            WHERE user_id = $1
              AND consumed_at >= $2
              AND consumed_at < $3
            ORDER BY consumed_at DESC, id
        """, owner, start, end)
    finally:
        await conn.close()

    rows = [dict(row) for row in records]

    totals = {
        key: sum(
            row[key] for row in rows
            if row[key] is not None
        )
        for key in NUTRIENTS
    }

    missing = {
        key: sum(
            row[key] is None for row in rows
        )
        for key in NUTRIENTS
    }

    return {
        "date": day.isoformat(),
        "totals": totals,
        "missing": missing,
        "entry_count": len(rows),
        "entries": rows,
    }


@router.delete("/{event_id}")
async def delete_consumption(
    event_id: UUID,
    user=Depends(require_token),
):
    owner = owner_id(user)
    conn = await connect()

    try:
        result = await conn.execute("""
            DELETE FROM nutrition_consumption_events
            WHERE id = $1 AND user_id = $2
        """, event_id, owner)

        if result != "DELETE 1":
            raise HTTPException(404, "Entry not found")
    finally:
        await conn.close()

    return {"deleted": True}
