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

- **Windows (recommended):** in PowerShell, run `winget install --id Gyan.FFmpeg --exact`. This installs Gyan's full FFmpeg build and adds its `bin` directory to the current user's PATH. Close and reopen PowerShell (and restart the backend) after installation so the new PATH is inherited. If an integrated terminal still cannot find the commands, restart VS Code itself because its terminals inherit PATH from the VS Code process.
- **Windows (manual):** download a full Windows build from [Gyan's FFmpeg builds](https://www.gyan.dev/ffmpeg/builds/). Extract it so both `ffmpeg.exe` and `ffprobe.exe` are in `C:\ffmpeg\bin`, then add that directory to the current user's PATH:

  ```powershell
  $ffmpegBin = 'C:\ffmpeg\bin'
  $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
  if (($userPath -split ';') -notcontains $ffmpegBin) {
      [Environment]::SetEnvironmentVariable('Path', "$userPath;$ffmpegBin", 'User')
  }
  ```

  Restart the terminal and backend (and VS Code itself when using its integrated terminal). To confirm that Windows can resolve both executables:

  ```powershell
  Get-Command ffmpeg, ffprobe
  ffmpeg -version
  ffprobe -version
  ffmpeg -hide_banner -encoders | Select-String 'libx264|aac'
  ```

- **macOS:** `brew install ffmpeg`
- **Debian/Ubuntu:** `sudo apt install ffmpeg`

The backend discovers both executables with `shutil.which`, so the backend process itself must inherit the updated PATH. It encodes H.264 video as `yuv420p` with AAC audio and fast-start MP4 metadata. If FFmpeg is unavailable, the application returns a verified OpenCV video-only fallback when possible and reports that audio was not preserved. If ffprobe is missing or fails, audio muxing may be attempted, but the API does not claim that audio was preserved.

On Windows, `ffmpeg`/`ffprobe` commands use the resolved `.exe` path and are invoked without a shell. Paths containing spaces are supported.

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

The API is available at `http://127.0.0.1:8000` (also reachable as `http://localhost:8000` on most systems); its interactive schema is at `http://127.0.0.1:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). During development, the frontend defaults to `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` to use another backend origin. When the frontend is served from a different origin, set the backend's comma-separated `FRAMESHIFT_ALLOWED_ORIGINS` environment variable to include that frontend origin.

Build the production frontend with:

```bash
cd frontend
npm run build
```

## Deploy to Vercel and Render

The frontend is a static Vite application and the API runs as a Docker web service. Deploying does not create durable video storage: completed MP4 files and download IDs are kept in the backend process/container filesystem. Render's filesystem is ephemeral, so exports can disappear on a restart, redeploy, or instance replacement. The current download model also requires requests to reach the same running backend instance; do not scale it horizontally expecting shared downloads.

### Deploy the backend to Render

1. Push the repository to GitHub and create a **Web Service** in Render connected to `Rudranshhhhh/frame-shift`.
2. Select **Docker** as the runtime. Set **Root Directory** to `backend` and **Dockerfile Path** to `./Dockerfile` (relative to that root).
3. Configure `FRAMESHIFT_ALLOWED_ORIGINS` with the exact deployed frontend origins, comma-separated and without trailing slashes, for example `https://your-frontend.vercel.app`. Add a custom domain or a specific preview origin only if needed; do not use `*`.
4. Render provides `PORT` to web services. The container listens on it and defaults to `8000` for local runs. Do not hardcode a different port in the start command.
5. Optionally set Render's health check path to `/api/health`. Deploy and wait for the service to become healthy. The Docker build installs `ffmpeg`/`ffprobe` and verifies that the H.264 `libx264` and AAC encoders are present.
6. Confirm `https://<your-render-service>.onrender.com/api/health` returns a JSON status of `ok`.

### Deploy the frontend to Vercel

1. Import the same GitHub repository as a Vercel project.
2. Set **Root Directory** to `frontend`.
3. Use the Vite framework preset, build command `npm run build`, and output directory `dist`.
4. Set `VITE_API_BASE_URL` to the full backend origin, such as `https://<your-render-service>.onrender.com` (no trailing slash). Set it for each Vercel environment you intend to use. Vite embeds this value at build time, so redeploy after changing it.
5. Deploy. `frontend/vercel.json` sends SPA navigation paths to the Vite entry page.

### Connect and verify both services

1. Set Render's `FRAMESHIFT_ALLOWED_ORIGINS` to the exact Vercel production origin (and any explicitly needed custom/preview origins), save, and redeploy/restart the backend. The local development origins are allowed by default only when this variable is unset.
2. Set Vercel's `VITE_API_BASE_URL` to the Render service origin and redeploy the frontend.
3. Open the Vercel URL, transform an image, then upload and transform a video. Play and download the resulting MP4. Check the browser network panel for requests to the Render origin, and verify the backend health endpoint directly.

The root `.env.example` contains placeholder examples only. Vercel variables belong in the Vercel project settings; Render variables belong in the Render service settings. For local Vite development, the API variable is optional and defaults to `http://127.0.0.1:8000`; if set locally, provide it to Vite in `frontend/.env.local`. Never put production secrets or credentials in the repository.

### Local Docker check

From the repository root, build and run the backend container:

```powershell
docker build -t frame-shift-backend .\backend
docker run --rm -p 8000:8000 -e PORT=8000 frame-shift-backend
```

In another terminal, open `http://127.0.0.1:8000/api/health`. FFmpeg and ffprobe versions plus H.264/AAC encoder availability are checked during image build.

## Supported media and controls

- Images: PNG, JPEG, WebP, BMP, and TIFF when supported by the installed Pillow/OpenCV codecs.
- Videos: MP4, MOV, AVI, MKV, and WebM when supported by the installed OpenCV video codecs.
- Maximum upload size: 300 MB.
- Maximum decoded image/frame size: 25 megapixels.
- Controls: ASCII or binary mode, reconstruction width, binary threshold, and inversion.
- Video output: MP4 at the source frame rate when it is readable; invalid frame rates use 24 FPS. Audio is preserved when FFmpeg/ffprobe can read and mux it. The result reports when audio is unavailable or muxing fails.

## API endpoints

The backend runs at `http://localhost:8000` by default. Transformation endpoints accept multipart form data with a `file` plus:

- `mode`: `ascii` or `binary` (default `ascii`).
- `columns`: reconstruction width from 24 to 180 (default `100`).
- `threshold`: binary threshold from 0 to 255 (default `127`).
- `invert`: `true` or `false` (default `false`).

| Method | Endpoint | Response |
| --- | --- | --- |
| `GET` | `/api/health` | Service status and supported modes. |
| `POST` | `/api/transform/image` | Reconstructed PNG (`image/png`). |
| `POST` | `/api/transform/video` | JSON with job ID, frame/FPS information, audio status, and download URL. |
| `GET` | `/api/download/{job_id}` | Completed MP4 (`video/mp4`); unknown IDs return 404. |

## Tests

From the `backend/` directory, install the development requirements and run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests cover renderer output, aspect ratio, inversion and invalid inputs, generated video decoding/FPS/frame counts, API health and transformation responses, and safe download errors. They also verify missing-FFmpeg and missing-ffprobe behavior, failed-encode cleanup, and (when both tools are installed) AAC audio preservation and H.264/`yuv420p` output using ffprobe. The audio integration test skips when FFmpeg or ffprobe is unavailable; video-only tests skip when the OpenCV build has no MP4 encoder.

## Local media verification (Windows PowerShell)

Start the backend and frontend using the commands above. Set `$Image` to an image file and post it:

```powershell
$Image = 'C:\path\to\image.png'
curl.exe --fail --silent --show-error -X POST 'http://localhost:8000/api/transform/image' `
  -F "file=@$Image" -F 'mode=ascii' -F 'columns=80' -F 'threshold=127' -F 'invert=false' `
  -o "$env:TEMP\frameshift-image.png"
```

For a reproducible video with a generated audio track, create the input, confirm it has audio, transform it, download the result, and inspect its streams:

```powershell
$Video = "$env:TEMP\frameshift-audio-input.mp4"
ffmpeg -hide_banner -loglevel error -y `
  -f lavfi -i 'testsrc2=size=128x72:rate=12:duration=2' `
  -f lavfi -i 'sine=frequency=440:sample_rate=44100:duration=2' `
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest $Video
ffprobe -v error -select_streams a:0 -show_entries stream=codec_name `
  -of default=noprint_wrappers=1:nokey=1 $Video

curl.exe --fail --silent --show-error -X POST 'http://localhost:8000/api/transform/video' `
  -F "file=@$Video" -F 'mode=ascii' -F 'columns=48' -F 'threshold=127' -F 'invert=false' `
  -o "$env:TEMP\frameshift-job.json"
$Job = Get-Content "$env:TEMP\frameshift-job.json" -Raw | ConvertFrom-Json
$Job | Format-List frames, fps, audio_preserved, audio_status
curl.exe --fail --silent --show-error "http://localhost:8000$($Job.download_url)" `
  -o "$env:TEMP\frameshift-output.mp4"
ffprobe -v error -show_entries stream=codec_type,codec_name,pix_fmt `
  -of default=noprint_wrappers=1 "$env:TEMP\frameshift-output.mp4"
```

Expected output streams are H.264 video (`yuv420p`) and AAC audio, with `audio_preserved: true` when probing and muxing both succeed. Open `"$env:TEMP\frameshift-output.mp4"` in a browser to verify playback on that machine.

## Limitations

- Codec support depends on the local OpenCV build; install FFmpeg for the most reliable video input and browser-compatible H.264 output.
- Video transformations run during the API request. Large or long videos can take time and use substantial CPU/disk; uploads are capped at 300 MB.
- Completed video exports remain in `backend/outputs/` locally until removed or the process/container is replaced. Render's filesystem is ephemeral; exports are not guaranteed to survive restarts or redeploys. The in-memory/local filesystem download design is intended for a single backend instance, not horizontally scaled services.
- ASCII and binary output are raster images of characters, not editable text documents.

## Troubleshooting

- **`ffmpeg` or `ffprobe` is not recognized on Windows:** confirm both executables are in the configured `bin` folder, reopen PowerShell, and restart VS Code if using its integrated terminal. Restart the backend after PATH changes; an already-running process does not inherit later environment updates.
- **Video reports `ffmpeg_unavailable` or `ffprobe_unavailable`:** run `Get-Command ffmpeg, ffprobe` in the same environment used to launch the backend. A video-only fallback does not indicate that source audio was preserved.
- **Video upload fails to decode:** input format support depends on the local OpenCV codec build. Install FFmpeg and use a standard MP4/H.264 source if an AVI, MOV, MKV, or WebM file cannot be read.
- **Frontend cannot reach the API:** verify `http://localhost:8000/api/health`, then ensure the backend CORS allow-list contains the frontend origin. For a different frontend host, configure `FRAMESHIFT_ALLOWED_ORIGINS` before starting the API.
- **Python module is missing:** activate the backend virtual environment and run `python -m pip install -r requirements.txt`.
- **Frontend dependencies are missing or inconsistent:** from `frontend/`, run `npm ci` to install the versions recorded in `package-lock.json`.
- **Glyph appearance differs between computers:** the renderer uses an installed monospace font (Consolas, DejaVu Sans Mono, Menlo, Courier New, or Lucida Console) and rasterizes its masks. Output remains glyph-only, but rasterized glyph shapes vary slightly by font.
