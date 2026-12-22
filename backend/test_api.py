import cv2
import numpy as np
from fastapi.testclient import TestClient
import pytest
import struct
import zlib

import app as app_module


client = TestClient(app_module.app)


def oversized_png_header(width, height):
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunks = []
    for kind, data in ((b"IHDR", header), (b"IDAT", b""), (b"IEND", b"")):
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        chunks.append(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc))
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunks)


def make_video(path):
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10,
        (64, 48),
    )
    if not writer.isOpened():
        return False
    for index in range(3):
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        cv2.circle(frame, (20 + index * 3, 24), 10, (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    return path.is_file() and path.stat().st_size > 0


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["modes"] == ["ascii", "binary"]


@pytest.mark.parametrize(("mode", "output_width"), [("ascii", 24 * 10), ("binary", 24 * 20)])
def test_image_endpoint_returns_reconstructed_png(mode, output_width):
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    frame[:, 20:44] = 255
    ok, encoded = cv2.imencode(".png", frame)
    assert ok

    response = client.post(
        "/api/transform/image",
        files={"file": ("sample.png", encoded.tobytes(), "image/png")},
        data={"mode": mode, "columns": "24"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    output = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert output is not None
    assert output.shape[1] == output_width


def test_upload_size_limit_returns_413(monkeypatch):
    monkeypatch.setattr(app_module, "MAX_UPLOAD", 2)
    response = client.post(
        "/api/transform/image",
        files={"file": ("sample.png", b"123", "image/png")},
    )
    assert response.status_code == 413
    assert "300 MB limit" in response.json()["detail"]


def test_invalid_image_and_parameters_return_client_errors():
    invalid_image = client.post(
        "/api/transform/image",
        files={"file": ("broken.png", b"not an image", "image/png")},
    )
    invalid_options = client.post(
        "/api/transform/image",
        files={"file": ("broken.png", b"data", "image/png")},
        data={"mode": "invalid"},
    )

    assert invalid_image.status_code == 400
    assert "Could not decode" in invalid_image.json()["detail"]
    assert invalid_options.status_code == 400
    empty_upload = client.post(
        "/api/transform/image",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_upload.status_code == 400


def test_image_pixel_limit_is_checked_before_decode():
    response = client.post(
        "/api/transform/image",
        files={"file": ("large.png", oversized_png_header(5001, 5000), "image/png")},
    )
    assert response.status_code == 400
    assert "25-megapixel" in response.json()["detail"]


def test_video_endpoint_creates_playable_download(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "OUTPUTS", tmp_path)
    source = tmp_path / "source.mp4"
    if not make_video(source):
        pytest.skip("This OpenCV build has no MP4 video encoder.")

    response = client.post(
        "/api/transform/video",
        files={"file": ("source.mp4", source.read_bytes(), "video/mp4")},
        data={"mode": "ascii", "columns": "24"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["frames"] == 3
    assert result["download_url"] == f"/api/download/{result['job_id']}"
    download = client.get(result["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"] == "video/mp4"
    downloaded_file = tmp_path / "downloaded.mp4"
    downloaded_file.write_bytes(download.content)
    capture = cv2.VideoCapture(str(downloaded_file))
    try:
        assert capture.isOpened()
        assert capture.read()[0]
    finally:
        capture.release()


def test_video_and_download_errors_are_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "OUTPUTS", tmp_path)
    work = tmp_path / "temporary-video-work"

    def create_work_directory(prefix):
        work.mkdir()
        return str(work)

    monkeypatch.setattr(app_module.tempfile, "mkdtemp", create_work_directory)
    invalid_video = client.post(
        "/api/transform/video",
        files={"file": ("broken.mp4", b"not a video", "video/mp4")},
    )

    assert invalid_video.status_code == 400
    assert "Could not decode this video" in invalid_video.json()["detail"]
    assert not work.exists()
    assert client.get("/api/download/../../app").status_code == 404
    assert client.get("/api/download/00000000000000000000000000000000").status_code == 404
