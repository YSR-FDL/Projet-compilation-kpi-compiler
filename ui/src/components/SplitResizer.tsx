import { useCallback, useRef, type KeyboardEvent, type PointerEvent } from "react";

export interface SplitResizerProps {
  value: number;
  min: number;
  max: number;
  defaultValue: number;
  direction?: "left" | "right";
  ariaLabel?: string;
  onChange: (next: number) => void;
}

/**
 * Poignée interactive (souris, tactile et clavier) pour redimensionner
 * deux cartes côte à côte. Double-clic pour réinitialiser la largeur.
 */
export default function SplitResizer({
  value,
  min,
  max,
  defaultValue,
  direction = "left",
  ariaLabel = "Redimensionner les panneaux",
  onChange,
}: SplitResizerProps) {
  const dragStateRef = useRef<{ startX: number; startValue: number } | null>(
    null,
  );

  const clamp = useCallback(
    (next: number) => Math.max(min, Math.min(max, Math.round(next))),
    [min, max],
  );

  const handlePointerDown = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    dragStateRef.current = { startX: event.clientX, startValue: value };
  };

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const drag = dragStateRef.current;
    if (!drag) return;
    const delta = event.clientX - drag.startX;
    const next =
      direction === "left" ? drag.startValue + delta : drag.startValue - delta;
    onChange(clamp(next));
  };

  const handlePointerUp = (event: PointerEvent<HTMLDivElement>) => {
    if (dragStateRef.current) {
      dragStateRef.current = null;
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId);
      }
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 40 : 16;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      onChange(clamp(direction === "left" ? value - step : value + step));
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      onChange(clamp(direction === "left" ? value + step : value - step));
    } else if (event.key === "Home") {
      event.preventDefault();
      onChange(min);
    } else if (event.key === "End") {
      event.preventDefault();
      onChange(max);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onChange(defaultValue);
    }
  };

  return (
    <div
      className="split-resizer"
      role="separator"
      tabIndex={0}
      aria-orientation="vertical"
      aria-label={ariaLabel}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      title="Glisser pour redimensionner (double-clic pour réinitialiser)"
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
      onDoubleClick={() => onChange(defaultValue)}
      onKeyDown={handleKeyDown}
    >
      <span className="split-resizer-grip" aria-hidden="true" />
    </div>
  );
}
