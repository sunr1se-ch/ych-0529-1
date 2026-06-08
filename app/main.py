from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from . import models, schemas, crud
from .database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="充电枪插拔与热告警上报服务",
    description="公交总站充电枪插拔次数与电池包热告警独立上报服务",
    version="1.0.0"
)


@app.get("/", tags=["健康检查"])
def health_check():
    return {"status": "healthy", "service": "charging-gun-alert-service", "time": datetime.utcnow().isoformat()}


@app.post("/api/plug", response_model=schemas.PlugRegisterResponse, tags=["插拔登记"])
def register_plug(event: schemas.PlugEventCreate, db: Session = Depends(get_db)):
    """
    插拔事件登记

    - **gun_id**: 充电枪编号
    - **event_time**: 事件发生时间（ISO格式）
    - **plug_type**: 插拔类型，"插" 或 "拔"
    - **temperature**: 电池包表面温度（℃）
    """
    result = crud.register_plug_event(db, event)
    if not result.success and not result.gun_restricted:
        raise HTTPException(status_code=404, detail=result.message)
    return result


@app.get("/api/gun/{gun_id}", response_model=schemas.ChargingGunResponse, tags=["枪状态查询"])
def get_gun_status(gun_id: str, db: Session = Depends(get_db)):
    """
    查询充电枪实时状态

    - **gun_id**: 充电枪编号
    """
    status = crud.get_gun_status(db, gun_id)
    if not status:
        raise HTTPException(status_code=404, detail=f"充电枪 {gun_id} 不存在")
    return status


@app.post("/api/gun/{gun_id}/unrestrict", response_model=schemas.UnrestrictResponse, tags=["限用解除"])
def unrestrict_gun(gun_id: str, db: Session = Depends(get_db)):
    """
    解除充电枪限用状态（运维操作）

    - **gun_id**: 充电枪编号
    """
    gun = crud.get_gun(db, gun_id)
    if not gun:
        raise HTTPException(status_code=404, detail=f"充电枪 {gun_id} 不存在")

    if not gun.is_restricted:
        return schemas.UnrestrictResponse(
            success=True,
            message=f"充电枪 {gun_id} 未处于限用状态",
            gun_id=gun_id
        )

    crud.unrestrict_gun(db, gun_id)
    return schemas.UnrestrictResponse(
        success=True,
        message=f"充电枪 {gun_id} 限用状态已解除",
        gun_id=gun_id
    )


@app.get("/api/guns/restricted", response_model=List[schemas.ChargingGunResponse], tags=["限用枪列表"])
def list_restricted_guns(db: Session = Depends(get_db)):
    """
    获取所有处于限用状态的充电枪列表
    """
    restricted_guns = crud.get_restricted_guns(db)
    result = []
    for gun in restricted_guns:
        status = crud.get_gun_status(db, gun.gun_id)
        if status:
            result.append(status)
    return result
