/*
 * From Uiverse.io by zanina-yassine - https://uiverse.io/zanina-yassine/curly-shrimp-52
 * MIT License, Copyright (c) zanina-yassine (Yassine Zanina)
 */
import { useId, type CSSProperties } from "react";

export interface SegmentedTabOption<T extends string> {
  value: T;
  label: string;
  count?: number;
}

export interface SegmentedTabsProps<T extends string> {
  ariaLabel: string;
  options: readonly SegmentedTabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  fullWidth?: boolean;
  className?: string;
}

export default function SegmentedTabs<T extends string>({
  ariaLabel,
  options,
  value,
  onChange,
  fullWidth = false,
  className,
}: SegmentedTabsProps<T>) {
  const groupId = useId();
  const activeIndex = Math.max(
    0,
    options.findIndex((opt) => opt.value === value),
  );

  const style = {
    "--uiv-tab-count": options.length,
    "--uiv-tab-index": activeIndex,
  } as CSSProperties;

  return (
    <div
      className={[
        "uiv-tab-container",
        fullWidth ? "is-full" : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      style={style}
      role="radiogroup"
      aria-label={ariaLabel}
    >
      {options.map((opt, idx) => {
        const inputId = `${groupId}-${idx}`;
        const checked = opt.value === value;
        return (
          <div key={opt.value} className="uiv-tab-item">
            <input
              type="radio"
              name={groupId}
              id={inputId}
              className="uiv-tab-input"
              checked={checked}
              onChange={() => onChange(opt.value)}
            />
            <label className="uiv-tab-label" htmlFor={inputId}>
              <span>{opt.label}</span>
              {opt.count !== undefined && (
                <span className="uiv-tab-count">{opt.count}</span>
              )}
            </label>
          </div>
        );
      })}
      <div className="uiv-tab-indicator" aria-hidden="true" />
    </div>
  );
}
