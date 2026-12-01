import { useRef, useState, type KeyboardEvent, type PointerEvent, type RefObject } from "react";
import type { Point, Worksheet } from "../../api/types";
import {
  AVAILABLE, clampPoint, detectedRef, sectionColor, yAt, type Action, type Layout, type Tool,
} from "../../lib/worksheet";

type ToPhoto = (e: { clientX: number; clientY: number }) => Point;

const CORNERS = ["top left", "top right", "bottom right", "bottom left"];
const pct = (v: number, of: number) => `${(v / of) * 100}%`;

/** A draggable corner: mouse, touch, or arrow keys (Shift for bigger steps). */
function Handle({ p, ws, boxRef, label, color, onMove, toPhoto }: {
  p: Point;
  ws: Worksheet;
  boxRef: RefObject<HTMLDivElement | null>;
  label: string;
  color: string;
  onMove: (p: Point) => void;
  toPhoto: ToPhoto;
}) {
  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!dir) return;
    e.preventDefault();
    const screenPx = ws.width / (boxRef.current?.getBoundingClientRect().width || ws.width);
    const step = screenPx * (e.shiftKey ? 10 : 1);
    onMove(clampPoint([p[0] + dir[0]! * step, p[1] + dir[1]! * step], ws.width, ws.height));
  };
  return (
    <button
      type="button"
      aria-label={`${label}. Drag, or use the arrow keys, to move it.`}
      title={label}
      className="absolute z-10 size-4 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none rounded-full border-2
                 border-white shadow-[0_0_0_1px_rgba(0,0,0,0.5)] active:cursor-grabbing"
      style={{ left: pct(p[0], ws.width), top: pct(p[1], ws.height), background: color }}
      onPointerDown={(e) => {
        e.stopPropagation();
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId)) onMove(toPhoto(e));
      }}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={onKeyDown}
    />
  );
}

/**
 * The worksheet photo with everything you picked drawn over it. The overlay's coordinates are the
 * photo's own pixels (an SVG viewBox), so it lines up at any display size.
 */
export function PhotoCanvas({ ws, photoUrl, layout, tool, dispatch, setTool }: {
  ws: Worksheet;
  photoUrl: string;
  layout: Layout;
  tool: Tool;
  dispatch: (a: Action) => void;
  setTool: (t: Tool) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<Point | null>(null);
  const { width: W, height: H } = ws;

  const toPhoto: ToPhoto = (e) => {
    const r = box.current!.getBoundingClientRect();
    return clampPoint([((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H], W, H);
  };

  const onClick = (e: { clientX: number; clientY: number }) => {
    if (tool.kind === "lines") return;
    const p = toPhoto(e);
    if (tool.kind === "draw") {
      if (!tool.start) setTool({ kind: "draw", start: p });
      else {
        dispatch({ type: "drawLine", a: tool.start, b: p });
        setTool({ kind: "lines" });
      }
    } else if (tool.kind === "page") {
      dispatch({ type: "addPagePoint", p });
      if (layout.pageQuad.length + 1 >= 4) setTool({ kind: "lines" });
    } else {
      const frame = layout.frames.find((f) => f.id === tool.frameId);
      dispatch({ type: "addFramePoint", frameId: tool.frameId, p });
      if (!frame || frame.quad.length + 1 >= 4) setTool({ kind: "lines" });
    }
  };

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (tool.kind === "draw" && tool.start) setHover(toPhoto(e));
  };

  // Which section (if any) each line belongs to.
  const owner = new Map<string, number>();
  layout.sections.forEach((s, i) => s.lines.forEach((r) => owner.set(r, i)));
  const lines = [
    ...ws.lines.map((l) => ({ ref: detectedRef(l.index), x0: l.x0, x1: l.x1, k: l.k, name: `Line ${l.index + 1}` })),
    ...layout.drawn.map((l, i) => ({ ref: l.id, x0: l.x0, x1: l.x1, k: l.k, name: `Drawn line ${i + 1}` })),
  ];
  const picking = tool.kind === "lines";
  const quadPoints = (q: Point[]) => q.map((p) => p.join(",")).join(" ");

  return (
    <div
      ref={box}
      role="group"
      aria-label="Worksheet photo"
      onClick={onClick}
      onPointerMove={onPointerMove}
      onPointerLeave={() => setHover(null)}
      className={`relative select-none overflow-hidden rounded-md bg-white shadow-[0_12px_32px_-8px_rgba(60,40,10,0.28)]
                  ${picking ? "" : "cursor-crosshair"}`}
      style={{ aspectRatio: `${W} / ${H}` }}
    >
      <img src={photoUrl} alt="The worksheet page you uploaded" draggable={false}
           className="pointer-events-none absolute inset-0 size-full" />

      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 size-full">
        {layout.pageQuad.length > 0 && (
          layout.pageQuad.length === 4
            ? <polygon points={quadPoints(layout.pageQuad)} fill="rgba(43,58,143,0.07)" stroke="#2b3a8f"
                       strokeWidth={2} strokeDasharray="8 6" vectorEffect="non-scaling-stroke" pointerEvents="none" />
            : <polyline points={quadPoints(layout.pageQuad)} fill="none" stroke="#2b3a8f" strokeWidth={2}
                        strokeDasharray="8 6" vectorEffect="non-scaling-stroke" pointerEvents="none" />
        )}
        {layout.frames.map((f) => f.quad.length > 1 && (
          <polygon key={f.id} points={quadPoints(f.quad)} fill="rgba(192,38,211,0.08)" stroke="#c026d3"
                   strokeWidth={2} strokeDasharray="4 4" vectorEffect="non-scaling-stroke" pointerEvents="none" />
        ))}

        {lines.map(({ ref, x0, x1, k, name }) => {
          const i = owner.get(ref);
          const color = i === undefined ? AVAILABLE : sectionColor(i);
          const coords = { x1: x0, y1: yAt(k, x0), x2: x1, y2: yAt(k, x1) };
          return (
            <g key={ref} className="group">
              <line {...coords} stroke={color} strokeWidth={i === undefined ? 2 : 3.5}
                    strokeDasharray={i === undefined ? "7 5" : undefined} strokeLinecap="round"
                    opacity={i === undefined ? 0.75 : 1} vectorEffect="non-scaling-stroke" pointerEvents="none"
                    className="transition-[stroke-width] group-hover:[stroke-width:5]" />
              <line {...coords} stroke="transparent" strokeWidth={18} vectorEffect="non-scaling-stroke"
                    pointerEvents={picking ? "stroke" : "none"} className="cursor-pointer"
                    data-line={ref}
                    onClick={(e) => {
                      e.stopPropagation();
                      dispatch({ type: "toggleLine", ref });
                    }}>
                <title>{i === undefined ? `${name}: click to write on it` : `${name}: section ${i + 1}`}</title>
              </line>
            </g>
          );
        })}

        {tool.kind === "draw" && tool.start && (
          <>
            <circle cx={tool.start[0]} cy={tool.start[1]} r={5} fill={AVAILABLE} vectorEffect="non-scaling-stroke" />
            {hover && <line x1={tool.start[0]} y1={tool.start[1]} x2={hover[0]} y2={hover[1]} stroke={AVAILABLE}
                            strokeWidth={2} strokeDasharray="4 4" vectorEffect="non-scaling-stroke" pointerEvents="none" />}
          </>
        )}
      </svg>

      {/* Section numbers at the right end of their lines. */}
      {lines.map(({ ref, x1, k }) => {
        const i = owner.get(ref);
        return i === undefined ? null : (
          <span key={ref} aria-hidden="true"
                className="pointer-events-none absolute -translate-y-1/2 translate-x-1 rounded-full px-1.5 text-[10px]
                           font-semibold leading-4 text-white"
                style={{ left: pct(x1, W), top: pct(yAt(k, x1), H), background: sectionColor(i) }}>
            {i + 1}
          </span>
        );
      })}

      {layout.pageQuad.map((p, i) => (
        <Handle key={`page-${i}`} p={p} ws={ws} boxRef={box} toPhoto={toPhoto} color="#2b3a8f"
                label={layout.pageQuad.length === 4 ? `Page corner, ${CORNERS[i]}` : `Page corner ${i + 1}`}
                onMove={(q) => dispatch({ type: "movePagePoint", i, p: q })} />
      ))}
      {layout.frames.flatMap((f) => f.quad.map((p, i) => (
        <Handle key={`${f.id}-${i}`} p={p} ws={ws} boxRef={box} toPhoto={toPhoto} color="#c026d3"
                label={`${f.name}, corner ${f.quad.length === 4 ? CORNERS[i] : i + 1}`}
                onMove={(q) => dispatch({ type: "moveFramePoint", frameId: f.id, i, p: q })} />
      )))}
    </div>
  );
}
