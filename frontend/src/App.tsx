import { useEffect, useRef, useState } from "react";
import { eraseSweep } from "./lib/erase";
import { colorizeLayers, downloadPng, downloadBlob } from "./lib/api";
import type { ColorizeResult } from "./lib/api";
import type { PointerEvent as ReactPointerEvent } from "react";
import {
  Pencil,
  Paintbrush,
  Upload,
  CircleHelp,
  MoreVertical,
  Eye,
  FileJson,
  Image as ImageIcon,
  Eraser,
  Undo2,
  Redo2,
  Trash2,
  Sparkles,
  RotateCcw,
  Download,
  Palette,
  LoaderCircle,
} from "lucide-react";
type Point = { x: number; y: number; t: number };
type Stroke = {
  points: Point[];
  width: number;
  image?: HTMLImageElement;
  erase?: boolean;
  tool: "draw" | "label" | "arrow";
};
type Layer = "sketch" | "labels";
type History = Record<Layer, Stroke[][]>;
const emptyHistory = (): History => ({ sketch: [], labels: [] });
type Drawing = {
  sketch: Stroke[];
  labels: Stroke[];
};
type CanvasSize = { width: number; height: number };
const empty = (): Drawing => ({ sketch: [], labels: [] });
function paint(
  canvas: HTMLCanvasElement,
  drawing: Drawing,
  layer: Layer,
  draft?: Stroke,
) {
  const { width: WIDTH, height: HEIGHT } = canvas;
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, WIDTH, HEIGHT);
  const stroke = (s: Stroke, color: string) => {
    if (s.image) {
      const scale = Math.min(WIDTH / s.image.width, HEIGHT / s.image.height);
      const w = s.image.width * scale,
        h = s.image.height * scale;
      ctx.drawImage(s.image, (WIDTH - w) / 2, (HEIGHT - h) / 2, w, h);
      return;
    }
    ctx.globalCompositeOperation = s.erase ? "destination-out" : "source-over";
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = s.width;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    s.points.forEach((p, i) =>
      i
        ? ctx.lineTo(p.x * (WIDTH - 1), p.y * (HEIGHT - 1))
        : ctx.moveTo(p.x * (WIDTH - 1), p.y * (HEIGHT - 1)),
    );
    ctx.stroke();
    if (
      s.points.length &&
      s.points.every((p) => p.x === s.points[0].x && p.y === s.points[0].y)
    ) {
      const p = s.points[0];
      ctx.beginPath();
      ctx.arc(
        p.x * (WIDTH - 1),
        p.y * (HEIGHT - 1),
        s.width / 2,
        0,
        Math.PI * 2,
      );
      ctx.fill();
    }
    ctx.globalCompositeOperation = "source-over";
  };
  const ink = "#25251e";
  drawing[layer].forEach((s) => stroke(s, ink));
  if (draft) stroke(draft, ink);
}

function exportLayer(
  drawing: Drawing,
  layer: Layer,
  size: CanvasSize,
): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = size.width;
  canvas.height = size.height;
  paint(canvas, drawing, layer);
  const context = canvas.getContext("2d")!;
  context.globalCompositeOperation = "destination-over";
  context.fillStyle = "white";
  context.fillRect(0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Unable to export the drawing."));
    }, "image/png");
  });
}

export default function App() {
  const [drawing, setDrawing] = useState<Drawing>(empty);
  const [past, setPast] = useState<History>(emptyHistory),
    [future, setFuture] = useState<History>(emptyHistory);
  const [mode, setMode] = useState<Layer>("sketch");
  const [erasing, setErasing] = useState(false);
  const [width, setWidth] = useState(4);
  const [result, setResult] = useState<ColorizeResult | null>(null);
  const [debugView, setDebugView] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const resultMenu = useRef<HTMLDetailsElement>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const canvas = useRef<HTMLCanvasElement>(null);
  const sketchCanvas = useRef<HTMLCanvasElement>(null);
  const canvasPanel = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<CanvasSize>({ width: 1200, height: 700 });
  useEffect(() => {
    const panel = canvasPanel.current;
    if (!panel) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      const scale = Math.min(1, 4096 / Math.max(width, height));
      const next = {
        width: Math.max(1, Math.round(width * scale)),
        height: Math.max(1, Math.round(height * scale)),
      };
      setSize((previous) =>
        previous.width === next.width && previous.height === next.height
          ? previous
          : next,
      );
    });
    observer.observe(panel);
    return () => observer.disconnect();
  }, [result]);
  const eraseGesture = useRef<{
    before: Drawing;
    current: Drawing;
    layer: Layer;
    last: Point;
  } | null>(null);
  const draft = useRef<Stroke | null>(null),
    pointer = useRef<number | null>(null);
  const render = (pending?: Stroke) => {
    if (sketchCanvas.current)
      paint(
        sketchCanvas.current,
        drawing,
        "sketch",
        pending?.tool === "draw" ? pending : undefined,
      );
    if (canvas.current)
      paint(
        canvas.current,
        drawing,
        "labels",
        pending && pending.tool !== "draw" ? pending : undefined,
      );
  };
  useEffect(() => {
    render();
  }, [drawing, result, mode, size]);
  const commit = (next: Drawing) => {
    for (const layer of ["sketch", "labels"] as const) {
      if (next[layer] !== drawing[layer]) {
        setPast((p) => ({
          ...p,
          [layer]: [...p[layer].slice(-79), drawing[layer]],
        }));
        setFuture((f) => ({ ...f, [layer]: [] }));
      }
    }
    setDrawing(next);
    setWarnings([]);
    setError("");
  };
  const point = (e: ReactPointerEvent<HTMLCanvasElement>): Point => {
    const r = e.currentTarget.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)),
      y: Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)),
      t: e.timeStamp,
    };
  };
  const down = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (
      busy ||
      pointer.current !== null ||
      (e.pointerType === "mouse" && e.button !== 0)
    )
      return;
    const p = point(e);
    if (
      erasing &&
      !(mode === "sketch" && drawing.sketch.some((s) => s.image))
    ) {
      e.currentTarget.setPointerCapture(e.pointerId);
      pointer.current = e.pointerId;
      const next = {
        ...drawing,
        [mode]: eraseSweep(
          drawing[mode],
          p,
          p,
          Math.max(14, width * 2),
          size.width,
          size.height,
        ),
      };
      eraseGesture.current = {
        before: drawing,
        current: next,
        layer: mode,
        last: p,
      };
      setDrawing(next);
      return;
    }
    e.currentTarget.setPointerCapture(e.pointerId);
    pointer.current = e.pointerId;
    draft.current = {
      points: [p],
      width: erasing ? Math.max(28, width * 4) : width,
      erase: erasing,
      tool: mode === "sketch" ? "draw" : "label",
    };
    render(draft.current);
  };
  const move = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (eraseGesture.current && pointer.current === e.pointerId) {
      const gesture = eraseGesture.current,
        p = point(e);
      gesture.current = {
        ...gesture.current,
        [gesture.layer]: eraseSweep(
          gesture.current[gesture.layer],
          gesture.last,
          p,
          Math.max(14, width * 2),
          size.width,
          size.height,
        ),
      };
      gesture.last = p;
      setDrawing(gesture.current);
      return;
    }
    if (!draft.current || pointer.current !== e.pointerId) return;
    draft.current.points.push(point(e));
    render(draft.current);
  };
  const up = (e: ReactPointerEvent<HTMLCanvasElement>) => {
    if (pointer.current !== e.pointerId) return;
    if (eraseGesture.current) {
      move(e);
      const { before, current, layer } = eraseGesture.current;
      if (current[layer] !== before[layer]) {
        setPast((p) => ({
          ...p,
          [layer]: [...p[layer].slice(-79), before[layer]],
        }));
        setFuture((f) => ({ ...f, [layer]: [] }));
      }
      eraseGesture.current = null;
      pointer.current = null;
      setError("");
      return;
    }
    if (!draft.current) return;
    const s = draft.current;
    s.points.push(point(e));
    draft.current = null;
    pointer.current = null;
    const layer = s.tool === "draw" ? "sketch" : "labels";
    const strokes = [...drawing[layer], s];
    commit({
      ...drawing,
      [layer]: strokes,
    });
  };
  const undo = () => {
    if (!past[mode].length) return;
    setFuture((f) => ({ ...f, [mode]: [drawing[mode], ...f[mode]] }));
    setDrawing({
      ...drawing,
      [mode]: past[mode][past[mode].length - 1],
    });
    setPast((p) => ({ ...p, [mode]: p[mode].slice(0, -1) }));
  };
  const redo = () => {
    if (!future[mode].length) return;
    setPast((p) => ({ ...p, [mode]: [...p[mode], drawing[mode]] }));
    setDrawing({ ...drawing, [mode]: future[mode][0] });
    setFuture((f) => ({ ...f, [mode]: f[mode].slice(1) }));
  };
  const clear = () => {
    commit(empty());
    setDebugView(false);
    setMode("sketch");
    setErasing(false);
  };
  const reset = () => {
    setDrawing(empty());
    setWarnings([]);
    setDebugView(false);
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const refine = () => {
    if (!result) return;
    setDebugView(false);
    setWarnings([]);
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const colorize = async () => {
    if (busy || pointer.current !== null) return;
    if (!drawing.sketch.length) {
      setError("Draw or import a sketch first.");
      return;
    }
    setBusy(true);
    setError("");
    setWarnings([]);
    try {
      const [drawingImage, annotations] = await Promise.all([
        exportLayer(drawing, "sketch", size),
        exportLayer(drawing, "labels", size),
      ]);
      const data = await colorizeLayers(drawingImage, annotations);
      setWarnings(data.warnings);
      if (data.associations.some((item) => item.status === "matched")) {
        setResult(data);
        setDebugView(false);
      } else {
        setError("No colors applied. Review your color notes and try again.");
      }
    } catch (error) {
      setError(
        error instanceof TypeError
          ? "Unable to connect. Please try again."
          : error instanceof Error
            ? error.message
            : "Unable to process the drawing.",
      );
    } finally {
      setBusy(false);
    }
  };
  const importImage = async (file?: File) => {
    if (!file) return;
    if (
      !["image/png", "image/jpeg", "image/webp"].includes(file.type) ||
      file.size > 8 * 1024 * 1024
    ) {
      setError("Choose a PNG, JPEG, or WebP image under 8 MB.");
      return;
    }
    const url = URL.createObjectURL(file);
    setBusy(true);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      commit({
        ...drawing,
        sketch: [{ points: [], width: 0, tool: "draw", image }],
      });
      setErasing(false);
    } catch {
      setError("Unable to open this image. Please choose another file.");
    } finally {
      URL.revokeObjectURL(url);
      setBusy(false);
    }
  };
  const menuAction = (action: () => void) => {
    action();
    if (resultMenu.current) resultMenu.current.open = false;
  };
  const exportDetails = () => {
    if (!result) return;
    const { colored_image, debug_image, ...metadata } = result;
    downloadBlob(
      new Blob([JSON.stringify(metadata, null, 2)], {
        type: "application/json",
      }),
      "colorscribe-detection.json",
    );
  };
  return (
    <div className="app">
      <header>
        <a className="brand" href="/" onClick={(e) => e.preventDefault()}>
          <span className="brand-icon">
            <Palette />
          </span>
          <span>ColorScribe</span>
        </a>
        <span className="header-tagline">Color your sketches with words!</span>
        <a
          className="help-link icon-button"
          aria-label="Help and documentation"
          title="Help and documentation"
          href="https://github.com/Avishka-Shamendra/ColorScribe#readme"
          target="_blank"
          rel="noreferrer"
        >
          <CircleHelp />
        </a>
      </header>
      {busy && (
        <div className="modal-backdrop">
          <section
            className="loading-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="loading-title"
          >
            <LoaderCircle className="loading-spinner" size={32} />
            <h2 id="loading-title">Preparing your drawing</h2>
            <p>Please wait a moment.</p>
          </section>
        </div>
      )}
      <main inert={busy}>
        <h1 className="sr-only">
          {result ? "Your drawing in color" : "Draw and color your sketch"}
        </h1>
        <input
          ref={fileInput}
          className="sr-only"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          tabIndex={-1}
          aria-label="Import a drawing"
          onChange={(e) => {
            void importImage(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        {result ? (
          <div className="toolbar result-toolbar">
            <button onClick={refine}>
              <Pencil />
              Refine
            </button>
            <button onClick={reset}>
              <RotateCcw />
              Try again
            </button>
            <div className="result-options">
              <button
                className="primary"
                onClick={() => downloadPng(result.colored_image)}
              >
                <Download />
                Download
              </button>
              <details
                className="result-menu"
                ref={resultMenu}
                onKeyDown={(e) => {
                  if (e.key === "Escape") e.currentTarget.open = false;
                }}
              >
                <summary
                  aria-label="More result options"
                  title="More result options"
                >
                  <MoreVertical />
                </summary>
                <div className="menu-items">
                  <button
                    disabled={!result.debug_image}
                    onClick={() => menuAction(() => setDebugView(!debugView))}
                  >
                    <Eye />
                    {debugView ? "View colored drawing" : "View debug image"}
                  </button>
                  <button
                    disabled={!result.debug_image}
                    onClick={() =>
                      menuAction(() =>
                        downloadPng(
                          result.debug_image!,
                          "colorscribe-debug.png",
                        ),
                      )
                    }
                  >
                    <ImageIcon />
                    Download debug image
                  </button>
                  <button onClick={() => menuAction(exportDetails)}>
                    <FileJson />
                    Export detection JSON
                  </button>
                </div>
              </details>
            </div>
          </div>
        ) : (
          <div className="toolbar">
            <div className="segmented modes" aria-label="Drawing mode">
              <button
                aria-pressed={mode === "sketch"}
                className={mode === "sketch" ? "selected" : ""}
                onClick={() => {
                  setMode("sketch");
                  setErasing(false);
                }}
              >
                <Pencil />
                Draw
              </button>
              <button
                aria-pressed={mode === "labels"}
                className={mode === "labels" ? "selected" : ""}
                onClick={() => {
                  setMode("labels");
                  setErasing(false);
                }}
              >
                <Paintbrush />
                Color
              </button>
            </div>
            <span className="divider" />
            <div className="segmented" aria-label="Pen tools">
              <button
                className={`icon-button ${!erasing ? "selected" : ""}`}
                title="Pen"
                aria-label="Pen"
                aria-pressed={!erasing}
                onClick={() => setErasing(false)}
              >
                <Pencil />
              </button>
              <button
                className={`icon-button ${erasing ? "selected" : ""}`}
                title="Erase"
                aria-label="Erase"
                aria-pressed={erasing}
                onClick={() => setErasing(true)}
              >
                <Eraser />
              </button>
            </div>
            <select
              className="stroke-size"
              aria-label="Stroke size"
              value={width}
              onChange={(e) => setWidth(+e.target.value)}
            >
              {[1, 2, 4, 6, 8, 12, 16].map((size) => (
                <option key={size} value={size}>
                  {size}px
                </option>
              ))}
            </select>
            <span className="divider" />
            <div className="history-tools">
              <button
                className="icon-button"
                title="Undo"
                aria-label="Undo"
                disabled={!past[mode].length}
                onClick={undo}
              >
                <Undo2 />
              </button>
              <button
                className="icon-button"
                title="Redo"
                aria-label="Redo"
                disabled={!future[mode].length}
                onClick={redo}
              >
                <Redo2 />
              </button>
              <button
                className="icon-button"
                title="Clear drawing and color notes"
                aria-label="Clear all"
                disabled={!drawing.sketch.length && !drawing.labels.length}
                onClick={clear}
              >
                <Trash2 />
              </button>
            </div>
            <div className="toolbar-action">
              {mode === "sketch" ? (
                <button
                  className="primary"
                  onClick={() => fileInput.current?.click()}
                >
                  <Upload />
                  Import
                </button>
              ) : (
                <button className="primary" onClick={colorize}>
                  <Sparkles />
                  Colorize
                </button>
              )}
            </div>
          </div>
        )}
        {!result && (
          <p
            className={`color-hint ${mode === "labels" ? "" : "hidden-hint"}`}
            aria-hidden={mode !== "labels"}
          >
            Write a color name beside each region, then draw an arrow pointing
            inside it.
          </p>
        )}
        {result ? (
          <div className="colored-artwork">
            <img
              src={`data:image/png;base64,${debugView ? result.debug_image : result.colored_image}`}
              alt={
                debugView ? "Drawing with detection details" : "Colored drawing"
              }
            />
          </div>
        ) : (
          <div className="canvas-card">
            <div className="canvas-wrap" ref={canvasPanel}>
              <canvas
                ref={sketchCanvas}
                width={size.width}
                height={size.height}
                className="sketch-layer"
                aria-hidden="true"
              />
              <canvas
                ref={canvas}
                width={size.width}
                height={size.height}
                aria-label="Drawing, color names, and arrows"
                onPointerDown={down}
                onPointerMove={move}
                onPointerUp={up}
                onPointerCancel={() => {
                  if (eraseGesture.current)
                    setDrawing(eraseGesture.current.before);
                  eraseGesture.current = null;
                  draft.current = null;
                  pointer.current = null;
                  render();
                }}
              />
              {!drawing.sketch.length && !drawing.labels.length && (
                <div className="canvas-placeholder">
                  A little sketch, a little magic.
                </div>
              )}
            </div>
          </div>
        )}
        <div role="status" aria-live="polite">
          {warnings.length > 0 && (
            <ul className="warnings">
              {warnings.map((warning, i) => (
                <li key={i}>{warning}</li>
              ))}
            </ul>
          )}
          {error && <p className="error">{error}</p>}
        </div>
      </main>
    </div>
  );
}
