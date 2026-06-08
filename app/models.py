from sqlalchemy import Column, String, Integer, Float, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime

from .database import Base


class ChargingGun(Base):
    __tablename__ = "charging_guns"

    gun_id = Column(String(50), primary_key=True, index=True)
    station_id = Column(String(50), nullable=False)
    max_plug_count = Column(Integer, default=10000)
    is_restricted = Column(Boolean, default=False)
    restricted_reason = Column(String(200), nullable=True)
    restricted_at = Column(DateTime, nullable=True)
    frequent_plug_at = Column(DateTime, nullable=True)
    heat_alert_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    plug_events = relationship("PlugEvent", back_populates="gun", cascade="all, delete-orphan")
    alerts = relationship("AlertRecord", back_populates="gun", cascade="all, delete-orphan")


class PlugEvent(Base):
    __tablename__ = "plug_events"

    id = Column(Integer, primary_key=True, index=True)
    gun_id = Column(String(50), ForeignKey("charging_guns.gun_id"), nullable=False)
    event_time = Column(DateTime, nullable=False)
    plug_type = Column(String(10), nullable=False)
    temperature = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    gun = relationship("ChargingGun", back_populates="plug_events")


class AlertRecord(Base):
    __tablename__ = "alert_records"

    id = Column(Integer, primary_key=True, index=True)
    gun_id = Column(String(50), ForeignKey("charging_guns.gun_id"), nullable=False)
    alert_type = Column(String(20), nullable=False)
    alert_time = Column(DateTime, nullable=False)
    description = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    gun = relationship("ChargingGun", back_populates="alerts")
