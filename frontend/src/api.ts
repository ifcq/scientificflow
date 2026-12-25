import { desktopApi } from "./desktop";
import type { Bootstrap, BoardView, Command, CommandResponse, ResultPreview, Scope, ProjectCommand } from "./types";

const token = document.querySelector<HTMLMetaElement>('meta[name="sf-token"]')?.content;

async function checked(response: Response): Promise<Response> {
  if (!response.ok) {
    let detail: unknown;
    try { detail = ((await response.json()) as {detail?: unknown}).detail; } catch { /* non-JSON error */ }
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return response;
}

const resultPath = (node: string, port: string) =>
  `/api/result/${encodeURIComponent(node)}/${encodeURIComponent(port)}`;
const scopeQuery = (scope: Scope) => new URLSearchParams({board: scope.board, project: scope.project}).toString();

async function request<T>(path: string, payload?: Record<string, unknown>): Promise<T> {
  const response = await fetch(path, {
    method: payload === undefined ? "GET" : "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      "X-ScientificFlow-Token": token ?? "",
      ...(payload === undefined ? {} : { "Content-Type": "application/json" }),
    },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  });
  return (await (await checked(response)).json()) as T;
}
const web = {
  bootstrap: () => request<Bootstrap>("/api/bootstrap"),
  state: (scope: Scope) => request<BoardView>(`/api/state?${scopeQuery(scope)}`),
  poll: async (scope: Scope, key: string | null): Promise<BoardView | null> => {
    if (!key) return web.state(scope);
    const response = await checked(await fetch(`/api/state?${scopeQuery(scope)}&since=${encodeURIComponent(key)}`, {
      cache: "no-store", headers: {"X-ScientificFlow-Token": token ?? ""},
    }));
    return response.status === 204 ? null : await response.json() as BoardView;
  },
  command: (scope: Scope, action: Command, payload: Record<string, unknown>) =>
    request<CommandResponse>(`/api/command/${action}?${scopeQuery(scope)}`, payload),
  projectCommand: (scope: Scope, action: ProjectCommand, payload: Record<string, unknown>) =>
    request<CommandResponse>(`/api/project/command/${action}?${scopeQuery(scope)}`, payload),
  preview: (scope: Scope, node: string, port: string, path: number[], offset: number) =>
    request<ResultPreview>(`${resultPath(node, port)}/preview?path=${path.join(".")}&offset=${offset}&${scopeQuery(scope)}`),
  exportObject: async (scope: Scope, node: string, port: string, key: string): Promise<Blob> => {
    const response = await checked(await fetch(`${resultPath(node, port)}/download?${scopeQuery(scope)}&result_key=${encodeURIComponent(key)}`, {
      credentials: "same-origin", cache: "no-store",
      headers: {"X-ScientificFlow-Token": token ?? ""},
    }));
    return await response.blob();
  },
  importObject: async (scope: Scope, file: File, x: number, y: number): Promise<CommandResponse> => {
    const response = await checked(await fetch(`/api/object/import?x=${x}&y=${y}&${scopeQuery(scope)}`, {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"X-ScientificFlow-Token": token ?? "", "Content-Type": "application/octet-stream"},
      body: file,
    }));
    return await response.json() as CommandResponse;
  },
  saveProject: async (scope: Scope): Promise<Blob> => {
    const response = await checked(await fetch(`/api/project/download?${scopeQuery(scope)}`, {
      credentials: "same-origin", cache: "no-store", headers: {"X-ScientificFlow-Token": token ?? ""},
    }));
    return await response.blob();
  },
  openProject: async (scope: Scope, file: File): Promise<CommandResponse> => {
    const response = await checked(await fetch(`/api/project/open?${scopeQuery(scope)}`, {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"X-ScientificFlow-Token": token ?? "", "Content-Type": "application/octet-stream"},
      body: file,
    }));
    return await response.json() as CommandResponse;
  },
};

const bridge = (window as Window & { chrome?: { webview?: Parameters<typeof desktopApi>[0] } }).chrome?.webview;
export const desktop = bridge && location.origin === "https://app.scientificflow.invalid" ? desktopApi(bridge) : null;
export const api = desktop ? {...web, ...desktop} : web;
