/*
 * Hold-to-confirm danger button adapted from Uiverse.io by shah1345 - https://uiverse.io/shah1345/spicy-liger-32
 * MIT License, Copyright (c) shah1345 (Shah Newaz)
 */
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react";

export interface HoldDangerButtonProps {
  children: ReactNode;
  onConfirm: () => void;
  holdMs?: number;
  hintLabel?: string;
  ariaLabel?: string;
  title?: string;
  compact?: boolean;
  className?: string;
}

const DEFAULT_HOLD_MS = 1100;

export default function HoldDangerButton({
  children,
  onConfirm,
  holdMs = DEFAULT_HOLD_MS,
  hintLabel = "Maintenir…",
  ariaLabel,
  title = "Maintenir enfoncé pour confirmer",
  compact = false,
  className,
}: HoldDangerButtonProps) {
  const [holding, setHolding] = useState(false);
  const [showHint, setShowHint] = useState(false);

  const holdTimerRef = useRef<number | null>(null);
  const hintTimerRef = useRef<number | null>(null);
  const startedAtRef = useRef<number>(0);
  const confirmedRef = useRef<boolean>(false);

  useEffect(() => {
    return () => {
      if (holdTimerRef.current !== null) {
        window.clearTimeout(holdTimerRef.current);
      }
      if (hintTimerRef.current !== null) {
        window.clearTimeout(hintTimerRef.current);
      }
    };
  }, []);

  const clearHoldTimer = () => {
    if (holdTimerRef.current !== null) {
      window.clearTimeout(holdTimerRef.current);
      holdTimerRef.current = null;
    }
  };

  const triggerHint = () => {
    setShowHint(true);
    if (hintTimerRef.current !== null) {
      window.clearTimeout(hintTimerRef.current);
    }
    hintTimerRef.current = window.setTimeout(() => {
      setShowHint(false);
      hintTimerRef.current = null;
    }, 1400);
  };

  const startHold = () => {
    if (holdTimerRef.current !== null) return;
    confirmedRef.current = false;
    startedAtRef.current = Date.now();
    setShowHint(false);
    setHolding(true);

    holdTimerRef.current = window.setTimeout(() => {
      holdTimerRef.current = null;
      confirmedRef.current = true;
      setHolding(false);
      onConfirm();
    }, holdMs);
  };

  const cancelHold = (allowHint: boolean) => {
    const wasHolding = holdTimerRef.current !== null;
    clearHoldTimer();
    setHolding(false);
    if (
      allowHint &&
      wasHolding &&
      !confirmedRef.current &&
      Date.now() - startedAtRef.current < 450
    ) {
      triggerHint();
    }
  };

  const handlePointerDown = (event: PointerEvent<HTMLButtonElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    event.stopPropagation();
    startHold();
  };

  const handlePointerUp = (event: PointerEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    cancelHold(true);
  };

  const handlePointerLeave = () => {
    cancelHold(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    event.stopPropagation();
    if (event.repeat) return;
    startHold();
  };

  const handleKeyUp = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    event.stopPropagation();
    cancelHold(true);
  };

  const style = {
    "--uiv-hold-ms": `${holdMs}ms`,
  } as CSSProperties;

  return (
    <button
      type="button"
      className={[
        "btn",
        "btn-sm",
        "uiv-hold-danger",
        compact ? "is-compact" : "",
        holding ? "is-holding" : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      style={style}
      onClick={(e) => e.stopPropagation()}
      onPointerDown={handlePointerDown}
      onPointerUp={handlePointerUp}
      onPointerLeave={handlePointerLeave}
      onPointerCancel={handlePointerLeave}
      onKeyDown={handleKeyDown}
      onKeyUp={handleKeyUp}
      onBlur={() => cancelHold(false)}
      aria-label={ariaLabel}
      title={title}
    >
      <span className="uiv-hold-danger-label">
        {showHint ? hintLabel : children}
      </span>
    </button>
  );
}
