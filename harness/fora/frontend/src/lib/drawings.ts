export const DRAW_CANVAS_WIDTH = 860;
export const DRAW_CANVAS_HEIGHT = 460;
export const DRAW_BACKGROUND = "#0b0b0b";
export const DRAW_MENTION_PREFIX = "draw:";

export type DrawScope = "workspace" | "project" | "focus" | "session";
export type DrawTool = "pen" | "rectangle" | "circle" | "line" | "arrow" | "eraser";
export type DrawShapeType = DrawTool;

export interface DrawShape {
  id: string;
  type: DrawShapeType;
  color: string;
  stroke_width: number;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  cx?: number;
  cy?: number;
  rx?: number;
  ry?: number;
  x1?: number;
  y1?: number;
  x2?: number;
  y2?: number;
  points?: Array<[number, number]>;
}

export interface DrawingRecord {
  id: string;
  name: string;
  scope: DrawScope;
  project_id: string | null;
  focus_id: string | null;
  session_id: string | null;
  pinned: boolean;
  width: number;
  height: number;
  background: string;
  shapes: DrawShape[];
  created_at: string;
  updated_at: string;
  mention: string;
  preview_available?: boolean;
}

export interface DrawFilterState {
  projectId: string;
  focusId: string;
  sessionId: string;
}

export const DRAW_FILTER_ALL = "all";

export function mentionDrawing(id: string): string {
  const token = String(id || "").trim();
  if (!token) return "";
  return token.startsWith(DRAW_MENTION_PREFIX) ? token : `${DRAW_MENTION_PREFIX}${token}`;
}

export function parseDrawingMention(value: string): string | null {
  const token = String(value || "")
    .trim()
    .replace(/^@+/, "")
    .replace(/^"|"$/g, "");
  if (token.startsWith(DRAW_MENTION_PREFIX)) {
    const id = token.slice(DRAW_MENTION_PREFIX.length).trim();
    return id || null;
  }
  if (token.startsWith("drw_")) return token;
  return null;
}

export function inferDrawScope(filter: DrawFilterState): DrawScope {
  if (filter.sessionId && filter.sessionId !== DRAW_FILTER_ALL) return "session";
  if (filter.focusId && filter.focusId !== DRAW_FILTER_ALL) return "focus";
  if (filter.projectId && filter.projectId !== DRAW_FILTER_ALL) return "project";
  return "workspace";
}

export function drawingMatchesFilter(
  drawing: Pick<DrawingRecord, "project_id" | "focus_id" | "session_id">,
  filter: DrawFilterState,
  focusSessionIds: string[] = [],
): boolean {
  if (filter.sessionId && filter.sessionId !== DRAW_FILTER_ALL) {
    return drawing.session_id === filter.sessionId;
  }
  if (filter.focusId && filter.focusId !== DRAW_FILTER_ALL) {
    if (drawing.focus_id === filter.focusId) return true;
    return Boolean(drawing.session_id && focusSessionIds.includes(drawing.session_id));
  }
  if (filter.projectId && filter.projectId !== DRAW_FILTER_ALL) {
    return drawing.project_id === filter.projectId;
  }
  return true;
}

export function scopeLabel(scope: DrawScope): string {
  if (scope === "session") return "session";
  if (scope === "focus") return "focus";
  if (scope === "project") return "project";
  return "workspace";
}

function newShapeId(): string {
  return `shp_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

export function makeShape(partial: Omit<DrawShape, "id"> & { id?: string }): DrawShape {
  return {
    id: partial.id || newShapeId(),
    type: partial.type,
    color: partial.color || "#ffffff",
    stroke_width: partial.stroke_width || 3,
    x: partial.x,
    y: partial.y,
    w: partial.w,
    h: partial.h,
    cx: partial.cx,
    cy: partial.cy,
    rx: partial.rx,
    ry: partial.ry,
    x1: partial.x1,
    y1: partial.y1,
    x2: partial.x2,
    y2: partial.y2,
    points: partial.points,
  };
}

function applyStroke(ctx: CanvasRenderingContext2D, color: string, width: number, cap: CanvasLineCap = "round") {
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = width;
  ctx.lineCap = cap;
  ctx.lineJoin = cap === "square" ? "miter" : "round";
}

function validPoints(points: unknown): Array<[number, number]> {
  if (!Array.isArray(points)) return [];
  return points.filter(
    (point): point is [number, number] => Array.isArray(point) && Number.isFinite(point[0]) && Number.isFinite(point[1]),
  );
}

export function paintShape(ctx: CanvasRenderingContext2D, shape: DrawShape, background = DRAW_BACKGROUND) {
  if (!shape || typeof shape !== "object") return;
  const width = Math.max(1, shape.stroke_width || 3);
  if (shape.type === "eraser") {
    applyStroke(ctx, background, Math.max(width * 4, 16));
    const points = validPoints(shape.points);
    if (points.length === 0) return;
    ctx.beginPath();
    ctx.moveTo(points[0][0], points[0][1]);
    for (const point of points.slice(1)) ctx.lineTo(point[0], point[1]);
    ctx.stroke();
    return;
  }

  applyStroke(ctx, shape.color || "#ffffff", width, shape.type === "rectangle" ? "square" : "round");

  if (shape.type === "rectangle") {
    ctx.strokeRect(shape.x ?? 0, shape.y ?? 0, shape.w ?? 0, shape.h ?? 0);
    return;
  }
  if (shape.type === "circle") {
    ctx.beginPath();
    ctx.ellipse(shape.cx ?? 0, shape.cy ?? 0, Math.max(shape.rx ?? 0.1, 0.1), Math.max(shape.ry ?? 0.1, 0.1), 0, 0, Math.PI * 2);
    ctx.stroke();
    return;
  }
  if (shape.type === "line") {
    ctx.beginPath();
    ctx.moveTo(shape.x1 ?? 0, shape.y1 ?? 0);
    ctx.lineTo(shape.x2 ?? 0, shape.y2 ?? 0);
    ctx.stroke();
    return;
  }
  if (shape.type === "arrow") {
    const x1 = shape.x1 ?? 0;
    const y1 = shape.y1 ?? 0;
    const x2 = shape.x2 ?? 0;
    const y2 = shape.y2 ?? 0;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
    const angle = Math.atan2(y2 - y1, x2 - x1);
    const headLen = Math.max(14, width * 3.5);
    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
    ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
    ctx.closePath();
    ctx.fill();
    return;
  }
  const points = validPoints(shape.points);
  if (points.length === 0) return;
  ctx.beginPath();
  ctx.moveTo(points[0][0], points[0][1]);
  for (const point of points.slice(1)) ctx.lineTo(point[0], point[1]);
  ctx.stroke();
}

export function renderShapesToCanvas(
  canvas: HTMLCanvasElement,
  shapes: DrawShape[],
  background = DRAW_BACKGROUND,
) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.fillStyle = background;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  for (const shape of shapes) paintShape(ctx, shape, background);
}

export async function shapesToPngFile(shapes: DrawShape[], filename: string): Promise<File | null> {
  if (typeof document === "undefined") return null;
  const canvas = document.createElement("canvas");
  canvas.width = DRAW_CANVAS_WIDTH;
  canvas.height = DRAW_CANVAS_HEIGHT;
  renderShapesToCanvas(canvas, shapes);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) return null;
  return new File([blob], filename, { type: "image/png" });
}

export function drawingToTab(record: DrawingRecord) {
  return {
    id: record.id,
    name: record.name,
    imageDataUrl: null as string | null,
    isPinned: record.pinned,
    scope: record.scope,
    project_id: record.project_id,
    focus_id: record.focus_id,
    session_id: record.session_id,
    shapes: Array.isArray(record.shapes)
      ? record.shapes.map((shape) => shape && typeof shape === "object"
          ? {
              ...shape,
              points: Array.isArray(shape.points)
                ? shape.points.map((point) => Array.isArray(point) ? [point[0], point[1]] as [number, number] : point)
                : shape.points,
            }
          : shape)
      : [],
    selected: false,
    persisted: true,
  };
}
