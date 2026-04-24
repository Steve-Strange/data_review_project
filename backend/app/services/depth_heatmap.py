"""Convert depth video (gray16le) to heatmap MP4 using JET colormap."""

import subprocess
import numpy as np
import os

# JET colormap table (precomputed from OpenCV's COLORMAP_JET, 256 entries)
# Each row: [B, G, R] — we need [R, G, B] for raw RGB output
import cv2

# Build the JET lookup table
_jet_lut = cv2.applyColorMap(np.arange(256, dtype=np.uint8), cv2.COLORMAP_JET).flatten()  # length 768


def depth_to_heatmap_mp4(input_path: str, output_path: str, max_depth_mm: int = 5000, trim: dict | None = None):
    """Read a gray16le depth video and produce an H.264 MP4 with JET heatmap visualization.

    Args:
        input_path: Path to the depth video (MKV/FFV1/gray16le).
        output_path: Where to write the MP4.
        max_depth_mm: Depth values >= this map to the hottest color.
    """
    # Probe input
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", input_path],
        capture_output=True, text=True,
    )
    import json
    info = json.loads(probe.stdout)
    stream = info["streams"][0]
    w, h = stream["width"], stream["height"]
    fps_str = stream.get("r_frame_rate", "30/1")
    fps = eval(fps_str)  # e.g. "30/1" -> 30.0

    total_pixels = w * h
    # Scale factor to fit height to 720 (match other videos)
    scale = 720.0 / h
    out_w = int(w * scale / 2) * 2  # round to even
    out_h = 720

    # Pipeline:
    # 1. ffmpeg decode -> stdout raw gray16le frames
    # 2. Python applies JET colormap + scale to out_w x out_h
    # 3. ffmpeg stdin raw bgr24 -> encode H.264 MP4

    decoder_cmd = ["ffmpeg", "-y"]
    if trim:
        skip_s = trim["skip_from_start_ms"] / 1000.0
        duration_s = trim["duration_ms"] / 1000.0
        decoder_cmd += ["-ss", str(skip_s), "-i", input_path, "-t", str(duration_s)]
    else:
        decoder_cmd += ["-i", input_path]
    decoder_cmd += ["-f", "rawvideo", "-pix_fmt", "gray16le", "-"]

    decoder = subprocess.Popen(
        decoder_cmd,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    encoder = subprocess.Popen(
        [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{out_w}x{out_h}",
            "-r", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-movflags", "+faststart",
            output_path,
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    frame_data = np.empty((h, w, 3), dtype=np.uint8)

    while True:
        raw = decoder.stdout.read(total_pixels * 2)
        if not raw:
            break
        depth16 = np.frombuffer(raw, dtype=np.uint16).reshape((h, w))

        # Normalize to 0-255: clamp to max_depth range
        indices = np.clip(depth16, 0, max_depth_mm - 1) * 255 // max_depth_mm
        indices = indices.astype(np.uint8)

        # Apply JET colormap via LUT (BGR order from cv2)
        # _jet_lut: B0, G0, R0, B1, G1, R1, ...
        flat = indices.ravel()
        bgr = np.empty((flat.size, 3), dtype=np.uint8)
        bgr[:, 0] = _jet_lut[flat * 3 + 0]  # B
        bgr[:, 1] = _jet_lut[flat * 3 + 1]  # G
        bgr[:, 2] = _jet_lut[flat * 3 + 2]  # R
        frame_data = bgr.reshape((h, w, 3))

        # Zero depth (invalid) = black
        frame_data[depth16 == 0] = [0, 0, 0]

        # Resize to output dimensions
        resized = cv2.resize(frame_data, (out_w, out_h), interpolation=cv2.INTER_NEAREST)
        encoder.stdin.write(resized.tobytes())

    encoder.stdin.close()
    encoder.wait()
    decoder.wait()

    if encoder.returncode != 0:
        err = encoder.stderr.read().decode()[:500] if encoder.stderr else "unknown"
        raise RuntimeError(f"heatmap encode failed: {err}")
