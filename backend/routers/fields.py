import hashlib
import secrets
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Literal, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from database import get_db
import models
from schemas import (
    FieldCreate,
    FieldOut,
    ManualReadingCreate,
    ManualReadingOut,
    FieldLocationUpdate,
    FieldAlertSettingsIn,
    FieldAlertSettingsOut,
    FieldAlertSettingsDefaults,
    FieldExplanationOut,
    FieldAskIn,
    FieldAskOut,
)
from services.sensor import get_field_latest_sensor_reading, STALE_AFTER_MINUTES
from services.conditions import get_field_conditions
from pump import resolve_pump_flow
from ml.predict import predict_for_field
from ml.explain_facts import get_field_facts
from ml.explain_rules import build_explanation
from ml.scheduler import slots_from_recommendation
from ml.ask import build_context, answer_question
from ml.sarvam_client import ask_sarvam
from ml.sarvam_translate import translate_text
from alerts_config import HEAVY_RAIN_MM, STALE_READING_HOURS
from crop_targets import get_target_range
from growth import get_growth_stage
from routers.auth import get_current_farmer


def _generate_device_key() -> tuple[str, str]:
    """Return (plain_key, sha256_hex_hash). The plain key is a 32-byte URL-safe token."""
    plain = secrets.token_urlsafe(32)
    hashed = hashlib.sha256(plain.encode()).hexdigest()
    return plain, hashed


def _jsonable(obj):
    """Recursively convert non-JSON-serializable types to strings."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(i) for i in obj]
    if isinstance(obj, (datetime,)):
        return obj.isoformat()
    try:
        from datetime import date
        if isinstance(obj, date):
            return obj.isoformat()
    except Exception:
        pass
    return obj


# APIRouter for field-related endpoints
router = APIRouter(prefix="/fields", tags=["Fields"])

# Create a new field
@router.post("", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_field(
    field_in: FieldCreate,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    # Check if device_id is already assigned to an existing field
    if field_in.device_id:
        existing_device = db.query(models.Field).filter(models.Field.device_id == field_in.device_id).first()
        if existing_device:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Device ID '{field_in.device_id}' is already in use by another field."
            )

    # Resolve pump flow rate and source based on typed flow or horsepower
    flow_lph, flow_source = resolve_pump_flow(field_in.pump_flow_rate, field_in.pump_hp)

    # Generate device key when has_sensor is true (returned once, only hash stored)
    plain_key: Optional[str] = None
    key_hash: Optional[str] = None
    if field_in.has_sensor:
        plain_key, key_hash = _generate_device_key()

    # Instantiate the new field with logged-in farmer_id
    new_field = models.Field(
        farmer_id=current_farmer.farmer_id,
        nickname=field_in.nickname,
        latitude=field_in.latitude,
        longitude=field_in.longitude,
        area=field_in.area,
        area_unit=field_in.area_unit,
        crop=field_in.crop,
        sowing_date=field_in.sowing_date,
        soil_type=field_in.soil_type,
        water_source=field_in.water_source,
        irrigation_method=field_in.irrigation_method,
        pump_flow_rate=flow_lph,
        pump_hp=field_in.pump_hp,
        pump_flow_source=flow_source,
        has_sensor=field_in.has_sensor,
        device_id=field_in.device_id if field_in.device_id else None,
        device_key_hash=key_hash,
    )

    db.add(new_field)
    db.commit()
    db.refresh(new_field)

    # Build response from FieldOut, then inject device_key once if sensor field
    out = FieldOut.model_validate(new_field) if hasattr(FieldOut, "model_validate") else FieldOut.from_orm(new_field)
    response_data = out.model_dump() if hasattr(out, "model_dump") else out.dict()
    if plain_key is not None:
        response_data["device_key"] = plain_key
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=_jsonable(response_data))


# POST /fields/{field_id}/device-key — farmer owner only, make or rotate the device key
@router.post("/{field_id}/device-key", status_code=status.HTTP_201_CREATED)
def rotate_device_key(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    """
    Issue or rotate the device key for a sensor field.
    - 404 if the field does not exist or belongs to another farmer.
    - 400 if has_sensor is False or the field has no device_id.
    - Returns device_key once; only the hash is stored.
    """
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found.",
        )
    if not field.has_sensor:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This field has no sensor. Device key requires has_sensor=true.",
        )
    if not field.device_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This field has no device_id set. Assign a device_id before issuing a key.",
        )

    plain_key, key_hash = _generate_device_key()
    field.device_key_hash = key_hash
    db.commit()

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={"field_id": field_id, "device_id": field.device_id, "device_key": plain_key},
    )

# List all fields for the logged-in farmer, ordered newest first
@router.get("", response_model=List[FieldOut])
@router.get("/", response_model=List[FieldOut], include_in_schema=False)
def get_fields(
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    fields = (
        db.query(models.Field)
        .filter(models.Field.farmer_id == current_farmer.farmer_id)
        .order_by(models.Field.registered_at.desc(), models.Field.id.desc())
        .all()
    )
    return fields

# Get a single field by ID
@router.get("/{field_id}", response_model=FieldOut)
def get_field(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found."
        )
    return field


def _build_alert_settings_response(field: models.Field) -> FieldAlertSettingsOut:
    """Build alert settings response with saved values and field-specific defaults."""
    stage = get_growth_stage(field.sowing_date, field.crop)
    default_dry_limit = int(round(float(get_target_range(field.crop, stage)[0])))

    return FieldAlertSettingsOut(
        field_id=field.id,
        dry_limit=field.alert_dry_limit,
        offline_hours=field.alert_offline_hours,
        rain_mm=field.alert_rain_mm,
        defaults=FieldAlertSettingsDefaults(
            dry_limit=default_dry_limit,
            offline_hours=STALE_READING_HOURS,
            rain_mm=float(HEAVY_RAIN_MM),
        ),
    )


# Read per-field alert thresholds and field-specific defaults (read-only)
@router.get("/{field_id}/alert-settings", response_model=FieldAlertSettingsOut)
@router.get("/{field_id}/alert-settings/", response_model=FieldAlertSettingsOut, include_in_schema=False)
def get_field_alert_settings(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldAlertSettingsOut:
    """Return saved per-field alert limits and defaults for the field owner."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found",
        )
    return _build_alert_settings_response(field)


# Update per-field alert thresholds (null resets a setting to its default)
@router.put("/{field_id}/alert-settings", response_model=FieldAlertSettingsOut)
@router.put("/{field_id}/alert-settings/", response_model=FieldAlertSettingsOut, include_in_schema=False)
def update_field_alert_settings(
    field_id: int,
    payload: FieldAlertSettingsIn,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldAlertSettingsOut:
    """Save or reset per-field alert limits for the field owner."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found",
        )

    field.alert_dry_limit = payload.dry_limit
    field.alert_offline_hours = payload.offline_hours
    field.alert_rain_mm = payload.rain_mm

    try:
        db.commit()
        db.refresh(field)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save alert settings.",
        )

    return _build_alert_settings_response(field)

# Get the latest sensor reading status for a field
@router.get("/{field_id}/latest-reading")
def get_latest_reading(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    # 404 if the field does not exist or belongs to another farmer
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found."
        )

    reading = get_field_latest_sensor_reading(db, field)
    return {
        "field_id": field_id,
        "status": reading["status"],
        "message": reading["message"],
        "moisture_percent": reading["moisture_percent"],
        "time": reading["time"],
        "age_minutes": reading["age_minutes"],
        "source": reading.get("source"),
    }

# Get combined conditions (soil moisture, weather, crop, notes) for a field
@router.get("/{field_id}/conditions")
def get_field_conditions_endpoint(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    """
    Get aggregated field telemetry and current conditions:
    soil moisture, weather snapshot, days since sowing, and notices.
    May save a weather reading and forecast snapshot when fetching weather.
    """
    # 404 if the field does not exist or belongs to another farmer
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found"
        )

    try:
        return get_field_conditions(db, field)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while gathering field conditions."
        )


# Record a manual soil moisture reading for a field
@router.post("/{field_id}/manual-reading", response_model=ManualReadingOut, status_code=status.HTTP_201_CREATED)
@router.post("/{field_id}/manual-reading/", response_model=ManualReadingOut, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_manual_reading(
    field_id: int,
    reading_in: ManualReadingCreate,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    """
    Record a manual soil moisture reading (0 to 100%) for a field.
    Flows through the same pipeline as sensor readings so history and conditions reflect it.
    """
    # 404 if the field does not exist or belongs to another farmer
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found"
        )

    now_utc = datetime.now(timezone.utc)
    # Manual readings have no real raw sensor value, so raw_value stores the typed moisture percent rounded to a whole number
    rounded_raw = int(round(reading_in.moisture_percent))
    device_id = f"manual-{field.id}"

    new_reading = models.SensorReading(
        time=now_utc,
        device_id=device_id,
        field_id=field.id,
        raw_value=rounded_raw,
        moisture_percent=reading_in.moisture_percent,
        source="manual",
    )

    try:
        db.add(new_reading)
        db.commit()
        db.refresh(new_reading)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save manual reading."
        )

    # Save a recommendation immediately after a manual reading so the plan is always backed by a saved row.
    # The reading must always succeed; ignore any failure here.
    try:
        from services.auto_recommend import ensure_recommendation
        ensure_recommendation(db, field.id)
    except Exception:
        db.rollback()
        print("[manual-reading] ensure_recommendation failed; rolled back session")

    return {
        "field_id": field.id,
        "moisture_percent": reading_in.moisture_percent,
        "time": new_reading.time,
        "source": "manual",
    }


# GET /fields/{field_id}/prediction — ML irrigation prediction for one field
@router.get("/{field_id}/prediction")
def get_field_prediction(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> Dict[str, Any]:
    """
    Return an ML-based irrigation prediction for a single field.

    - 404 if the field does not exist or belongs to another farmer.
    - May save a weather reading and forecast snapshot when fetching weather. (Use GET /fields/{id}/explain for a strictly read-only check.)
    - status "ok": full prediction result.
    - status "not_enough_data": no moisture reading or field not sown.
    - status "error": model files missing or other failure.
    """
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found.",
        )

    try:
        return predict_for_field(db, field_id)
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Prediction failed: {exc.__class__.__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not make a prediction right now. Try again later.",
        )


# Update field location (latitude and longitude)
@router.patch("/{field_id}/location", response_model=FieldOut)
def update_field_location(
    field_id: int,
    loc_in: FieldLocationUpdate,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
):
    """
    Update the latitude and longitude of an existing field.
    Only the field's owner can update its location (returns 404 for another farmer's field).
    """
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found."
        )

    field.latitude = loc_in.latitude
    field.longitude = loc_in.longitude
    db.commit()
    db.refresh(field)
    return field


def _build_alert_settings_response(field: models.Field) -> FieldAlertSettingsOut:
    """Build alert settings response with saved values and field-specific defaults."""
    stage = get_growth_stage(field.sowing_date, field.crop)
    default_dry_limit = int(round(float(get_target_range(field.crop, stage)[0])))

    return FieldAlertSettingsOut(
        field_id=field.id,
        dry_limit=field.alert_dry_limit,
        offline_hours=field.alert_offline_hours,
        rain_mm=field.alert_rain_mm,
        defaults=FieldAlertSettingsDefaults(
            dry_limit=default_dry_limit,
            offline_hours=STALE_READING_HOURS,
            rain_mm=float(HEAVY_RAIN_MM),
        ),
    )


# Read per-field alert thresholds and field-specific defaults (read-only)
@router.get("/{field_id}/alert-settings", response_model=FieldAlertSettingsOut)
@router.get("/{field_id}/alert-settings/", response_model=FieldAlertSettingsOut, include_in_schema=False)
def get_field_alert_settings(
    field_id: int,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldAlertSettingsOut:
    """Return saved per-field alert limits and defaults for the field owner."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found",
        )
    return _build_alert_settings_response(field)


# Update per-field alert thresholds (null resets a setting to its default)
@router.put("/{field_id}/alert-settings", response_model=FieldAlertSettingsOut)
@router.put("/{field_id}/alert-settings/", response_model=FieldAlertSettingsOut, include_in_schema=False)
def update_field_alert_settings(
    field_id: int,
    payload: FieldAlertSettingsIn,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldAlertSettingsOut:
    """Save or reset per-field alert limits for the field owner."""
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Field not found",
        )

    field.alert_dry_limit = payload.dry_limit
    field.alert_offline_hours = payload.offline_hours
    field.alert_rain_mm = payload.rain_mm

    try:
        db.commit()
        db.refresh(field)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save alert settings.",
        )

    return _build_alert_settings_response(field)


# Shared helper to collect facts and build explanation
def get_field_facts_and_explanation(
    db: Session, field: models.Field
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Collect read-only facts and build the plain-language explanation for a field.
    Shared by both GET /fields/{field_id}/explain and POST /fields/{field_id}/ask
    to guarantee consistency.
    """
    # 1. Collect read-only facts
    facts = get_field_facts(db, field)

    # 2. Check for active saved recommendation (pending, or done within 24 hours)
    rec_24h_cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    active_rec = (
        db.query(models.Recommendation)
        .filter(
            models.Recommendation.field_id == field.id,
            models.Recommendation.status == "pending",
        )
        .order_by(models.Recommendation.created_at.desc())
        .first()
    )
    if not active_rec:
        active_rec = (
            db.query(models.Recommendation)
            .filter(
                models.Recommendation.field_id == field.id,
                models.Recommendation.status == "done",
                models.Recommendation.created_at >= rec_24h_cutoff,
            )
            .order_by(models.Recommendation.created_at.desc())
            .first()
        )

    # 3. If saved recommendation exists, take sessions and done state from it
    if active_rec:
        rec_slots = slots_from_recommendation(active_rec, db=db)
        is_all_done = (
            active_rec.status == "done"
            or (len(rec_slots) > 0 and all(s.get("done") for s in rec_slots))
        )
        advice_lower = (active_rec.advice_text or "").lower()
        is_rain_dry_rec = "rain may come, but water a little today" in advice_lower
        if not is_rain_dry_rec and len(rec_slots) == 1 and (rec_slots[0].get("duration_minutes") or 0) <= 20:
            rain_mm_val = facts.get("rain_forecast_mm") or 0.0
            sm = facts.get("soil_moisture_percent")
            dl = facts.get("dry_limit_percent")
            if 5.0 <= rain_mm_val < 20.0 and sm is not None and dl is not None and sm < dl:
                is_rain_dry_rec = True
        if is_rain_dry_rec and rec_slots:
            rec_slots[0]["is_rain_dry"] = True
        facts["scheduler_decision"] = {
            "blocked": False if (rec_slots and not is_all_done) else True,
            "block_rule": "all_done" if is_all_done else (None if rec_slots else "model_no_need"),
            "sessions": rec_slots,
            "all_done": is_all_done,
            "from_saved_rec": True,
            "is_rain_dry": is_rain_dry_rec,
        }

    # 4. Build plain-language explanation
    explanation = build_explanation(facts)
    return facts, explanation


def _translate_items(
    texts: List[str],
    language: str,
    farmer_id: str,
) -> Optional[List[str]]:
    """Translate a list of English strings; return None for 'en' or on any failure."""
    if language == "en":
        return None
    translated: List[str] = []
    for item in texts:
        if not item:
            translated.append(item)
            continue
        res = translate_text(item, language, farmer_id=farmer_id)
        if not res.get("ok"):
            return None
        translated.append(res["text"])
    return translated


# Plain-language explanation of irrigation advice for a field
@router.get("/{field_id}/explain", response_model=FieldExplanationOut)
@router.get("/{field_id}/explain/", response_model=FieldExplanationOut, include_in_schema=False)
def explain_field(
    field_id: int,
    language: Literal["en", "hi", "kn"] = Query("en"),
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldExplanationOut:
    """
    Return plain-language explanation for a field's irrigation advice.
    Read-only: does not write to the database, does not call ensure_recommendation,
    and does not call the weather API.
    404 for unknown field or field belonging to another farmer.
    """
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found.",
        )

    _facts, explanation = get_field_facts_and_explanation(db, field)
    headline = explanation["headline"]
    reasons = explanation["reasons"]

    translated_all = _translate_items(
        [headline, *reasons],
        language=language,
        farmer_id=current_farmer.farmer_id,
    )
    if translated_all is not None:
        headline_translated: Optional[str] = translated_all[0]
        reasons_translated: Optional[List[str]] = translated_all[1:]
        out_language: Optional[Literal["en", "hi", "kn"]] = language
    else:
        headline_translated = None
        reasons_translated = None
        out_language = None

    return FieldExplanationOut(
        field_id=field_id,
        action=explanation["action"],
        headline=headline,
        reasons=reasons,
        headline_translated=headline_translated,
        reasons_translated=reasons_translated,
        language=out_language,
    )


# Ask a question about irrigation advice for a field
@router.post("/{field_id}/ask", response_model=FieldAskOut)
@router.post("/{field_id}/ask/", response_model=FieldAskOut, include_in_schema=False)
def ask_field(
    field_id: int,
    payload: FieldAskIn,
    db: Session = Depends(get_db),
    current_farmer: models.Farmer = Depends(get_current_farmer),
) -> FieldAskOut:
    """
    Answer a question about a field's irrigation advice.
    Read-only: does not write to the database, does not call ensure_recommendation,
    and does not call the weather API.
    404 for unknown field or field belonging to another farmer.
    422 for empty question or question longer than 500 characters.
    """
    field = db.query(models.Field).filter(models.Field.id == field_id).first()
    if not field or field.farmer_id != current_farmer.farmer_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field with ID {field_id} not found.",
        )

    facts, explanation = get_field_facts_and_explanation(db, field)
    context = build_context(facts, explanation)
    result = answer_question(
        context=context,
        question=payload.question,
        farmer_id=current_farmer.farmer_id,
        field_id=field_id,
        ask_fn=ask_sarvam,
    )

    answer = result["answer"]
    lines = result["lines"]
    translated_all = _translate_items(
        [answer, *lines],
        language=payload.language,
        farmer_id=current_farmer.farmer_id,
    )
    if translated_all is not None:
        answer_translated: Optional[str] = translated_all[0]
        lines_translated: Optional[List[str]] = translated_all[1:]
        out_language: Optional[Literal["en", "hi", "kn"]] = payload.language
    else:
        answer_translated = None
        lines_translated = None
        out_language = None

    return FieldAskOut(
        field_id=field_id,
        answer=answer,
        lines=lines,
        source=result["source"],
        answer_translated=answer_translated,
        lines_translated=lines_translated,
        language=out_language,
    )



