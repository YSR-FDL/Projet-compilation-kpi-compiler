/*
 * From Uiverse.io by Cybercom682 - https://uiverse.io/Cybercom682/empty-wolverine-58
 * MIT License, Copyright (c) Cybercom682
 */
import type { ReactNode } from "react";

export type AlertVariant = "success" | "info" | "warning" | "error";

export interface AlertCardProps {
  variant?: AlertVariant;
  title?: ReactNode;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}

export default function AlertCard({
  variant = "info",
  title,
  children,
  action,
  className,
}: AlertCardProps) {
  return (
    <div
      role="alert"
      className={["uiv-alert", `uiv-alert--${variant}`, className ?? ""]
        .filter(Boolean)
        .join(" ")}
    >
      <svg
        stroke="currentColor"
        viewBox="0 0 24 24"
        fill="none"
        className="uiv-alert-icon"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <path
          d="M13 16h-1v-4h1m0-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      </svg>
      <div className="uiv-alert-body">
        {title && <strong className="uiv-alert-title">{title}</strong>}
        <div className="uiv-alert-text">{children}</div>
      </div>
      {action && <div className="uiv-alert-actions">{action}</div>}
    </div>
  );
}
