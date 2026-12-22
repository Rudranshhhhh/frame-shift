import cv2
import numpy as np
import pytest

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
    assert stats["audio_status"] in {
        "preserved", "source_has_no_audio", "audio_mux_unverified",
        "mux_failed_video_only", "ffmpeg_unavailable",
    }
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
