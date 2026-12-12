"""Supervisor email recipient endpoints per field."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import get_current_farmer
from services.email_alerts import normalize_optional_email

router = APIRouter(prefix="/fields", tags=["supervisors"])

MAX_SUPERVISORS_PER_FIELD = 3


class SupervisorEmailOut(BaseModel):
    id: int
    email: str


class SupervisorEmailCreate(BaseModel):
    email: str


def _get_owned_field(
    db: Session,
    field_id: int,
    farmer: models.Farmer,
) -> models.Field:
    field = (
        db.query(models.Field)
        .filter(
            models.Field.id == field_id,
            models.Field.farmer_id == farmer.farmer_id,
        )
        .first()
    )
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found")
    return field


@router.get("/{field_id}/supervisors", response_model=List[SupervisorEmailOut])
def list_supervisors(
    field_id: int,
    farmer: models.Farmer = Depends(get_current_farmer),
    db: Session = Depends(get_db),
) -> List[SupervisorEmailOut]:
    """List supervisor email addresses configured for one owned field."""
    _get_owned_field(db, field_id, farmer)
    rows = (
        db.query(models.SupervisorEmail)
        .filter(models.SupervisorEmail.field_id == field_id)
        .order_by(models.SupervisorEmail.id.asc())
        .all()
    )
    return [SupervisorEmailOut(id=r.id, email=r.email) for r in rows]


@router.post(
    "/{field_id}/supervisors",
    response_model=SupervisorEmailOut,
    status_code=status.HTTP_201_CREATED,
)
def add_supervisor(
    field_id: int,
    body: SupervisorEmailCreate,
    farmer: models.Farmer = Depends(get_current_farmer),
    db: Session = Depends(get_db),
) -> SupervisorEmailOut:
    """Add a supervisor email to an owned field (max 3, lowercased, no duplicates)."""
    _get_owned_field(db, field_id, farmer)

    clean_email, is_valid = normalize_optional_email(body.email)
    if not clean_email or not is_valid:
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")

    existing = (
        db.query(models.SupervisorEmail)
        .filter(models.SupervisorEmail.field_id == field_id)
        .all()
    )
    if any(r.email.lower() == clean_email for r in existing):
        raise HTTPException(
            status_code=409,
            detail="This supervisor email is already added for this field.",
        )
    if len(existing) >= MAX_SUPERVISORS_PER_FIELD:
        raise HTTPException(
            status_code=422,
            detail=f"You can add at most {MAX_SUPERVISORS_PER_FIELD} supervisor emails per field.",
        )

    row = models.SupervisorEmail(field_id=field_id, email=clean_email)
    db.add(row)
    db.commit()
    db.refresh(row)
    return SupervisorEmailOut(id=row.id, email=row.email)


@router.delete("/{field_id}/supervisors/{supervisor_id}")
def delete_supervisor(
    field_id: int,
    supervisor_id: int,
    farmer: models.Farmer = Depends(get_current_farmer),
    db: Session = Depends(get_db),
):
    """Remove a supervisor email from an owned field."""
    _get_owned_field(db, field_id, farmer)

    row = (
        db.query(models.SupervisorEmail)
        .filter(
            models.SupervisorEmail.id == supervisor_id,
            models.SupervisorEmail.field_id == field_id,
        )
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Supervisor email not found")

    db.delete(row)
    db.commit()
    return {"deleted": True, "id": supervisor_id}
