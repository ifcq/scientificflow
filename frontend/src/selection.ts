import type { Link } from "./types";
import type { Point } from "./layout";

export type Bounds = {left:number; top:number; right:number; bottom:number};
export const edgeId = (link: Link) => `${link.target_node}:${link.target_port}`;

export function rectangle(a: Point, b: Point): Bounds {
  return {left:Math.min(a.x,b.x), top:Math.min(a.y,b.y), right:Math.max(a.x,b.x), bottom:Math.max(a.y,b.y)};
}

export function overlaps(a: Bounds, b: Bounds) {
  return a.left <= b.right && a.right >= b.left && a.top <= b.bottom && a.bottom >= b.top;
}

export function internalEdges(ids: string[], links: Link[]) {
  const nodes = new Set(ids);
  return links.filter(link => nodes.has(link.source_node) && nodes.has(link.target_node)).map(edgeId);
}

export function combine(ids: string[], hits: string[], additive: boolean) {
  return additive ? [...new Set([...ids, ...hits])] : hits;
}

// Screen-space bounds already account for viewport translation, zoom and expanded nodes.
export function hitTest(canvas: HTMLElement, box: Bounds) {
  const nodes: string[] = [], edges: string[] = [];
  canvas.querySelectorAll<HTMLElement>(".react-flow__node[data-id]").forEach(node => {
    if (overlaps(box, node.getBoundingClientRect())) nodes.push(node.dataset.id!);
  });
  // A node selection carries only its internal wires. A wire-only box may
  // cross several curves. Test the paths themselves, not just their bounds.
  if (!nodes.length) canvas.querySelectorAll<SVGPathElement>(".react-flow__edge-path").forEach(path => {
    if (!overlaps(box, path.getBoundingClientRect())) return;
    const matrix = path.getScreenCTM(), id = path.closest("[data-id]")?.getAttribute("data-id");
    if (!matrix || !id) return;
    const length = path.getTotalLength();
    const steps = Math.max(1, Math.min(4096, Math.ceil(length * Math.hypot(matrix.a, matrix.b) / 4)));
    for (let i=0; i<=steps; i++) {
      const p = path.getPointAtLength(length * i / steps).matrixTransform(matrix);
      if (p.x >= box.left-2 && p.x <= box.right+2 && p.y >= box.top-2 && p.y <= box.bottom+2) {
        edges.push(id);
        break;
      }
    }
  });
  return {nodes, edges};
}
