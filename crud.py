from sqlalchemy.orm import Session
from datetime import datetime
import models
import schemas


def get_shift(db: Session, shift_id: int):
    return db.query(models.Shift).filter(models.Shift.id == shift_id).first()


def get_shifts(db: Session, skip: int = 0, limit: int = 100, active_only: bool = False):
    query = db.query(models.Shift)
    if active_only:
        query = query.filter(models.Shift.is_active == True)
    return query.order_by(models.Shift.created_at.desc()).offset(skip).limit(limit).all()


def create_shift(db: Session, shift: schemas.ShiftCreate):
    db_shift = models.Shift(
        shift_name=shift.shift_name,
        shift_date=shift.shift_date,
        oncall_person=shift.oncall_person,
        remarks=shift.remarks,
    )
    db.add(db_shift)
    db.commit()
    db.refresh(db_shift)
    return db_shift


def update_shift(db: Session, shift_id: int, shift_update: schemas.ShiftUpdate):
    db_shift = get_shift(db, shift_id)
    if not db_shift:
        return None
    update_data = shift_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_shift, key, value)
    db.commit()
    db.refresh(db_shift)
    return db_shift


def close_shift(db: Session, shift_id: int):
    db_shift = get_shift(db, shift_id)
    if not db_shift:
        return None
    db_shift.is_active = False
    db_shift.end_time = datetime.utcnow()
    db.commit()
    db.refresh(db_shift)
    return db_shift


def get_handoff(db: Session, handoff_id: int):
    return db.query(models.Handoff).filter(models.Handoff.id == handoff_id).first()


def get_handoffs(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.Handoff).order_by(models.Handoff.handoff_time.desc()).offset(skip).limit(limit).all()


def get_handoffs_by_shift(db: Session, shift_id: int):
    return db.query(models.Handoff).filter(
        (models.Handoff.from_shift_id == shift_id) | (models.Handoff.to_shift_id == shift_id)
    ).order_by(models.Handoff.handoff_time.desc()).all()


def create_handoff(db: Session, handoff: schemas.HandoffCreate):
    try:
        db_handoff = models.Handoff(
            from_shift_id=handoff.from_shift_id,
            to_shift_id=handoff.to_shift_id,
            handoff_notes=handoff.handoff_notes,
            handed_by=handoff.handed_by,
            received_by=handoff.received_by,
        )

        open_risks = db.query(models.RiskItem).filter(
            models.RiskItem.shift_id == handoff.from_shift_id,
            models.RiskItem.status == "open"
        ).all()

        for risk in open_risks:
            new_risk = models.RiskItem(
                shift_id=handoff.to_shift_id,
                title=risk.title,
                description=risk.description,
                severity=risk.severity,
                status="open",
                assignee=risk.assignee,
                rolled_over=True,
                original_shift_id=risk.original_shift_id if risk.original_shift_id else risk.shift_id,
            )
            risk.status = "rolled_over"
            db.add(new_risk)

        from_shift = get_shift(db, handoff.from_shift_id)
        if from_shift:
            from_shift.is_active = False
            from_shift.end_time = datetime.utcnow()

        to_shift = get_shift(db, handoff.to_shift_id)
        if to_shift:
            to_shift.is_active = True

        db.add(db_handoff)
        db.commit()
        db.refresh(db_handoff)
        return db_handoff
    except Exception:
        db.rollback()
        raise


def get_risk_item(db: Session, risk_id: int):
    return db.query(models.RiskItem).filter(models.RiskItem.id == risk_id).first()


def get_risk_items(db: Session, skip: int = 0, limit: int = 100, status: str = None, shift_id: int = None):
    query = db.query(models.RiskItem)
    if status:
        query = query.filter(models.RiskItem.status == status)
    if shift_id:
        query = query.filter(models.RiskItem.shift_id == shift_id)
    query = query.order_by(models.RiskItem.created_at.desc()).offset(skip)
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def create_risk_item(db: Session, risk: schemas.RiskItemCreate):
    db_risk = models.RiskItem(
        shift_id=risk.shift_id,
        title=risk.title,
        description=risk.description,
        severity=risk.severity,
        assignee=risk.assignee,
    )
    db.add(db_risk)
    db.commit()
    db.refresh(db_risk)
    return db_risk


def update_risk_item(db: Session, risk_id: int, risk_update: schemas.RiskItemUpdate):
    db_risk = get_risk_item(db, risk_id)
    if not db_risk:
        return None
    update_data = risk_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_risk, key, value)
    db.commit()
    db.refresh(db_risk)
    return db_risk


def rollover_risk_item(db: Session, risk_id: int, target_shift_id: int):
    db_risk = get_risk_item(db, risk_id)
    if not db_risk:
        return None
    new_risk = models.RiskItem(
        shift_id=target_shift_id,
        title=db_risk.title,
        description=db_risk.description,
        severity=db_risk.severity,
        status="open",
        assignee=db_risk.assignee,
        rolled_over=True,
        original_shift_id=db_risk.original_shift_id if db_risk.original_shift_id else db_risk.shift_id,
    )
    db_risk.status = "rolled_over"
    db.add(new_risk)
    db.commit()
    db.refresh(new_risk)
    return new_risk


def get_shift_summary(db: Session, shift_id: int):
    shift = get_shift(db, shift_id)
    if not shift:
        return None
    all_risks = get_risk_items(db, shift_id=shift_id, limit=None)
    total = len(all_risks)
    open_count = len([r for r in all_risks if r.status == "open"])
    resolved_count = len([r for r in all_risks if r.status == "resolved"])
    rolled_over_count = len([r for r in all_risks if r.status == "rolled_over"])

    return schemas.HandoffSummary(
        shift_id=shift.id,
        shift_name=shift.shift_name,
        shift_date=shift.shift_date,
        oncall_person=shift.oncall_person,
        total_risks=total,
        open_risks=open_count,
        resolved_risks=resolved_count,
        rolled_over_risks=rolled_over_count,
    )
