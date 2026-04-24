from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, JSON, ForeignKey
from sqlalchemy.sql import func
from app.database import Base


class RecordingSession(Base):
    __tablename__ = "recording_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    device_sn = Column(String(64), nullable=True, index=True)
    subject = Column(String(64), nullable=True)
    mode = Column(String(32), nullable=True)
    status = Column(String(32), nullable=True)

    start_time_utc = Column(DateTime, nullable=True)
    end_time_utc = Column(DateTime, nullable=True)
    duration_actual_s = Column(Float, nullable=True)
    duration_target_s = Column(Float, nullable=True)

    has_session_json = Column(Boolean, default=True)
    has_png_frames = Column(Boolean, default=False)
    has_raw_video = Column(Boolean, default=False)

    camera_count = Column(Integer, default=0)
    frame_summary = Column(JSON, nullable=True)
    camera_specs = Column(JSON, nullable=True)

    audit_status = Column(String(32), default="pending", index=True)
    audit_label_auto = Column(String(32), nullable=True)
    audit_label_manual = Column(String(32), nullable=True)
    audit_notes = Column(Text, nullable=True)

    session_path = Column(String(512), nullable=False)
    audit_json_path = Column(String(512), nullable=True)

    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class CameraQualityReport(Base):
    __tablename__ = "camera_quality_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False)
    nominal_fps = Column(Float, nullable=True)
    expected_frames = Column(Integer, nullable=True)
    actual_frames = Column(Integer, nullable=True)
    frame_ratio = Column(Float, nullable=True)
    mean_gap_ms = Column(Float, nullable=True)
    max_gap_ms = Column(Float, nullable=True)
    large_gap_count = Column(Integer, default=0)
    interpolation_count = Column(Integer, default=0)
    interpolation_score = Column(Float, nullable=True)
    loss_pct = Column(Float, nullable=True)
    gap_jitter = Column(Float, nullable=True)
    gap_std_ms = Column(Float, nullable=True)
    quality_label = Column(String(32), nullable=True)
    anomaly_zones = Column(JSON, nullable=True)
    interpolation_zones = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=func.now())


class AuditTask(Base):
    __tablename__ = "audit_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    celery_task_id = Column(String(256), nullable=True)
    status = Column(String(32), default="pending")
    filter_device_sn = Column(String(64), nullable=True)
    filter_date_from = Column(String(32), nullable=True)
    filter_date_to = Column(String(32), nullable=True)
    total_sessions = Column(Integer, default=0)
    completed_sessions = Column(Integer, default=0)
    failed_sessions = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime, nullable=True)


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_sn = Column(String(64), unique=True, nullable=False, index=True)
    last_heartbeat = Column(DateTime, nullable=True)
    status = Column(String(32), default="unknown")
    total_sessions = Column(Integer, default=0)
    sessions_with_issues = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class DeviceHeartbeat(Base):
    __tablename__ = "device_heartbeats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_sn = Column(String(64), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    is_ok = Column(Boolean, nullable=False)
    battery = Column(Float, nullable=True)
    fps = Column(Float, nullable=True)
    details = Column(JSON, nullable=True)


class DeviceAlert(Base):
    __tablename__ = "device_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_sn = Column(String(64), nullable=False, index=True)
    alert_type = Column(String(32), nullable=False)
    severity = Column(String(16), default="warning")
    message = Column(String(512), nullable=False)
    acknowledged = Column(Boolean, default=False)
    triggered_at = Column(DateTime, default=func.now())
    resolved_at = Column(DateTime, nullable=True)
