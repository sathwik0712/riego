"""Farmer profile email endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import get_current_farmer
from services.email_alerts import normalize_optional_email

router = APIRouter(prefix="/farmer", tags=["farmer"])


class FarmerEmailOut(BaseModel):
    email: Optional[str] = None


class FarmerEmailUpdate(BaseModel):
    email: Optional[str] = None


@router.get("/email", response_model=FarmerEmailOut)
def get_farmer_email(
    farmer: models.Farmer = Depends(get_current_farmer),
) -> FarmerEmailOut:
    """Return the logged-in farmer's optional email address."""
    return FarmerEmailOut(email=getattr(farmer, "email", None))


@router.put("/email", response_model=FarmerEmailOut)
def update_farmer_email(
    body: FarmerEmailUpdate,
    farmer: models.Farmer = Depends(get_current_farmer),
    db: Session = Depends(get_db),
) -> FarmerEmailOut:
    """Set or clear the logged-in farmer's email address."""
    clean_email, is_valid = normalize_optional_email(body.email)
    if not is_valid:
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")

    farmer.email = clean_email
    db.commit()
    db.refresh(farmer)
    return FarmerEmailOut(email=farmer.email)
