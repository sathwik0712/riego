import asyncio
import math
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text
from database import engine, SessionLocal, Base
import models
from services.collector import collector_loop, alert_sync_loop
from routers.fields import router as fields_router
from routers.sensor_readings import router as sensor_readings_router
from routers.auth import router as auth_router
from routers.weather import router as weather_router
from routers.recommendations import router as recommendations_router
from routers.irrigation_log import router as irrigation_log_router
from routers.geo import router as geo_router
from routers.alerts import router as alerts_router
from routers.tts import router as tts_router
from routers.push import router as push_router
from routers.sms import router as sms_router
from routers.supervisors import router as supervisors_router
from routers.farmer import router as farmer_router

# Lifespan event handler to create tables, seed data, and set up hypertable
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create standard database tables
    Base.metadata.create_all(bind=engine)

    # Seed sample farmer if not present (safe to run on every restart)
    db = SessionLocal()
    try:
        exists = db.query(models.Farmer).filter(models.Farmer.farmer_id == "farmer_001").first()
        if not exists:
            db.add(models.Farmer(
                farmer_id="farmer_001",
                name="Ramesh Kumar",
                phone="9876543210",
                village="Hebballi",
                preferred_language="en",
            ))
            db.commit()
            print("Seeded sample farmer: farmer_001")
    finally:
        db.close()

    # Convert sensor_readings to a TimescaleDB hypertable on the 'time' column
    try:
        with engine.begin() as conn:
            conn.execute(
                text("SELECT create_hypertable('sensor_readings', 'time', if_not_exists => TRUE);")
            )
    except Exception as e:
        # Log notice if hypertable already exists or non-critical error
        print(f"Hypertable creation notice: {e}")

    # Convert weather_readings to a TimescaleDB hypertable on the 'recorded_at' column
    try:
        with engine.begin() as conn:
            conn.execute(
                text("SELECT create_hypertable('weather_readings', 'recorded_at', if_not_exists => TRUE);")
            )
    except Exception as e:
        # Log notice if hypertable already exists or non-critical error
        print(f"Weather hypertable creation notice: {e}")

    # Start background collector and 5-minute alert sync tasks
    collector_task = asyncio.create_task(collector_loop())
    alert_sync_task = asyncio.create_task(alert_sync_loop())

    yield

    # Cleanly cancel background tasks on shutdown
    collector_task.cancel()
    alert_sync_task.cancel()
    for task in (collector_task, alert_sync_task):
        try:
            await task
        except asyncio.CancelledError:
            pass

# Initialize FastAPI application
app = FastAPI(title="Riego API", lifespan=lifespan)


def _sanitize_errors(obj):
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_errors(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_errors(v) for v in obj]
    return obj


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(_sanitize_errors(exc.errors()))},
    )

def _get_cors_origins() -> list[str]:
    raw = (os.getenv("CORS_ORIGINS") or "").strip()
    if raw:
        origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
        if origins:
            return origins
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


# Real site address is set via CORS_ORIGINS when deploying
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(fields_router)
app.include_router(sensor_readings_router)
app.include_router(auth_router)
app.include_router(weather_router)
app.include_router(recommendations_router)
app.include_router(irrigation_log_router)
app.include_router(geo_router)
app.include_router(alerts_router)
app.include_router(tts_router)
app.include_router(push_router)
app.include_router(sms_router)
app.include_router(supervisors_router)
app.include_router(farmer_router)

# Health check route
@app.get("/health")
def get_health():
    return {"status": "ok"}
