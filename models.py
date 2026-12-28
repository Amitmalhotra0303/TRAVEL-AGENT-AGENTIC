from datetime import date
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Profile(BaseModel):
    model_config=ConfigDict(extra="forbid")
    origin: str|None=None
    destination: str|None=None
    start_date: date|None=None
    duration_days: int|None=Field(default=None,ge=2,le=14)
    travellers: int|None=Field(default=None,ge=1,le=12)
    budget_inr: int|None=Field(default=None,gt=0,le=10000000)
    pace: Literal["relaxed","balanced","packed"]|None=None
    interests: list[str]=Field(default_factory=list)
    food_preferences: list[str]=Field(default_factory=list)
    purpose: str|None=None
    hotel_preference: str|None=None

class Turn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    intent: Literal["plan","edit","enquiry","chat","unsupported"]="plan"
    patch: dict=Field(default_factory=dict)
    day: int|None=Field(default=None,ge=1,le=14)
    edit: Literal["lighter","cheaper","sunset","replan"]|None=None
    hotel_id: str|None=None
    room_preference: str|None=Field(default=None,max_length=100)

class ChatIn(BaseModel):
    message: str=Field(min_length=1,max_length=2000)

class Confirmation(BaseModel):
    action_id: str
    payload_hash: str
    approve: bool
