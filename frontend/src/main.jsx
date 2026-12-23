import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  Binary,
  Download,
  Film,
  Image as ImageIcon,
  LoaderCircle,
  SlidersHorizontal,
  Sparkles,
  Type,
  Upload,
  X,
} from "lucide-react";
import "./style.css";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL
  || (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")
).replace(/\/$/, "");
const MAX_UPLOAD_BYTES = 300 * 1024 * 1024;
const IMAGE_EXTENSIONS = new Set(["png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff"]);
const VIDEO_EXTENSIONS = new Set(["mp4", "mov", "avi", "mkv", "webm"]);
const ACCEPTED_FORMATS = ".png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.mp4,.mov,.avi,.mkv,.webm";
const AUDIO_STATUS_MESSAGES = {
  preserved: "Original audio preserved.",
  source_has_no_audio: "This source has no audio track.",
  mux_failed_video_only: "Audio could not be preserved; the video-only export is available.",
  ffmpeg_unavailable: "FFmpeg is unavailable; the export is video-only.",
  ffprobe_unavailable: "ffprobe is missing from PATH. Add FFmpeg's bin folder to PATH and restart the backend to verify audio.",
  ffprobe_failed: "ffprobe could not inspect this source. Check the video and FFmpeg installation; audio preservation is unverified.",
  audio_mux_unverified: "Audio could not be verified; check that FFmpeg and ffprobe are installed.",
};

function mediaKind(file) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  if (IMAGE_EXTENSIONS.has(extension)) return "image";
  if (VIDEO_EXTENSIONS.has(extension)) return "video";
  return "";
}

function App() {
  const [file, setFile] = useState(null);
  const [mode, setMode] = useState("ascii");
  const [columns, setColumns] = useState(100);
  const [threshold, setThreshold] = useState(127);
  const [invert, setInvert] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const [progressLabel, setProgressLabel] = useState("");
  const [videoPlaybackError, setVideoPlaybackError] = useState(false);
  const fileInput = useRef(null);

  const kind = file ? mediaKind(file) : "";
  const previewUrl = useMemo(() => (file ? URL.createObjectURL(file) : ""), [file]);
  const videoOutputUrl = result?.kind === "video"
    ? new URL(result.data.download_url, `${API_BASE_URL || window.location.origin}/`).toString()
    : "";

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  useEffect(() => () => {
    if (result?.kind === "image") URL.revokeObjectURL(result.url);
  }, [result]);

  function chooseFile(nextFile) {
    if (!nextFile || busy) return;
    const nextKind = mediaKind(nextFile);
    if (!nextKind) {
      setError("Choose a supported image or video format.");
      return;
    }
    if (nextFile.size === 0) {
      setError("That file is empty. Choose another file.");
      return;
    }
    if (nextFile.size > MAX_UPLOAD_BYTES) {
      setError("Files must be 300 MB or smaller.");
      return;
    }
    setFile(nextFile);
    setResult(null);
    setError("");
    setVideoPlaybackError(false);
  }

  function clearFile() {
    if (busy) return;
    setFile(null);
    setResult(null);
    setError("");
    setVideoPlaybackError(false);
    if (fileInput.current) fileInput.current.value = "";
  }

  function uploadAnother() {
    if (busy || !fileInput.current) return;
    fileInput.current.value = "";
    fileInput.current.click();
  }

  function updateSetting(setter, value) {
    setter(value);
    setResult(null);
    setError("");
  }

  async function transform() {
    if (!file || busy) return;
    setBusy(true);
    setError("");
    setResult(null);
    setVideoPlaybackError(false);
    setProgressLabel(kind === "image" ? "RECONSTRUCTING IMAGE..." : "RECONSTRUCTING VIDEO FRAMES...");

    const body = new FormData();
    body.append("file", file);
    body.append("mode", mode);
    body.append("columns", String(columns));
    body.append("threshold", String(threshold));
    body.append("invert", String(invert));

    try {
      const response = await fetch(`${API_BASE_URL}/api/transform/${kind}`, { method: "POST", body });
      if (!response.ok) {
        let message = `Transformation failed (${response.status}).`;
        try {
          const data = await response.json();
          if (typeof data.detail === "string") message = data.detail;
        } catch {
          // Keep the useful status message when the server does not return JSON.
        }
        throw new Error(message);
      }

      if (kind === "image") {
        const blob = await response.blob();
        if (!blob.type.startsWith("image/")) throw new Error("The server returned an invalid image.");
        setResult({ kind: "image", url: URL.createObjectURL(blob) });
      } else {
        const data = await response.json();
        if (!data.download_url || !Number.isFinite(data.frames) || !Number.isFinite(data.fps)) {
          throw new Error("The server returned incomplete video information.");
        }
        setResult({ kind: "video", data });
      }
    } catch (requestError) {
      setError(requestError instanceof TypeError
        ? `Could not connect to the FRAME//SHIFT API at ${API_BASE_URL || window.location.origin}. Start the backend and try again.`
        : requestError.message || "Transformation failed. Please try again.");
    } finally {
      setBusy(false);
      setProgressLabel("");
    }
  }

  function handleDrop(event) {
    event.preventDefault();
    setDrag(false);
    chooseFile(event.dataTransfer.files?.[0]);
  }

  return (
    <main className="shell" id="top">
      <nav className="nav" aria-label="Main navigation">
        <a className="brand" href="#top">
          <span className="brand-mark">F/</span>
          FRAME<span className="slash">//</span>SHIFT
        </a>
        <span className="nav-note"><span className="live-dot" /> MEDIA RECONSTRUCTION ENGINE <span className="version">V 0.3</span></span>
      </nav>

      <section className="hero">
        <div className="eyebrow"><Sparkles size={13} /> CHARACTER-BASED MEDIA RECONSTRUCTION</div>
        <h1>Pixels become<br /><em>pure characters.</em></h1>
        <p className="intro">
          Rebuild images and video frames using nothing but actual ASCII glyphs or binary digits.
          Source pixels shape the characters; they never appear in the final artwork.
        </p>
      </section>

      <section className="workspace" aria-label="Media reconstruction studio">
        <div className="preview-panel">
          <div className="panel-head"><span>01 / SOURCE MEDIA</span><span className="muted">INPUT VIEWPORT</span></div>
          <div
            className={`dropzone ${drag ? "dragging" : ""} ${busy ? "is-busy" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              if (!busy) setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={handleDrop}
            aria-label="Drop an image or video file here"
          >
            {file ? (
              kind === "image"
                ? <img className="source-media" src={previewUrl} alt={`Source image: ${file.name}`} />
                : <video className="source-media" src={previewUrl} controls aria-label={`Source video: ${file.name}`} />
            ) : (
              <div className="empty-state">
                <div className="upload-icon"><Upload size={25} /></div>
                <h3>Drop an image or video</h3>
                <p>Reconstruct the entire visual using characters.</p>
                <button className="browse" type="button" onClick={() => fileInput.current?.click()} disabled={busy}>
                  CHOOSE MEDIA
                </button>
                <small>PNG · JPG · WEBP · BMP · MP4 · MOV · AVI · MKV · WEBM</small>
                <small>Maximum file size: 300 MB</small>
              </div>
            )}
          </div>
          <input
            ref={fileInput}
            className="file-input"
            type="file"
            accept={ACCEPTED_FORMATS}
            onChange={(event) => {
              chooseFile(event.target.files?.[0]);
              event.target.value = "";
            }}
            aria-label="Choose an image or video"
          />

          {file && (
            <div className="file-row">
              {kind === "image" ? <ImageIcon size={15} /> : <Film size={15} />}
              <span className="file-name" title={file.name}>{file.name}</span>
              <span className="muted">{(file.size / 1024 / 1024).toFixed(1)} MB</span>
              <button className="text-button" type="button" onClick={() => fileInput.current?.click()} disabled={busy}>REPLACE</button>
              <button className="icon-button" type="button" onClick={clearFile} disabled={busy} aria-label="Remove uploaded file"><X size={15} /></button>
            </div>
          )}

          <div className="panel-head output-head"><span>02 / RECONSTRUCTION</span><span className="muted">CHARACTER OUTPUT</span></div>
          {result?.kind === "image" ? (
            <div className="result-media">
              <img src={result.url} alt={`${mode === "ascii" ? "ASCII glyph" : "Binary digit"} reconstruction`} />
              <div className="result-meta">{mode.toUpperCase()} · {columns} COLUMNS · MONOCHROME PNG</div>
              <a className="download" href={result.url} download="frameshift-reconstruction.png">
                <Download size={16} /> DOWNLOAD PNG
              </a>
            </div>
          ) : result?.kind === "video" ? (
            <div className="result-media">
              <video
                className="result-video"
                src={videoOutputUrl}
                controls
                playsInline
                preload="metadata"
                aria-label="Reconstructed video"
                onError={() => setVideoPlaybackError(true)}
              />
              {videoPlaybackError && (
                <p className="playback-error" role="alert">
                  This browser could not play the export. Try downloading it; installing FFmpeg on the backend enables browser-friendly H.264 encoding.
                </p>
              )}
              <div className="result-meta">
                {result.data.frames.toLocaleString()} FRAMES · {result.data.fps} FPS · {mode.toUpperCase()} · {columns} COLUMNS
              </div>
              <p className="audio-status" role="status">
                {AUDIO_STATUS_MESSAGES[result.data.audio_status] || AUDIO_STATUS_MESSAGES.audio_mux_unverified}
              </p>
              <a className="download" href={videoOutputUrl} download="frameshift-reconstruction.mp4">
                <Download size={16} /> DOWNLOAD MP4 <ArrowUpRight size={14} />
              </a>
            </div>
          ) : (
            <div className="export-placeholder">
              <Type size={20} />
              <span>{busy ? progressLabel : "The reconstructed character artwork will appear here."}</span>
            </div>
          )}
          {result && (
            <button className="upload-another" type="button" onClick={uploadAnother} disabled={busy}>
              <Upload size={15} /> UPLOAD ANOTHER MEDIA
            </button>
          )}
          {error && <div className="error" role="alert">{error}</div>}
        </div>

        <aside className="controls" aria-label="Reconstruction settings">
          <div className="panel-head"><span>03 / RECONSTRUCTION SETTINGS</span><SlidersHorizontal size={15} /></div>
          <div className="control-section">
            <label className="section-label">OUTPUT LANGUAGE</label>
            <div className="mode-grid">
              <button
                className={mode === "ascii" ? "mode active" : "mode"}
                type="button"
                onClick={() => updateSetting(setMode, "ascii")}
                disabled={busy}
                aria-pressed={mode === "ascii"}
              >
                <Type size={20} /><b>ASCII GLYPHS</b><small>FONT SHAPE MATCHING</small>
              </button>
              <button
                className={mode === "binary" ? "mode active" : "mode"}
                type="button"
                onClick={() => updateSetting(setMode, "binary")}
                disabled={busy}
                aria-pressed={mode === "binary"}
              >
                <Binary size={20} /><b>BINARY</b><small>0 / 1 PATTERNS</small>
              </button>
            </div>
          </div>

          <div className="control-section">
            <div className="label-line"><label className="section-label" htmlFor="columns">RECONSTRUCTION WIDTH</label><output htmlFor="columns">{columns} CELLS</output></div>
            <input id="columns" type="range" min="24" max="180" value={columns} onChange={(event) => updateSetting(setColumns, Number(event.target.value))} disabled={busy} />
            <div className="range-labels"><span>FASTER / COARSER</span><span>MORE DETAIL</span></div>
          </div>

          {mode === "binary" && (
            <div className="control-section">
              <div className="label-line"><label className="section-label" htmlFor="threshold">BINARY THRESHOLD</label><output htmlFor="threshold">{threshold}</output></div>
              <input id="threshold" type="range" min="0" max="255" value={threshold} onChange={(event) => updateSetting(setThreshold, Number(event.target.value))} disabled={busy} />
              <div className="range-labels"><span>MORE 1s</span><span>MORE 0s</span></div>
            </div>
          )}

          <div className="control-section toggle-row">
            <div><label className="section-label" htmlFor="invert">INVERT LUMINANCE</label><p>Reverse light and dark regions</p></div>
            <button
              id="invert"
              className={`toggle ${invert ? "on" : ""}`}
              type="button"
              onClick={() => updateSetting(setInvert, !invert)}
              disabled={busy}
              aria-label="Invert luminance"
              aria-pressed={invert}
            ><span /></button>
          </div>

          <div className="render-info">
            <span className="info-kicker">RENDER PROFILE</span>
            <div><span>MODE</span><b>{mode === "ascii" ? "RASTER GLYPH MATCHING" : "SPATIAL 0 / 1 PATTERNS"}</b></div>
            <div><span>WIDTH</span><b>{columns} CHARACTER CELLS</b></div>
            <div><span>APPEARANCE</span><b>WHITE CHARACTERS / BLACK</b></div>
            <div><span>MEDIA</span><b>IMAGE + VIDEO</b></div>
          </div>

          <button className="render-button" type="button" disabled={!file || busy} onClick={transform}>
            {busy
              ? <><LoaderCircle className="spin" size={17} /> {progressLabel}</>
              : <><Sparkles size={17} /> RECONSTRUCT MEDIA <ArrowUpRight size={16} /></>}
          </button>
          <p className="privacy">Processing runs through your configured FRAME//SHIFT API.</p>
        </aside>
      </section>

      <footer><span>FRAME//SHIFT © 2026</span><span>EVERY PIXEL, REBUILT AS TYPE.</span><span>EXPERIMENT / RECONSTRUCT / EXPORT</span></footer>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
