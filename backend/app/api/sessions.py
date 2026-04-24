from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import RecordingSession, CameraQualityReport, AuditTask
import json
from app.schemas import SessionResponse, SessionListResponse, ManualLabelRequest
from app.services.scanner import scan_nas
from pathlib import Path
from typing import Optional

router = APIRouter()


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    device_sn: Optional[str] = None,
    status: Optional[str] = None,
    audit_status: Optional[str] = None,
    audit_label: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(RecordingSession)
    count_query = select(func.count()).select_from(RecordingSession)

    if device_sn:
        query = query.where(RecordingSession.device_sn == device_sn)
        count_query = count_query.where(RecordingSession.device_sn == device_sn)
    if status:
        query = query.where(RecordingSession.status == status)
        count_query = count_query.where(RecordingSession.status == status)
    if audit_status:
        query = query.where(RecordingSession.audit_status == audit_status)
        count_query = count_query.where(RecordingSession.audit_status == audit_status)

    result = await db.execute(count_query)
    total = result.scalar()

    query = query.order_by(RecordingSession.start_time_utc.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    sessions = result.scalars().all()

    return SessionListResponse(
        sessions=[SessionResponse.model_validate(s) for s in sessions],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(session_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RecordingSession).where(RecordingSession.session_id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.get("/{session_id}/cameras")
async def get_session_cameras(session_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(CameraQualityReport).where(CameraQualityReport.session_id == session_id)
    )
    reports = result.scalars().all()
    return {"cameras": [r.__dict__ for r in reports]}


@router.get("/{session_id}/frame-gaps")
async def get_frame_gap_data(session_id: str, camera_id: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    """Return raw frame gap time series for visualization."""
    import json as json_mod

    result = await db.execute(select(RecordingSession).where(RecordingSession.session_id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")

    session_json_path = Path(session.session_path) / "session.json"
    if not session_json_path.exists():
        return {"error": "session.json not found"}

    with open(session_json_path, "r") as f:
        sj = json.load(f)

    groups = sj.get("configured_groups", {})
    camera_info = {}
    for gname, gdata in groups.items():
        for cid, cdata in gdata.get("cameras", {}).items():
            if camera_id and cid != camera_id:
                continue
            camera_info[cid] = {
                "nominal_fps": cdata.get("nominal_fps", 30),
                "unit_id": cdata.get("unit_id"),
            }

    raw_dir = Path(session.session_path) / "head_cameras" / "raw"
    all_data = {}
    seen_ts_files = {}  # Deduplicate: multiple cameras may share one timestamp file

    for cid, info in camera_info.items():
        ts_file = _find_ts_file(raw_dir, cid)
        if ts_file is None:
            # Seeker shared timestamps
            if raw_dir.is_dir():
                for dd in raw_dir.iterdir():
                    if dd.is_dir() and dd.name.startswith("seeker"):
                        sts = dd / "timestamps.jsonl"
                        if sts.exists():
                            ts_file = sts
                            break

        if ts_file is None:
            continue

        ts_key = str(ts_file)
        # If we already processed this timestamp file (e.g. Seeker cameras share one), skip
        if ts_key in seen_ts_files:
            continue

        entries = _read_timestamps_raw(ts_file)
        gaps = []
        for i in range(1, len(entries)):
            gap_ms = (entries[i] - entries[i - 1]) / 1e6
            gaps.append({"frame": i, "gap_ms": round(gap_ms, 2), "time_s": round((entries[i] - entries[0]) / 1e9, 3)})

        nominal_gap = 1000.0 / info["nominal_fps"]
        # Use "seeker" as key for Seeker shared cameras, otherwise camera id
        key = "seeker" if info["unit_id"] and "seeker" in info["unit_id"] else cid
        seen_ts_files[ts_key] = key
        all_data[key] = {
            "nominal_fps": info["nominal_fps"],
            "nominal_gap_ms": round(nominal_gap, 2),
            "frame_count": len(entries),
            "gaps": gaps,
        }

    return all_data


from app.services.quality_analyzer import _find_timestamps as _find_ts_file


def _read_timestamps_raw(ts_file: Path) -> list:
    """Read timestamps and return list of ns values."""
    entries = []
    try:
        with open(ts_file, "r") as f:
            for line in f:
                entry = json.loads(line)
                ts = entry.get("world_unix_ns") or entry.get("camera_primary_timestamp_ns") or entry.get("host_monotonic_ns", 0)
                if ts:
                    entries.append(ts)
    except Exception:
        pass
    return entries


@router.put("/{session_id}/audit-label")
async def set_manual_label(
    session_id: str,
    body: ManualLabelRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(RecordingSession).where(RecordingSession.session_id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")
    session.audit_label_manual = body.label
    session.audit_notes = body.notes
    session.audit_status = "reviewed"
    await db.commit()
    return {"status": "ok", "label": body.label}


@router.post("/scan")
async def trigger_scan(db: AsyncSession = Depends(get_db)):
    result = await scan_nas(db)
    return result


@router.get("/{session_id}/videos")
async def list_session_videos(session_id: str, db: AsyncSession = Depends(get_db)):
    """List available video files for a session."""
    result = await db.execute(select(RecordingSession).where(RecordingSession.session_id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")

    base = Path(session.session_path)
    videos = []
    # Scan head_cameras/raw/ for video files
    raw_dir = base / "head_cameras" / "raw"
    if raw_dir.is_dir():
        for vf in sorted(raw_dir.rglob("*")):
            if vf.is_file() and vf.suffix.lower() in (".mkv", ".mp4", ".mjpg", ".avi", ".webm"):
                rel = vf.relative_to(base)
                videos.append({
                    "camera": vf.parent.name,
                    "device": vf.parent.parent.name,
                    "path": str(vf),
                    "relative_path": str(rel),
                    "size_bytes": vf.stat().st_size,
                })
                # Add heatmap variant for depth files
                if vf.suffix.lower() == ".mkv" and "depth" in vf.name.lower():
                    videos.append({
                        "camera": vf.parent.name,
                        "device": vf.parent.parent.name,
                        "path": str(vf),
                        "relative_path": str(rel) + ".heatmap",
                        "size_bytes": vf.stat().st_size,
                        "is_heatmap": True,
                    })

    # Also check session root for videos
    for vf in sorted(base.rglob("*")):
        if vf.is_file() and vf.suffix.lower() in (".mkv", ".mp4", ".mjpg", ".avi", ".webm"):
            rel = vf.relative_to(base)
            # Skip hidden/cache directories
            if any(p.startswith(".") for p in rel.parts):
                continue
            # Avoid duplicates
            if not any(v["path"] == str(vf) for v in videos):
                videos.append({
                    "camera": vf.parent.name,
                    "device": vf.parent.parent.name if vf.parent.parent != base else "root",
                    "path": str(vf),
                    "relative_path": str(rel),
                    "size_bytes": vf.stat().st_size,
                })

    return {"videos": videos}

@router.get("/{session_id}/video/{relative_path:path}")
async def stream_session_video(session_id: str, relative_path: str, db: AsyncSession = Depends(get_db)):
    """Stream a video file with HTTP range support. MKV/FFV1 auto-transcoded to MP4."""
    from fastapi.responses import FileResponse

    # Security: ensure path doesn't escape session directory
    result = await db.execute(select(RecordingSession).where(RecordingSession.session_id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Session not found")

    # For heatmap: resolve to the actual .mkv file
    is_heatmap_request = relative_path.endswith(".heatmap")
    if is_heatmap_request:
        relative_path = relative_path[:-len(".heatmap")]

    # For transcoded: resolve to the actual .mkv file
    is_transcoded_request = relative_path.endswith(".transcoded")
    if is_transcoded_request:
        relative_path = relative_path[:-len(".transcoded")]

    file_path = Path(session.session_path) / relative_path
    file_path = file_path.resolve()
    session_path = Path(session.session_path).resolve()

    if not str(file_path).startswith(str(session_path)):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Access denied")

    if not file_path.is_file():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Video file not found")

    ext = file_path.suffix.lower()
    if ext in (".mp4", ".webm", ".mov"):
        return FileResponse(str(file_path), media_type=f"video/{ext.lstrip('.')}")

    # MJPEG/MKV/other: transcode to MP4 with H.264 and cache
    import subprocess

    cache_dir = session_path / ".cache_mp4"
    cache_dir.mkdir(exist_ok=True)
    mp4_name = relative_path.replace("/", "_").replace("\\", "_") + ".mp4"
    mp4_path = cache_dir / mp4_name

    is_depth = file_path.suffix.lower() == ".mkv" and "depth" in file_path.name.lower()
    is_heatmap = is_heatmap_request and is_depth
    is_seeker = "seeker" in relative_path.lower() and "composite" in relative_path.lower()

    # Cache file name: _heatmap suffix for depth visualization
    cache_suffix = "_heatmap" if is_heatmap else ""
    mp4_name = relative_path.replace("/", "_").replace("\\", "_") + cache_suffix + ".mp4"
    mp4_path = cache_dir / mp4_name

    if not mp4_path.exists():
        if is_heatmap:
            # Depth video: convert gray16le to JET heatmap MP4
            from app.services.depth_heatmap import depth_to_heatmap_mp4
            try:
                depth_to_heatmap_mp4(str(file_path), str(mp4_path))
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Depth heatmap failed: {e}")
        elif is_seeker:
            vf_flag = "-filter_complex"
            vf = (
                "[0:v]crop=1088:1280:0:0[tl];"
                "[0:v]crop=1088:1280:0:1280[tr];"
                "[0:v]crop=1088:1280:0:2560[bl];"
                "[0:v]crop=1088:1280:0:3840[br];"
                "[tl][tr]hstack[top];"
                "[bl][br]hstack[bot];"
                "[top][bot]vstack,scale=-2:720"
            )
            cmd = ["ffmpeg", "-y", "-i", str(file_path),
                   "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                   "-c:a", "aac", "-b:a", "128k",
                   "-movflags", "+faststart",
                   vf_flag, vf,
                   str(mp4_path)]
            proc = subprocess.run(cmd, capture_output=True, timeout=600)
            if proc.returncode != 0:
                raise HTTPException(status_code=500, detail=f"Transcode failed: {proc.stderr.decode()[:500]}")
        else:
            cmd = ["ffmpeg", "-y", "-i", str(file_path),
                   "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                   "-c:a", "aac", "-b:a", "128k",
                   "-movflags", "+faststart",
                   "-vf", "scale=-2:720",
                   str(mp4_path)]
            proc = subprocess.run(cmd, capture_output=True, timeout=600)
            if proc.returncode != 0:
                raise HTTPException(status_code=500, detail=f"Transcode failed: {proc.stderr.decode()[:500]}")

    return FileResponse(str(mp4_path), media_type="video/mp4")
