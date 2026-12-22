import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { Upload, Film, Binary, Type, Download, SlidersHorizontal, Sparkles, LoaderCircle, ArrowUpRight, Image as ImageIcon } from "lucide-react";
import "./style.css";

const API = "http://localhost:8000";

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

  const isImage = file?.type.startsWith("image/");
  const isVideo = file?.type.startsWith("video/");
  const previewUrl = useMemo(() => file ? URL.createObjectURL(file) : "", [file]);
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  function chooseFile(f) {
    if (!f) return;
    if (!f.type.startsWith("image/") && !f.type.startsWith("video/")) {
      setError("Please choose an image or video file."); return;
    }
    setFile(f); setResult(null); setError("");
  }

  async function transform() {
    if (!file) return;
    setBusy(true); setError(""); setResult(null);
    setProgressLabel(isImage ? "RECONSTRUCTING IMAGE..." : "RECONSTRUCTING VIDEO FRAMES...");
    const body = new FormData();
    body.append("file", file);
    body.append("mode", mode);
    body.append("columns", String(columns));
    body.append("threshold", String(threshold));
    body.append("invert", String(invert));
    try {
      const endpoint = isImage ? "image" : "video";
      const response = await fetch(`${API}/api/transform/${endpoint}`, { method: "POST", body });
      if (!response.ok) {
        let message = "Transformation failed.";
        try { const data = await response.json(); message = data.detail || message; } catch {}
        throw new Error(message);
      }
      if (isImage) {
        const blob = await response.blob();
        setResult({ kind: "image", url: URL.createObjectURL(blob) });
      } else {
        setResult({ kind: "video", data: await response.json() });
      }
    } catch (e) {
      setError(`${e.message} Check that the Python API is running on port 8000.`);
    } finally { setBusy(false); setProgressLabel(""); }
  }

  const outputUrl = result?.kind === "image" ? result.url : null;

  return <main className="shell">
    <nav className="nav">
      <a className="brand" href="#"><span className="brand-mark">F/</span> FRAME<span className="slash">//</span>SHIFT</a>
      <span className="nav-note"><span className="live-dot"/> MEDIA RECONSTRUCTION ENGINE <span className="version">V 0.2</span></span>
    </nav>
    <section className="hero">
      <div className="eyebrow"><Sparkles size={13}/> CHARACTER-BASED MEDIA RECONSTRUCTION</div>
      <h1>Pixels become<br/><em>pure characters.</em></h1>
      <p className="intro">Upload an image or video. Rebuild every visible detail using nothing but ASCII glyphs or binary digits.</p>
    </section>
    <section className="workspace">
      <div className="preview-panel">
        <div className="panel-head"><span>01 / SOURCE MEDIA</span><span className="muted">INPUT VIEWPORT</span></div>
        <div className={`dropzone ${drag ? "dragging" : ""}`} onDragOver={e => {e.preventDefault();setDrag(true)}} onDragLeave={() => setDrag(false)} onDrop={e => {e.preventDefault();setDrag(false);chooseFile(e.dataTransfer.files?.[0])}}>
          {file ? (isImage ? <img className="source-video" src={previewUrl} alt="Uploaded source"/> : <video className="source-video" src={previewUrl} controls />) : <div className="empty-state"><div className="upload-icon"><Upload size={25}/></div><h3>Drop an image or video</h3><p>Reconstruct the entire visual using characters.</p><label className="browse">CHOOSE MEDIA<input type="file" accept="image/*,video/*" onChange={e => chooseFile(e.target.files?.[0])}/></label><small>PNG · JPG · WEBP · MP4 · MOV · AVI</small></div>}
        </div>
        {file && <div className="file-row">{isImage ? <ImageIcon size={15}/> : <Film size={15}/>}<span>{file.name}</span><span className="muted">{(file.size/1024/1024).toFixed(1)} MB</span><button className="text-button" onClick={() => {setFile(null);setResult(null)}}>REMOVE</button></div>}
        <div className="panel-head output-head"><span>02 / RECONSTRUCTION</span><span className="muted">CHARACTER OUTPUT</span></div>
        {result?.kind === "image" ? <div className="result-media"><img src={outputUrl} alt="Character reconstructed output"/><a className="download" href={outputUrl} download="frameshift-reconstruction.png"><Download size={16}/> DOWNLOAD PNG</a></div>
          : result?.kind === "video" ? <div className="result-card"><div><span className="success-dot"/> RECONSTRUCTION COMPLETE</div><p>{result.data.frames.toLocaleString()} frames · {result.data.fps} FPS · {result.data.audio_preserved ? "Audio preserved" : "Video only"}</p><a className="download" href={`${API}${result.data.download_url}`}><Download size={16}/> DOWNLOAD MP4 <ArrowUpRight size={14}/></a></div>
          : <div className="export-placeholder"><Type size={20}/><span>The reconstructed character artwork will appear here.</span></div>}
        {error && <div className="error">{error}</div>}
      </div>
      <aside className="controls">
        <div className="panel-head"><span>03 / RECONSTRUCTION SETTINGS</span><SlidersHorizontal size={15}/></div>
        <div className="control-section">
          <label className="section-label">OUTPUT LANGUAGE</label>
          <div className="mode-grid">
            <button className={mode === "ascii" ? "mode active" : "mode"} onClick={() => {setMode("ascii");setResult(null)}}><Type size={20}/><b>ASCII GLYPHS</b><small>FONT SHAPE MATCHING</small></button>
            <button className={mode === "binary" ? "mode active" : "mode"} onClick={() => {setMode("binary");setResult(null)}}><Binary size={20}/><b>BINARY</b><small>0 / 1 PATTERNS</small></button>
          </div>
        </div>
        <div className="control-section">
          <div className="label-line"><label className="section-label">RECONSTRUCTION WIDTH</label><output>{columns} CELLS</output></div>
          <input type="range" min="24" max="180" value={columns} onChange={e => setColumns(+e.target.value)}/>
          <div className="range-labels"><span>FASTER / COARSER</span><span>MORE DETAIL</span></div>
        </div>
        {mode === "binary" && <div className="control-section">
          <div className="label-line"><label className="section-label">BINARY THRESHOLD</label><output>{threshold}</output></div>
          <input type="range" min="0" max="255" value={threshold} onChange={e => setThreshold(+e.target.value)}/>
        </div>}
        <div className="control-section toggle-row"><div><label className="section-label">INVERT LUMINANCE</label><p>Reverse light and dark regions</p></div><button className={`toggle ${invert ? "on" : ""}`} onClick={() => setInvert(!invert)} aria-label="Toggle invert"><span/></button></div>
        <div className="render-info"><span className="info-kicker">RENDER PROFILE</span><div><span>ASCII</span><b>RASTER GLYPH MATCHING</b></div><div><span>BINARY</span><b>SPATIAL 0 / 1 PATTERNS</b></div><div><span>APPEARANCE</span><b>MONOCHROME / WHITE ON BLACK</b></div><div><span>MEDIA</span><b>IMAGE + VIDEO</b></div></div>
        <button className="render-button" disabled={!file || busy} onClick={transform}>{busy ? <><LoaderCircle className="spin" size={17}/> {progressLabel}</> : <><Sparkles size={17}/> RECONSTRUCT MEDIA <ArrowUpRight size={16}/></>}</button>
        <p className="privacy">Source pixels are sampled, then replaced by rendered character glyphs.</p>
      </aside>
    </section>
    <footer><span>FRAME//SHIFT © 2026</span><span>EVERY PIXEL, REBUILT AS TYPE.</span><span>EXPERIMENT / RECONSTRUCT / EXPORT</span></footer>
  </main>;
}
createRoot(document.getElementById("root")).render(<App />);
