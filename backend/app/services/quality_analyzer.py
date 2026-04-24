"""Comprehensive quality analysis for egomanip sessions.

Detects:
- 掉帧 (dropped_frames): timestamp gaps > 1.5x nominal
- 插值 (interpolated): duplicate/near-duplicate timestamps (< 5ms gap)
- 丢失过多 (loss_excessive): frame ratio < 0.5 or excessive large gaps
- 正常 (normal): within acceptable range
"""
import json
from pathlib import Path


def analyze_session(session_path: str) -> dict:
    """Analyze session quality. Returns per-camera reports."""
    path = Path(session_path)
    if not path.is_dir():
        return {}

    session_json = path / "session.json"
    if not session_json.exists():
        return {}

    with open(session_json, "r") as f:
        sj = json.load(f)

    duration = sj.get("elapsed_s", 0)
    groups = sj.get("configured_groups", {})

    # Build camera info
    camera_info = {}
    for gname, gdata in groups.items():
        for cid, cdata in gdata.get("cameras", {}).items():
            camera_info[cid] = {
                "nominal_fps": cdata.get("nominal_fps", 30),
                "unit_id": cdata.get("unit_id"),
            }

    results = {}
    raw_dir = path / "head_cameras" / "raw"

    for cam_id, info in camera_info.items():
        ts_file = _find_timestamps(raw_dir, cam_id)

        # Seeker cameras share timestamps at device level
        if ts_file is None and raw_dir.is_dir():
            for device_dir in raw_dir.iterdir():
                if device_dir.is_dir() and device_dir.name.startswith("seeker"):
                    shared_ts = device_dir / "timestamps.jsonl"
                    if shared_ts.exists():
                        ts_file = shared_ts
                        break

        nominal_fps = info["nominal_fps"]
        nominal_gap_ms = 1000.0 / nominal_fps
        expected_frames = int(duration * nominal_fps) if duration > 0 else 0

        if ts_file:
            analysis = _analyze_timestamps(ts_file, nominal_fps)
        else:
            analysis = _empty_analysis()

        actual_frames = analysis["frame_count"]
        frame_ratio = actual_frames / expected_frames if expected_frames > 0 else 0
        label = _classify_quality(frame_ratio, actual_frames, analysis)

        results[cam_id] = {
            "nominal_fps": nominal_fps,
            "expected_frames": expected_frames,
            "actual_frames": actual_frames,
            "frame_ratio": round(frame_ratio, 4),
            "mean_gap_ms": round(analysis["mean_gap_ms"], 2),
            "max_gap_ms": round(analysis["max_gap_ms"], 2),
            "gap_std_ms": round(analysis["gap_std_ms"], 2),
            "large_gap_count": analysis["dropped_count"],
            "interpolation_count": analysis["interpolation_count"],
            "loss_pct": round(analysis["loss_pct"], 2),
            "gap_jitter": round(analysis["gap_jitter"], 4),
            "quality_label": label,
            "anomaly_zones": analysis["anomaly_zones"],
            "interpolation_zones": analysis["interpolation_zones"],
        }

    return results


def _find_timestamps(raw_dir: Path, camera_id: str) -> Path | None:
    """Find timestamps.jsonl for a given camera_id."""
    if not raw_dir.is_dir():
        return None
    for ts_file in raw_dir.rglob("timestamps.jsonl"):
        parent = ts_file.parent
        if parent.name == camera_id:
            return ts_file
    return None


def _empty_analysis() -> dict:
    return {
        "frame_count": 0,
        "mean_gap_ms": 0.0,
        "max_gap_ms": 0.0,
        "gap_std_ms": 0.0,
        "dropped_count": 0,
        "interpolation_count": 0,
        "loss_pct": 100.0,
        "gap_jitter": 0.0,
        "anomaly_zones": [],
        "interpolation_zones": [],
    }


def _analyze_timestamps(ts_file: Path, nominal_fps: float) -> dict:
    """Comprehensive timestamp analysis.

    Returns dict with:
      - frame_count, mean_gap_ms, max_gap_ms, gap_std_ms
      - dropped_count: frames with gaps > 1.5x nominal
      - interpolation_count: frames with gaps < 5ms (likely interpolated)
      - loss_pct: percentage of expected frames missing
      - gap_jitter: coefficient of variation of gaps
      - anomaly_zones: contiguous regions with large gaps
      - interpolation_zones: contiguous regions with tiny gaps
    """
    nominal_gap_ms = 1000.0 / nominal_fps
    entries = []

    try:
        with open(ts_file, "r") as f:
            for line in f:
                entry = json.loads(line)
                ts = entry.get("world_unix_ns") or entry.get("camera_primary_timestamp_ns") or entry.get("host_monotonic_ns", 0)
                if ts:
                    entries.append(ts)
    except Exception:
        return _empty_analysis()

    frame_count = len(entries)
    if frame_count < 2:
        return {**_empty_analysis(), "frame_count": frame_count}

    # Calculate all gaps in ms
    gaps_ms = []
    for i in range(1, len(entries)):
        gaps_ms.append((entries[i] - entries[i - 1]) / 1e6)

    mean_gap = sum(gaps_ms) / len(gaps_ms)
    max_gap = max(gaps_ms)
    gap_std = (sum((g - mean_gap) ** 2 for g in gaps_ms) / len(gaps_ms)) ** 0.5

    # Classify each gap
    drop_threshold = nominal_gap_ms * 1.5
    interp_threshold = 5.0  # < 5ms likely interpolated

    dropped_count = 0
    interpolation_count = 0
    for g in gaps_ms:
        if g > drop_threshold:
            dropped_count += 1
        elif g < interp_threshold:
            interpolation_count += 1

    # Gap jitter: coefficient of variation
    gap_jitter = gap_std / mean_gap if mean_gap > 0 else 0.0

    # Loss percentage: how many frames are missing vs expected
    total_duration_ms = sum(gaps_ms)
    expected_count_in_span = total_duration_ms / nominal_gap_ms if nominal_gap_ms > 0 else frame_count
    missing = max(0, expected_count_in_span - frame_count)
    loss_pct = (missing / expected_count_in_span * 100) if expected_count_in_span > 0 else 0.0

    # Build anomaly zones from contiguous dropped frames
    anomaly_zones = _build_zones_from_gaps(gaps_ms, nominal_gap_ms)
    interpolation_zones = _build_interp_zones(gaps_ms, interp_threshold)

    return {
        "frame_count": frame_count,
        "mean_gap_ms": mean_gap,
        "max_gap_ms": max_gap,
        "gap_std_ms": gap_std,
        "dropped_count": dropped_count,
        "interpolation_count": interpolation_count,
        "loss_pct": loss_pct,
        "gap_jitter": gap_jitter,
        "anomaly_zones": anomaly_zones,
        "interpolation_zones": interpolation_zones,
    }


def _build_zones_from_gaps(gaps_ms: list, nominal_gap_ms: float) -> list:
    """Group contiguous large gaps into anomaly zones with severity classification."""
    zones = []
    threshold = nominal_gap_ms * 1.5
    critical_threshold = nominal_gap_ms * 3.0
    current_zone = None

    for i, gap in enumerate(gaps_ms):
        if gap > threshold:
            if current_zone is None:
                current_zone = {
                    "start_frame": i,
                    "end_frame": i + 1,
                    "max_gap_ms": gap,
                    "gap_count": 1,
                }
            else:
                current_zone["end_frame"] = i + 1
                current_zone["max_gap_ms"] = max(current_zone["max_gap_ms"], gap)
                current_zone["gap_count"] += 1
        else:
            if current_zone:
                current_zone["severity"] = _zone_severity(current_zone["max_gap_ms"], nominal_gap_ms)
                zones.append(current_zone)
                current_zone = None

    if current_zone:
        current_zone["severity"] = _zone_severity(current_zone["max_gap_ms"], nominal_gap_ms)
        zones.append(current_zone)

    return zones


def _build_interp_zones(gaps_ms: list, interp_threshold: float) -> list:
    """Group contiguous tiny gaps (possible interpolation) into zones."""
    zones = []
    current_zone = None

    for i, gap in enumerate(gaps_ms):
        if gap < interp_threshold:
            if current_zone is None:
                current_zone = {
                    "start_frame": i,
                    "end_frame": i + 1,
                    "min_gap_ms": gap,
                    "count": 1,
                }
            else:
                current_zone["end_frame"] = i + 1
                current_zone["min_gap_ms"] = min(current_zone["min_gap_ms"], gap)
                current_zone["count"] += 1
        else:
            if current_zone:
                zones.append(current_zone)
                current_zone = None

    if current_zone:
        zones.append(current_zone)

    return zones


def _zone_severity(max_gap_ms: float, nominal_gap_ms: float) -> str:
    """Classify zone severity."""
    if max_gap_ms > nominal_gap_ms * 5:
        return "critical"
    if max_gap_ms > nominal_gap_ms * 3:
        return "severe"
    if max_gap_ms > nominal_gap_ms * 1.5:
        return "warning"
    return "normal"


def _classify_quality(frame_ratio: float, actual_frames: int, analysis: dict) -> str:
    """Classify quality based on multiple signals:
    - frame ratio vs expected
    - number of dropped frames
    - interpolation count
    - loss percentage
    """
    if actual_frames == 0:
        return "no_data"

    loss_pct = analysis["loss_pct"]
    interp_count = analysis["interpolation_count"]
    dropped_count = analysis["dropped_count"]

    # Loss excessive: more than 50% missing or extreme gaps
    if frame_ratio < 0.5 or loss_pct > 20:
        return "loss_excessive"

    # Interpolated: detected duplicate/near-duplicate frames
    if interp_count > actual_frames * 0.05:  # > 5% of frames are interpolated
        return "interpolated"

    # Dropped frames: any dropped frames or jitter > 0.3
    if dropped_count > 0 or frame_ratio < 0.9:
        return "dropped_frames"

    # Gap jitter too high: unstable timing even if frame count is OK
    if analysis["gap_jitter"] > 0.5:
        return "dropped_frames"

    return "normal"
