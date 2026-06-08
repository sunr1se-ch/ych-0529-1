from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from typing import List, Optional, Tuple

from . import models, schemas


HEAT_ALERT_THRESHOLD = 52.0
FREQUENT_PLUG_WINDOW_MINUTES = 10
FREQUENT_PLUG_THRESHOLD = 4
RESTRICTION_WINDOW_HOURS = 24


def get_gun(db: Session, gun_id: str) -> Optional[models.ChargingGun]:
    return db.query(models.ChargingGun).filter(models.ChargingGun.gun_id == gun_id).first()


def create_gun(db: Session, gun: schemas.ChargingGunCreate) -> models.ChargingGun:
    db_gun = models.ChargingGun(
        gun_id=gun.gun_id,
        station_id=gun.station_id,
        max_plug_count=gun.max_plug_count
    )
    db.add(db_gun)
    db.commit()
    db.refresh(db_gun)
    return db_gun


def get_restricted_guns(db: Session) -> List[models.ChargingGun]:
    return db.query(models.ChargingGun).filter(models.ChargingGun.is_restricted == True).all()


def get_total_plug_count(db: Session, gun_id: str) -> int:
    return db.query(models.PlugEvent).filter(models.PlugEvent.gun_id == gun_id).count()


def get_recent_alerts(db: Session, gun_id: str, hours: int = 24) -> List[str]:
    since = datetime.utcnow() - timedelta(hours=hours)
    alerts = db.query(models.AlertRecord).filter(
        models.AlertRecord.gun_id == gun_id,
        models.AlertRecord.alert_time >= since
    ).order_by(models.AlertRecord.alert_time.desc()).all()
    return [f"{a.alert_type}@{a.alert_time.strftime('%Y-%m-%d %H:%M:%S')}" for a in alerts]


def check_frequent_plug(db: Session, gun_id: str, event_time: datetime) -> bool:
    window_start = event_time - timedelta(minutes=FREQUENT_PLUG_WINDOW_MINUTES)
    count = db.query(models.PlugEvent).filter(
        models.PlugEvent.gun_id == gun_id,
        models.PlugEvent.event_time >= window_start,
        models.PlugEvent.event_time <= event_time
    ).count()
    return count >= FREQUENT_PLUG_THRESHOLD


def check_heat_alert(temperature: float) -> bool:
    return temperature >= HEAT_ALERT_THRESHOLD


def check_should_restrict(db: Session, gun_id: str, current_time: datetime) -> Tuple[bool, Optional[str]]:
    gun = get_gun(db, gun_id)
    if not gun:
        return False, None

    window_start = current_time - timedelta(hours=RESTRICTION_WINDOW_HOURS)

    has_frequent = False
    if gun.frequent_plug_at and gun.frequent_plug_at >= window_start:
        has_frequent = True
    else:
        frequent_count = db.query(models.AlertRecord).filter(
            models.AlertRecord.gun_id == gun_id,
            models.AlertRecord.alert_type == "频繁插拔",
            models.AlertRecord.alert_time >= window_start
        ).count()
        has_frequent = frequent_count > 0

    has_heat = False
    if gun.heat_alert_at and gun.heat_alert_at >= window_start:
        has_heat = True
    else:
        heat_count = db.query(models.AlertRecord).filter(
            models.AlertRecord.gun_id == gun_id,
            models.AlertRecord.alert_type == "热告警",
            models.AlertRecord.alert_time >= window_start
        ).count()
        has_heat = heat_count > 0

    if has_frequent and has_heat:
        reason = f"24小时内同时出现频繁插拔与热告警（频繁插拔@{gun.frequent_plug_at or '最近24小时内'}，热告警@{gun.heat_alert_at or '最近24小时内'}）"
        return True, reason

    return False, None


def create_alert(db: Session, gun_id: str, alert_type: str, alert_time: datetime, description: Optional[str] = None) -> models.AlertRecord:
    alert = models.AlertRecord(
        gun_id=gun_id,
        alert_type=alert_type,
        alert_time=alert_time,
        description=description
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def restrict_gun(db: Session, gun_id: str, reason: str, event_time: datetime) -> Optional[models.ChargingGun]:
    gun = get_gun(db, gun_id)
    if gun:
        gun.is_restricted = True
        gun.restricted_reason = reason
        gun.restricted_at = event_time
        gun.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(gun)
    return gun


def unrestrict_gun(db: Session, gun_id: str) -> Optional[models.ChargingGun]:
    gun = get_gun(db, gun_id)
    if gun:
        gun.is_restricted = False
        gun.restricted_reason = None
        gun.restricted_at = None
        gun.frequent_plug_at = None
        gun.heat_alert_at = None
        gun.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(gun)
    return gun


def register_plug_event(db: Session, event: schemas.PlugEventCreate) -> schemas.PlugRegisterResponse:
    gun = get_gun(db, event.gun_id)

    if not gun:
        return schemas.PlugRegisterResponse(
            success=False,
            message=f"充电枪 {event.gun_id} 不存在"
        )

    if gun.is_restricted:
        return schemas.PlugRegisterResponse(
            success=False,
            message=f"充电枪 {event.gun_id} 处于限用状态，拒绝新的插拔登记",
            gun_restricted=True,
            restriction_reason=gun.restricted_reason
        )

    db_event = models.PlugEvent(
        gun_id=event.gun_id,
        event_time=event.event_time,
        plug_type=event.plug_type,
        temperature=event.temperature
    )
    db.add(db_event)
    db.flush()

    triggered_alerts: List[str] = []
    current_time = event.event_time

    is_frequent = check_frequent_plug(db, event.gun_id, current_time)
    if is_frequent:
        description = f"{FREQUENT_PLUG_WINDOW_MINUTES}分钟内插拔{FREQUENT_PLUG_THRESHOLD}次"
        create_alert(db, event.gun_id, "频繁插拔", current_time, description)
        triggered_alerts.append("频繁插拔")
        gun.frequent_plug_at = current_time

    is_heat = check_heat_alert(event.temperature)
    if is_heat:
        description = f"电池包温度 {event.temperature}℃ ≥ {HEAT_ALERT_THRESHOLD}℃"
        create_alert(db, event.gun_id, "热告警", current_time, description)
        triggered_alerts.append("热告警")
        gun.heat_alert_at = current_time

    should_restrict, restrict_reason = check_should_restrict(db, event.gun_id, current_time)
    if should_restrict:
        restrict_gun(db, event.gun_id, restrict_reason, current_time)
        create_alert(db, event.gun_id, "限用", current_time, restrict_reason)
        triggered_alerts.append("限用")

    db.commit()
    db.refresh(db_event)
    db.refresh(gun)

    return schemas.PlugRegisterResponse(
        success=True,
        message="插拔登记成功",
        event=schemas.PlugEventResponse.model_validate(db_event),
        triggered_alerts=triggered_alerts,
        gun_restricted=gun.is_restricted,
        restriction_reason=gun.restricted_reason
    )


def get_gun_status(db: Session, gun_id: str) -> Optional[schemas.ChargingGunResponse]:
    gun = get_gun(db, gun_id)
    if not gun:
        return None

    total_count = get_total_plug_count(db, gun_id)
    recent_alerts = get_recent_alerts(db, gun_id)

    return schemas.ChargingGunResponse(
        gun_id=gun.gun_id,
        station_id=gun.station_id,
        max_plug_count=gun.max_plug_count,
        is_restricted=gun.is_restricted,
        restricted_reason=gun.restricted_reason,
        restricted_at=gun.restricted_at,
        frequent_plug_at=gun.frequent_plug_at,
        heat_alert_at=gun.heat_alert_at,
        total_plug_count=total_count,
        recent_alerts=recent_alerts
    )
