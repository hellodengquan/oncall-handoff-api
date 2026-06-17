from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List

import models
import schemas
import crud
from database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="值班交接风险跟踪系统",
    description="用于记录班次交接、登记风险事项并追踪未完成项滚动的后端服务",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["根目录"])
def root():
    return {
        "message": "值班交接风险跟踪系统 API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.post("/shifts/", response_model=schemas.Shift, tags=["班次管理"])
def create_shift(shift: schemas.ShiftCreate, db: Session = Depends(get_db)):
    return crud.create_shift(db=db, shift=shift)


@app.get("/shifts/", response_model=List[schemas.Shift], tags=["班次管理"])
def get_shifts(skip: int = 0, limit: int = 100, active_only: bool = False, db: Session = Depends(get_db)):
    return crud.get_shifts(db, skip=skip, limit=limit, active_only=active_only)


@app.get("/shifts/{shift_id}", response_model=schemas.ShiftDetail, tags=["班次管理"])
def get_shift(shift_id: int, db: Session = Depends(get_db)):
    db_shift = crud.get_shift(db, shift_id=shift_id)
    if db_shift is None:
        raise HTTPException(status_code=404, detail="班次不存在")
    return db_shift


@app.put("/shifts/{shift_id}", response_model=schemas.Shift, tags=["班次管理"])
def update_shift(shift_id: int, shift_update: schemas.ShiftUpdate, db: Session = Depends(get_db)):
    db_shift = crud.update_shift(db, shift_id=shift_id, shift_update=shift_update)
    if db_shift is None:
        raise HTTPException(status_code=404, detail="班次不存在")
    return db_shift


@app.post("/shifts/{shift_id}/close", response_model=schemas.Shift, tags=["班次管理"])
def close_shift(shift_id: int, db: Session = Depends(get_db)):
    db_shift = crud.close_shift(db, shift_id=shift_id)
    if db_shift is None:
        raise HTTPException(status_code=404, detail="班次不存在")
    return db_shift


@app.get("/shifts/{shift_id}/summary", response_model=schemas.HandoffSummary, tags=["班次管理"])
def get_shift_summary(shift_id: int, db: Session = Depends(get_db)):
    summary = crud.get_shift_summary(db, shift_id=shift_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="班次不存在")
    return summary


@app.post("/handoffs/", response_model=schemas.Handoff, tags=["交接管理"])
def create_handoff(handoff: schemas.HandoffCreate, db: Session = Depends(get_db)):
    if handoff.from_shift_id == handoff.to_shift_id:
        raise HTTPException(status_code=400, detail="交班班次与接班班次不能相同")
    from_shift = crud.get_shift(db, shift_id=handoff.from_shift_id)
    if from_shift is None:
        raise HTTPException(status_code=404, detail="交班班次不存在")
    if not from_shift.is_active:
        raise HTTPException(status_code=400, detail="交班班次已关闭，无法再次交接")
    to_shift = crud.get_shift(db, shift_id=handoff.to_shift_id)
    if to_shift is None:
        raise HTTPException(status_code=404, detail="接班班次不存在")
    if not to_shift.is_active:
        raise HTTPException(status_code=400, detail="接班班次已关闭，无法作为接班班次")
    return crud.create_handoff(db=db, handoff=handoff)


@app.get("/handoffs/", response_model=List[schemas.Handoff], tags=["交接管理"])
def get_handoffs(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud.get_handoffs(db, skip=skip, limit=limit)


@app.get("/handoffs/{handoff_id}", response_model=schemas.HandoffDetail, tags=["交接管理"])
def get_handoff(handoff_id: int, db: Session = Depends(get_db)):
    db_handoff = crud.get_handoff(db, handoff_id=handoff_id)
    if db_handoff is None:
        raise HTTPException(status_code=404, detail="交接记录不存在")
    return db_handoff


@app.get("/shifts/{shift_id}/handoffs/", response_model=List[schemas.Handoff], tags=["交接管理"])
def get_shift_handoffs(shift_id: int, db: Session = Depends(get_db)):
    return crud.get_handoffs_by_shift(db, shift_id=shift_id)


@app.post("/risks/", response_model=schemas.RiskItem, tags=["风险事项"])
def create_risk_item(risk: schemas.RiskItemCreate, db: Session = Depends(get_db)):
    shift = crud.get_shift(db, shift_id=risk.shift_id)
    if shift is None:
        raise HTTPException(status_code=404, detail="班次不存在")
    return crud.create_risk_item(db=db, risk=risk)


@app.get("/risks/", response_model=List[schemas.RiskItem], tags=["风险事项"])
def get_risk_items(
    skip: int = 0,
    limit: int = 100,
    status: str = None,
    shift_id: int = None,
    db: Session = Depends(get_db),
):
    return crud.get_risk_items(db, skip=skip, limit=limit, status=status, shift_id=shift_id)


@app.get("/risks/{risk_id}", response_model=schemas.RiskItem, tags=["风险事项"])
def get_risk_item(risk_id: int, db: Session = Depends(get_db)):
    db_risk = crud.get_risk_item(db, risk_id=risk_id)
    if db_risk is None:
        raise HTTPException(status_code=404, detail="风险事项不存在")
    return db_risk


@app.put("/risks/{risk_id}", response_model=schemas.RiskItem, tags=["风险事项"])
def update_risk_item(risk_id: int, risk_update: schemas.RiskItemUpdate, db: Session = Depends(get_db)):
    db_risk = crud.update_risk_item(db, risk_id=risk_id, risk_update=risk_update)
    if db_risk is None:
        raise HTTPException(status_code=404, detail="风险事项不存在")
    return db_risk


@app.post("/risks/{risk_id}/rollover", response_model=schemas.RiskItem, tags=["风险事项"])
def rollover_risk_item(risk_id: int, rollover: schemas.RiskItemRollOver, db: Session = Depends(get_db)):
    target_shift = crud.get_shift(db, shift_id=rollover.target_shift_id)
    if target_shift is None:
        raise HTTPException(status_code=404, detail="目标班次不存在")
    new_risk = crud.rollover_risk_item(db, risk_id=risk_id, target_shift_id=rollover.target_shift_id)
    if new_risk is None:
        raise HTTPException(status_code=404, detail="风险事项不存在")
    return new_risk
