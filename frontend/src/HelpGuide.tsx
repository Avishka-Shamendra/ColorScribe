import { useEffect, useRef } from "react";
import { X } from "lucide-react";

export default function HelpGuide({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="help-guide"
      aria-labelledby="help-title"
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div>
        <div className="help-heading">
          <h2 id="help-title">How ColorScribe works</h2>
          <button
            className="icon-button"
            aria-label="Close help"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        <img
          src="/color-guide.svg"
          alt="A house and tree with handwritten color labels and arrows, beside the colored result."
        />
        <ol>
          <li>
            <strong>Draw or import.</strong> Create your sketch in Draw mode, or
            import a PNG, JPG, or WebP image.
          </li>
          <li>
            <strong>Add color notes.</strong> Switch to Color, write color
            names, and draw arrows with their tips inside the regions you want
            to fill.
          </li>
          <li>
            <strong>Colorize.</strong> Select Colorize to fill your drawing. The
            labels and arrows disappear from the result.
          </li>
          <li>
            <strong>Fine-tune.</strong> Tap a region in the result, adjust Hue,
            Saturation, or Brightness, then select Done. Download saves your
            image; Try again starts fresh.
          </li>
        </ol>
        <button className="primary help-done" onClick={onClose}>
          Got it
        </button>
      </div>
    </dialog>
  );
}
