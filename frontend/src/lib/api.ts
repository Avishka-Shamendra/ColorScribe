type Point = [number, number];
type Box = [number, number, number, number];

export type ColorizeResult = {
  colored_image: string;
  debug_image: string | null;
  regions: { id: string; area: number; bbox: Box; center: Point }[];
  labels: {
    id: string;
    text: string;
    confidence: number;
    bbox: Box;
    color: string;
    hex: string;
    match_type: string;
    match_score: number;
    source_ids: string[];
  }[];
  arrows: {
    id: string;
    bbox: Box;
    pixel_count: number;
    tail: Point;
    tip: Point;
  }[];
  associations: {
    label_id: string;
    color: string;
    hex: string;
    arrow_id: string | null;
    region_id: string | null;
    estimated_tip: Point | null;
    status: string;
  }[];
  warnings: string[];
};

export async function colorizeLayers(
  drawing: Blob,
  annotations: Blob,
): Promise<ColorizeResult> {
  const form = new FormData();
  form.append("drawing", drawing, "drawing.png");
  form.append("annotations", annotations, "annotations.png");
  form.append("debug", "true");
  const response = await fetch("/api/colorize", { method: "POST", body: form });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Unable to process the drawing. Please try again.",
    );
  }
  return response.json();
}

export async function refineRegion(
  drawing: Blob,
  colored: string,
  x: number,
  y: number,
  color: string,
): Promise<{ colored_image: string; region_id: string }> {
  const form = new FormData();
  form.append("drawing", drawing, "drawing.png");
  form.append("colored", pngBlob(colored), "colored.png");
  form.append("x", String(x));
  form.append("y", String(y));
  form.append("color", color);
  const response = await fetch("/api/refine", { method: "POST", body: form });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Unable to update this region.",
    );
  }
  return response.json();
}

function pngBlob(image: string): Blob {
  const bytes = Uint8Array.from(atob(image), (character) =>
    character.charCodeAt(0),
  );
  return new Blob([bytes], { type: "image/png" });
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadPng(image: string, filename = "colorscribe.png") {
  downloadBlob(pngBlob(image), filename);
}
