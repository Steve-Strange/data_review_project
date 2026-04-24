from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import RecordingSession, Device, DeviceAlert, DeviceHeartbeat, CameraQualityReport
from app.schemas import StatsSummary
from datetime import datetime, timedelta

router = APIRouter()


@router.get("/summary", response_model=StatsSummary)
async def stats_summary(db: AsyncSession = Depends(get_db)):
    total = await db.execute(select(func.count()).select_from(RecordingSession))
    total_sessions = total.scalar()

    pending = await db.execute(
        select(func.count()).select_from(RecordingSession).where(RecordingSession.audit_status == "pending")
    )
    pending_audit = pending.scalar()

    normal = await db.execute(
        select(func.count()).select_from(RecordingSession).where(RecordingSession.audit_label_auto == "normal")
    )
    normal_count = normal.scalar()

    issues = await db.execute(
        select(func.count()).select_from(RecordingSession).where(
            RecordingSession.audit_label_auto.in_(["dropped_frames", "interpolated", "loss_excessive"])
        )
    )
    issues_count = issues.scalar()

    online = await db.execute(
        select(func.count()).select_from(Device).where(Device.status == "online")
    )
    online_count = online.scalar()

    active = await db.execute(
        select(func.count()).select_from(DeviceAlert).where(DeviceAlert.resolved_at.is_(None))
    )
    active_count = active.scalar()

    return StatsSummary(
        total_sessions=total_sessions,
        pending_audit=pending_audit,
        normal=normal_count,
        issues=issues_count,
        devices_online=online_count,
        active_alerts=active_count,
    )


@router.get("/charts/{device_sn}")
async def device_charts(device_sn: str, db: AsyncSession = Depends(get_db)):
    """Health trend and quality distribution for a specific device."""
    device_result = await db.execute(select(Device).where(Device.device_sn == device_sn))
    if not device_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Device not found")

    now = datetime.utcnow()
    cutoff = now - timedelta(hours=24)

    heartbeat_result = await db.execute(
        select(DeviceHeartbeat).where(
            DeviceHeartbeat.device_sn == device_sn,
            DeviceHeartbeat.timestamp >= cutoff,
        ).order_by(DeviceHeartbeat.timestamp)
    )
    heartbeats = heartbeat_result.scalars().all()

    heartbeat_history = [
        {
            "time": hb.timestamp.isoformat() if hb.timestamp else "",
            "is_ok": hb.is_ok,
            "battery": hb.battery,
            "fps": hb.fps,
        }
        for hb in heartbeats
    ]

    quality_result = await db.execute(
        select(CameraQualityReport, RecordingSession.audit_label_auto)
        .join(RecordingSession, CameraQualityReport.session_id == RecordingSession.session_id)
        .where(RecordingSession.device_sn == device_sn)
    )
    quality_rows = quality_result.all()

    quality_dist = {"normal": 0, "dropped_frames": 0, "interpolated": 0, "loss_excessive": 0, "no_data": 0}
    for _report, label in quality_rows:
        if label and label in quality_dist:
            quality_dist[label] += 1

    alert_result = await db.execute(
        select(DeviceAlert).where(DeviceAlert.device_sn == device_sn)
        .order_by(DeviceAlert.triggered_at.desc()).limit(10)
    )
    alerts = alert_result.scalars().all()
    alert_list = [
        {
            "id": a.id,
            "type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "triggered_at": a.triggered_at.isoformat() if a.triggered_at else "",
            "acknowledged": a.acknowledged,
        }
        for a in alerts
    ]

    return {
        "device_sn": device_sn,
        "heartbeat_history": heartbeat_history,
        "quality_distribution": quality_dist,
        "recent_alerts": alert_list,
    }


@router.get("/alerts")
async def active_alerts(db: AsyncSession = Depends(get_db)):
    """List all unresolved device alerts."""
    result = await db.execute(
        select(DeviceAlert).where(DeviceAlert.resolved_at.is_(None))
        .order_by(DeviceAlert.triggered_at.desc()).limit(50)
    )
    alerts = result.scalars().all()
    return [
        {
            "id": a.id,
            "device_sn": a.device_sn,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "triggered_at": a.triggered_at.isoformat() if a.triggered_at else "",
            "acknowledged": a.acknowledged,
        }
        for a in alerts
    ]
