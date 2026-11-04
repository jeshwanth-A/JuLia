import type { LetterNode } from "./letterRuntime";

export const LETTER_CARD_W = 196;
export const LETTER_CARD_H = 126;
export const LETTER_GAP_X = 22;
export const LETTER_GAP_Y = 52;
export const LETTER_PAD = 24;

export type PlacedLetterNode = {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  role: string;
  status: string;
  heading: string;
  title: string;
  summary: string;
  boss_id: string | null;
  model_token?: string;
  thinking?: string;
};

export type LetterTreeEdge = { from: string; to: string };

export type LetterTreeLayout = {
  nodes: PlacedLetterNode[];
  edges: LetterTreeEdge[];
  width: number;
  height: number;
};

function kidsOf(nodes: LetterNode[]): Record<string, string[]> {
  const ids = new Set(nodes.map((node) => node.id));
  const children: Record<string, string[]> = {};
  for (const node of nodes) {
    children[node.id] = [];
  }
  for (const node of nodes) {
    if (node.boss_id && ids.has(node.boss_id)) {
      children[node.boss_id].push(node.id);
    }
  }
  return children;
}

function subtreeWidth(
  id: string,
  children: Record<string, string[]>,
  memo: Record<string, number>,
  visiting: Set<string> = new Set(),
): number {
  if (memo[id] != null) {
    return memo[id];
  }
  if (visiting.has(id)) {
    return LETTER_CARD_W;
  }
  const kids = children[id] || [];
  if (kids.length === 0) {
    memo[id] = LETTER_CARD_W;
    return LETTER_CARD_W;
  }
  visiting.add(id);
  let total = 0;
  kids.forEach((kid, index) => {
    total += subtreeWidth(kid, children, memo, visiting);
    if (index) {
      total += LETTER_GAP_X;
    }
  });
  visiting.delete(id);
  memo[id] = Math.max(LETTER_CARD_W, total);
  return memo[id];
}

function depthsOf(nodes: LetterNode[]): Record<string, number> {
  const byId = Object.fromEntries(nodes.map((node) => [node.id, node]));
  const memo: Record<string, number> = {};
  const walk = (id: string, seen: Set<string>): number => {
    if (memo[id] != null) {
      return memo[id];
    }
    if (seen.has(id)) {
      return 0;
    }
    const node = byId[id];
    if (!node?.boss_id || !byId[node.boss_id]) {
      memo[id] = 0;
      return 0;
    }
    const next = new Set(seen);
    next.add(id);
    const depth = walk(node.boss_id, next) + 1;
    memo[id] = depth;
    return depth;
  };
  for (const node of nodes) {
    walk(node.id, new Set());
  }
  return memo;
}

function placeNode(
  id: string,
  left: number,
  top: number,
  byId: Record<string, LetterNode>,
  children: Record<string, string[]>,
  widths: Record<string, number>,
  placed: PlacedLetterNode[],
): void {
  const node = byId[id];
  const span = widths[id];
  const heading = node.heading || id;
  placed.push({
    id,
    x: left + Math.max(0, Math.floor((span - LETTER_CARD_W) / 2)),
    y: top,
    w: LETTER_CARD_W,
    h: LETTER_CARD_H,
    role: node.role,
    status: node.status,
    heading: id,
    title: heading === id ? "" : heading,
    summary: node.summary || "",
    boss_id: node.boss_id,
    model_token: node.model_token,
    thinking: node.thinking,
  });
  let cursor = left;
  for (const kid of children[id] || []) {
    placeNode(kid, cursor, top + LETTER_CARD_H + LETTER_GAP_Y, byId, children, widths, placed);
    cursor += widths[kid] + LETTER_GAP_X;
  }
}

export function layoutLetterTree(
  nodes: LetterNode[],
  width = 960,
  height = 640,
  padding = LETTER_PAD,
): LetterTreeLayout {
  const items = nodes.filter((node) => Boolean(node.id));
  const paneW = Math.max(width, 160);
  const paneH = Math.max(height, 160);
  const pad = Math.max(padding, 8);
  const ids = new Set(items.map((node) => node.id));
  const edges: LetterTreeEdge[] = [];
  for (const node of items) {
    if (node.boss_id && ids.has(node.boss_id)) {
      edges.push({ from: node.boss_id, to: node.id });
    }
  }
  if (items.length === 0) {
    return { nodes: [], edges, width: paneW, height: paneH };
  }
  const byId = Object.fromEntries(items.map((node) => [node.id, node]));
  const children = kidsOf(items);
  const roots = items
    .filter((node) => !node.boss_id || !ids.has(node.boss_id))
    .map((node) => node.id);
  const widths: Record<string, number> = {};
  for (const node of items) {
    subtreeWidth(node.id, children, widths);
  }
  let contentW = pad * 2;
  if (roots.length) {
    contentW += roots.reduce((sum, id) => sum + widths[id], 0) + LETTER_GAP_X * (roots.length - 1);
  }
  const depths = depthsOf(items);
  const rowCount = (Object.values(depths).length ? Math.max(...Object.values(depths)) : 0) + 1;
  const contentH = pad * 2 + rowCount * LETTER_CARD_H + Math.max(rowCount - 1, 0) * LETTER_GAP_Y;
  const boardW = Math.max(paneW, contentW);
  const boardH = Math.max(paneH, contentH);
  const originX = pad + Math.max(0, Math.floor((boardW - contentW) / 2));
  const originY = pad + Math.max(0, Math.floor((boardH - contentH) / 2));
  const placed: PlacedLetterNode[] = [];
  let cursor = originX;
  for (const id of roots) {
    placeNode(id, cursor, originY, byId, children, widths, placed);
    cursor += widths[id] + LETTER_GAP_X;
  }
  return { nodes: placed, edges, width: boardW, height: boardH };
}

export function letterEdgePath(
  from: Pick<PlacedLetterNode, "x" | "y" | "w" | "h">,
  to: Pick<PlacedLetterNode, "x" | "y" | "w" | "h">,
): string {
  const x1 = from.x + from.w / 2;
  const y1 = from.y + from.h;
  const x2 = to.x + to.w / 2;
  const y2 = to.y;
  const mid = y1 + (y2 - y1) / 2;
  return `M${x1} ${y1} L${x1} ${mid} L${x2} ${mid} L${x2} ${y2}`;
}
