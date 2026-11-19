import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { X } from "lucide-react";

type Props = {
  color: string;
  anchor: { x: number; y: number };
  onApply: (color: string) => void;
  onClose: () => void;
};

function toHSV(color: string) {
  const [r, g, b] = [1, 3, 5].map(
    (offset) => parseInt(color.slice(offset, offset + 2), 16) / 255,
  );
  const max = Math.max(r, g, b),
    min = Math.min(r, g, b),
    delta = max - min;
  const hue = !delta
    ? 0
    : max === r
      ? (g - b) / delta
      : max === g
        ? (b - r) / delta + 2
        : (r - g) / delta + 4;
  return [(hue * 60 + 360) % 360, max ? (delta / max) * 100 : 0, max * 100];
}

function toHex([h, s, v]: number[]) {
  const saturation = s / 100,
    brightness = v / 100;
  return (
    "#" +
    [5, 3, 1]
      .map((n) => {
        const k = (n + h / 60) % 6;
        const channel =
          brightness * (1 - saturation * Math.max(0, Math.min(k, 4 - k, 1)));
        return Math.round(channel * 255)
          .toString(16)
          .padStart(2, "0");
      })
      .join("")
  );
}

export default function ColorSliders({
  color,
  anchor,
  onApply,
  onClose,
}: Props) {
  const panel = useRef<HTMLElement>(null);
  const [channels, setChannels] = useState(() => toHSV(color));
  const [position, setPosition] = useState({
    left: 0,
    top: 0,
    arrow: 0,
    above: true,
  });
  const hex = toHex(channels);
  useLayoutEffect(() => {
    const { width, height } = panel.current!.getBoundingClientRect();
    const left = Math.max(
      12,
      Math.min(anchor.x - width / 2, window.innerWidth - width - 12),
    );
    const above = anchor.y - height - 20 >= 12;
    const top = Math.max(
      12,
      Math.min(
        above ? anchor.y - height - 20 : anchor.y + 20,
        window.innerHeight - height - 12,
      ),
    );
    setPosition({
      left,
      top,
      above,
      arrow: Math.max(24, Math.min(anchor.x - left, width - 24)),
    });
    panel.current
      ?.querySelector<HTMLInputElement>("input")
      ?.focus({ preventScroll: true });
  }, [anchor.x, anchor.y]);
  useEffect(() => {
    const dismiss = (event: PointerEvent) => {
      if (!panel.current?.contains(event.target as Node)) onClose();
    };
    window.addEventListener("pointerdown", dismiss);
    window.addEventListener("resize", onClose);
    return () => {
      window.removeEventListener("pointerdown", dismiss);
      window.removeEventListener("resize", onClose);
    };
  }, [onClose]);
  const gradients = [
    "linear-gradient(to right, red, yellow, lime, cyan, blue, magenta, red)",
    `linear-gradient(to right, ${toHex([channels[0], 0, channels[2]])}, ${toHex([channels[0], 100, channels[2]])})`,
    `linear-gradient(to right, #000000, ${toHex([channels[0], channels[1], 100])})`,
  ];
  return (
    <section
      ref={panel}
      className={`color-sliders ${position.above ? "above" : "below"}`}
      role="dialog"
      aria-modal="false"
      aria-label="Adjust color"
      style={{ left: position.left, top: position.top }}
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      <span
        className="picker-pointer"
        style={{ left: position.arrow }}
        aria-hidden="true"
      />
      <div className="slider-heading">
        <span
          className="color-preview"
          style={{ background: hex }}
          aria-label="Color preview"
        />
        <h2>Adjust color</h2>
        <button className="primary" onClick={() => onApply(hex)}>
          Done
        </button>
        <button
          className="icon-button"
          aria-label="Cancel color adjustment"
          onClick={onClose}
        >
          <X />
        </button>
      </div>
      {["Hue", "Saturation", "Brightness"].map((name, index) => (
        <label className="color-channel" key={name}>
          <span>{name}</span>
          <input
            type="range"
            min="0"
            max={index ? 100 : 360}
            step="0.1"
            value={channels[index]}
            style={{ background: gradients[index] }}
            onChange={(event) => {
              const value = Number(event.target.value);
              setChannels((current) => {
                const next = [...current];
                next[index] = value;
                if (index === 0) {
                  if (next[1] === 0) next[1] = 100;
                  if (next[2] === 0) next[2] = 100;
                }
                return next;
              });
            }}
          />
        </label>
      ))}
    </section>
  );
}
