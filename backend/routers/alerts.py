from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import get_current_farmer
from schemas import AlertItemOut, AlertReadAllOut, AlertsListOut

router = APIRouter(prefix="/alerts", tags=["Alerts"])

RESOLVED_LOOKBACK_DAYS = 7


def _serialize_alert(alert: models.Alert, field: models.Field) -> AlertItemOut:
    """Convert an Alert and its Field into the API response item."""
    field_name = field.nickname or f"Field {field.id}"
    return AlertItemOut(
        id=alert.id,
        field_id=alert.field_id,
        field_name=field_name,
        alert_type=alert.alert_type,
        severity=alert.severity,
        message=alert.message,
        action=alert.action,
        params=alert.params,
        status=alert.status,
        created_at=alert.created_at,
        resolved_at=alert.resolved_at,
        is_read=alert.read_at is not None,
    )


@router.get("", response_model=AlertsListOut)
@router.get("/", response_model=AlertsListOut, include_in_schema=False)
def list_alerts(
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> AlertsListOut:
    """Return active alerts and resolved alerts from the last 7 days for the logged-in farmer."""
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=RESOLVED_LOOKBACK_DAYS)
        status_order = case((models.Alert.status == "active", 0), else_=1)

        rows = (
            db.query(models.Alert, models.Field)
            .join(models.Field, models.Alert.field_id == models.Field.id)
            .filter(
                models.Field.farmer_id == current_farmer.farmer_id,
                or_(
                    models.Alert.status == "active",
                    and_(
                        models.Alert.status == "resolved",
                        func.coalesce(models.Alert.resolved_at, models.Alert.created_at) >= cutoff,
                    ),
                ),
            )
            .order_by(
                status_order.asc(),
                models.Alert.created_at.desc(),
                models.Alert.id.desc(),
            )
            .all()
        )

        items = [_serialize_alert(alert, field) for alert, field in rows]
        active_count = sum(1 for item in items if item.status == "active")
        unread_count = sum(1 for item in items if not item.is_read)

        return AlertsListOut(
            alerts=items,
            active_count=active_count,
            unread_count=unread_count,
        )
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Failed to list alerts: {exc.__class__.__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load alerts right now. Try again later.",
        )


@router.post("/read-all", response_model=AlertReadAllOut)
@router.post("/read-all/", response_model=AlertReadAllOut, include_in_schema=False)
def mark_all_alerts_read(
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> AlertReadAllOut:
    """Mark all unread alerts belonging to the logged-in farmer as read."""
    try:
        now_utc = datetime.now(timezone.utc)
        unread_rows = (
            db.query(models.Alert)
            .join(models.Field, models.Alert.field_id == models.Field.id)
            .filter(
                models.Field.farmer_id == current_farmer.farmer_id,
                models.Alert.read_at.is_(None),
            )
            .all()
        )

        changed = 0
        for alert in unread_rows:
            alert.read_at = now_utc
            changed += 1

        if changed > 0:
            db.commit()

        return AlertReadAllOut(updated=changed)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Failed to mark all alerts read: {exc.__class__.__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not update alerts right now. Try again later.",
        )


@router.post("/{alert_id}/read", response_model=AlertItemOut)
@router.post("/{alert_id}/read/", response_model=AlertItemOut, include_in_schema=False)
def mark_alert_read(
    alert_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> AlertItemOut:
    """Mark a single alert as read if it belongs to the logged-in farmer."""
    try:
        row = (
            db.query(models.Alert, models.Field)
            .join(models.Field, models.Alert.field_id == models.Field.id)
            .filter(
                models.Alert.id == alert_id,
                models.Field.farmer_id == current_farmer.farmer_id,
            )
            .first()
        )
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Alert not found.",
            )

        alert, field = row
        if alert.read_at is None:
            alert.read_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(alert)

        return _serialize_alert(alert, field)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Failed to mark alert read: {exc.__class__.__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not update alert right now. Try again later.",
        )
