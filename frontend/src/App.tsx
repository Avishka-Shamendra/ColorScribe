import { useEffect, useRef, useState } from "react";
import { eraseSweep } from "./lib/erase";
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
  base?: string;
};
type Result = {
  image: string;
  fill_image: string;
  message?: string;
};
const WIDTH = 1200,
  HEIGHT = 700;
const empty = (): Drawing => ({ sketch: [], labels: [] });
function paint(
  canvas: HTMLCanvasElement,
  drawing: Drawing,
  layer: Layer,
  draft?: Stroke,
  base?: HTMLImageElement | null,
) {
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, WIDTH, HEIGHT);
  if (base && layer === "sketch") ctx.drawImage(base, 0, 0, WIDTH, HEIGHT);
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

export default function App() {
  const [drawing, setDrawing] = useState<Drawing>(empty);
  const [past, setPast] = useState<History>(emptyHistory),
    [future, setFuture] = useState<History>(emptyHistory);
  const [mode, setMode] = useState<Layer>("sketch");
  const [erasing, setErasing] = useState(false);
  const [width, setWidth] = useState(4);
  const [result, setResult] = useState<Result | null>(null);
  const baseImage = useRef<HTMLImageElement | null>(null);
  const [baseReady, setBaseReady] = useState(true);
  const [downloading, setDownloading] = useState(false);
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
  useEffect(() => {
    baseImage.current = null;
    if (!drawing.base) {
      setBaseReady(true);
      return;
    }
    setBaseReady(false);
    let cancelled = false;
    const image = new Image();
    image.onload = () => {
      if (!cancelled) {
        baseImage.current = image;
        setBaseReady(true);
      }
    };
    image.onerror = () => {
      if (!cancelled) setError("Unable to open the artwork for editing.");
    };
    image.src = drawing.base;
    return () => {
      cancelled = true;
    };
  }, [drawing.base]);
  const render = (pending?: Stroke) => {
    if (sketchCanvas.current)
      paint(
        sketchCanvas.current,
        drawing,
        "sketch",
        pending?.tool === "draw" ? pending : undefined,
        drawing.base ? baseImage.current : null,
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
  }, [drawing, result, baseReady, mode]);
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
      !baseReady ||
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
    setMode("sketch");
    setErasing(false);
  };
  const reset = () => {
    setDrawing(empty());
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const refine = () => {
    if (!result) return;
    setDrawing({ ...drawing, base: result.fill_image });
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const download = async () => {
    if (!result || downloading) return;
    setDownloading(true);
    setError("");
    try {
      const response = await fetch("/api/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: result.image }),
      });
      if (!response.ok)
        throw new Error("Unable to download the image. Please try again.");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      const filename = response.headers
        .get("Content-Disposition")
        ?.match(/filename\*=UTF-8''(.+)/)?.[1];
      link.href = url;
      link.download = filename
        ? decodeURIComponent(filename)
        : "text-2-color.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError("Unable to download the image. Please try again.");
    } finally {
      setDownloading(false);
    }
  };
  const colorize = async () => {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/colorize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sketch: drawing.sketch,
          label_strokes: drawing.labels,
          annotations: [],
          width: WIDTH,
          height: HEIGHT,
          auto_detect: true,
        }),
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Unable to process the drawing. Please try again.",
        );
      }
      const data: Result = await response.json();
      setResult(data);
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "Unable to connect. Please try again."
          : e instanceof Error
            ? e.message
            : "Unable to process the drawing. Please try again.",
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
          <span>Text-2-Color</span>
        </a>
        <div className="header-right">
          <span>Draw it. Name it. Color it.</span>
          <a
            className="docs-link"
            href="https://github.com/Avishka-Shamendra/text-2-color/tree/dev-2#readme"
            target="_blank"
            rel="noreferrer"
          >
            Docs
          </a>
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
            <h2 id="loading-title">Coloring your sketch</h2>
            <p>Processing your drawing.</p>
            <span>Please wait while processing completes.</span>
          </section>
        </div>
      )}
      <main inert={busy}>
        <div className="intro">
          <h1>
            {result ? "Your sketch, in color." : "Draw and color your sketch."}
          </h1>
          <p>
            {result
              ? "Your color notes are removed from the finished artwork."
              : drawing.base
                ? "Edit your sketch or color labels, then colorize again."
                : "Draw your sketch, then use Label for color names and arrows."}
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
                Label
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
                disabled={
                  !drawing.sketch.length &&
                  !drawing.labels.length &&
                  !drawing.base
                }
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
        {result ? (
          <div className="colored-artwork">
            <img src={result.image} alt="Colored artwork" />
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
              aria-label="Sketch, color names, and arrows"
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
            {!drawing.sketch.length &&
              !drawing.labels.length &&
              !drawing.base && (
                <div className="canvas-placeholder">
                  <div className="pencil-mark">
                    <Pencil size={38} />
                  </div>
                  <h2>A blank page, all yours.</h2>
                  <p>
                    Draw a shape. Write a color.
                    <br />
                    Point to it with an arrow.
                  </p>
                </div>
              )}
            <span className="canvas-note">
              {erasing
                ? `Drag to erase strokes from the ${mode === "sketch" ? "Draw" : "Label"} layer.`
                : mode === "labels"
                  ? "Write color names and draw arrows with the same pen."
                  : "Draw your sketch, then switch to Label to add colors."}
            </span>
          </div>
        )}
        <div role="status" aria-live="polite">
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
            disabled={!baseReady}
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
            <button onClick={download} disabled={downloading}>
              <Download />
              {downloading ? "Downloading…" : "Download PNG"}
            </button>
          ) : null}
        </div>
      </main>
    </div>
  );
}
