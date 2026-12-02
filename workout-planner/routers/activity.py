from datetime import datetime, date, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from core.database import get_db, get_cursor, USE_SQLITE
from core.internal_identity import OWNER_ID
from routers.auth import get_current_user

router = APIRouter(prefix="/activity", tags=["Daily Activity"])

ZONE = ZoneInfo("America/Chicago")

EXERCISES = (
    "pull_up",
    "push_up",
    "air_squat",
)


class ExerciseSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    exercise: Literal["pull_up", "push_up", "air_squat"]
    repetitions: int = Field(ge=1, le=1000)


def require_owner(user):
    if user.user_id != OWNER_ID:
        raise HTTPException(403, "Owner required")

    if USE_SQLITE:
        raise HTTPException(503, "PostgreSQL required")

    return user.user_id


@router.post("/sets", status_code=201)
def record_set(
    item: ExerciseSet,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                INSERT INTO exercise_set_events (
                    id, user_id, exercise, repetitions
                )
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (id) DO NOTHING
            """, (
                str(item.id),
                owner,
                item.exercise,
                item.repetitions,
            ))

            cur.execute("""
                SELECT *
                FROM exercise_set_events
                WHERE id = %s AND user_id = %s
            """, (str(item.id), owner))

            row = cur.fetchone()

            if (
                not row
                or row["exercise"] != item.exercise
                or row["repetitions"] != item.repetitions
            ):
                raise HTTPException(
                    409, "Conflicting activity identifier"
                )

            return dict(row)


@router.get("/sets")
def daily_sets(
    day: date | None = None,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    day = day or datetime.now(ZONE).date()

    start = datetime.combine(day, time.min, ZONE)
    end = datetime.combine(
        day + timedelta(days=1), time.min, ZONE
    )

    totals = {exercise: 0 for exercise in EXERCISES}

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                SELECT id, exercise, repetitions, performed_at
                FROM exercise_set_events
                WHERE user_id = %s
                  AND performed_at >= %s
                  AND performed_at < %s
                ORDER BY performed_at DESC, id
            """, (owner, start, end))

            rows = [dict(row) for row in cur.fetchall()]

    for row in rows:
        totals[row["exercise"]] += row["repetitions"]

    return {
        "date": day.isoformat(),
        "totals": totals,
        "set_count": len(rows),
        "total_repetitions": sum(totals.values()),
        "sets": rows,
    }


class VolumeTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_target: int | None = Field(
        default=None, ge=0, le=10000
    )
    weekly_target: int | None = Field(
        default=None, ge=0, le=70000
    )


@router.get("/targets")
def get_targets(user=Depends(get_current_user)):
    owner = require_owner(user)

    targets = {
        exercise: {
            "daily_target": None,
            "weekly_target": None,
        }
        for exercise in EXERCISES
    }

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                SELECT exercise, daily_target, weekly_target
                FROM exercise_volume_targets
                WHERE user_id = %s
            """, (owner,))

            for row in cur.fetchall():
                targets[row["exercise"]] = {
                    "daily_target": row["daily_target"],
                    "weekly_target": row["weekly_target"],
                }

    return targets


@router.put("/targets/{exercise}")
def save_target(
    exercise: Literal["pull_up", "push_up", "air_squat"],
    item: VolumeTarget,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                INSERT INTO exercise_volume_targets (
                    user_id, exercise,
                    daily_target, weekly_target
                )
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (user_id, exercise)
                DO UPDATE SET
                    daily_target = EXCLUDED.daily_target,
                    weekly_target = EXCLUDED.weekly_target,
                    updated_at = now()
            """, (
                owner,
                exercise,
                item.daily_target,
                item.weekly_target,
            ))

    return get_targets(user)


@router.get("/weekly")
def weekly_volume(
    day: date | None = None,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    day = day or datetime.now(ZONE).date()
    monday = day - timedelta(days=day.weekday())

    start = datetime.combine(monday, time.min, ZONE)
    end = datetime.combine(
        monday + timedelta(days=7), time.min, ZONE
    )

    days = {
        (monday + timedelta(days=i)).isoformat(): {
            exercise: 0 for exercise in EXERCISES
        }
        for i in range(7)
    }

    totals = {exercise: 0 for exercise in EXERCISES}

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                SELECT exercise, repetitions, performed_at
                FROM exercise_set_events
                WHERE user_id = %s
                  AND performed_at >= %s
                  AND performed_at < %s
            """, (owner, start, end))

            rows = cur.fetchall()

    for row in rows:
        local_date = row["performed_at"].astimezone(
            ZONE
        ).date().isoformat()

        exercise = row["exercise"]
        repetitions = row["repetitions"]

        days[local_date][exercise] += repetitions
        totals[exercise] += repetitions

    return {
        "week_start": monday.isoformat(),
        "week_end": (
            monday + timedelta(days=6)
        ).isoformat(),
        "totals": totals,
        "set_count": len(rows),
        "days": days,
    }


class SetCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repetitions: int = Field(ge=1, le=1000)


@router.patch("/sets/{event_id}")
def correct_set(
    event_id: UUID,
    item: SetCorrection,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                UPDATE exercise_set_events
                SET repetitions = %s
                WHERE id = %s AND user_id = %s
                RETURNING *
            """, (
                item.repetitions,
                str(event_id),
                owner,
            ))

            row = cur.fetchone()

            if not row:
                raise HTTPException(404, "Set not found")

            return dict(row)


@router.delete("/sets/{event_id}")
def remove_set(
    event_id: UUID,
    user=Depends(get_current_user),
):
    owner = require_owner(user)

    with get_db() as conn:
        with get_cursor(conn) as cur:
            cur.execute("""
                DELETE FROM exercise_set_events
                WHERE id = %s AND user_id = %s
                RETURNING id
            """, (str(event_id), owner))

            if not cur.fetchone():
                raise HTTPException(404, "Set not found")

    return {"deleted": True}
