from pathlib import Path
import shutil
import tempfile
import uuid

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from engine.media import reconstruct_frame, encode_png
from engine.video_renderer import render_video

app = FastAPI(title="FRAME//SHIFT API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE = Path(__file__).parent
OUTPUTS = BASE / "outputs"
OUTPUTS.mkdir(exist_ok=True)
MAX_UPLOAD = 300 * 1024 * 1024

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "frame-shift", "modes": ["ascii", "binary"]}

async def save_upload(file: UploadFile, destination: Path):
    size = 0
    with destination.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "Upload exceeds the 300 MB limit.")
            out.write(chunk)

def validate_options(mode, columns, threshold):
    if mode not in {"ascii", "binary"}:
        raise HTTPException(400, "Mode must be ascii or binary.")
    if not 24 <= columns <= 180:
        raise HTTPException(400, "Columns must be between 24 and 180.")
    if not 0 <= threshold <= 255:
        raise HTTPException(400, "Threshold must be between 0 and 255.")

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
        source = work / (Path(file.filename or "upload").name)
        await save_upload(file, source)
        raw = np.fromfile(str(source), dtype=np.uint8)
        frame = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(400, "Could not decode this image.")
        reconstructed = reconstruct_frame(frame, mode, columns, threshold, invert)
        return Response(
            content=encode_png(reconstructed),
            media_type="image/png",
            headers={"Content-Disposition": 'inline; filename="frameshift-reconstruction.png"'}
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"Image reconstruction failed: {exc}")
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
    source = work / (Path(file.filename or "upload.mp4").name)
    silent = work / "silent.mp4"
    final = OUTPUTS / f"{job_id}.mp4"
    try:
        await save_upload(file, source)
        stats = render_video(source, silent, final, mode, columns, threshold, invert)
        return {
            "job_id": job_id,
            **stats,
            "mode": mode,
            "download_url": f"/api/download/{job_id}",
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Video reconstruction failed: {exc}")
    finally:
        await file.close()
        shutil.rmtree(work, ignore_errors=True)

@app.get("/api/download/{job_id}")
def download(job_id: str):
    path = OUTPUTS / f"{job_id}.mp4"
    if not path.exists():
        raise HTTPException(404, "Export not found.")
    return FileResponse(path, media_type="video/mp4", filename=f"frameshift-{job_id[:8]}.mp4")
