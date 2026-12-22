# FRAME//SHIFT

FRAME//SHIFT reconstructs images and video frames as character artwork. It samples the source to understand luminance and local structure, then draws a new monochrome image entirely from actual ASCII glyphs or `0`/`1` glyphs. Source pixels are never composited into the result.

## How reconstruction works

- **ASCII Glyphs** rasterizes a monospace character atlas and selects a glyph for each image region using its average brightness and local shape. The output is white glyphs on black.
- **Binary** samples each region into a spatial grid, applies a locally adjusted threshold, and draws literal white `0` and `1` glyphs on black.
- Both modes preserve the source aspect ratio, support luminance inversion, and export as PNG or MP4. Reconstruction width is adjustable from 24 to 180 character cells in the interface.

## Project architecture

- `frontend/` — React interface bundled by Vite. It handles previews, controls, progress/errors, playback, and downloads.
- `backend/app.py` — FastAPI health, image, video, and download endpoints.
- `backend/engine/` — shared frame validation, ASCII and binary renderers, PNG encoding, and video rendering.
- `backend/outputs/` — completed video exports, retained so their download links remain available.

Video frame processing is synchronous from the caller's perspective; work is moved off the API event loop, but there is no background job queue. The interface remains responsive while the request is processing.

## Requirements

- Python 3.10 or later
- Node.js 20 or later
- FFmpeg and ffprobe on `PATH` for H.264 encoding and source-audio preservation. Without FFmpeg, the renderer returns a video-only MP4 when OpenCV's encoder is available; playback compatibility may be more limited.

Install FFmpeg:

- **Windows:** install an FFmpeg build and add its `bin` directory to `PATH`.
- **macOS:** `brew install ffmpeg`
- **Debian/Ubuntu:** `sudo apt install ffmpeg`

Check that both tools are available:

```text
ffmpeg -version
ffprobe -version
```

## Run locally

Use two terminals from the project root.

### Backend

Windows PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload --port 8000
```

macOS/Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload --port 8000
```

The API is available at `http://localhost:8000`; its interactive schema is at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). The frontend uses `http://localhost:8000` by default. To use another API origin, set `VITE_API_URL` before starting or building Vite. When the frontend is served from a different origin, set the backend's comma-separated `FRAMESHIFT_ALLOWED_ORIGINS` environment variable to include that frontend origin.

Build the production frontend with:

```bash
cd frontend
npm run build
```

## Supported media and controls

- Images: PNG, JPEG, WebP, BMP, and TIFF when supported by the installed Pillow/OpenCV codecs.
- Videos: MP4, MOV, AVI, MKV, and WebM when supported by the installed OpenCV video codecs.
- Maximum upload size: 300 MB.
- Maximum decoded image/frame size: 25 megapixels.
- Controls: ASCII or binary mode, reconstruction width, binary threshold, and inversion.
- Video output: MP4 at the source frame rate when it is readable; invalid frame rates use 24 FPS. Audio is preserved when FFmpeg/ffprobe can read and mux it. The result reports when audio is unavailable or muxing fails.

## Tests

From the `backend/` directory, install the development requirements and run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests cover renderer output, aspect ratio, inversion and invalid inputs, generated video decoding/FPS/frame counts, API health and transformation responses, and safe download errors. Video-encoding tests skip when the local OpenCV build has no MP4 encoder.

## Limitations

- Codec support depends on the local OpenCV build; install FFmpeg for the most reliable video input and browser-compatible H.264 output.
- Video transformations run during the API request. Large or long videos can take time and use substantial CPU/disk; uploads are capped at 300 MB.
- Completed video exports remain in `backend/outputs/` so they can be downloaded. Remove old exports manually to reclaim disk space.
- ASCII and binary output are raster images of characters, not editable text documents.
