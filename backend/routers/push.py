"""Web Push subscription and test-notification router."""

from datetime import datetime
from typing import Dict, Literal, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

import models
from database import get_db
from routers.auth import get_current_farmer
from services.push import get_vapid_public_key, send_push_to_farmer

router = APIRouter(prefix="/push", tags=["Push"])

IST = ZoneInfo("Asia/Kolkata")
MAX_SUBSCRIPTIONS_PER_FARMER = 5
MAX_TEST_PUSHES_PER_FARMER_PER_DAY = 5

# In-memory daily test push counter per farmer (Asia/Kolkata calendar day)
_TEST_DAILY_PUSHES: Dict[Tuple[str, str], int] = {}


def clear_test_memory() -> None:
    """Clear in-memory test-push rate limit counters."""
    _TEST_DAILY_PUSHES.clear()


class PushKeysIn(BaseModel):
    p256dh: str
    auth: str

    @field_validator("p256dh", "auth")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Push key cannot be empty")
        return cleaned


class PushSubscribeIn(BaseModel):
    endpoint: str
    keys: PushKeysIn
    language: Literal["en", "hi", "kn"] = "en"

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.startswith("https://"):
            raise ValueError("Push endpoint must start with https://")
        if len(cleaned) >= 1000:
            raise ValueError("Push endpoint must be under 1000 characters")
        return cleaned


class PushUnsubscribeIn(BaseModel):
    endpoint: str

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Endpoint cannot be empty")
        return cleaned


@router.get("/public-key")
def get_push_public_key() -> Dict[str, str]:
    """Return the VAPID public key for browser PushManager.subscribe()."""
    pub = get_vapid_public_key()
    if not pub:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Push notifications are not configured.",
        )
    return {"public_key": pub}


@router.post("/subscribe")
def subscribe_push(
    body: PushSubscribeIn,
    request: Request,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> Dict[str, bool]:
    """Save or update a browser push subscription for the logged-in farmer."""
    raw_ua: Optional[str] = request.headers.get("user-agent")
    user_agent = raw_ua.strip()[:200] if raw_ua and raw_ua.strip() else None

    existing = (
        db.query(models.PushSubscription)
        .filter(models.PushSubscription.endpoint == body.endpoint)
        .first()
    )
    if existing:
        existing.farmer_id = current_farmer.farmer_id
        existing.p256dh = body.keys.p256dh
        existing.auth = body.keys.auth
        existing.language = body.language
        existing.user_agent = user_agent
        existing.failure_count = 0
    else:
        sub = models.PushSubscription(
            farmer_id=current_farmer.farmer_id,
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            language=body.language,
            user_agent=user_agent,
            failure_count=0,
        )
        db.add(sub)

    db.flush()

    # Keep at most MAX_SUBSCRIPTIONS_PER_FARMER per farmer (drop oldest)
    farmer_subs = (
        db.query(models.PushSubscription)
        .filter(models.PushSubscription.farmer_id == current_farmer.farmer_id)
        .order_by(models.PushSubscription.created_at.asc(), models.PushSubscription.id.asc())
        .all()
    )
    if len(farmer_subs) > MAX_SUBSCRIPTIONS_PER_FARMER:
        excess = len(farmer_subs) - MAX_SUBSCRIPTIONS_PER_FARMER
        for old_sub in farmer_subs[:excess]:
            db.delete(old_sub)

    db.commit()
    return {"subscribed": True}


@router.post("/unsubscribe")
def unsubscribe_push(
    body: PushUnsubscribeIn,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> Dict[str, bool]:
    """Remove a push subscription belonging to the logged-in farmer."""
    row = (
        db.query(models.PushSubscription)
        .filter(
            models.PushSubscription.farmer_id == current_farmer.farmer_id,
            models.PushSubscription.endpoint == body.endpoint,
        )
        .first()
    )
    if row:
        db.delete(row)
        db.commit()
    return {"unsubscribed": True}


@router.post("/test")
def test_push_notification(
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> Dict[str, int]:
    """Send a test push notification to all of the farmer's subscribed devices."""
    if not get_vapid_public_key():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Push notifications are not configured.",
        )

    day_str = datetime.now(IST).strftime("%Y-%m-%d")
    used = _TEST_DAILY_PUSHES.get((day_str, current_farmer.farmer_id), 0)
    if used >= MAX_TEST_PUSHES_PER_FARMER_PER_DAY:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Test notification limit reached for today.",
        )

    _TEST_DAILY_PUSHES[(day_str, current_farmer.farmer_id)] = used + 1
    sent = send_push_to_farmer(
        db=db,
        farmer_id=current_farmer.farmer_id,
        alert_type="test",
        count_against_daily_cap=False,
    )
    return {"sent": sent}
