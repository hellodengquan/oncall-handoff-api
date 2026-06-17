from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class Shift(Base):
    __tablename__ = "shifts"

    id = Column(Integer, primary_key=True, index=True)
    shift_name = Column(String(50), nullable=False)
    shift_date = Column(String(20), nullable=False)
    oncall_person = Column(String(100), nullable=False)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    remarks = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    handoffs_from = relationship("Handoff", foreign_keys="Handoff.from_shift_id", back_populates="from_shift")
    handoffs_to = relationship("Handoff", foreign_keys="Handoff.to_shift_id", back_populates="to_shift")
    risk_items = relationship("RiskItem", back_populates="shift")


class Handoff(Base):
    __tablename__ = "handoffs"

    id = Column(Integer, primary_key=True, index=True)
    from_shift_id = Column(Integer, ForeignKey("shifts.id"), nullable=False)
    to_shift_id = Column(Integer, ForeignKey("shifts.id"), nullable=False)
    handoff_time = Column(DateTime, default=datetime.utcnow)
    handoff_notes = Column(Text, default="")
    handed_by = Column(String(100), nullable=False)
    received_by = Column(String(100), nullable=False)
    status = Column(String(20), default="completed")

    from_shift = relationship("Shift", foreign_keys=[from_shift_id], back_populates="handoffs_from")
    to_shift = relationship("Shift", foreign_keys=[to_shift_id], back_populates="handoffs_to")


class RiskItem(Base):
    __tablename__ = "risk_items"

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("shifts.id"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    severity = Column(String(20), default="medium")
    status = Column(String(20), default="open")
    assignee = Column(String(100), default="")
    rolled_over = Column(Boolean, default=False)
    original_shift_id = Column(Integer, nullable=True)
    resolution = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    shift = relationship("Shift", back_populates="risk_items")
