from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Device, DeviceHeartbeat, DeviceAlert, RecordingSession
from app.schemas import DeviceResponse, HeartbeatPost, AlertResponse
from datetime import datetime, timezone

router = APIRouter()


@router.get("", response_model=list[DeviceResponse])
async def list_devices(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Device).order_by(Device.device_sn))
    devices = result.scalars().all()
    # Update session counts
    for dev in devices:
        total = await db.execute(
            select(func.count()).select_from(RecordingSession).where(RecordingSession.device_sn == dev.device_sn)
        )
        dev.total_sessions = total.scalar()
        issues = await db.execute(
            select(func.count()).select_from(RecordingSession).where(
                RecordingSession.device_sn == dev.device_sn,
                RecordingSession.audit_label_auto.in_(["dropped_frames", "interpolated", "loss_excessive"]),
            )
        )
        dev.sessions_with_issues = issues.scalar()
    return devices


@router.get("/{device_sn}")
async def get_device(device_sn: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Device).where(Device.device_sn == device_sn))
    device = result.scalar_one_or_none()
    if not device:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("/{device_sn}/heartbeat")
async def post_heartbeat(device_sn: str, body: HeartbeatPost, db: AsyncSession = Depends(get_db)):
    """Device sends heartbeat."""
    heartbeat = DeviceHeartbeat(
        device_sn=device_sn,
        timestamp=datetime.utcnow(),
        is_ok=body.is_ok,
        battery=body.battery,
        fps=body.fps,
        details=body.details,
    )
    db.add(heartbeat)

    device_result = await db.execute(select(Device).where(Device.device_sn == device_sn))
    device = device_result.scalar_one_or_none()
    if not device:
        device = Device(device_sn=device_sn)
        db.add(device)
    device.last_heartbeat = heartbeat.timestamp
    device.status = "online" if body.is_ok else "degraded"

    await db.commit()
    return {"status": "ok"}


@router.get("/{device_sn}/alerts", response_model=list[AlertResponse])
async def get_device_alerts(device_sn: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(DeviceAlert).where(DeviceAlert.device_sn == device_sn)
        .order_by(DeviceAlert.triggered_at.desc())
    )
    return result.scalars().all()


@router.get("/{device_sn}/sessions")
async def get_device_sessions(device_sn: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(RecordingSession).where(RecordingSession.device_sn == device_sn)
        .order_by(RecordingSession.start_time_utc.desc())
    )
    return result.scalars().all()
