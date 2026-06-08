from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from .database import engine, Base, SessionLocal
from . import models, schemas, crud


def init_database():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        _init_guns(db)
        _init_demo_data(db)
        print("演示数据初始化完成")
    finally:
        db.close()


def _init_guns(db: Session):
    guns = [
        {"gun_id": "GUN-001", "station_id": "STA-01", "max_plug_count": 50000},
        {"gun_id": "GUN-002", "station_id": "STA-01", "max_plug_count": 50000},
        {"gun_id": "GUN-003", "station_id": "STA-02", "max_plug_count": 50000},
        {"gun_id": "GUN-004", "station_id": "STA-02", "max_plug_count": 50000},
        {"gun_id": "GUN-005", "station_id": "STA-03", "max_plug_count": 50000},
    ]

    for gun_data in guns:
        existing = crud.get_gun(db, gun_data["gun_id"])
        if not existing:
            gun = schemas.ChargingGunCreate(**gun_data)
            crud.create_gun(db, gun)
            print(f"已创建充电枪: {gun_data['gun_id']}")


def _init_demo_data(db: Session):
    now = datetime.utcnow()

    print("正在生成演示数据...")

    # GUN-001: 正常使用，无告警
    _create_plug_events(db, "GUN-001", now - timedelta(hours=5), [
        ("插", 35.2), ("拔", 36.1),
        ("插", 34.8), ("拔", 35.5),
    ], interval_minutes=30)

    # GUN-002: 有频繁插拔，但无热告警（未限用）
    frequent_start = now - timedelta(hours=2)
    _create_plug_events(db, "GUN-002", frequent_start, [
        ("插", 38.0), ("拔", 38.5),
        ("插", 37.8), ("拔", 39.0),
    ], interval_minutes=2)

    # GUN-003: 有热告警，但无频繁插拔（未限用）
    _create_plug_events(db, "GUN-003", now - timedelta(hours=1), [
        ("插", 42.0), ("拔", 53.5),
    ], interval_minutes=15)

    # GUN-004: 24小时内同时有频繁插拔和热告警（已限用）
    restrict_start = now - timedelta(hours=3)
    events = [
        ("插", 39.0), ("拔", 40.0),
        ("插", 41.0), ("拔", 52.5),
    ]
    _create_plug_events_and_check(db, "GUN-004", restrict_start, events, interval_minutes=3)

    # GUN-005: 正常使用，有一些历史数据
    _create_plug_events(db, "GUN-005", now - timedelta(hours=10), [
        ("插", 33.0), ("拔", 34.0),
        ("插", 32.5), ("拔", 33.8),
        ("插", 35.0), ("拔", 36.2),
    ], interval_minutes=60)

    print("演示数据生成完成")


def _create_plug_events(db: Session, gun_id: str, start_time: datetime, events: list, interval_minutes: int):
    current_time = start_time
    for plug_type, temp in events:
        event = schemas.PlugEventCreate(
            gun_id=gun_id,
            event_time=current_time,
            plug_type=plug_type,
            temperature=temp
        )
        db_event = models.PlugEvent(
            gun_id=event.gun_id,
            event_time=event.event_time,
            plug_type=event.plug_type,
            temperature=event.temperature
        )
        db.add(db_event)

        if temp >= 52.0:
            gun = crud.get_gun(db, gun_id)
            if gun:
                gun.heat_alert_at = current_time
                alert = models.AlertRecord(
                    gun_id=gun_id,
                    alert_type="热告警",
                    alert_time=current_time,
                    description=f"电池包温度 {temp}℃ ≥ 52℃"
                )
                db.add(alert)

        current_time += timedelta(minutes=interval_minutes)
    db.commit()


def _create_plug_events_and_check(db: Session, gun_id: str, start_time: datetime, events: list, interval_minutes: int):
    current_time = start_time
    for idx, (plug_type, temp) in enumerate(events):
        event = schemas.PlugEventCreate(
            gun_id=gun_id,
            event_time=current_time,
            plug_type=plug_type,
            temperature=temp
        )
        result = crud.register_plug_event(db, event)
        if result.triggered_alerts:
            print(f"  GUN-004 事件 {idx+1} 触发告警: {result.triggered_alerts}")
        if result.gun_restricted:
            print(f"  GUN-004 已进入限用状态")
        current_time += timedelta(minutes=interval_minutes)


if __name__ == "__main__":
    init_database()
