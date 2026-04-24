from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class SessionResponse(BaseModel):
    id: int
    session_id: str
    device_sn: Optional[str] = None
    subject: Optional[str] = None
    mode: Optional[str] = None
    status: Optional[str] = None
    start_time_utc: Optional[datetime] = None
    end_time_utc: Optional[datetime] = None
    duration_actual_s: Optional[float] = None
    duration_target_s: Optional[float] = None
    audit_status: str = "pending"
    audit_label_auto: Optional[str] = None
    audit_label_manual: Optional[str] = None
    has_session_json: bool = True
    has_png_frames: bool = False
    has_raw_video: bool = False
    camera_count: int = 0
    frame_summary: Optional[dict] = None
    camera_specs: Optional[list] = None
    session_path: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SessionListResponse(BaseModel):
    sessions: list[SessionResponse]
    total: int
    page: int
    page_size: int


class AuditTaskCreate(BaseModel):
    device_sn: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    session_ids: Optional[list[str]] = None


class AuditTaskResponse(BaseModel):
    id: int
    status: str
    total_sessions: int
    completed_sessions: int
    failed_sessions: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class CameraQualityResponse(BaseModel):
    id: int
    session_id: str
    camera_id: str
    nominal_fps: Optional[float] = None
    expected_frames: Optional[int] = None
    actual_frames: Optional[int] = None
    frame_ratio: Optional[float] = None
    quality_label: Optional[str] = None
    anomaly_zones: Optional[list] = None


class ManualLabelRequest(BaseModel):
    label: str
    notes: Optional[str] = None


class DeviceResponse(BaseModel):
    device_sn: str
    status: str
    last_heartbeat: Optional[datetime] = None
    total_sessions: int = 0
    sessions_with_issues: int = 0


class HeartbeatPost(BaseModel):
    battery: Optional[float] = None
    fps: Optional[float] = None
    is_ok: bool = True
    details: Optional[dict] = None


class AlertResponse(BaseModel):
    id: int
    alert_type: str
    severity: str
    message: str
    acknowledged: bool
    triggered_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None


class StatsSummary(BaseModel):
    total_sessions: int = 0
    pending_audit: int = 0
    normal: int = 0
    issues: int = 0
    devices_online: int = 0
    active_alerts: int = 0
