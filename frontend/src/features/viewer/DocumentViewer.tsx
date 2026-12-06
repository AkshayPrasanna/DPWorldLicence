import { useState } from "react";

import type { Box, Highlight } from "../../api/types";
import { Button } from "../../components/ui";

interface Props {
  src: string;
  alt: string;
  highlight?: Highlight | null;
  /** When set, the image shows these boxes as selectable licences (the picker). */
  candidates?: Box[];
  onSelectCandidate?: (index: number) => void;
  disabled?: boolean;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 3;
const PAD = 0.004; // grow the outline slightly so it does not touch the glyphs

function placement(box: Box): React.CSSProperties {
  const x0 = Math.max(box.x0 - PAD, 0);
  const y0 = Math.max(box.y0 - PAD, 0);
  const x1 = Math.min(box.x1 + PAD, 1);
  const y1 = Math.min(box.y1 + PAD, 1);
  return {
    left: `${x0 * 100}%`,
    top: `${y0 * 100}%`,
    width: `${(x1 - x0) * 100}%`,
    height: `${(y1 - y0) * 100}%`,
  };
}

/** The uploaded image with boxes drawn over it. Boxes are fractions, so they survive any zoom. */
export function DocumentViewer({
  src,
  alt,
  highlight,
  candidates,
  onSelectCandidate,
  disabled,
}: Props) {
  const [zoom, setZoom] = useState(1);

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-fg">Document</span>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            aria-label="Zoom out"
            disabled={zoom <= MIN_ZOOM}
            onClick={() => setZoom((z) => Math.max(MIN_ZOOM, +(z - 0.5).toFixed(1)))}
          >
            −
          </Button>
          <span className="w-12 text-center text-xs text-muted" aria-live="polite">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            variant="ghost"
            aria-label="Zoom in"
            disabled={zoom >= MAX_ZOOM}
            onClick={() => setZoom((z) => Math.min(MAX_ZOOM, +(z + 0.5).toFixed(1)))}
          >
            +
          </Button>
        </div>
      </div>

      <div className="max-h-[78vh] overflow-auto rounded-lg border border-line bg-surface shadow-sm">
        <div className="relative" style={{ width: `${zoom * 100}%` }}>
          <img src={src} alt={alt} draggable={false} className="block h-auto w-full select-none" />

          {highlight?.boxes.map((box, i) => (
            <div
              key={`h${i}`}
              data-testid="highlight-box"
              aria-hidden="true"
              className="pointer-events-none absolute rounded-sm border-2 border-amber-500 bg-amber-300/25"
              style={placement(box)}
            >
              {i === 0 && highlight.label && (
                <span className="absolute -top-5 left-0 whitespace-nowrap rounded bg-amber-500 px-1.5 py-0.5 text-[10px] font-medium text-white">
                  {highlight.label}
                </span>
              )}
            </div>
          ))}

          {candidates?.map((box, i) => (
            <button
              key={`c${i}`}
              type="button"
              disabled={disabled}
              aria-label={`Select licence ${i + 1}`}
              onClick={() => onSelectCandidate?.(i)}
              className="absolute rounded-md border-2 border-primary bg-primary/10 transition-colors hover:bg-primary/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-wait"
              style={placement(box)}
            >
              <span className="absolute left-0 top-0 rounded-br bg-primary px-2 py-0.5 text-xs font-medium text-primary-fg">
                Licence {i + 1}
              </span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
