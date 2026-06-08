from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List


class PlugEventCreate(BaseModel):
    gun_id: str = Field(..., description="充电枪编号")
    event_time: datetime = Field(..., description="插拔事件发生时间")
    plug_type: str = Field(..., pattern="^(插|拔)$", description="插拔类型：插或拔")
    temperature: float = Field(..., description="电池包表面温度（℃）")


class PlugEventResponse(BaseModel):
    id: int
    gun_id: str
    event_time: datetime
    plug_type: str
    temperature: float
    created_at: datetime

    class Config:
        from_attributes = True


class ChargingGunBase(BaseModel):
    gun_id: str
    station_id: str
    max_plug_count: int


class ChargingGunCreate(ChargingGunBase):
    pass


class ChargingGunResponse(BaseModel):
    gun_id: str
    station_id: str
    max_plug_count: int
    is_restricted: bool
    restricted_reason: Optional[str]
    restricted_at: Optional[datetime]
    frequent_plug_at: Optional[datetime]
    heat_alert_at: Optional[datetime]
    total_plug_count: int
    recent_alerts: List[str]

    class Config:
        from_attributes = True


class AlertRecordResponse(BaseModel):
    id: int
    gun_id: str
    alert_type: str
    alert_time: datetime
    description: Optional[str]

    class Config:
        from_attributes = True


class PlugRegisterResponse(BaseModel):
    success: bool
    message: str
    event: Optional[PlugEventResponse] = None
    triggered_alerts: List[str] = Field(default_factory=list)
    gun_restricted: bool = False
    restriction_reason: Optional[str] = None


class UnrestrictResponse(BaseModel):
    success: bool
    message: str
    gun_id: str
