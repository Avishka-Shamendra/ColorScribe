import { useEffect, useRef, useState } from "react";
import { eraseSweep } from "./lib/erase";
import { colorizeLayers, downloadPng } from "./lib/api";
import type { ColorizeResult } from "./lib/api";
import type { PointerEvent as ReactPointerEvent } from "react";
import {
  Pencil,
  MessageCircle,
  Eraser,
  Undo2,
  Redo2,
  Trash2,
  Sparkles,
  RotateCcw,
  Download,
  ArrowRight,
  Palette,
  LoaderCircle,
} from "lucide-react";
type Point = { x: number; y: number; t: number };
type Stroke = {
  points: Point[];
  width: number;
  tool: "draw" | "label" | "arrow";
};
type Layer = "sketch" | "labels";
type History = Record<Layer, Stroke[][]>;
const emptyHistory = (): History => ({ sketch: [], labels: [] });
type Drawing = {
  sketch: Stroke[];
  labels: Stroke[];
};
const WIDTH = 1200,
  HEIGHT = 700;
const empty = (): Drawing => ({ sketch: [], labels: [] });
function paint(
  canvas: HTMLCanvasElement,
  drawing: Drawing,
  layer: Layer,
  draft?: Stroke,
) {
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, WIDTH, HEIGHT);
  const stroke = (s: Stroke, color: string) => {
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
    if (s.points.length === 1) {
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
  };
  const ink = layer === "labels" ? "#2563eb" : "#25251e";
  drawing[layer].forEach((s) => stroke(s, ink));
  if (draft) stroke(draft, ink);
}

function exportLayer(drawing: Drawing, layer: Layer): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  paint(canvas, drawing, layer);
  const context = canvas.getContext("2d")!;
  context.globalCompositeOperation = "destination-over";
  context.fillStyle = "white";
  context.fillRect(0, 0, WIDTH, HEIGHT);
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
  const [refining, setRefining] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const canvas = useRef<HTMLCanvasElement>(null);
  const sketchCanvas = useRef<HTMLCanvasElement>(null);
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
  }, [drawing, result, mode]);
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
    if (erasing) {
      e.currentTarget.setPointerCapture(e.pointerId);
      pointer.current = e.pointerId;
      const next = {
        ...drawing,
        [mode]: eraseSweep(
          drawing[mode],
          p,
          p,
          Math.max(14, width * 2),
          WIDTH,
          HEIGHT,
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
      width,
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
          WIDTH,
          HEIGHT,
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
    setRefining(false);
    setMode("sketch");
    setErasing(false);
  };
  const reset = () => {
    setDrawing(empty());
    setWarnings([]);
    setRefining(false);
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const refine = () => {
    if (!result) return;
    setRefining(true);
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
      setError("Draw a doodle first.");
      return;
    }
    setBusy(true);
    setError("");
    setWarnings([]);
    try {
      const [drawingImage, annotations] = await Promise.all([
        exportLayer(drawing, "sketch"),
        exportLayer(drawing, "labels"),
      ]);
      const data = await colorizeLayers(drawingImage, annotations);
      setWarnings(data.warnings);
      if (data.associations.some((item) => item.status === "matched")) {
        setResult(data);
        setRefining(false);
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
  return (
    <div className="app">
      <header>
        <a className="brand" href="/" onClick={(e) => e.preventDefault()}>
          <Palette size={34} />
          <span>ColorScribe</span>
        </a>
        <div className="header-right">
          <span>Color your doodles with words!</span>
          <a
            className="docs-link"
            href="https://github.com/Avishka-Shamendra/ColorScribe#readme"
            target="_blank"
            rel="noreferrer"
          >
            Docs
          </a>
          <button className="help-link" type="button" disabled>
            Help
          </button>
        </div>
      </header>
      {busy && (
        <div className="modal-backdrop loading-backdrop">
          <section
            className="loading-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="loading-title"
          >
            <LoaderCircle className="loading-spinner" size={38} />
            <h2 id="loading-title">Coloring your doodle</h2>
            <p>Processing your drawing.</p>
            <span>Please wait while processing completes.</span>
          </section>
        </div>
      )}
      <main inert={busy}>
        <div className="intro">
          <h1>
            {result ? "Look at Your Doodle Glow!" : "Make Your Doodles Come to Life!"}
          </h1>
          <p>
            {result
              ? "A little doodle, a lot of color."
              : refining
                ? "A little touch-up? Make it yours."
                : "A little writing, a lot of color"}
          </p>
        </div>
        {!result && (
          <div className="toolbar">
            <div className="tools">
              <button
                disabled={!!result}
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
                <MessageCircle />
                Color
              </button>
              <span className="divider" />
              <button
                disabled={!!result}
                className={erasing ? "selected" : ""}
                aria-pressed={erasing}
                onClick={() => {
                  setErasing(!erasing);
                }}
              >
                <Eraser />
                Erase
              </button>
              <button
                title="Undo"
                disabled={!past[mode].length || !!result}
                onClick={undo}
              >
                <Undo2 />
                <span className="optional">Undo</span>
              </button>
              <button
                title="Redo"
                disabled={!future[mode].length || !!result}
                onClick={redo}
              >
                <Redo2 />
                <span className="optional">Redo</span>
              </button>
              <button
                disabled={!drawing.sketch.length && !drawing.labels.length}
                onClick={clear}
              >
                <Trash2 />
                <span className="optional">Clear all</span>
              </button>
            </div>
            <label className="stroke-size">
              Stroke size
              <input
                aria-label="Stroke size"
                type="range"
                min="1"
                max="16"
                value={width}
                disabled={!!result}
                onChange={(e) => setWidth(+e.target.value)}
              />
              <span>{width}</span>
            </label>
          </div>
        )}
        {!result && mode === "labels" && (
          <p className="color-hint">
            Give each region a color: write its color name nearby, then draw an
            arrow pointing.
          </p>
        )}
        {result ? (
          <div className="colored-artwork">
            <img src={`data:image/png;base64,${result.colored_image}`} alt="Colored artwork" />
          </div>
        ) : (
          <div className="canvas-wrap">
            <canvas
              ref={sketchCanvas}
              width={WIDTH}
              height={HEIGHT}
              className="sketch-layer"
              aria-hidden="true"
            />
            <canvas
              ref={canvas}
              width={WIDTH}
              height={HEIGHT}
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
                <h2>Doodle Away!</h2>
              </div>
            )}
          </div>
        )}
        <div role="status" aria-live="polite">
          {warnings.length > 0 && (
            <ul className="warnings">
              {warnings.map((warning, index) => (
                <li key={index}>{warning}</li>
              ))}
            </ul>
          )}
          {error && (
            <div className="error">
              <p>{error}</p>
            </div>
          )}
          {busy && (
            <p className="status">
              Processing your drawing…
            </p>
          )}
        </div>
        <div
          className={`actions ${result ? "result-actions" : "editing-actions"}`}
        >
          <button
            className="primary"
            disabled={busy}
            onClick={result ? refine : colorize}
          >
            {result ? <Pencil /> : <Sparkles />}
            {busy ? "Coloring…" : result ? "Refine" : "Colorize"}
            {!result && <ArrowRight className="action-arrow" />}
          </button>
          {result && (
            <button onClick={reset}>
              <RotateCcw />
              Try again
            </button>
          )}
          {result ? (
            <button onClick={() => downloadPng(result.colored_image)}>
              <Download />
              Download PNG
            </button>
          ) : null}
        </div>
      </main>
    </div>
  );
}
