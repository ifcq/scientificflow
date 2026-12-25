import type { ComponentType } from "react";
import type { ResultPreview } from "../types";

export interface RendererProps {
  data: ResultPreview;
}
export type ResultRenderer = ComponentType<RendererProps>;

const renderers = new Map<string, ResultRenderer>();
const types = new Map<string, string>();

/** Register trusted frontend code. Result data can only select a registered ID. */
export function registerResultRenderer(id: string, renderer: ResultRenderer, objectType?: string) {
  if (!/^[a-zA-Z][a-zA-Z0-9_.-]{0,79}$/.test(id) || renderers.has(id))
    throw new Error("Invalid or duplicate result renderer: " + id);
  if (objectType && types.has(objectType))
    throw new Error("A renderer is already registered for " + objectType);
  renderers.set(id, renderer);
  if (objectType) types.set(objectType, id);
}

export function resolveResultRenderer(data: ResultPreview) {
  const id = data.kind === "display" ? (data.renderer ?? "json") : types.get(data.type);
  return {id, component: id ? renderers.get(id) : undefined};
}
