from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List


class ShiftBase(BaseModel):
    shift_name: str
    shift_date: str
    oncall_person: str
    remarks: Optional[str] = ""


class ShiftCreate(ShiftBase):
    pass


class ShiftUpdate(BaseModel):
    shift_name: Optional[str] = None
    oncall_person: Optional[str] = None
    remarks: Optional[str] = None
    is_active: Optional[bool] = None


class Shift(ShiftBase):
    id: int
    start_time: datetime
    end_time: Optional[datetime] = None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ShiftDetail(Shift):
    risk_items: List["RiskItem"] = []


class HandoffBase(BaseModel):
    from_shift_id: int
    to_shift_id: int
    handoff_notes: Optional[str] = ""
    handed_by: str
    received_by: str


class HandoffCreate(HandoffBase):
    pass


class Handoff(HandoffBase):
    id: int
    handoff_time: datetime
    status: str

    class Config:
        from_attributes = True


class HandoffDetail(Handoff):
    from_shift: Optional[Shift] = None
    to_shift: Optional[Shift] = None


class RiskItemBase(BaseModel):
    title: str
    description: Optional[str] = ""
    severity: Optional[str] = "medium"
    assignee: Optional[str] = ""


class RiskItemCreate(RiskItemBase):
    shift_id: int


class RiskItemUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    severity: Optional[str] = None
    status: Optional[str] = None
    assignee: Optional[str] = None
    resolution: Optional[str] = None


class RiskItem(RiskItemBase):
    id: int
    shift_id: int
    status: str
    rolled_over: bool
    original_shift_id: Optional[int] = None
    resolution: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RiskItemRollOver(BaseModel):
    target_shift_id: int


class HandoffSummary(BaseModel):
    shift_id: int
    shift_name: str
    shift_date: str
    oncall_person: str
    total_risks: int
    open_risks: int
    resolved_risks: int
    rolled_over_risks: int


ShiftDetail.model_rebuild()
