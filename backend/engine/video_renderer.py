from pathlib import Path
import shutil
import subprocess
import cv2
from .media import reconstruct_frame

def render_video(source: Path, silent_output: Path, final_output: Path,
                 mode="ascii", columns=100, threshold=127, invert=False):
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise ValueError("Could not decode this video.")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0 or fps > 240:
        fps = 24.0

    ok, first = cap.read()
    if not ok:
        cap.release()
        raise ValueError("The video contains no readable frames.")

    first_render = reconstruct_frame(first, mode, columns, threshold, invert)
    height, width = first_render.shape
    writer = cv2.VideoWriter(
        str(silent_output), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height), False
    )
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Could not initialize the video encoder.")

    count = 0
    try:
        writer.write(first_render)
        count += 1
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            writer.write(reconstruct_frame(frame, mode, columns, threshold, invert))
            count += 1
    finally:
        cap.release()
        writer.release()

    ffmpeg = shutil.which("ffmpeg")
    audio_preserved = False
    if ffmpeg:
        ffprobe = shutil.which("ffprobe")
        has_source_audio = False
        if ffprobe:
            probe = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "a:0",
                 "-show_entries", "stream=index", "-of", "csv=p=0", str(source)],
                capture_output=True, text=True
            )
            has_source_audio = probe.returncode == 0 and bool(probe.stdout.strip())
        cmd = [
            ffmpeg, "-y", "-i", str(silent_output), "-i", str(source),
            "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "libx264",
            "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(final_output)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            audio_preserved = has_source_audio
        else:
            shutil.copy2(silent_output, final_output)
    else:
        shutil.copy2(silent_output, final_output)

    return {"frames": count, "fps": round(fps, 2), "audio_preserved": audio_preserved}
