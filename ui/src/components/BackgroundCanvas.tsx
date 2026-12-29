import { useEffect, useId, useState } from "react";
import "./BackgroundCanvas.css";

export interface BackgroundCanvasProps {
  /** Manually pause all ambient animations (also auto-pauses when tab is hidden). */
  paused?: boolean;
  /** Visual prominence of the ambient drafting telemetry layer. Defaults to "subtle". */
  intensity?: "subtle" | "calm";
  /** Optional additional className applied to the root fixed container. */
  className?: string;
}

interface BarSpec {
  x: number;
  y: number;
  height: number;
  accent?: boolean;
  delayClass: string;
}

interface TrendNodeSpec {
  cx: number;
  cy: number;
  nodeClass: string;
  haloClass?: string;
}

const KPI_BARS: readonly BarSpec[] = [
  { x: 128, y: 830, height: 74, delayClass: "bgc-bar-d1" },
  { x: 172, y: 786, height: 118, delayClass: "bgc-bar-d2" },
  { x: 216, y: 808, height: 96, delayClass: "bgc-bar-d3" },
  { x: 260, y: 748, height: 156, accent: true, delayClass: "bgc-bar-d4" },
  { x: 304, y: 772, height: 132, delayClass: "bgc-bar-d5" },
  { x: 348, y: 716, height: 188, accent: true, delayClass: "bgc-bar-d6" },
  { x: 392, y: 740, height: 164, delayClass: "bgc-bar-d7" },
  { x: 436, y: 690, height: 214, accent: true, delayClass: "bgc-bar-d8" },
];

const TREND_PRIMARY_PATH =
  "M 584 862 " +
  "C 640 854, 682 824, 732 818 " +
  "C 782 812, 830 842, 880 836 " +
  "C 936 829, 982 746, 1036 728 " +
  "C 1090 710, 1142 764, 1196 754 " +
  "C 1254 743, 1300 644, 1356 618 " +
  "C 1412 592, 1464 562, 1516 548";

const TREND_AREA_PATH = `${TREND_PRIMARY_PATH} L 1516 904 L 584 904 Z`;

const TREND_SECONDARY_PATH =
  "M 584 884 " +
  "C 648 878, 708 866, 768 858 " +
  "C 832 849, 892 802, 956 796 " +
  "C 1020 790, 1084 816, 1148 808 " +
  "C 1212 800, 1274 724, 1338 706 " +
  "C 1400 688, 1458 674, 1516 668";

const TREND_NODES: readonly TrendNodeSpec[] = [
  { cx: 732, cy: 818, nodeClass: "bgc-node-1", haloClass: "bgc-halo-1" },
  { cx: 880, cy: 836, nodeClass: "bgc-node-2" },
  { cx: 1036, cy: 728, nodeClass: "bgc-node-3", haloClass: "bgc-halo-3" },
  { cx: 1196, cy: 754, nodeClass: "bgc-node-4" },
  { cx: 1356, cy: 618, nodeClass: "bgc-node-5", haloClass: "bgc-halo-5" },
  { cx: 1516, cy: 548, nodeClass: "bgc-node-6", haloClass: "bgc-halo-6" },
];

const TREND_DROPLINES: readonly { x: number; yTop: number }[] = [
  { x: 1036, yTop: 734 },
  { x: 1356, yTop: 624 },
  { x: 1516, yTop: 554 },
];

const TREND_X_TICKS: readonly number[] = [
  640, 760, 880, 1000, 1120, 1240, 1360, 1480,
];

const BAR_GUIDE_YS: readonly number[] = [708, 756, 804, 852];

const REGISTRATION_MARKS: readonly { x: number; y: number }[] = [
  { x: 160, y: 160 },
  { x: 1440, y: 160 },
  { x: 160, y: 840 },
  { x: 1440, y: 840 },
  { x: 800, y: 80 },
  { x: 800, y: 920 },
];

export function BackgroundCanvas({
  paused = false,
  intensity = "subtle",
  className,
}: BackgroundCanvasProps) {
  const uid = useId().replace(/:/g, "");
  const gridPatternId = `bgc-grid-${uid}`;
  const gridMaskGradId = `bgc-mask-grad-${uid}`;
  const gridMaskId = `bgc-grid-mask-${uid}`;
  const areaGradId = `bgc-area-grad-${uid}`;

  const [isTabHidden, setIsTabHidden] = useState<boolean>(
    () => typeof document !== "undefined" && document.visibilityState === "hidden",
  );

  useEffect(() => {
    const handleVisibilityChange = () => {
      setIsTabHidden(document.visibilityState === "hidden");
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  const isPaused = paused || isTabHidden;
  const rootClassName = className ? `bg-canvas ${className}` : "bg-canvas";

  return (
    <div
      className={rootClassName}
      data-paused={isPaused ? "true" : "false"}
      data-intensity={intensity}
      aria-hidden="true"
    >
      <svg
        className="bg-canvas__svg"
        viewBox="0 0 1600 1000"
        preserveAspectRatio="xMidYMid slice"
        focusable="false"
      >
        <defs>
          {/* Architectural 80x80 drafting coordinate grid */}
          <pattern
            id={gridPatternId}
            width="80"
            height="80"
            patternUnits="userSpaceOnUse"
          >
            <path
              className="bgc-grid-line"
              d="M 80 0 L 0 0 0 80"
              strokeWidth="1"
            />
            <path
              className="bgc-grid-cross"
              d="M 38 40 H 42 M 40 38 V 42"
            />
          </pattern>

          {/* Soft vignette mask keeping central reading zone serene */}
          <radialGradient
            id={gridMaskGradId}
            cx="50%"
            cy="48%"
            r="56%"
            fx="50%"
            fy="48%"
          >
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.22" />
            <stop offset="52%" stopColor="#ffffff" stopOpacity="0.45" />
            <stop offset="86%" stopColor="#ffffff" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0.55" />
          </radialGradient>

          <mask id={gridMaskId}>
            <rect width="1600" height="1000" fill={`url(#${gridMaskGradId})`} />
          </mask>

          {/* Soft vertical gradient beneath the primary trend curve */}
          <linearGradient id={areaGradId} x1="0" y1="0" x2="0" y2="1">
            <stop
              offset="0%"
              stopColor="var(--bgc-stroke-primary)"
              stopOpacity="0.95"
            />
            <stop
              offset="65%"
              stopColor="var(--bgc-stroke-primary)"
              stopOpacity="0.22"
            />
            <stop
              offset="100%"
              stopColor="var(--bgc-stroke-primary)"
              stopOpacity="0"
            />
          </linearGradient>
        </defs>

        {/* Layer 0: Static Coordinate Grid & Architectural Registration Marks */}
        <g className="bgc-grid-layer" mask={`url(#${gridMaskId})`}>
          <rect width="1600" height="1000" fill={`url(#${gridPatternId})`} />
          {REGISTRATION_MARKS.map(({ x, y }) => (
            <path
              key={`${x}-${y}`}
              className="bgc-reg-mark"
              d={`M ${x - 6} ${y} H ${x + 6} M ${x} ${y - 6} V ${y + 6}`}
            />
          ))}
        </g>

        {/* Layer 4: Upper-Left Peripheral Telemetry Micro-Cluster (15s cycle) */}
        <g className="bgc-ul-layer">
          {/* Corner framing brackets */}
          <path
            className="bgc-stroke-secondary bgc-ul-bracket"
            pathLength={100}
            d="M 82 116 V 82 H 116"
          />
          <path
            className="bgc-stroke-secondary bgc-ul-bracket"
            pathLength={100}
            d="M 392 224 V 258 H 358"
          />

          {/* Twin concentric radial KPI indicator rings */}
          <circle
            className="bgc-track-static"
            cx="146"
            cy="152"
            r="32"
            strokeWidth="1.8"
          />
          <circle
            className="bgc-ul-ring-outer"
            cx="146"
            cy="152"
            r="32"
            transform="rotate(-90 146 152)"
            pathLength={100}
          />
          <circle
            className="bgc-track-static"
            cx="146"
            cy="152"
            r="21"
            strokeWidth="1.45"
          />
          <circle
            className="bgc-ul-ring-inner"
            cx="146"
            cy="152"
            r="21"
            transform="rotate(-90 146 152)"
            pathLength={100}
          />

          {/* Stepped KPI trend line & endpoint nodes */}
          <path
            className="bgc-stroke-primary bgc-ul-step-line"
            pathLength={100}
            d="M 206 184 H 242 V 162 H 282 V 170 H 322 V 134 H 362 V 118 H 386"
          />
          <g className="bgc-ul-node">
            <circle cx="242" cy="162" r="3" />
          </g>
          <g className="bgc-ul-node">
            <circle cx="322" cy="134" r="3" />
          </g>
          <g className="bgc-ul-node">
            <circle cx="386" cy="118" r="3.4" />
          </g>

          {/* Subtle drafting baseline */}
          <path
            className="bgc-stroke-secondary bgc-ul-baseline"
            pathLength={100}
            d="M 206 206 H 386 M 242 203 V 209 M 282 203 V 209 M 322 203 V 209 M 362 203 V 209"
          />
        </g>

        {/* Layer 1: Upper-Right KPI Card Wireframe & Radial Gauge (17s cycle) */}
        <g className="bgc-kpi-card-layer">
          {/* Wireframe card outline */}
          <path
            className="bgc-stroke-secondary bgc-kpi-frame"
            pathLength={100}
            d="M 1136 80 H 1490 Q 1502 80 1502 92 V 326 Q 1502 338 1490 338 H 1136 Q 1124 338 1124 326 V 92 Q 1124 80 1136 80 Z"
          />

          {/* Blueprint corner ticks */}
          <path
            className="bgc-stroke-primary bgc-kpi-bracket"
            pathLength={100}
            d="M 1114 92 H 1124 M 1136 70 V 80 M 1502 326 H 1512 M 1490 338 V 348"
          />

          {/* Minimalist card header divider & title placeholder bars */}
          <path
            className="bgc-stroke-secondary bgc-kpi-header-line"
            pathLength={100}
            d="M 1148 122 H 1478 M 1148 102 H 1244 M 1426 102 H 1478"
          />

          {/* Radial KPI gauge */}
          <circle className="bgc-gauge-ticks" cx="1216" cy="228" r="62" />
          <circle className="bgc-gauge-track" cx="1216" cy="228" r="50" />
          <circle
            className="bgc-gauge-arc"
            cx="1216"
            cy="228"
            r="50"
            transform="rotate(-90 1216 228)"
            pathLength={100}
          />
          <circle
            className="bgc-gauge-inner-ring"
            cx="1216"
            cy="228"
            r="36"
            transform="rotate(-90 1216 228)"
            pathLength={100}
          />
          <g className="bgc-gauge-center-dot">
            <circle cx="1216" cy="228" r="3" />
          </g>

          {/* Horizontal KPI ratio bars (scaleX from left edge) */}
          <line
            className="bgc-kpi-hbar-track"
            x1="1304"
            y1="168"
            x2="1474"
            y2="168"
          />
          <g className="bgc-kpi-hbar-fill-wrap">
            <rect
              className="bgc-kpi-hbar-fill"
              x="1302"
              y="166"
              width="126"
              height="4"
              rx="2"
            />
          </g>

          <line
            className="bgc-kpi-hbar-track"
            x1="1304"
            y1="194"
            x2="1474"
            y2="194"
          />
          <g className="bgc-kpi-hbar-fill-wrap bgc-kpi-hbar-fill-wrap--2">
            <rect
              className="bgc-kpi-hbar-fill bgc-kpi-hbar-fill--secondary"
              x="1302"
              y="192"
              width="92"
              height="4"
              rx="2"
            />
          </g>

          {/* Mini sparkline inside the KPI card */}
          <path
            className="bgc-stroke-primary bgc-kpi-sparkline"
            pathLength={100}
            d="M 1302 284 C 1326 280, 1336 258, 1358 262 C 1380 266, 1396 236, 1422 242 C 1446 248, 1456 220, 1476 216"
          />
          <g className="bgc-kpi-spark-dot">
            <circle cx="1476" cy="216" r="3.5" />
          </g>
        </g>

        {/* Layer 2: Lower-Left Rising KPI Bar Chart Silhouette (19s cycle) */}
        <g className="bgc-bars-layer">
          {/* Coordinate L-axis */}
          <path
            className="bgc-stroke-secondary bgc-bar-axis"
            pathLength={100}
            d="M 96 660 V 904 H 492"
          />

          {/* Faint horizontal drafting guides */}
          {BAR_GUIDE_YS.map((y) => (
            <line
              key={y}
              className="bgc-bar-guide"
              x1="90"
              y1={y}
              x2="488"
              y2={y}
            />
          ))}

          {/* 8 KPI columns rising smoothly via transform: scaleY (origin bottom) */}
          {KPI_BARS.map((bar) => (
            <g
              key={bar.x}
              className={`bgc-bar-wrap ${bar.accent ? "bgc-bar-wrap--accent" : ""} ${bar.delayClass}`}
            >
              <rect
                className={
                  bar.accent ? "bgc-bar-rect bgc-bar-rect--accent" : "bgc-bar-rect"
                }
                x={bar.x}
                y={bar.y}
                width="26"
                height={bar.height}
                rx="2.5"
              />
            </g>
          ))}

          {/* Target KPI threshold rule & peak indicator */}
          <path
            className="bgc-stroke-primary bgc-bar-target-line"
            pathLength={100}
            d="M 96 724 H 484"
          />
          <g className="bgc-bar-peak-marker">
            <circle cx="449" cy="690" r="3.8" />
          </g>
        </g>

        {/* Layer 3: Sweeping Bezier Trend Chart, Area Fill & Data Nodes (22s cycle) */}
        <g className="bgc-trend-layer">
          {/* Drafting baseline & x-axis ticks */}
          <path
            className="bgc-stroke-secondary bgc-trend-baseline"
            pathLength={100}
            d="M 580 904 H 1524"
          />
          <g className="bgc-trend-ticks">
            {TREND_X_TICKS.map((x) => (
              <line key={x} x1={x} y1="900" x2={x} y2="910" />
            ))}
          </g>

          {/* Soft gradient area silhouette beneath the primary curve */}
          <path
            className="bgc-trend-area"
            d={TREND_AREA_PATH}
            fill={`url(#${areaGradId})`}
          />

          {/* Secondary comparison trend line */}
          <path
            className="bgc-stroke-secondary bgc-trend-secondary"
            pathLength={100}
            d={TREND_SECONDARY_PATH}
          />

          {/* Projection drop-lines from key peaks to baseline */}
          {TREND_DROPLINES.map(({ x, yTop }) => (
            <path
              key={x}
              className="bgc-stroke-secondary bgc-trend-dropline"
              pathLength={100}
              d={`M ${x} ${yTop} V 904`}
            />
          ))}

          {/* Primary smooth Bezier KPI trend curve */}
          <path
            className="bgc-stroke-primary bgc-trend-primary"
            pathLength={100}
            d={TREND_PRIMARY_PATH}
          />

          {/* Glowing/pulsing telemetry data point nodes along the curve */}
          {TREND_NODES.map(({ cx, cy, nodeClass, haloClass }) => (
            <g key={`${cx}-${cy}`}>
              {haloClass ? (
                <g className={`bgc-node-halo ${haloClass}`}>
                  <circle cx={cx} cy={cy} r="9" />
                </g>
              ) : null}
              <g className={`bgc-node-wrap ${nodeClass}`}>
                <circle className="bgc-node-core" cx={cx} cy={cy} r="4.2" />
              </g>
            </g>
          ))}
        </g>
      </svg>

      {/* Optical frosted blur veil separating ambient KPI animations from foreground UI */}
      <div className="bg-blur-veil" aria-hidden="true" />
    </div>
  );
}
