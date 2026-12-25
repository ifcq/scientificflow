import type { BoardView, EditorNode } from "./types";

export type Point = { x: number; y: number };
export type LayoutDraft = { id: string; phase: "dragging"; ids?: string[]; positions?: Map<string, Point> } |
  { id: string; phase: "saving"; position: Point; positions?: Map<string, Point> };
export type BoardSnapshot = { view: BoardView | null; draft: LayoutDraft | null };

/** A local gesture is presentation-only. The Python board remains authoritative. */
export function displayPosition(
  model: Pick<EditorNode, "id" | "x" | "y">, previous: Point | undefined, draft: LayoutDraft | null,
): Point {
  const saved = draft?.positions?.get(model.id);
  if (saved) return saved;
  if (draft?.phase === "saving") {
    if (draft.id === model.id) return draft.position;
  } else if (previous && (draft?.id === model.id || draft?.ids?.includes(model.id))) {
    return previous;
  }
  return { x: model.x, y: model.y };
}

/** Apply a confirmed/recovered server snapshot and settle the matching move in one update. */
export function acceptView(snapshot: BoardSnapshot, view: BoardView, settledMove?: string): BoardSnapshot {
  const switched = snapshot.view !== null &&
    (snapshot.view.board?.id !== view.board?.id || snapshot.view.project?.id !== view.project?.id);
  return { view, draft: switched || settledMove === snapshot.draft?.id ? null : snapshot.draft };
}

export function cancelMove(snapshot: BoardSnapshot, id: string): BoardSnapshot {
  return snapshot.draft?.id === id ? { ...snapshot, draft: null } : snapshot;
}

type Box = Point & {width: number; height: number};

/** Search the visible area first. If full, use the first clear row below it. */
export function freePosition(view: Box, occupied: Box[], size = {width: 232, height: 270}): Point {
  const left = view.x, top = view.y;
  const right = left + Math.max(0, view.width - size.width);
  const bottom = top + Math.max(0, view.height - size.height);
  const boxes = occupied.filter(b => b.x + b.width + 28 > left && b.x < right + size.width + 28);
  const rows = [...new Set([top, ...boxes.map(b => b.y + b.height + 24).filter(y => y > top)])];
  rows.sort((a,b) => a-b);
  boxes.sort((a,b) => a.x-b.x);
  for (const y of rows) {
    if (y > bottom) break;
    let x = left;
    for (const b of boxes) {
      if (b.y + b.height + 24 <= y || b.y >= y + size.height + 24) continue;
      if (b.x >= x + size.width + 28) break;
      x = Math.max(x, b.x + b.width + 28);
    }
    if (x <= right) return {x,y};
  }
  let y = top;
  for (const b of boxes.sort((a,b) => a.y-b.y)) {
    if (b.x >= left + size.width + 28) continue;
    if (b.y >= y + size.height + 24) break;
    y = Math.max(y, b.y + b.height + 24);
  }
  return {x:left, y};
}
