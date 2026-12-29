/*
 * From Uiverse.io by Nawsome - https://uiverse.io/Nawsome/light-husky-91
 * MIT License, Copyright (c) Nawsome
 */

export interface SkeletonLoaderProps {
  ariaLabel?: string;
  className?: string;
}

export default function SkeletonLoader({
  ariaLabel = "Chargement en cours",
  className,
}: SkeletonLoaderProps) {
  return (
    <div
      className={className ? `uiv-loader ${className}` : "uiv-loader"}
      role="status"
      aria-busy="true"
      aria-label={ariaLabel}
    >
      <div className="uiv-loader-wrapper" aria-hidden="true">
        <div className="uiv-loader-circle" />
        <div className="uiv-loader-line-1" />
        <div className="uiv-loader-line-2" />
        <div className="uiv-loader-line-3" />
        <div className="uiv-loader-line-4" />
      </div>
    </div>
  );
}
