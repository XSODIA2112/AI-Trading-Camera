"""Offline visual-change sampling for chart videos.

This helper measures frame-to-frame pixel changes inside an explicit chart ROI.
It does not detect candle boundaries, infer OHLC, or validate the configured
candle interval. It is deliberately separate from the live camera API.
"""
import math
import os
import tempfile


def _unavailable(reason: str) -> dict:
    return {
        "available": False,
        "method": "opencv_video_roi_temporal_change",
        "reason": reason,
        "samples": [],
        "windows": [],
        "candle_interval_confirmed": False,
        "ohlc_available": False,
        "signal_available": False,
    }


def _finite_positive(value, name: str):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a positive finite number.")
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be a positive finite number.")
    if not math.isfinite(numeric) or numeric <= 0:
        raise ValueError(f"{name} must be a positive finite number.")
    return numeric


def _sample_timestamps(duration: float, interval: float) -> list[float]:
    """Return requested sample times from zero, excluding the duration endpoint."""
    count = int(math.ceil(duration / interval))
    return [round(index * interval, 3)
            for index in range(count)
            if index * interval < duration]


def _normalize_roi(roi: dict, width: int, height: int):
    if not isinstance(roi, dict):
        raise ValueError("A caller-supplied chart ROI is required.")
    try:
        raw = [roi[key] for key in ("x", "y", "width", "height")]
        if any(isinstance(value, bool) for value in raw):
            raise ValueError
        values = [float(value) for value in raw]
        if not all(math.isfinite(value) and value.is_integer() for value in values):
            raise ValueError
        x, y, roi_width, roi_height = (int(value) for value in values)
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("ROI must contain finite integer x, y, width and height coordinates.")
    if x < 0 or y < 0 or roi_width < 32 or roi_height < 32:
        raise ValueError("ROI is negative or too small for temporal inspection.")
    if x + roi_width > width or y + roi_height > height:
        raise ValueError("ROI extends beyond the oriented video frame.")
    return x, y, roi_width, roi_height


def _rotate_frame(frame, rotation: str, cv2):
    if rotation == "none":
        return frame
    if rotation == "cw90":
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotation == "ccw90":
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if rotation == "180":
        return cv2.rotate(frame, cv2.ROTATE_180)
    raise ValueError("rotation must be one of: none, cw90, ccw90, 180.")


def _actual_frame_timestamp(capture, frame_index: int, fps: float, cv2):
    """Prefer the decoder's timestamp; fall back to the selected frame index."""
    fallback = frame_index / fps
    try:
        position_ms = float(capture.get(cv2.CAP_PROP_POS_MSEC))
    except (AttributeError, TypeError, ValueError, OverflowError):
        position_ms = 0.0
    if math.isfinite(position_ms) and position_ms > 0:
        timestamp = position_ms / 1000.0
        if math.isfinite(timestamp) and timestamp <= fallback + max(1.0, 2.0 / fps):
            return timestamp, "decoder_position"
    return fallback, "frame_index_fps_fallback"


def _motion_compensated_difference(previous_gray, gray, cv2, np):
    """Best-effort global alignment; retain raw metrics when ECC is unreliable."""
    raw_difference = cv2.absdiff(previous_gray, gray)
    raw_fraction = float(np.count_nonzero(raw_difference >= 18)) / raw_difference.size
    result = {
        "raw_changed_pixel_fraction": raw_fraction,
        "motion_compensated_changed_pixel_fraction": raw_fraction,
        "camera_motion_compensated": False,
        "camera_motion_compensation_method": "unavailable_raw_fallback",
        "camera_motion_correlation": None,
    }
    try:
        warp = np.eye(2, 3, dtype=np.float32)
        criteria = (
            cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
            50,
            1e-5,
        )
        correlation, warp = cv2.findTransformECC(
            gray, previous_gray, warp, cv2.MOTION_EUCLIDEAN, criteria
        )
        aligned = cv2.warpAffine(
            previous_gray,
            warp,
            (gray.shape[1], gray.shape[0]),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
        difference = cv2.absdiff(aligned, gray)
        result.update({
            "motion_compensated_changed_pixel_fraction": (
                float(np.count_nonzero(difference >= 18)) / difference.size
            ),
            "camera_motion_compensated": True,
            "camera_motion_compensation_method": "ecc_euclidean_global_alignment",
            "camera_motion_correlation": float(correlation),
        })
    except (cv2.error, ValueError, TypeError):
        # A failed/ambiguous alignment must never suppress the raw measurement.
        pass
    return result


def inspect_video_temporal_changes(
    video_bytes: bytes,
    roi: dict,
    candle_interval_seconds: float = 5.0,
    sample_interval_seconds: float = 1.0,
    rotation: str = "none",
) -> dict:
    """Measure visual change in a caller-supplied chart ROI at fixed time steps.

    ROI coordinates refer to frames after the requested rotation. The reported
    changed-pixel fraction is a raw visual-change metric, not a candle detector.
    """
    if not isinstance(video_bytes, (bytes, bytearray)) or not video_bytes:
        return _unavailable("Video data is empty or invalid.")
    if len(video_bytes) > 100_000_000:
        return _unavailable("Video exceeds the 100 MB offline inspection limit.")
    try:
        candle_interval = _finite_positive(candle_interval_seconds, "candle_interval_seconds")
        sample_interval = _finite_positive(sample_interval_seconds, "sample_interval_seconds")
        if not isinstance(rotation, str) or rotation not in {"none", "cw90", "ccw90", "180"}:
            raise ValueError("rotation must be one of: none, cw90, ccw90, 180.")
    except ValueError as exc:
        return _unavailable(str(exc))

    try:
        import cv2
        import numpy as np
    except ImportError:
        return _unavailable("Install requirements-vision.txt to enable OpenCV video inspection.")

    path = None
    capture = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as stream:
            stream.write(video_bytes)
            path = stream.name
        capture = cv2.VideoCapture(path)
        if not capture.isOpened():
            return _unavailable("OpenCV could not decode this video container.")

        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        source_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        source_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if (not math.isfinite(fps) or fps <= 0 or frame_count < 2
                or source_width <= 0 or source_height <= 0):
            return _unavailable("Video metadata is incomplete or invalid.")
        duration = frame_count / fps
        if not math.isfinite(duration) or duration <= 0 or duration > 300:
            return _unavailable("Video duration must be between zero and 300 seconds.")

        if rotation in {"cw90", "ccw90"}:
            oriented_width, oriented_height = source_height, source_width
        else:
            oriented_width, oriented_height = source_width, source_height
        try:
            x, y, roi_width, roi_height = _normalize_roi(
                roi, oriented_width, oriented_height
            )
        except ValueError as exc:
            return _unavailable(str(exc))

        timestamps = _sample_timestamps(duration, sample_interval)
        samples = []
        transitions = []
        previous_gray = None
        failed_sample_count = 0
        for requested_timestamp in timestamps:
            frame_index = min(frame_count - 1, max(0, int(round(requested_timestamp * fps))))
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ok, frame = capture.read()
            if not ok or frame is None:
                failed_sample_count += 1
                continue
            frame = _rotate_frame(frame, rotation, cv2)
            if frame.shape[1] != oriented_width or frame.shape[0] != oriented_height:
                return _unavailable("Decoded frame dimensions changed during video inspection.")
            crop = frame[y:y + roi_height, x:x + roi_width]
            if crop.size == 0:
                return _unavailable("The chart ROI could not be cropped from a decoded frame.")
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (320, 180), interpolation=cv2.INTER_AREA)
            gray = cv2.GaussianBlur(gray, (3, 3), 0)
            actual_timestamp, timestamp_source = _actual_frame_timestamp(
                capture, frame_index, fps, cv2
            )
            if samples and actual_timestamp <= samples[-1]["time_seconds"]:
                actual_timestamp = frame_index / fps
                timestamp_source = "frame_index_fps_fallback"
            sample = {
                "time_seconds": round(actual_timestamp, 3),
                "requested_time_seconds": round(requested_timestamp, 3),
                "timestamp_source": timestamp_source,
                "frame_index": frame_index,
            }
            if previous_gray is not None:
                difference = cv2.absdiff(previous_gray, gray)
                mean_difference = float(np.mean(difference)) / 255.0
                motion = _motion_compensated_difference(previous_gray, gray, cv2, np)
                sample["mean_pixel_change"] = round(mean_difference, 5)
                sample["changed_pixel_fraction"] = round(
                    motion["raw_changed_pixel_fraction"], 5
                )
                sample["motion_compensated_changed_pixel_fraction"] = round(
                    motion["motion_compensated_changed_pixel_fraction"], 5
                )
                sample["camera_motion_compensated"] = motion["camera_motion_compensated"]
                sample["camera_motion_compensation_method"] = (
                    motion["camera_motion_compensation_method"]
                )
                sample["camera_motion_correlation"] = (
                    round(motion["camera_motion_correlation"], 5)
                    if motion["camera_motion_correlation"] is not None else None
                )
                transitions.append({
                    "time_seconds": round(actual_timestamp, 3),
                    "mean_pixel_change": mean_difference,
                    "changed_pixel_fraction": motion["raw_changed_pixel_fraction"],
                    "motion_compensated_changed_pixel_fraction": (
                        motion["motion_compensated_changed_pixel_fraction"]
                    ),
                    "camera_motion_compensated": motion["camera_motion_compensated"],
                    "camera_motion_compensation_method": (
                        motion["camera_motion_compensation_method"]
                    ),
                    "camera_motion_correlation": motion["camera_motion_correlation"],
                })
            samples.append(sample)
            previous_gray = gray

        if len(samples) < 2:
            return _unavailable("Fewer than two frames could be sampled from the video.")

        window_count = int(math.ceil(duration / candle_interval))
        windows = []
        for index in range(window_count):
            start = index * candle_interval
            end = min(duration, (index + 1) * candle_interval)
            window_samples = [s for s in samples if start <= s["time_seconds"] < end]
            window_transitions = [t for t in transitions
                                  if start < t["time_seconds"] <= end]
            windows.append({
                "start_seconds": round(start, 3),
                "end_seconds": round(end, 3),
                "is_partial": end - start < candle_interval,
                "sample_count": len(window_samples),
                "transition_count": len(window_transitions),
                "mean_changed_pixel_fraction": round(
                    sum(t["changed_pixel_fraction"] for t in window_transitions)
                    / len(window_transitions), 5
                ) if window_transitions else None,
                "max_changed_pixel_fraction": round(
                    max(t["changed_pixel_fraction"] for t in window_transitions), 5
                ) if window_transitions else None,
                "mean_motion_compensated_changed_pixel_fraction": round(
                    sum(t["motion_compensated_changed_pixel_fraction"]
                        for t in window_transitions) / len(window_transitions), 5
                ) if window_transitions else None,
                "motion_compensated_transition_count": sum(
                    1 for t in window_transitions if t["camera_motion_compensated"]
                ),
            })

        return {
            "available": True,
            "method": "opencv_video_roi_temporal_change",
            "video": {
                "width": source_width,
                "height": source_height,
                "oriented_width": oriented_width,
                "oriented_height": oriented_height,
                "fps": round(fps, 4),
                "frame_count": frame_count,
                "duration_seconds": round(duration, 3),
            },
            "roi": {"x": x, "y": y, "width": roi_width, "height": roi_height},
            "rotation": rotation,
            "sampling": {
                "sample_interval_seconds": sample_interval,
                "candle_interval_seconds": candle_interval,
                "samples_per_full_candle_window_expected": round(
                    candle_interval / sample_interval, 3
                ),
                "sample_count": len(samples),
                "failed_sample_count": failed_sample_count,
                "timestamp_policy": "decoder_position_when_available_else_frame_index_over_fps",
                "camera_motion_compensation": (
                    "best_effort_ecc_euclidean; raw pixel-change metrics are retained"
                ),
            },
            "samples": samples,
            "windows": windows,
            "candle_interval_confirmed": False,
            "ohlc_available": False,
            "signal_available": False,
            "reason": (
                "Visual pixel changes were measured inside the supplied ROI only. "
                "Best-effort global ECC alignment is reported separately and may fail; raw " 
                "pixel changes are always retained. These measurements cannot identify candle boundaries, confirm the "
                "configured candle interval, recover OHLC, or generate a signal."
            ),
        }
    except Exception as exc:
        return _unavailable("Video inspection failed: " + type(exc).__name__ + ".")
    finally:
        if capture is not None:
            capture.release()
        if path and os.path.exists(path):
            os.unlink(path)
