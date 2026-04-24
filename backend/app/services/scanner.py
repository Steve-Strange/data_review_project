"""Scanner: walk data directory, read session metadata, index sessions into DB."""
import os
import json
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import RecordingSession, CameraQualityReport
from app.config import settings


def is_calibration_session(path: Path) -> bool:
    """Check if a directory is a multi_camera_calibration session."""
    return (path / "sync_info.json").exists() or any(
        d.name.startswith("camera") and d.is_dir() for d in path.iterdir()
    )


def discover_sessions(base_path: Path) -> list:
    """Recursively find all session directories.

    Supports two formats:
    1. Flat: base_path/{session_id}/ (dataset_viewer format)
    2. Nested: base_path/{date}/{session_name}/ (multi_camera_calibration format)
    """
    sessions = []
    if not base_path.is_dir():
        return sessions

    # Check if base_path itself has session directories (flat format)
    for entry in sorted(base_path.iterdir()):
        if not entry.is_dir():
            continue
        # Flat format: entries directly contain session.json
        if (entry / "session.json").exists():
            sessions.append(entry)
        # Nested format: entries contain subdirectories with sessions
        elif any(d.name.startswith("camera") and d.is_dir() for d in entry.iterdir() if d.is_dir()):
            # This entry itself might be a session
            if is_calibration_session(entry):
                sessions.append(entry)
        else:
            # Check subdirectories for calibration sessions
            for sub in sorted(entry.iterdir()):
                if sub.is_dir() and is_calibration_session(sub):
                    sessions.append(sub)

    return sessions


def read_calibration_metadata(path: Path) -> dict:
    """Read metadata from multi_camera_calibration format."""
    result = {}

    # Try sync_info.json
    sync_info = path / "sync_info.json"
    if sync_info.exists():
        try:
            with open(sync_info, "r") as f:
                si = json.load(f)
            result["synced_frame_count"] = si.get("synced_frame_count", 0)
            result["dropped_count"] = si.get("dropped_count", 0)
            result["sync_quality"] = si.get("sync_quality", {})
        except Exception:
            pass

    # Count cameras
    cameras = [d.name for d in path.iterdir() if d.is_dir() and d.name.startswith("camera")]
    result["camera_count"] = len(cameras)
    result["camera_specs"] = [{"camera_id": c} for c in sorted(cameras)]

    # Try to get duration from timestamps.json
    ts_file = path / "timestamps.json"
    if ts_file.exists():
        try:
            with open(ts_file, "r") as f:
                timestamps = json.load(f)
            if isinstance(timestamps, list) and len(timestamps) > 1:
                first = timestamps[0].get("timestamp", timestamps[0].get("mono_ns", 0))
                last = timestamps[-1].get("timestamp", timestamps[-1].get("mono_ns", 0))
                if first and last and last > first:
                    result["duration_s"] = (last - first) / 1e9
                    result["start_time"] = datetime.fromtimestamp(first / 1e9)
                    result["end_time"] = datetime.fromtimestamp(last / 1e9)
        except Exception:
            pass

    # Count PNG frames per camera
    frame_summary = {}
    for cam_name in cameras:
        rgb_dir = path / cam_name / "rgb"
        if rgb_dir.is_dir():
            count = len(list(rgb_dir.glob("*.png")))
            if count > 0:
                frame_summary[cam_name] = count
        elif (path / cam_name).is_dir():
            pngs = list((path / cam_name).glob("*.png"))
            if pngs:
                frame_summary[cam_name] = len(pngs)
    result["frame_summary"] = frame_summary
    result["has_png_frames"] = any(v > 0 for v in frame_summary.values())

    # Check for video files
    result["has_raw_video"] = any(
        path.glob("*.mp4")
    ) or any(
        path.glob("*.mkv")
    )

    return result


async def scan_nas(db: AsyncSession) -> dict:
    """Scan data directory and index sessions into DB."""
    nas_path = Path(settings.NAS_DATA_PATH)
    if not nas_path.is_dir():
        return {"error": f"Data path not found: {nas_path}"}

    # Clean up sessions whose paths no longer exist
    all_sessions = await db.execute(select(RecordingSession))
    for old_session in all_sessions.scalars().all():
        if not Path(old_session.session_path).is_dir():
            # Also delete related quality reports and alerts
            reports = await db.execute(
                select(CameraQualityReport).where(CameraQualityReport.session_id == old_session.session_id)
            )
            for r in reports.scalars().all():
                await db.delete(r)
            await db.delete(old_session)
    await db.commit()

    added = 0
    updated = 0
    skipped = 0

    session_dirs = discover_sessions(nas_path)

    for entry in session_dirs:
        session_id = entry.name

        # Check if already indexed
        result = await db.execute(
            select(RecordingSession).where(RecordingSession.session_id == session_id)
        )
        existing = result.scalar_one_or_none()

        if existing:
            updated += 1
            record = existing
        else:
            record = RecordingSession(session_id=session_id, session_path=str(entry))
            db.add(record)
            added += 1

        # Always update session_path (may have changed if data path moved)
        record.session_path = str(entry)

        # Read metadata based on format
        if (entry / "session.json").exists():
            # dataset_viewer format
            with open(entry / "session.json", "r") as f:
                sj = json.load(f)
            record.has_session_json = True
            record.subject = sj.get("subject")
            record.mode = sj.get("mode")
            record.status = sj.get("status")
            record.duration_target_s = sj.get("duration_target_s")

            start_ns = sj.get("session_start_unix_ns")
            end_ns = sj.get("session_end_unix_ns")
            if start_ns:
                record.start_time_utc = datetime.fromtimestamp(start_ns / 1e9, tz=timezone.utc)
            if end_ns:
                record.end_time_utc = datetime.fromtimestamp(end_ns / 1e9, tz=timezone.utc)
            if record.start_time_utc and record.end_time_utc:
                record.duration_actual_s = (record.end_time_utc - record.start_time_utc).total_seconds()

            # Extract camera count and frames from configured_groups + timestamps
            groups = sj.get("configured_groups", {})
            cam_ids = set()
            for gname, gdata in groups.items():
                for cid in gdata.get("cameras", {}):
                    cam_ids.add(cid)
            record.camera_count = len(cam_ids)

            # Count frames: PNG first, then fallback to timestamps.jsonl count
            frame_summary = {}
            has_png = False
            for cam_id in cam_ids:
                # Try PNG frames first
                cam_dir = entry / "head_cameras" / cam_id
                if cam_dir.is_dir():
                    count = len(list(cam_dir.glob("*_rgb.png")))
                    if count > 0:
                        frame_summary[cam_id] = count
                        has_png = True
                        continue

                # Fallback: count lines in timestamps.jsonl under head_cameras/raw/
                raw_dir = entry / "head_cameras" / "raw"
                if raw_dir.is_dir():
                    # Direct match: raw/{device}/{cam_id}/timestamps.jsonl
                    for ts_file in raw_dir.rglob("timestamps.jsonl"):
                        if ts_file.parent.name == cam_id:
                            count = sum(1 for _ in open(ts_file))
                            if count > 0:
                                frame_summary[cam_id] = count
                                has_png = True
                            break
                    # Seeker cameras: 4 cameras share one timestamps.jsonl at raw/seeker__*/
                    if cam_id not in frame_summary:
                        for device_dir in raw_dir.iterdir():
                            if device_dir.is_dir() and device_dir.name.startswith("seeker"):
                                ts = device_dir / "timestamps.jsonl"
                                if ts.exists():
                                    count = sum(1 for _ in open(ts))
                                    if count > 0:
                                        frame_summary[cam_id] = count
                                        has_png = True
                                    break

            record.frame_summary = frame_summary
            record.has_png_frames = has_png
            record.has_raw_video = any(
                (entry / "head_cameras").glob("**/*.mp4")
            ) or any(
                (entry / "head_cameras").glob("**/*.mkv")
            ) or any(
                (entry / "head_cameras").glob("**/*.mjpg")
            )
        else:
            # multi_camera_calibration format
            meta = read_calibration_metadata(entry)
            record.has_session_json = False
            record.subject = entry.parent.name if entry.parent != nas_path else None
            record.mode = "calibration"
            record.status = "completed"
            record.duration_target_s = meta.get("duration_s")
            record.duration_actual_s = meta.get("duration_s")

            if meta.get("start_time"):
                record.start_time_utc = meta["start_time"]
            if meta.get("end_time"):
                record.end_time_utc = meta["end_time"]

            record.camera_count = meta.get("camera_count", 0)
            record.frame_summary = meta.get("frame_summary", {})
            record.has_png_frames = meta.get("has_png_frames", False)
            record.has_raw_video = meta.get("has_raw_video", False)
            record.camera_specs = meta.get("camera_specs", [])

        # Extract device_sn from parent dir (only if it looks like a real device, not a date/seq name)
        parent_name = entry.parent.name if entry.parent != nas_path else ""
        if parent_name and parent_name.startswith("DEV-"):
            record.device_sn = parent_name
        else:
            record.device_sn = None

    await db.commit()
    return {"added": added, "updated": updated, "skipped": skipped}
