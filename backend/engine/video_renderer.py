from pathlib import Path
import math
import shutil
import subprocess

import cv2
import numpy as np

from .image_utils import grayscale_frame
from .media import reconstruct_frame


def _fit_frame(frame: np.ndarray, width: int, height: int) -> np.ndarray:
    source_height, source_width = frame.shape[:2]
    if source_width == width and source_height == height:
        return frame

    scale = min(width / source_width, height / source_height)
    resized_width = max(1, round(source_width * scale))
    resized_height = max(1, round(source_height * scale))
    resized = cv2.resize(frame, (resized_width, resized_height), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    x = (width - resized_width) // 2
    y = (height - resized_height) // 2
    canvas[y:y + resized_height, x:x + resized_width] = resized
    return canvas


def _probe_audio(ffprobe: str, source: Path) -> bool:
    result = subprocess.run(
        [
            ffprobe, "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(source),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, result.args)
    return bool(result.stdout.strip())


def _encode_with_ffmpeg(ffmpeg: str, silent: Path, source: Path, output: Path) -> None:
    subprocess.run(
        [
            ffmpeg, "-v", "error", "-y", "-i", str(silent), "-i", str(source),
            "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "libx264",
            "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-movflags", "+faststart", str(output),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def _is_readable_video(path: Path) -> bool:
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            return False
        ok, frame = capture.read()
        return ok and frame is not None and frame.size > 0
    finally:
        capture.release()


def render_video(source: Path, silent_output: Path, final_output: Path,
                 mode="ascii", columns=100, threshold=127, invert=False):
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        cap.release()
        raise ValueError("Could not decode this video. Check that the file is a supported video.")

    writer = None
    count = 0
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0 or fps > 240:
            fps = 24.0

        ok, first = cap.read()
        if not ok or first is None or first.size == 0:
            raise ValueError("The video contains no readable frames.")

        source_height, source_width = first.shape[:2]
        first_gray = grayscale_frame(first)
        previous_gray = first_gray
        first_render = reconstruct_frame(first_gray, mode, columns, threshold, invert)
        height, width = first_render.shape
        writer = cv2.VideoWriter(
            str(silent_output),
            cv2.VideoWriter_fourcc(*"mp4v"),
            fps,
            (width, height),
            False,
        )
        if not writer.isOpened():
            raise RuntimeError("Could not initialize the video encoder.")

        writer.write(first_render)
        count = 1
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame is None or frame.size == 0:
                raise ValueError("The video contains an unreadable frame.")

            frame = _fit_frame(frame, source_width, source_height)
            current_gray = grayscale_frame(frame)
            if current_gray.shape == previous_gray.shape:
                stable_gray = cv2.addWeighted(current_gray, 0.88, previous_gray, 0.12, 0)
            else:
                stable_gray = current_gray
            writer.write(reconstruct_frame(stable_gray, mode, columns, threshold, invert))
            previous_gray = current_gray
            count += 1
    finally:
        cap.release()
        if writer is not None:
            writer.release()

    if count == 0:
        raise ValueError("The video contains no readable frames.")
    if not _is_readable_video(silent_output):
        raise RuntimeError("The video encoder produced an unreadable file.")

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    audio_present = False
    audio_probe_succeeded = False
    audio_probe_failed = False
    if ffprobe:
        try:
            audio_present = _probe_audio(ffprobe, source)
            audio_probe_succeeded = True
        except (OSError, subprocess.SubprocessError):
            audio_probe_failed = True

    audio_status = "ffmpeg_unavailable"
    audio_preserved = False
    if ffmpeg:
        try:
            _encode_with_ffmpeg(ffmpeg, silent_output, source, final_output)
            if not _is_readable_video(final_output):
                raise subprocess.SubprocessError("The encoded video could not be decoded.")
            if audio_present:
                audio_preserved = True
                audio_status = "preserved"
            elif audio_probe_succeeded:
                audio_status = "source_has_no_audio"
            elif ffprobe is None:
                audio_status = "ffprobe_unavailable"
            elif audio_probe_failed:
                audio_status = "ffprobe_failed"
            else:
                audio_status = "audio_mux_unverified"
        except (OSError, subprocess.SubprocessError):
            final_output.unlink(missing_ok=True)
            shutil.copy2(silent_output, final_output)
            audio_status = "mux_failed_video_only"
    else:
        shutil.copy2(silent_output, final_output)

    if not _is_readable_video(final_output):
        final_output.unlink(missing_ok=True)
        raise RuntimeError("Could not produce a readable MP4 video.")

    return {
        "frames": count,
        "fps": round(fps, 2),
        "audio_preserved": audio_preserved,
        "audio_status": audio_status,
    }
