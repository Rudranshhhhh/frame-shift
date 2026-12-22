# FRAME//SHIFT

A local-first cinematic video transformation studio. Upload a video, render it as ASCII or binary art, and export an MP4 with the original audio when FFmpeg is installed.

## Requirements
- Python 3.10+
- Node.js 20+
- FFmpeg installed and available on PATH

## Run the backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

## Run the frontend
In another terminal:
```bash
cd frontend
npm install
npm run dev
```
Open the Vite URL (normally http://localhost:5173).

## MVP notes
- Supported input: common video formats readable by OpenCV.
- Output: MP4.
- Modes: ASCII and binary.
- The backend processes one video per request. This is an MVP, not a production job queue.
- Audio is copied from the source with FFmpeg when available. If FFmpeg is missing or audio muxing fails, the video-only MP4 is still returned.
- Uploads are limited to 300 MB by default.
