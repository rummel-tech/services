"""Owner-scoped structured workout results with immutable retry identities."""
from datetime import date, datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from psycopg2.extras import Json
from core.database import get_db, get_cursor
from routers.activity import require_owner, ZONE
from routers.auth import get_current_user

router = APIRouter(prefix="/training", tags=["Training"])
Modality = Literal["strength","swim","murph","bodyweight","run","conditioning","mobility","recovery","other"]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True,allow_inf_nan=False)

class Set(Strict):
    lift: str = Field(min_length=1,max_length=100)
    weight_lb: float = Field(ge=0,le=2000)
    reps: int = Field(ge=1,le=1000)

class Swim(Strict):
    distance_yd: float = Field(gt=0,le=100000)
    seconds: int = Field(gt=0,le=86400)
    continuous: bool = False
    water: Literal["pool","open_water"] = "pool"

class Murph(Strict):
    run1_seconds: int = Field(gt=0,le=86400)
    run2_seconds: int = Field(gt=0,le=86400)
    run1_miles: float = Field(gt=0,le=10)
    run2_miles: float = Field(gt=0,le=10)
    pullups: int = Field(ge=0,le=1000)
    pushups: int = Field(ge=0,le=2000)
    squats: int = Field(ge=0,le=3000)
    vest_lb: float = Field(ge=0,le=100)
    total_seconds: int = Field(gt=0,le=86400)
    partition: str = Field(max_length=200)
    rx_confirmed: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.total_seconds < self.run1_seconds+self.run2_seconds:
            raise ValueError("Total time cannot be less than run splits")
        if self.rx_confirmed and (self.run1_miles!=1 or self.run2_miles!=1 or self.pullups!=100 or self.pushups!=200 or self.squats!=300 or self.vest_lb<20):
            raise ValueError("Rx confirmation requires full distance, repetitions and 20 lb vest")
        return self

class Result(Strict):
    id: UUID
    task_id: UUID
    performed_on: date
    modality: Modality
    duration_minutes: int = Field(ge=1,le=1440)
    notes: str = Field(default="",max_length=8000)
    sets: list[Set] = Field(default_factory=list,max_length=200)
    body_weight_lb: float | None = Field(default=None,gt=0,le=1500)
    swim: Swim | None = None
    murph: Murph | None = None

    @model_validator(mode="after")
    def check(self):
        if self.performed_on > datetime.now(ZONE).date():
            raise ValueError("Cannot record future results")
        if self.modality=="strength" and not self.sets:
            raise ValueError("Record at least one set")
        if (self.swim is not None)!=(self.modality=="swim") or (self.murph is not None)!=(self.modality=="murph"):
            raise ValueError("Modality-specific result required")
        if self.sets and self.modality!="strength":
            raise ValueError("Weighted sets require strength modality")
        return self

class Template(Strict):
    id: UUID
    title: str = Field(min_length=1,max_length=200)
    modality: Modality
    minutes: int = Field(ge=1,le=480)
    details: str = Field(default="",max_length=8000)

@router.get("/results")
def history(user=Depends(get_current_user)):
    owner=require_owner(user)
    with get_db() as conn, get_cursor(conn) as cur:
        cur.execute("SELECT payload FROM training_session_results WHERE user_id=%s ORDER BY performed_on DESC,created_at DESC LIMIT 200",(owner,))
        return [row["payload"] for row in cur.fetchall()]

@router.post("/results")
def record(item:Result,user=Depends(get_current_user)):
    owner=require_owner(user)
    payload=item.model_dump(mode="json")
    with get_db() as conn, get_cursor(conn) as cur:
        cur.execute("""
            INSERT INTO training_session_results(user_id,id,task_id,performed_on,modality,duration_minutes,payload)
            VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING payload
        """,(owner,str(item.id),str(item.task_id),item.performed_on,item.modality,item.duration_minutes,Json(payload)))
        row=cur.fetchone()
        if not row:
            cur.execute("SELECT payload FROM training_session_results WHERE user_id=%s AND (id=%s OR task_id=%s)",(owner,str(item.id),str(item.task_id)))
            rows=cur.fetchall()
            if len(rows)!=1 or rows[0]["payload"]!=payload:
                raise HTTPException(409,"A different result already exists for this workout")
        return payload

@router.get("/templates")
def templates(user=Depends(get_current_user)):
    owner=require_owner(user)
    with get_db() as conn,get_cursor(conn) as cur:
        cur.execute("SELECT payload FROM training_templates WHERE user_id=%s ORDER BY created_at DESC",(owner,))
        return [r["payload"] for r in cur.fetchall()]

@router.put("/templates/{template_id}")
def save_template(template_id:UUID,item:Template,user=Depends(get_current_user)):
    owner=require_owner(user)
    if template_id!=item.id:
        raise HTTPException(422,"Template identity mismatch")
    payload=item.model_dump(mode="json")
    with get_db() as conn,get_cursor(conn) as cur:
        cur.execute("INSERT INTO training_templates(user_id,id,payload) VALUES (%s,%s,%s) ON CONFLICT(user_id,id) DO UPDATE SET payload=EXCLUDED.payload",(owner,str(item.id),Json(payload)))
    return payload
