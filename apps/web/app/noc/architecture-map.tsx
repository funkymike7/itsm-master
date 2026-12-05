"use client";

import { useCallback, useMemo, useRef, useState } from "react";

import { laneFill, layerTitle, nodeChrome } from "@/lib/architecture-chrome";
import { elbowPath, layoutArchitecture } from "@/lib/architecture-layout";
import type { ImpactTreeNode } from "@/lib/impact-tree";

const MIN_SCALE = 0.35;
const MAX_SCALE = 2.4;
const ZOOM_STEP = 1.2;
const PAN_STEP = 96;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function fit(text: string, max: number): string {
  if (text.length <= max) {
    return text;
  }
  return `${text.slice(0, Math.max(1, max - 1))}…`;
}

export function ArchitectureMap({ nodes }: { nodes: ImpactTreeNode[] }) {
  const layout = useMemo(() => layoutArchitecture(nodes), [nodes]);
  const [scale, setScale] = useState(1);
  const [tx, setTx] = useState(16);
  const [ty, setTy] = useState(12);
  const drag = useRef<{ x: number; y: number; tx: number; ty: number } | null>(null);

  const zoomBy = useCallback((factor: number) => {
    setScale((current) => clamp(current * factor, MIN_SCALE, MAX_SCALE));
  }, []);

  const panBy = useCallback((dx: number, dy: number) => {
    setTx((current) => current + dx);
    setTy((current) => current + dy);
  }, []);

  const reset = useCallback(() => {
    setScale(1);
    setTx(16);
    setTy(12);
  }, []);

  if (layout.nodes.length === 0) {
    return <p className="text-sm text-muted-foreground">No architecture nodes.</p>;
  }

  const classes = [...new Set(layout.nodes.map((node) => node.ci_class))];

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2" role="toolbar" aria-label="Architecture map controls">
        <MapButton onClick={() => zoomBy(ZOOM_STEP)}>Zoom in</MapButton>
        <MapButton onClick={() => zoomBy(1 / ZOOM_STEP)}>Zoom out</MapButton>
        <MapButton onClick={() => panBy(-PAN_STEP, 0)}>Move left</MapButton>
        <MapButton onClick={() => panBy(PAN_STEP, 0)}>Move right</MapButton>
        <MapButton onClick={() => panBy(0, -PAN_STEP)}>Move up</MapButton>
        <MapButton onClick={() => panBy(0, PAN_STEP)}>Move down</MapButton>
        <MapButton onClick={reset}>Reset</MapButton>
      </div>
      <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground">
        {classes.map((ciClass) => (
          <li key={ciClass} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-3 w-3 rounded-sm border border-primary"
              style={{ background: laneFill(ciClass) }}
            />
            {layerTitle(ciClass)}
            <span>({ciClass})</span>
          </li>
        ))}
      </ul>
      <div
        className="h-[32rem] cursor-grab overflow-hidden rounded-md border border-primary bg-muted active:cursor-grabbing"
        data-architecture-map="true"
        tabIndex={0}
        role="application"
        aria-label="Service architecture map. Zoom and pan to move. Node names stay visible."
        onWheel={(event) => {
          event.preventDefault();
          zoomBy(event.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP);
        }}
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, tx, ty };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (!drag.current) {
            return;
          }
          setTx(drag.current.tx + (event.clientX - drag.current.x));
          setTy(drag.current.ty + (event.clientY - drag.current.y));
        }}
        onPointerUp={() => {
          drag.current = null;
        }}
        onKeyDown={(event) => {
          if (event.key === "+" || event.key === "=") {
            event.preventDefault();
            zoomBy(ZOOM_STEP);
          } else if (event.key === "-" || event.key === "_") {
            event.preventDefault();
            zoomBy(1 / ZOOM_STEP);
          } else if (event.key === "ArrowLeft") {
            event.preventDefault();
            panBy(-PAN_STEP, 0);
          } else if (event.key === "ArrowRight") {
            event.preventDefault();
            panBy(PAN_STEP, 0);
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            panBy(0, -PAN_STEP);
          } else if (event.key === "ArrowDown") {
            event.preventDefault();
            panBy(0, PAN_STEP);
          } else if (event.key === "0") {
            event.preventDefault();
            reset();
          }
        }}
      >
        <svg
          className="h-full w-full"
          role="img"
          aria-label="Configuration item relationships by layer"
        >
          <defs>
            <pattern id="arch-grid" width="24" height="24" patternUnits="userSpaceOnUse">
              <path
                d="M 24 0 L 0 0 0 24"
                fill="none"
                stroke="var(--border)"
                strokeWidth={0.8}
              />
            </pattern>
            <marker
              id="arch-arrow"
              markerWidth="9"
              markerHeight="9"
              refX="8"
              refY="4.5"
              orient="auto"
            >
              <path d="M 0 0 L 9 4.5 L 0 9 z" fill="var(--primary)" />
            </marker>
          </defs>
          <rect width="100%" height="100%" fill="url(#arch-grid)" />
          <g transform={`translate(${tx} ${ty}) scale(${scale})`}>
            {layout.columns.map((column) => (
              <g key={`lane-${column.depth}`}>
                <rect
                  x={column.x}
                  y={0}
                  width={column.width}
                  height={Math.max(layout.height, 160)}
                  rx={10}
                  fill={laneFill(column.ci_class)}
                  opacity={0.55}
                />
                <text
                  x={column.x + 14}
                  y={22}
                  fill="var(--primary)"
                  fontSize={13}
                  fontWeight={600}
                  fontFamily="IBM Plex Sans, ui-sans-serif, sans-serif"
                >
                  {column.label}
                </text>
              </g>
            ))}
            {layout.edges.map((edge) => (
              <path
                key={`${edge.from}-${edge.to}`}
                d={elbowPath(edge)}
                fill="none"
                stroke="var(--primary)"
                strokeWidth={2.25}
                markerEnd="url(#arch-arrow)"
              />
            ))}
            {layout.nodes.map((node, index) => {
              const chrome = nodeChrome(node.ci_class);
              const clipId = `arch-node-${index}`;
              return (
                <g key={node.id} transform={`translate(${node.x} ${node.y})`}>
                  <title>
                    {node.display_id} {node.name} {node.ci_class}
                  </title>
                  <defs>
                    <clipPath id={clipId}>
                      <rect width={node.width} height={node.height} rx={8} />
                    </clipPath>
                  </defs>
                  <g clipPath={`url(#${clipId})`}>
                    <rect width={node.width} height={node.height} fill={chrome.fill} />
                    <rect width={node.width} height={28} fill={chrome.header} />
                    <rect width={6} height={node.height} fill={chrome.bar} />
                  </g>
                  <rect
                    width={node.width}
                    height={node.height}
                    rx={8}
                    fill="none"
                    stroke="var(--primary)"
                    strokeWidth={1.5}
                  />
                  <text
                    x={16}
                    y={18}
                    fill={chrome.headerInk}
                    fontSize={12}
                    fontFamily="IBM Plex Mono, ui-monospace, monospace"
                  >
                    {fit(node.display_id, 22)}
                  </text>
                  <text
                    x={16}
                    y={50}
                    fill="var(--foreground)"
                    fontSize={13}
                    fontFamily="IBM Plex Sans, ui-sans-serif, sans-serif"
                  >
                    {fit(node.name, 28)}
                  </text>
                  <text
                    x={16}
                    y={70}
                    fill="var(--muted-foreground)"
                    fontSize={12}
                    fontFamily="IBM Plex Sans, ui-sans-serif, sans-serif"
                  >
                    {fit(node.ci_class, 28)}
                  </text>
                  <text
                    x={16}
                    y={86}
                    fill="var(--primary)"
                    fontSize={11}
                    fontFamily="IBM Plex Sans, ui-sans-serif, sans-serif"
                  >
                    {layerTitle(node.ci_class)}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>
      </div>
      <p className="text-xs text-muted-foreground">
        Bounded CMDB impact tree, left to right by layer. Ink-navy cards, class fills, IBM Plex
        labels. Zoom and pan locally. Not Grafana. Not a live mesh.
      </p>
    </div>
  );
}

function MapButton({
  children,
  onClick,
}: {
  children: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex h-9 items-center rounded-md border border-primary bg-card px-3 text-sm text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {children}
    </button>
  );
}
