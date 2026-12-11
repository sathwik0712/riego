"""SMS alert settings endpoints for farmers."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import get_current_farmer
from services.sms import normalize_phone

router = APIRouter(prefix="/sms", tags=["sms"])


class SmsSettingsOut(BaseModel):
    enabled: bool
    phone_last4: str


class SmsSettingsUpdate(BaseModel):
    enabled: bool


def _phone_last4(phone: str | None) -> str:
    clean = normalize_phone(phone)
    if clean:
        return clean[-4:]
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return digits[-4:] if len(digits) >= 4 else ""


@router.get("/settings", response_model=SmsSettingsOut)
def get_sms_settings(
    farmer: models.Farmer = Depends(get_current_farmer),
) -> SmsSettingsOut:
    """Return whether SMS alerts are enabled for the logged-in farmer."""
    return SmsSettingsOut(
        enabled=bool(getattr(farmer, "sms_enabled", False)),
        phone_last4=_phone_last4(farmer.phone),
    )


@router.put("/settings", response_model=SmsSettingsOut)
def update_sms_settings(
    body: SmsSettingsUpdate,
    farmer: models.Farmer = Depends(get_current_farmer),
    db: Session = Depends(get_db),
) -> SmsSettingsOut:
    """Enable or disable SMS alerts for the logged-in farmer."""
    farmer.sms_enabled = bool(body.enabled)
    db.commit()
    db.refresh(farmer)
    return SmsSettingsOut(
        enabled=bool(farmer.sms_enabled),
        phone_last4=_phone_last4(farmer.phone),
    )
