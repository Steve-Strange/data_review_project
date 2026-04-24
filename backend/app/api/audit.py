from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import RecordingSession, CameraQualityReport, AuditTask
from app.schemas import AuditTaskCreate, AuditTaskResponse
from datetime import datetime

router = APIRouter()


@router.post("/tasks", response_model=AuditTaskResponse)
async def create_audit_task(body: AuditTaskCreate, db: AsyncSession = Depends(get_db)):
    """Create audit task and run quality analysis inline (no Celery for MVP)."""
    query = select(RecordingSession)
    if body.device_sn:
        query = query.where(RecordingSession.device_sn == body.device_sn)
    if body.date_from:
        query = query.where(RecordingSession.start_time_utc >= datetime.fromisoformat(body.date_from))
    if body.date_to:
        query = query.where(RecordingSession.start_time_utc <= datetime.fromisoformat(body.date_to))
    if body.session_ids:
        query = query.where(RecordingSession.session_id.in_(body.session_ids))

    result = await db.execute(query)
    sessions = result.scalars().all()

    task = AuditTask(
        status="running",
        filter_device_sn=body.device_sn,
        filter_date_from=body.date_from,
        filter_date_to=body.date_to,
        total_sessions=len(sessions),
    )
    db.add(task)
    await db.flush()

    completed = 0
    failed = 0
    for session in sessions:
        try:
            await _analyze_session(db, session)
            completed += 1
        except Exception as e:
            failed += 1

    task.status = "completed"
    task.completed_sessions = completed
    task.failed_sessions = failed
    task.completed_at = datetime.utcnow()
    await db.commit()
    return task


@router.get("/tasks", response_model=list[AuditTaskResponse])
async def list_audit_tasks(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AuditTask).order_by(AuditTask.created_at.desc()))
    return result.scalars().all()


@router.get("/tasks/{task_id}", response_model=AuditTaskResponse)
async def get_audit_task(task_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AuditTask).where(AuditTask.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


async def _analyze_session(db: AsyncSession, session: RecordingSession):
    """Run quality analysis on a single session."""
    from app.services.quality_analyzer import analyze_session

    import asyncio
    results = await asyncio.to_thread(analyze_session, session.session_path)
    session.audit_status = "analyzing"

    for camera_id, report in results.items():
        existing = await db.execute(
            select(CameraQualityReport).where(
                CameraQualityReport.session_id == session.session_id,
                CameraQualityReport.camera_id == camera_id,
            )
        )
        existing_report = existing.scalar_one_or_none()

        if existing_report:
            for k, v in report.items():
                setattr(existing_report, k, v)
        else:
            db.add(CameraQualityReport(
                session_id=session.session_id,
                camera_id=camera_id,
                **report,
            ))

    # Determine overall label
    all_reports = await db.execute(
        select(CameraQualityReport).where(CameraQualityReport.session_id == session.session_id)
    )
    labels = [r.quality_label for r in all_reports.scalars().all() if r.quality_label]
    session.audit_label_auto = "normal" if not labels else max(set(labels), key=labels.count)
    session.audit_status = "needs_review" if labels else "pending"
