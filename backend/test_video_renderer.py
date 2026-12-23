import json
import shutil
import subprocess

import cv2
import numpy as np
import pytest

import engine.video_renderer as video_renderer
from engine.video_renderer import render_video


def create_video(path, fps=12, frames=4):
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (64, 48),
    )
    if not writer.isOpened():
        pytest.skip("This OpenCV build has no MP4 video encoder.")
    for index in range(frames):
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        cv2.rectangle(frame, (index * 5, 10), (index * 5 + 20, 35), (240, 240, 240), -1)
        writer.write(frame)
    writer.release()


@pytest.mark.parametrize(("mode", "output_width"), [("ascii", 24 * 10), ("binary", 24 * 4 * 5)])
def test_video_reconstruction_preserves_frames_fps_and_dimensions(tmp_path, mode, output_width):
    source = tmp_path / "source.mp4"
    silent = tmp_path / "silent.mp4"
    output = tmp_path / "reconstructed.mp4"
    create_video(source)

    stats = render_video(source, silent, output, mode=mode, columns=24)

    assert stats["frames"] == 4
    assert stats["fps"] == 12
    if not shutil.which("ffmpeg"):
        assert stats["audio_status"] == "ffmpeg_unavailable"
    elif not shutil.which("ffprobe"):
        assert stats["audio_status"] == "ffprobe_unavailable"
    else:
        assert stats["audio_status"] == "source_has_no_audio"
    assert output.is_file() and output.stat().st_size > 0
    capture = cv2.VideoCapture(str(output))
    try:
        assert capture.isOpened()
        assert round(capture.get(cv2.CAP_PROP_FPS)) == 12
        ok, rendered = capture.read()
        assert ok
        assert rendered.shape[1] == output_width
    finally:
        capture.release()


def test_corrupt_video_fails_with_a_clear_error(tmp_path):
    source = tmp_path / "corrupt.mp4"
    source.write_bytes(b"not a video")

    with pytest.raises(ValueError, match="Could not decode this video"):
        render_video(source, tmp_path / "silent.mp4", tmp_path / "output.mp4")


def test_missing_ffmpeg_uses_verified_video_only_fallback(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    create_video(source)
    monkeypatch.setattr(video_renderer.shutil, "which", lambda executable: None)

    stats = render_video(
        source, tmp_path / "silent.mp4", tmp_path / "output.mp4", columns=24
    )

    assert stats["audio_status"] == "ffmpeg_unavailable"
    assert stats["audio_preserved"] is False
    assert video_renderer._is_readable_video(tmp_path / "output.mp4")


@pytest.mark.skipif(
    not shutil.which("ffmpeg"),
    reason="FFmpeg is required to verify the ffprobe-missing encode path.",
)
def test_missing_ffprobe_is_reported_without_claiming_audio(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    create_video(source)
    ffmpeg_path = shutil.which("ffmpeg")
    monkeypatch.setattr(
        video_renderer.shutil,
        "which",
        lambda executable: ffmpeg_path if executable == "ffmpeg" else None,
    )

    stats = render_video(
        source, tmp_path / "silent.mp4", tmp_path / "output.mp4", columns=24
    )

    assert stats["audio_status"] == "ffprobe_unavailable"
    assert stats["audio_preserved"] is False
    assert video_renderer._is_readable_video(tmp_path / "output.mp4")


def test_failed_ffmpeg_encode_discards_partial_file_and_returns_silent_video(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    create_video(source)
    ffmpeg_path = shutil.which("ffmpeg") or "ffmpeg"

    def fail_after_partial_output(ffmpeg, silent, input_source, output):
        output.write_bytes(b"partial output")
        raise subprocess.CalledProcessError(1, ffmpeg)

    monkeypatch.setattr(
        video_renderer.shutil,
        "which",
        lambda executable: ffmpeg_path if executable == "ffmpeg" else None,
    )
    monkeypatch.setattr(video_renderer, "_encode_with_ffmpeg", fail_after_partial_output)

    stats = render_video(
        source, tmp_path / "silent.mp4", tmp_path / "output.mp4", columns=24
    )

    assert stats["audio_status"] == "mux_failed_video_only"
    assert stats["audio_preserved"] is False
    assert video_renderer._is_readable_video(tmp_path / "output.mp4")


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="FFmpeg and ffprobe are required for audio integration verification.",
)
def test_audio_video_is_encoded_as_h264_and_aac_and_probe_confirms_it(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    source = tmp_path / "source-with-audio.mp4"
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=128x72:rate=12:duration=1.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-shortest", str(source),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )

    silent = tmp_path / "silent.mp4"
    output = tmp_path / "reconstructed.mp4"
    stats = render_video(source, silent, output, mode="ascii", columns=24)
    probe = subprocess.run(
        [
            ffprobe, "-v", "error", "-show_entries",
            "stream=codec_type,codec_name,pix_fmt", "-of", "json", str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    streams = json.loads(probe.stdout)["streams"]
    video_stream = next(stream for stream in streams if stream["codec_type"] == "video")
    audio_stream = next(stream for stream in streams if stream["codec_type"] == "audio")

    assert stats["audio_preserved"] is True
    assert stats["audio_status"] == "preserved"
    assert video_stream["codec_name"] == "h264"
    assert video_stream["pix_fmt"] == "yuv420p"
    assert audio_stream["codec_name"] == "aac"
    assert video_renderer._is_readable_video(output)
