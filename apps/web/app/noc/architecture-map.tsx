"use client";

import { useCallback, useMemo, useRef, useState } from "react";

import { layoutArchitecture } from "@/lib/architecture-layout";
import type { ImpactTreeNode } from "@/lib/impact-tree";

const MIN_SCALE = 0.35;
const MAX_SCALE = 2.4;
const ZOOM_STEP = 1.2;
const PAN_STEP = 96;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function ArchitectureMap({ nodes }: { nodes: ImpactTreeNode[] }) {
  const layout = useMemo(() => layoutArchitecture(nodes), [nodes]);
  const [scale, setScale] = useState(1);
  const [tx, setTx] = useState(24);
  const [ty, setTy] = useState(24);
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
    setTx(24);
    setTy(24);
  }, []);

  if (layout.nodes.length === 0) {
    return <p className="text-sm text-muted-foreground">No architecture nodes.</p>;
  }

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
      <div
        className="h-[28rem] cursor-grab overflow-hidden rounded-md border border-border bg-card active:cursor-grabbing"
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
          aria-label="Configuration item relationships"
        >
          <g transform={`translate(${tx} ${ty}) scale(${scale})`}>
            {layout.edges.map((edge) => (
              <line
                key={`${edge.from}-${edge.to}`}
                x1={edge.x1}
                y1={edge.y1}
                x2={edge.x2}
                y2={edge.y2}
                stroke="var(--border)"
                strokeWidth={1.5}
              />
            ))}
            {layout.nodes.map((node) => (
              <g key={node.id} transform={`translate(${node.x} ${node.y})`}>
                <rect
                  width={node.width}
                  height={node.height}
                  rx={8}
                  fill="var(--card)"
                  stroke="var(--border)"
                  strokeWidth={1}
                />
                <text
                  x={12}
                  y={22}
                  fill="var(--foreground)"
                  fontSize={12}
                  fontFamily="IBM Plex Mono, ui-monospace, monospace"
                >
                  {node.display_id}
                </text>
                <text x={12} y={40} fill="var(--foreground)" fontSize={12}>
                  {node.name}
                </text>
                <text x={12} y={54} fill="var(--muted-foreground)" fontSize={11}>
                  {node.ci_class}
                </text>
              </g>
            ))}
          </g>
        </svg>
      </div>
      <p className="text-xs text-muted-foreground">
        Bounded CMDB impact tree. Zoom and pan locally. Not Grafana. Not a live mesh.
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
      className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {children}
    </button>
  );
}
