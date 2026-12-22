import logging
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

import cv2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError

from engine.image_utils import MAX_FRAME_PIXELS
from engine.media import encode_png, reconstruct_frame
from engine.video_renderer import render_video

logger = logging.getLogger("frameshift.api")
app = FastAPI(title="FRAME//SHIFT API", version="0.3.0")
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRAMESHIFT_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

BASE = Path(__file__).parent
OUTPUTS = BASE / "outputs"
OUTPUTS.mkdir(exist_ok=True)
MAX_UPLOAD = 300 * 1024 * 1024
JOB_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "frame-shift", "modes": ["ascii", "binary"]}


async def save_upload(file: UploadFile, destination: Path):
    size = 0
    with destination.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "Upload exceeds the 300 MB limit.")
            out.write(chunk)
    if size == 0:
        raise HTTPException(400, "The uploaded file is empty.")


def _upload_path(work: Path, filename: str | None, default_suffix: str) -> Path:
    suffix = Path(filename or "").suffix.lower()
    if len(suffix) > 12 or not re.fullmatch(r"\.[a-z0-9]{1,10}", suffix or ""):
        suffix = default_suffix
    return work / f"upload{suffix}"


def validate_options(mode, columns, threshold):
    if mode not in {"ascii", "binary"}:
        raise HTTPException(400, "Mode must be ascii or binary.")
    if not 24 <= columns <= 180:
        raise HTTPException(400, "Columns must be between 24 and 180.")
    if not 0 <= threshold <= 255:
        raise HTTPException(400, "Threshold must be between 0 and 255.")


def _render_image(source: Path, mode: str, columns: int, threshold: int, invert: bool) -> bytes:
    try:
        with Image.open(source) as image:
            width, height = image.size
            if width * height > MAX_FRAME_PIXELS:
                raise ValueError("The image exceeds the 25-megapixel processing limit.")
            image.verify()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValueError("Could not decode this image. Upload a supported image format.") from exc

    try:
        frame = cv2.imread(str(source), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ValueError("Could not decode this image. Upload a supported image format.") from exc
    if frame is None:
        raise ValueError("Could not decode this image. Upload a supported image format.")
    return encode_png(reconstruct_frame(frame, mode, columns, threshold, invert))


@app.post("/api/transform/image")
async def transform_image(
    file: UploadFile = File(...),
    mode: str = Form("ascii"),
    columns: int = Form(100),
    threshold: int = Form(127),
    invert: bool = Form(False),
):
    validate_options(mode, columns, threshold)
    work = Path(tempfile.mkdtemp(prefix="frameshift_image_"))
    try:
        source = _upload_path(work, file.filename, ".png")
        await save_upload(file, source)
        content = await run_in_threadpool(
            _render_image, source, mode, columns, threshold, invert
        )
        return Response(
            content=content,
            media_type="image/png",
            headers={"Content-Disposition": 'inline; filename="frameshift-reconstruction.png"'},
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("Image reconstruction failed")
        raise HTTPException(500, "Image reconstruction failed. Please try again.") from exc
    finally:
        await file.close()
        shutil.rmtree(work, ignore_errors=True)


@app.post("/api/transform/video")
async def transform_video(
    file: UploadFile = File(...),
    mode: str = Form("ascii"),
    columns: int = Form(100),
    threshold: int = Form(127),
    invert: bool = Form(False),
):
    validate_options(mode, columns, threshold)
    job_id = uuid.uuid4().hex
    work = Path(tempfile.mkdtemp(prefix="frameshift_video_"))
    source = _upload_path(work, file.filename, ".mp4")
    silent = work / "silent.mp4"
    final = OUTPUTS / f"{job_id}.mp4"
    succeeded = False
    try:
        await save_upload(file, source)
        stats = await run_in_threadpool(
            render_video, source, silent, final, mode, columns, threshold, invert
        )
        if not final.is_file() or final.stat().st_size == 0:
            raise RuntimeError("The video encoder produced no output.")
        succeeded = True
        return {
            "job_id": job_id,
            **stats,
            "mode": mode,
            "download_url": f"/api/download/{job_id}",
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logger.exception("Video reconstruction failed")
        raise HTTPException(500, "Video reconstruction failed. Please try a supported video.") from exc
    finally:
        await file.close()
        if not succeeded:
            final.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)


@app.get("/api/download/{job_id}")
def download(job_id: str):
    if not JOB_ID_PATTERN.fullmatch(job_id):
        raise HTTPException(404, "Export not found.")
    path = OUTPUTS / f"{job_id}.mp4"
    if not path.is_file():
        raise HTTPException(404, "Export not found.")
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=f"frameshift-{job_id[:8]}.mp4",
    )
