import { useEffect, useRef, useState } from "react";
import ColorSliders from "./ColorSliders";
import HelpGuide from "./HelpGuide";
import { eraseSweep } from "./lib/erase";
import {
  colorizeLayers,
  downloadPng,
  downloadBlob,
  refineRegion,
} from "./lib/api";
import type { ColorizeResult } from "./lib/api";
import type {
  MouseEvent as ReactMouseEvent,
  PointerEvent as ReactPointerEvent,
} from "react";
import {
  Pencil,
  ChevronDown,
  Paintbrush,
  Upload,
  CircleHelp,
  Github,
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
  const [helpOpen, setHelpOpen] = useState(false);
  const [coloringError, setColoringError] = useState("");
  const errorDialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (coloringError) errorDialog.current?.showModal();
    else errorDialog.current?.close();
  }, [coloringError]);
  const [drawing, setDrawing] = useState<Drawing>(empty);
  const [past, setPast] = useState<History>(emptyHistory),
    [future, setFuture] = useState<History>(emptyHistory);
  const [mode, setMode] = useState<Layer>("sketch");
  const [erasing, setErasing] = useState(false);
  const sketchLocked = mode === "sketch" && drawing.sketch.some((s) => s.image);
  const [width, setWidth] = useState(4);
  const [result, setResult] = useState<ColorizeResult | null>(null);
  const [debugView, setDebugView] = useState(false);
  const originalImage = useRef<Blob | null>(null);
  const [colorTarget, setColorTarget] = useState<{
    x: number;
    y: number;
    color: string;
    anchor: { x: number; y: number };
  } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const resultMenu = useRef<HTMLDetailsElement>(null);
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
      sketchLocked ||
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
    setColoringError("");
    setColorTarget(null);
    originalImage.current = null;
    setDrawing(empty());
    setDebugView(false);
    setPast(emptyHistory());
    setFuture(emptyHistory());
    setResult(null);
    setError("");
    setMode("sketch");
    setErasing(false);
  };
  const selectRegion = (event: ReactMouseEvent<HTMLImageElement>) => {
    if (!result || debugView || busy) return;
    const image = event.currentTarget;
    const bounds = image.getBoundingClientRect();
    const scale = Math.min(
      bounds.width / image.naturalWidth,
      bounds.height / image.naturalHeight,
    );
    const x =
      (event.clientX -
        bounds.left -
        (bounds.width - image.naturalWidth * scale) / 2) /
      scale;
    const y =
      (event.clientY -
        bounds.top -
        (bounds.height - image.naturalHeight * scale) / 2) /
      scale;
    if (x < 0 || y < 0 || x >= image.naturalWidth || y >= image.naturalHeight)
      return;
    setError("");
    const target = { x: Math.floor(x), y: Math.floor(y) };
    const sample = document.createElement("canvas");
    sample.width = sample.height = 1;
    const context = sample.getContext("2d")!;
    context.fillStyle = "white";
    context.fillRect(0, 0, 1, 1);
    context.drawImage(image, target.x, target.y, 1, 1, 0, 0, 1, 1);
    const pixel = context.getImageData(0, 0, 1, 1).data;
    const color =
      "#" +
      Array.from(pixel.slice(0, 3), (value) =>
        value.toString(16).padStart(2, "0"),
      ).join("");
    setColorTarget({
      ...target,
      color,
      anchor: { x: event.clientX, y: event.clientY },
    });
  };
  const applyColor = async (
    target: { x: number; y: number },
    color: string,
  ) => {
    if (!result || !originalImage.current || busy) return;
    setBusy(true);
    setError("");
    try {
      const updated = await refineRegion(
        originalImage.current,
        result.colored_image,
        target.x,
        target.y,
        color,
      );
      setResult({ ...result, colored_image: updated.colored_image });
    } catch {
      setError(
        "Unable to apply this color. Tap inside a closed region and try again.",
      );
    } finally {
      setBusy(false);
    }
  };
  const colorize = async () => {
    if (busy || pointer.current !== null) return;
    if (!drawing.sketch.length) {
      setError("Draw or import a sketch first.");
      return;
    }
    setBusy(true);
    setError("");
    let fallback: ColorizeResult | null = null;
    setColoringError("");
    try {
      const [drawingImage, annotations] = await Promise.all([
        exportLayer(drawing, "sketch", size),
        exportLayer(drawing, "labels", size),
      ]);
      originalImage.current = drawingImage;
      const preview = document.createElement("canvas");
      preview.width = size.width;
      preview.height = size.height;
      paint(preview, drawing, "sketch");
      fallback = {
        colored_image: preview.toDataURL("image/png").split(",")[1],
        debug_image: null,
        regions: [],
        labels: [],
        arrows: [],
        associations: [],
        warnings: [],
      };
      const data = await colorizeLayers(drawingImage, annotations);
      setResult(data);
      setDebugView(false);
      if (
        data.warnings.length ||
        !data.associations.some((item) => item.status === "matched")
      ) {
        const statuses = data.associations.map((item) => item.status);
        const reason = !data.regions.length
          ? "We couldn't find an area to fill. Check that the outlines are closed."
          : !data.labels.length
            ? "We couldn't read the color names."
            : statuses.includes("conflicting_colors")
              ? "Different color names point to the same area."
              : statuses.includes("ambiguous_arrow") || statuses.includes("ambiguous_region")
                ? "Some arrows could point to more than one color or area."
                : statuses.includes("no_arrow") || statuses.includes("no_region")
                  ? "We couldn't connect some color names and arrows to an area."
                  : "Some color notes or arrows couldn't be matched.";
        setColoringError(reason);
      }
    } catch (error) {
      if (fallback) {
        setResult(fallback);
        setDebugView(false);
      }
      setColoringError(error instanceof TypeError
        ? "We couldn't connect to the coloring service. Check your connection and that the app is running."
        : "Automatic coloring couldn't finish. Your drawing is still here.");
    } finally {
      setBusy(false);
    }
  };
  const importImage = async (file?: File) => {
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) {
      setError("Choose an image under 8 MB.");
      return;
    }
    setBusy(true);
    setError("");
    let stage = "reading";
    try {
      const contents = await new Promise<ArrayBuffer>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result as ArrayBuffer);
        reader.onerror = () => reject(reader.error);
        reader.onabort = () => reject(new Error("File reading was cancelled."));
        reader.readAsArrayBuffer(file);
      });
      const bytes = new Uint8Array(
        contents,
        0,
        Math.min(12, contents.byteLength),
      );
      const signature = String.fromCharCode(...bytes);
      const type = [137, 80, 78, 71, 13, 10, 26, 10].every(
        (byte, i) => bytes[i] === byte,
      )
        ? "image/png"
        : bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255
          ? "image/jpeg"
          : signature.startsWith("RIFF") && signature.slice(8) === "WEBP"
            ? "image/webp"
            : null;
      if (!type) {
        setError("Choose a PNG, JPEG, or WebP image.");
        return;
      }
      stage = "decoding";
      const image = await new Promise<HTMLImageElement>((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error("Unable to read the file."));
        reader.onabort = reader.onerror;
        reader.onload = () => {
          const loaded = new Image();
          loaded.onload = () => resolve(loaded);
          loaded.onerror = () => reject(new Error("Unable to load the image."));
          loaded.src = reader.result as string;
        };
        reader.readAsDataURL(new Blob([contents], { type }));
      });
      commit({
        ...drawing,
        sketch: [{ points: [], width: 0, tool: "draw", image }],
      });
      setMode("labels");
      setErasing(false);
    } catch (error) {
      console.error("Image import failed", {
        stage,
        type: file.type,
        size: file.size,
        error,
      });
      setError(
        stage === "reading"
          ? "Chrome could not read this file. Save the image in Downloads, then import it from Files."
          : "Unable to open this image. Try another PNG, JPG, or WebP file.",
      );
    } finally {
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
        <nav className="header-actions" aria-label="Help and documentation">
          <a
            className="docs-link icon-button"
            href="https://github.com/Avishka-Shamendra/ColorScribe#readme"
            target="_blank"
            rel="noreferrer"
            aria-label="Docs on GitHub"
          >
            <Github size={20} />
          </a>
          <button
            className="help-link icon-button"
            aria-label="Help"
            title="How to use ColorScribe"
            disabled={busy}
            onClick={() => setHelpOpen(true)}
          >
            <CircleHelp />
          </button>
        </nav>
      </header>
      {helpOpen && <HelpGuide onClose={() => setHelpOpen(false)} />}
      <dialog
        ref={errorDialog}
        className="coloring-error-dialog"
        aria-labelledby="coloring-error-title"
        aria-describedby="coloring-error-message"
        onCancel={() => setColoringError("")}
      >
        <h2 id="coloring-error-title">Automatic coloring needs a hand</h2>
        <p id="coloring-error-message">{coloringError}</p>
        <p>
          Choose <strong>Try again</strong> to clear the drawing and start fresh
          {result ? (
            <>, or choose <strong>Adjust manually</strong> and tap an area to change its color.</>
          ) : "."}
        </p>
        <div className="coloring-error-actions">
          <button onClick={() => setColoringError("")}>
            {result ? "Adjust manually" : "Close"}
          </button>
          <button className="primary" onClick={reset}>Try again</button>
        </div>
      </dialog>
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
      {colorTarget && (
        <ColorSliders
          key={`${colorTarget.x}:${colorTarget.y}:${colorTarget.color}`}
          anchor={colorTarget.anchor}
          color={colorTarget.color}
          onClose={() => setColorTarget(null)}
          onApply={(color) => {
            setColorTarget(null);
            void applyColor(colorTarget, color);
          }}
        />
      )}
      <main inert={busy}>
        <h1 className="sr-only">
          {result ? "Your drawing in color" : "Draw and color your sketch"}
        </h1>
        <input
          ref={fileInput}
          className="sr-only"
          type="file"
          tabIndex={-1}
          aria-label="Import a drawing"
          onChange={async (event) => {
            const input = event.currentTarget;
            await importImage(input.files?.[0]);
            input.value = "";
          }}
        />
        {result ? (
          <div className="toolbar result-toolbar">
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
                    onClick={() =>
                      menuAction(() => {
                        setColorTarget(null);
                        setDebugView(!debugView);
                      })
                    }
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
                disabled={sketchLocked}
                aria-pressed={!erasing}
                onClick={() => setErasing(false)}
              >
                <Pencil />
              </button>
              <button
                className={`icon-button ${erasing ? "selected" : ""}`}
                title="Erase"
                aria-label="Erase"
                disabled={sketchLocked}
                aria-pressed={erasing}
                onClick={() => setErasing(true)}
              >
                <Eraser />
              </button>
            </div>
            <details
              className="stroke-menu"
              onBlur={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false;
              }}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  e.currentTarget.open = false;
                  e.currentTarget.querySelector("summary")?.focus();
                }
              }}
            >
              <summary className="stroke-size" aria-label="Stroke size">
                {width}px <ChevronDown size={16} />
              </summary>
              <div className="stroke-slider">
                <input
                  type="range"
                  aria-label="Stroke width"
                  min={1}
                  max={16}
                  step={1}
                  value={width}
                  onChange={(e) => setWidth(+e.target.value)}
                />
                <output>{width}px</output>
              </div>
            </details>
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
          <div className={`colored-artwork ${!debugView ? "refining" : ""}`}>
            <img
              onClick={selectRegion}
              draggable={false}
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
          {error && <p className="error">{error}</p>}
        </div>
      </main>
    </div>
  );
}
